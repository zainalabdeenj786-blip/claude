#!/usr/bin/env python3
"""trader-futures: day-trade CME micro futures, from scan to ticket. Standard library only.

Same steps as the stock skills, sized in contracts instead of shares:

  specs     the contracts it knows: multiplier, tick, exchange, session times
  scan      every contract on your list: price, change, overnight and prior-day
            levels, the opening range and whether it has broken out
  check     one contract, bar by bar: waiting / triggered / expired / not yet
  plan      stop and target from the entry, rounded to the tick
  size      whole contracts that fit your max loss (with slippage and fees),
            your contract cap and your margin -> trader/futures/orders.json
  risk      PASS or BLOCK for each order, recorded by fingerprint
  ticket    show / approve / decline / result / flatten / log

It never talks to a broker and never places anything. An order reaches the
market only after `risk` passes that exact order today, you type an explicit
yes for that one order, and you click Allow once on Claude's own card.

    python3 futures.py specs
    python3 futures.py scan
    python3 futures.py check MES --side long
    python3 futures.py plan --stop or-mid --target 2R
    python3 futures.py size
    python3 futures.py risk
    python3 futures.py ticket show
    python3 futures.py ticket approve --index 1 --reply "yes"

Data: Yahoo Finance chart JSON for the continuous front contract (MES=F),
5-minute bars, free and unofficial. Times are New York time. --now
"2026-12-09 10:15" pins the clock; --offline DIR reads DIR/<ROOT>.json.
Exchange holidays are not modelled: check CME's holiday calendar.
"""

import argparse
import datetime
import hashlib
import json
import math
import os
import re
import sys
import time
import urllib.error
import urllib.request

UA = "Mozilla/5.0 (compatible; day-trader-skill/2.0; trader-futures)"
HOSTS = ("query2", "query1")

# root: name, exchange, multiplier ($ per 1.00 point), tick, rth open/close (New York), micro?, full-size twin
SPECS = {
    "MES": ("Micro E-mini S&P 500", "CME", 5.0, 0.25, "09:30", "16:00", True, "ES", "index"),
    "MNQ": ("Micro E-mini Nasdaq-100", "CME", 2.0, 0.25, "09:30", "16:00", True, "NQ", "index"),
    "MYM": ("Micro E-mini Dow", "CBOT", 0.5, 1.0, "09:30", "16:00", True, "YM", "index"),
    "M2K": ("Micro E-mini Russell 2000", "CME", 5.0, 0.10, "09:30", "16:00", True, "RTY", "index"),
    "MGC": ("Micro Gold", "COMEX", 10.0, 0.10, "08:20", "13:30", True, "GC", "metal"),
    "MCL": ("Micro WTI Crude Oil", "NYMEX", 100.0, 0.01, "09:00", "14:30", True, "CL", "energy"),
    "ES": ("E-mini S&P 500", "CME", 50.0, 0.25, "09:30", "16:00", False, None, "index"),
    "NQ": ("E-mini Nasdaq-100", "CME", 20.0, 0.25, "09:30", "16:00", False, None, "index"),
    "YM": ("E-mini Dow", "CBOT", 5.0, 1.0, "09:30", "16:00", False, None, "index"),
    "RTY": ("E-mini Russell 2000", "CME", 50.0, 0.10, "09:30", "16:00", False, None, "index"),
    "GC": ("Gold", "COMEX", 100.0, 0.10, "08:20", "13:30", False, None, "metal"),
    "CL": ("WTI Crude Oil", "NYMEX", 1000.0, 0.01, "09:00", "14:30", False, None, "energy"),
}
MONTH_CODES = {3: "H", 6: "M", 9: "U", 12: "Z"}

DEFAULTS = {
    "budget": 5000, "cash_buffer_pct": 10, "max_loss_per_trade_usd": 50, "max_daily_loss_usd": 150,
    "max_trades_per_day": 3, "min_reward_risk": 1.0, "flat_by": "15:55", "no_entries_after": "15:30",
    "paper": True,
}
FUT_DEFAULTS = {
    "broker": "ibkr", "symbols": ["MES", "MNQ", "MYM", "M2K", "MGC", "MCL"], "max_contracts": 1,
    "allow_full_size": False, "allow_short": False, "slippage_ticks": 1, "commission_per_side_usd": 0.0,
    "margin_usd": {}, "or_minutes": 15, "prop": None,
}

YES_WORDS = ("yes", "y")
BATCH_WORDS = {"all", "every", "everything", "rest", "remaining", "them", "both", "batch", "each"}
DOUBT_WORDS = {"no", "not", "dont", "don't", "wait", "cancel", "stop", "but", "maybe", "later",
               "hold", "unless", "if"}


class FutError(Exception):
    pass


# ---------------------------------------------------------------- time (New York, no tz files)

def _nth_weekday(year, month, weekday, n):
    d = datetime.date(year, month, 1)
    d += datetime.timedelta(days=(weekday - d.weekday()) % 7)
    return d + datetime.timedelta(weeks=n - 1)


def eastern_offset(utc_naive):
    y = utc_naive.year
    start = datetime.datetime.combine(_nth_weekday(y, 3, 6, 2), datetime.time(7, 0))
    end = datetime.datetime.combine(_nth_weekday(y, 11, 6, 1), datetime.time(6, 0))
    return -4 if start <= utc_naive < end else -5


def et_from_epoch(ts):
    utc = datetime.datetime(1970, 1, 1) + datetime.timedelta(seconds=int(ts))
    return utc + datetime.timedelta(hours=eastern_offset(utc))


def now_et(pinned=None):
    if pinned:
        return datetime.datetime.strptime(pinned, "%Y-%m-%d %H:%M")
    return et_from_epoch(time.time())


def hhmm(s):
    h, m = s.split(":")
    return datetime.time(int(h), int(m))


def at(day, s):
    return datetime.datetime.combine(day, hhmm(s))


def globex_open(t):
    """CME Globex: Sunday 18:00 to Friday 17:00 New York, with a daily halt 17:00-18:00.
    Holidays are not modelled."""
    wd, tm = t.weekday(), t.time()
    if wd == 5:
        return False
    if wd == 6:
        return tm >= datetime.time(18, 0)
    if wd == 4 and tm >= datetime.time(17, 0):
        return False
    return not (datetime.time(17, 0) <= tm < datetime.time(18, 0))


def prev_weekday(day):
    day -= datetime.timedelta(days=1)
    while day.weekday() >= 5:
        day -= datetime.timedelta(days=1)
    return day


def front_contract(root, today):
    """Front quarterly contract for the equity-index futures, with the roll date
    (8 days before the third-Friday expiry, when volume usually moves on)."""
    spec = SPECS[root]
    if spec[8] != "index":
        return None
    y, m = today.year, today.month
    for _ in range(6):
        qm = ((m - 1) // 3 + 1) * 3
        if qm > 12:
            qm, y = 3, y + 1
        expiry = _nth_weekday(y, qm, 4, 3)
        roll = expiry - datetime.timedelta(days=8)
        if today <= expiry:
            code = "%s%s%d" % (root, MONTH_CODES[qm], y % 10)
            nxt_m, nxt_y = (qm + 3, y) if qm < 12 else (3, y + 1)
            nxt = "%s%s%d" % (root, MONTH_CODES[nxt_m], nxt_y % 10)
            return {"contract": code, "expires": expiry.isoformat(), "roll": roll.isoformat(),
                    "next": nxt, "rolling": today >= roll}
        m = qm + 1
        if m > 12:
            m, y = 1, y + 1
    return None


# ---------------------------------------------------------------- files

class Store:
    def __init__(self, base):
        self.base = base
        self.fdir = os.path.join(base, "futures")

    def path(self, name):
        return os.path.join(self.fdir, name)

    def read(self, name, default=None):
        p = self.path(name)
        if not os.path.exists(p):
            return default
        with open(p) as f:
            return json.load(f)

    def write(self, name, data):
        os.makedirs(self.fdir, exist_ok=True)
        p = self.path(name)
        tmp = p + ".tmp"
        with open(tmp, "w") as f:
            json.dump(data, f, indent=2)
            f.write("\n")
        os.replace(tmp, p)
        return p

    def config(self):
        p = os.path.join(self.base, "config.json")
        cfg = dict(DEFAULTS)
        if os.path.exists(p):
            with open(p) as f:
                cfg.update(json.load(f))
        fut = dict(FUT_DEFAULTS)
        fut.update(cfg.get("futures") or {})
        cfg["futures"] = fut
        return cfg


# ---------------------------------------------------------------- data

def _open_url(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def fetch_chart(root, offline=None, rng="5d"):
    if offline:
        p = os.path.join(offline, "%s.json" % root)
        if not os.path.exists(p):
            raise FutError("no offline file %s" % p)
        with open(p) as f:
            return json.load(f)
    path = "/v8/finance/chart/%s%%3DF?range=%s&interval=5m&includePrePost=true" % (root, rng)
    last = "no answer"
    for host in HOSTS:
        try:
            return json.loads(_open_url("https://%s.finance.yahoo.com%s" % (host, path)))
        except urllib.error.HTTPError as e:
            last = "HTTP %d" % e.code
        except (urllib.error.URLError, OSError, ValueError) as e:
            last = str(e)
    raise FutError("Yahoo chart for %s=F: %s" % (root, last))


def parse_bars(chart):
    try:
        r = chart["chart"]["result"][0]
        ts = r.get("timestamp") or []
        q = r["indicators"]["quote"][0]
    except (KeyError, IndexError, TypeError):
        raise FutError("unexpected chart shape")
    bars = []
    for i, t in enumerate(ts):
        o, h, l, c = q["open"][i], q["high"][i], q["low"][i], q["close"][i]
        if None in (o, h, l, c):
            continue
        v = (q.get("volume") or [0] * len(ts))[i] or 0
        bars.append({"t": et_from_epoch(t), "o": o, "h": h, "l": l, "c": c, "v": v})
    return bars


GRACE = datetime.timedelta(minutes=1)   # Yahoo can still revise a bar just after it ends


def complete(bars, now):
    return [b for b in bars if b["t"] + datetime.timedelta(minutes=5) + GRACE <= now]


# ---------------------------------------------------------------- analysis

def rnd(x, tick, mode="near"):
    n = x / tick
    n = math.floor(n + 1e-9) if mode == "down" else math.ceil(n - 1e-9) if mode == "up" else round(n)
    return round(n * tick, 6)


def levels(root, bars, now, or_minutes):
    spec = SPECS[root]
    today = now.date()
    rth_open, rth_close = at(today, spec[4]), at(today, spec[5])
    or_end = rth_open + datetime.timedelta(minutes=or_minutes)
    done = complete(bars, now)
    out = {"root": root, "date": today.isoformat(), "rth_open": spec[4], "or_end": or_end.strftime("%H:%M")}
    if not done:
        raise FutError("%s: no completed bars" % root)
    out["last"] = done[-1]["c"]
    out["last_time"] = done[-1]["t"].strftime("%Y-%m-%d %H:%M")
    pday = prev_weekday(today)
    prior = [b for b in done if b["t"].date() == pday and at(pday, spec[4]) <= b["t"] < at(pday, spec[5])]
    if prior:
        out["prior_high"] = max(b["h"] for b in prior)
        out["prior_low"] = min(b["l"] for b in prior)
    settle = [b for b in done if b["t"] < at(pday, "17:00") and b["t"].date() == pday]
    if settle:
        out["prior_close"] = settle[-1]["c"]
        out["change_pct"] = round((out["last"] / out["prior_close"] - 1) * 100, 2)
    on = [b for b in done if at(pday, "18:00") <= b["t"] < rth_open]
    if on:
        out["on_high"] = max(b["h"] for b in on)
        out["on_low"] = min(b["l"] for b in on)
    orb = [b for b in done if rth_open <= b["t"] < or_end]
    need = or_minutes // 5
    if now < or_end or len(orb) < need:
        out["or_status"] = "forming" if now >= rth_open else "not open yet"
        return out, None
    out["or_high"] = max(b["h"] for b in orb)
    out["or_low"] = min(b["l"] for b in orb)
    out["or_mid"] = (out["or_high"] + out["or_low"]) / 2
    out["or_status"] = "set"
    after = [b for b in done if or_end <= b["t"] < rth_close]
    return out, after


def check(root, bars, now, cfg, side="long"):
    fut = cfg["futures"]
    lv, after = levels(root, bars, now, int(fut["or_minutes"]))
    res = {"root": root, "side": side, "as_of": now.strftime("%Y-%m-%d %H:%M"), "levels": lv}
    if after is None:
        res["status"] = "not yet"
        res["reason"] = "opening range %s until %s" % (lv["or_status"], lv["or_end"])
        return res
    cutoff = at(now.date(), cfg["no_entries_after"])
    for b in after:
        if b["t"] + datetime.timedelta(minutes=5) > cutoff:
            break
        hit = b["c"] > lv["or_high"] if side == "long" else b["c"] < lv["or_low"]
        if hit:
            res["status"] = "triggered"
            res["entry"] = b["c"]
            res["bar"] = b["t"].strftime("%H:%M")
            res["reason"] = "%s 5-minute bar closed at %s, %s the opening range %s" % (
                b["t"].strftime("%H:%M"), fmt(b["c"], root), "above" if side == "long" else "below",
                fmt(lv["or_high"] if side == "long" else lv["or_low"], root))
            return res
    if now >= cutoff:
        res["status"] = "expired"
        res["reason"] = "no close beyond the range before %s" % cfg["no_entries_after"]
        return res
    edge = lv["or_high"] if side == "long" else lv["or_low"]
    res["status"] = "waiting"
    res["reason"] = "last %s, needs a 5-minute close %s %s (%s points away)" % (
        fmt(lv["last"], root), "above" if side == "long" else "below", fmt(edge, root),
        fmt(abs(edge - lv["last"]), root))
    return res


def fmt(x, root):
    tick = SPECS[root][3]
    dec = 0 if float(tick).is_integer() else len(repr(float(tick)).split(".")[1])
    return ("%%.%df" % dec) % x


def money(x):
    return "${:,.2f}".format(x)


# ---------------------------------------------------------------- plan / size

def make_plan(entry_info, stop_mode, target_mode, cfg, price=None):
    root, side = entry_info["root"], entry_info["side"]
    lv = entry_info["levels"]
    tick, mult = SPECS[root][3], SPECS[root][2]
    entry = price if price is not None else entry_info.get("entry")
    if entry is None:
        raise FutError("no entry: run check until it says triggered, or pass --entry PRICE")
    sgn = 1 if side == "long" else -1
    m = re.match(r"^(or-mid|or-opposite|points:([\d.]+)|price:([\d.]+))$", stop_mode)
    if not m:
        raise FutError("--stop is or-mid, or-opposite, points:N or price:P")
    if stop_mode == "or-mid":
        stop = lv.get("or_mid")
    elif stop_mode == "or-opposite":
        stop = lv.get("or_low") if side == "long" else lv.get("or_high")
    elif m.group(2):
        stop = entry - sgn * float(m.group(2))
    else:
        stop = float(m.group(3))
    if stop is None:
        raise FutError("no opening range yet for %s" % stop_mode)
    stop = rnd(stop, tick, "down" if side == "long" else "up")
    risk = (entry - stop) * sgn
    if risk <= 0:
        raise FutError("stop %s is not %s the entry %s" % (fmt(stop, root), "below" if side == "long" else "above",
                                                           fmt(entry, root)))
    if risk < 2 * tick:
        raise FutError("stop is %s points away, under two ticks: the spread alone could hit it" % fmt(risk, root))
    tm = re.match(r"^(?:([\d.]+)R|price:([\d.]+))$", target_mode)
    if not tm:
        raise FutError("--target is 1R, 2R (any multiple) or price:P")
    target = entry + sgn * risk * float(tm.group(1)) if tm.group(1) else float(tm.group(2))
    target = rnd(target, tick, "down" if side == "long" else "up")
    reward = (target - entry) * sgn
    if reward <= 0:
        raise FutError("target %s is on the wrong side of the entry" % fmt(target, root))
    return {"root": root, "side": side, "entry": entry, "stop": stop, "target": target,
            "risk_points": round(risk, 6), "reward_points": round(reward, 6),
            "reward_risk": round(reward / risk, 2), "risk_per_contract_usd": round(risk * mult, 2),
            "flat_by": cfg["flat_by"], "stop_mode": stop_mode, "target_mode": target_mode,
            "date": entry_info["as_of"][:10], "levels": lv}


def size(plan, cfg):
    fut = cfg["futures"]
    root = plan["root"]
    name, exch, mult, tick = SPECS[root][:4]
    tick_value = mult * tick
    slip = float(fut["slippage_ticks"]) * tick_value
    fees = 2 * float(fut["commission_per_side_usd"])
    per = plan["risk_points"] * mult + slip + fees
    max_loss = float(cfg["max_loss_per_trade_usd"])
    limits = {"max loss": int(max_loss // per), "contract cap": int(fut["max_contracts"])}
    prop = fut.get("prop")
    margin = None if prop else (fut.get("margin_usd") or {}).get(root)
    avail = float(cfg["budget"]) * (1 - float(cfg["cash_buffer_pct"]) / 100)
    if margin:
        limits["margin"] = int(avail // float(margin))
    if prop and prop.get("max_contracts_firm"):
        limits["firm contract limit"] = int(prop["max_contracts_firm"])
    qty = min(limits.values())
    by = min(limits, key=lambda k: limits[k])
    if qty < 1:
        if by == "max loss":
            raise FutError("one %s contract risks %s at the stop (%s points x $%g + slippage %s + fees %s), "
                           "over your %s max loss. Use a tighter stop or a smaller contract; never a bigger "
                           "max loss to fit." % (root, money(per), fmt(plan["risk_points"], root), mult,
                                                 money(slip), money(fees), money(max_loss)))
        if by == "margin":
            raise FutError("one %s contract needs %s margin; you have %s after your cash buffer"
                           % (root, money(float(margin)), money(avail)))
        raise FutError("max_contracts is %s" % fut["max_contracts"])
    fc = front_contract(root, datetime.date.fromisoformat(plan["date"]))
    order = {
        "root": root, "name": name, "exchange": exch,
        "contract": fc["contract"] if fc else "%s front month" % root,
        "action": "BUY" if plan["side"] == "long" else "SELL", "side": plan["side"], "qty": qty,
        "type": "MKT", "tif": "DAY", "order_class": "bracket",
        "stop_loss": plan["stop"], "take_profit": plan["target"], "entry_ref": plan["entry"],
        "risk_points": plan["risk_points"], "multiplier": mult,
        "max_loss_usd": round(per * qty, 2), "reward_usd": round(plan["reward_points"] * mult * qty, 2),
        "decided_by": by, "date": plan["date"], "flat_by": plan["flat_by"], "closes": False,
        "margin_usd": float(margin) * qty if margin else None,
    }
    if fc:
        order["roll"] = fc
    order["why"] = "%s %s opening-range breakout: %d contract%s, bound by your %s (%s at the stop incl. %s slippage)" % (
        root, plan["side"], qty, "" if qty == 1 else "s", by, money(order["max_loss_usd"]), money(slip * qty))
    return order


def fingerprint(o):
    keys = ("root", "contract", "action", "qty", "type", "tif", "stop_loss", "take_profit", "closes", "date")
    return hashlib.sha256(json.dumps({k: o.get(k) for k in keys}, sort_keys=True).encode()).hexdigest()[:16]


# ---------------------------------------------------------------- risk

def day_log(store, day):
    log = store.read("state.json", {"entries": []})
    return [e for e in log["entries"] if e.get("date") == day]


def risk_check(order, cfg, store, now, latest=None):
    fut = cfg["futures"]
    reasons, notes = [], []
    root = order.get("root")
    if root not in SPECS:
        return ["unknown contract %r" % root], notes
    spec = SPECS[root]
    if not spec[6] and not fut["allow_full_size"]:
        reasons.append("%s is a full-size contract (%s per point); allow_full_size is off. Use %s" % (
            root, money(spec[2]), [k for k, v in SPECS.items() if v[7] == root][0]))
    if root not in fut["symbols"] and spec[6]:
        notes.append("%s is not on your futures symbols list" % root)
    qty = order.get("qty")
    if not isinstance(qty, int) or qty < 1:
        reasons.append("quantity must be a whole number of contracts")
        qty = 0
    if order.get("type") not in ("MKT", "LMT"):
        reasons.append("order type must be MKT or LMT")
    day = now.date().isoformat()
    if order.get("date") != day:
        reasons.append("order is dated %s, not today (%s): plan it again" % (order.get("date"), day))
    if not globex_open(now):
        reasons.append("Globex is closed at %s New York (open Sun 18:00 to Fri 17:00, halt 17:00-18:00)"
                       % now.strftime("%a %H:%M"))
    today = day_log(store, day)
    fp = fingerprint(order)
    if any(e.get("fingerprint") == fp and e.get("status") == "placed" for e in today):
        reasons.append("this exact order was already placed today")
    if order.get("closes"):
        notes.append("closes an open position: day limits and the entry window do not apply")
        return reasons, notes
    long_ = order.get("action") == "BUY"
    if not long_ and not fut["allow_short"]:
        reasons.append("short futures are off (futures.allow_short false)")
    if qty > int(fut["max_contracts"]):
        reasons.append("%d contracts is over your cap of %s" % (qty, fut["max_contracts"]))
    stop, tgt, entry = order.get("stop_loss"), order.get("take_profit"), order.get("entry_ref")
    if stop is None:
        reasons.append("no stop-loss: every futures entry needs one")
        return reasons, notes
    sgn = 1 if long_ else -1
    if entry is None or (entry - stop) * sgn <= 0:
        reasons.append("stop-loss is on the wrong side of the entry")
        return reasons, notes
    if tgt is None or (tgt - entry) * sgn <= 0:
        reasons.append("take-profit is missing or on the wrong side of the entry")
    ref = entry
    if latest is not None:
        ref = max(entry, latest) if long_ else min(entry, latest)
        if ref != entry:
            notes.append("price has moved to %s since the signal; risk measured from there" % fmt(latest, root))
    tick_value = spec[2] * spec[3]
    per = (ref - stop) * sgn * spec[2] + float(fut["slippage_ticks"]) * tick_value + 2 * float(
        fut["commission_per_side_usd"])
    loss = per * qty
    if loss > float(cfg["max_loss_per_trade_usd"]) + 1e-9:
        reasons.append("loss at the stop %s is over your %s max loss per trade" % (
            money(loss), money(float(cfg["max_loss_per_trade_usd"]))))
    if tgt is not None and (tgt - entry) * sgn > 0:
        rr = (tgt - ref) * sgn / ((ref - stop) * sgn)
        if rr + 1e-9 < float(cfg["min_reward_risk"]):
            reasons.append("reward:risk %.2f is under your minimum %s" % (rr, cfg["min_reward_risk"]))
    latest_by_fp = {}
    for e in today:
        latest_by_fp[e.get("fingerprint")] = e
    entries = [e for e in latest_by_fp.values() if e.get("status") in ("approved", "placed") and not e.get("closes")]
    committed = sum(float(e.get("max_loss_usd") or 0) for e in entries)
    if committed + loss > float(cfg["max_daily_loss_usd"]) + 1e-9:
        reasons.append("today's risk would be %s, over your %s daily loss limit" % (
            money(committed + loss), money(float(cfg["max_daily_loss_usd"]))))
    placed = {e["fingerprint"] for e in entries if e.get("status") == "placed"}
    if len(placed) >= int(cfg["max_trades_per_day"]):
        reasons.append("already %d trades today, your limit is %s" % (len(placed), cfg["max_trades_per_day"]))
    d = now.date()
    start = at(d, spec[4]) + datetime.timedelta(minutes=int(fut["or_minutes"]))
    if now < start:
        reasons.append("no entries before %s (the opening range ends then)" % start.strftime("%H:%M"))
    if now >= at(d, cfg["no_entries_after"]):
        reasons.append("no new entries after %s" % cfg["no_entries_after"])
    if now >= at(d, cfg["flat_by"]):
        reasons.append("past your flat-by time %s" % cfg["flat_by"])
    prop = fut.get("prop")
    if prop:
        firm = prop.get("firm", "prop firm")
        left = prop.get("drawdown_left_usd")
        if left is None:
            reasons.append("drawdown left is unknown: put the distance to your %s drawdown limit in "
                           "futures.prop.drawdown_left_usd in trader/config.json" % firm)
        elif committed + loss > float(left) + 1e-9:
            reasons.append("today's risk %s would breach your %s drawdown (%s left): the account could fail" % (
                money(committed + loss), firm, money(float(left))))
        elif loss > 0.5 * float(left):
            notes.append("this one trade risks %s of the %s drawdown you have left" % (
                money(loss), money(float(left))))
        cap = prop.get("max_contracts_firm")
        if cap is not None and qty > int(cap):
            reasons.append("%d contracts is over your %s account limit of %s" % (qty, firm, cap))
        dll = prop.get("daily_loss_limit_usd")
        if dll is not None and committed + loss > float(dll) + 1e-9:
            reasons.append("today's risk %s would pass your %s daily loss limit %s" % (
                money(committed + loss), firm, money(float(dll))))
        close_by = prop.get("close_by")
        if close_by and hhmm(cfg["flat_by"]) > hhmm(close_by):
            reasons.append("your flat-by %s is after %s's close-by time %s" % (cfg["flat_by"], firm, close_by))
        margin = None
    else:
        margin = (fut.get("margin_usd") or {}).get(root)
    avail = float(cfg["budget"]) * (1 - float(cfg["cash_buffer_pct"]) / 100)
    if prop:
        pass
    elif not margin:
        reasons.append("margin for %s is unknown: put your broker's intraday margin in "
                       "futures.margin_usd.%s in trader/config.json" % (root, root))
    elif float(margin) * qty > avail:
        reasons.append("margin %s is over the %s you can use after your cash buffer" % (
            money(float(margin) * qty), money(avail)))
    roll = order.get("roll")
    if roll and roll.get("rolling"):
        notes.append("roll week: most volume has moved to %s; %s expires %s" % (
            roll["next"], roll["contract"], roll["expires"]))
    if not cfg.get("paper", True):
        notes.append("LIVE account: paper is false in your config")
    return reasons, notes


# ---------------------------------------------------------------- tickets

def ticket_text(i, n, o, status):
    acct = "PAPER" if o.get("paper", True) else "LIVE"
    root = o["root"]
    lines = ["ORDER %d of %d, %s account, %s" % (i, n, acct, o.get("broker", "ibkr").upper()),
             "  %s %d %s (%s, %s), market, good for today" % (o["action"], o["qty"], o["contract"], o["name"],
                                                             o["exchange"])]
    if not o.get("closes"):
        lines += ["  stop-loss %s   take-profit %s   (signal price %s)" % (
            fmt(o["stop_loss"], root), fmt(o["take_profit"], root), fmt(o["entry_ref"], root)),
            "  each 1.00 point = %s per contract; max loss about %s at the stop, %s at the target" % (
                money(o["multiplier"]), money(o["max_loss_usd"]), money(o["reward_usd"])),
            "  a stop can fill worse than its price in a fast market",
            "  flat by %s New York" % o["flat_by"]]
        if o.get("margin_usd"):
            lines.append("  margin held: about %s" % money(o["margin_usd"]))
        if o.get("roll"):
            r = o["roll"]
            lines.append("  contract %s expires %s%s" % (r["contract"], r["expires"],
                         "; ROLL WEEK, most volume is in %s" % r["next"] if r["rolling"] else ""))
        lines.append("  why: %s" % o.get("why", ""))
    else:
        lines.append("  closes your open %s position" % root)
    lines.append("  " + status)
    return "\n".join(lines)


def tv_symbol(o):
    """TradingView's name for the contract: MESZ2026 for a dated contract, MGC1! for the front month."""
    r = o.get("roll")
    if r:
        return "%s%s%s" % (o["root"], r["contract"][len(o["root"])], r["expires"][:4])
    return "%s1!" % o["root"]


def tradingview_text(o):
    root, tick = o["root"], SPECS[o["root"]][3]
    sym = tv_symbol(o)
    lines = ["  In TradingView (you place it, connected to your account):",
             "    1. Open the chart for %s%s" % (sym, "" if sym.endswith("1!") else
                                                     " (or %s1!, but order on the dated contract)" % root),
             "    2. Order panel: %s, Market, Quantity %d" % ("Buy" if o["action"] == "BUY" else "Sell", o["qty"])]
    if not o.get("closes"):
        sl_t = int(round(abs(o["entry_ref"] - o["stop_loss"]) / tick))
        tp_t = int(round(abs(o["take_profit"] - o["entry_ref"]) / tick))
        lines += ["    3. Tick Take profit, price %s (about %d ticks)" % (fmt(o["take_profit"], root), tp_t),
                  "    4. Tick Stop loss, price %s (about %d ticks). Use the PRICE, not ticks: the fill moves the "
                  "tick distance" % (fmt(o["stop_loss"], root), sl_t),
                  "    5. Check the panel's stop-loss dollar figure is near %s, then place it" % money(
                      o["max_loss_usd"]),
                  "    6. Close it by %s New York if neither has filled" % o["flat_by"]]
    else:
        lines.append("    3. Or use Flatten / Close position on %s in the account panel" % sym)
    lines.append("  Then tell me the fill price so I can record it.")
    return "\n".join(lines)


def order_status(o, store, day):
    fp = fingerprint(o)
    risk = store.read("risk.json", {"verdicts": []})["verdicts"]
    v = [x for x in risk if x["fingerprint"] == fp and x["date"] == day]
    log = [e for e in day_log(store, day) if e.get("fingerprint") == fp]
    if log:
        return "DECIDED: %s" % log[-1]["status"], False
    if not v:
        return "NOT READY: run risk first", False
    if v[-1]["verdict"] != "PASS":
        return "BLOCKED: %s" % "; ".join(v[-1]["reasons"]), False
    return "READY: risk PASS, waiting for your yes", True


def yes_for(reply, o):
    words = re.findall(r"[a-z0-9.']+", reply.lower())
    if not words or words[0] not in YES_WORDS:
        return False, "the reply does not start with yes"
    if BATCH_WORDS & set(words):
        return False, "one order per yes; a yes for several orders is not recorded"
    if DOUBT_WORDS & set(words[1:]):
        return False, "the reply has a condition or a doubt in it"
    others = {k.lower() for k in SPECS} - {o["root"].lower(), o["contract"].lower()}
    if others & set(words):
        return False, "the reply names a different contract"
    nums = [w for w in words if re.match(r"^\d+(\.\d+)?$", w)]
    if any(float(n) != o["qty"] for n in nums):
        return False, "the reply names a different quantity"
    return True, ""


# ---------------------------------------------------------------- commands

def cmd_specs(a, store, cfg):
    print("root  name                        exch    $/point  tick   $/tick   RTH (New York)  micro")
    for k, s in SPECS.items():
        print("%-5s %-27s %-7s %8s  %-5g %8s   %s-%s     %s" % (
            k, s[0], s[1], money(s[2]), s[3], money(s[2] * s[3]), s[4], s[5], "yes" if s[6] else "no"))
    print("Globex hours: Sunday 18:00 to Friday 17:00 New York, daily halt 17:00-18:00. Holidays not modelled.")


def cmd_scan(a, store, cfg):
    now = now_et(a.now)
    syms = a.symbols.upper().split(",") if a.symbols else cfg["futures"]["symbols"]
    rows, failed = [], []
    for root in syms:
        if root not in SPECS:
            failed.append("%s: unknown" % root)
            continue
        try:
            bars = parse_bars(fetch_chart(root, a.offline))
            long_ = check(root, bars, now, cfg, "long")
            short = check(root, bars, now, cfg, "short")
        except FutError as e:
            failed.append(str(e))
            continue
        lv = long_["levels"]
        if long_["status"] == "triggered":
            sig = "LONG ORB triggered %s at %s" % (long_["bar"], fmt(long_["entry"], root))
        elif short["status"] == "triggered":
            sig = "SHORT ORB triggered %s at %s" % (short["bar"], fmt(short["entry"], root))
        elif long_["status"] == "not yet":
            sig = long_["reason"]
        else:
            sig = "inside the range" if long_["status"] == "waiting" else long_["status"]
        rows.append({"root": root, "signal": sig, "long": long_, "short": short, "levels": lv})
        ch = "%+.2f%%" % lv["change_pct"] if "change_pct" in lv else "n/a"
        print("%-4s %12s %8s  ON %s-%s  prior %s-%s  OR %s  %s" % (
            root, fmt(lv["last"], root), ch,
            fmt(lv["on_low"], root) if "on_low" in lv else "?", fmt(lv["on_high"], root) if "on_high" in lv else "?",
            fmt(lv["prior_low"], root) if "prior_low" in lv else "?",
            fmt(lv["prior_high"], root) if "prior_high" in lv else "?",
            "%s-%s" % (fmt(lv["or_low"], root), fmt(lv["or_high"], root)) if "or_high" in lv else "-", sig))
    for f in failed:
        print("failed: %s" % f)
    data = {"as_of": now.strftime("%Y-%m-%d %H:%M"), "rows": rows, "failed": failed}
    if not a.no_write:
        store.write("watchlist.json", data)
        print("Wrote %s. Last price = last completed 5-minute bar of the front contract (Yahoo, delayed)."
              % store.path("watchlist.json"))
    print("A breakout is a rule firing, not a prediction. Not financial advice.")
    return 0 if rows else 1


def cmd_check(a, store, cfg):
    now = now_et(a.now)
    root = a.root.upper()
    if root not in SPECS:
        raise FutError("unknown contract %s (see specs)" % root)
    res = check(root, parse_bars(fetch_chart(root, a.offline)), now, cfg, a.side)
    print("%s %s at %s New York: %s. %s" % (root, a.side, res["as_of"][11:], res["status"].upper(), res["reason"]))
    if not a.no_write:
        store.write("entry.json", res)
    return 0 if res["status"] == "triggered" else 1


def cmd_plan(a, store, cfg):
    info = store.read("entry.json")
    if not info:
        raise FutError("no trader/futures/entry.json: run check first")
    p = make_plan(info, a.stop, a.target, cfg, a.entry)
    r = p["root"]
    print("%s %s plan: entry %s, stop %s (%s points, %s a contract), target %s (%s points), reward:risk %.2f, "
          "flat by %s" % (r, p["side"], fmt(p["entry"], r), fmt(p["stop"], r), fmt(p["risk_points"], r),
                          money(p["risk_per_contract_usd"]), fmt(p["target"], r), fmt(p["reward_points"], r),
                          p["reward_risk"], p["flat_by"]))
    if not a.no_write:
        store.write("plan.json", p)
    return 0


def cmd_size(a, store, cfg):
    p = store.read("plan.json")
    if not p:
        raise FutError("no trader/futures/plan.json: run plan first")
    o = size(p, cfg)
    o["paper"] = bool(cfg.get("paper", True))
    o["broker"] = cfg["futures"]["broker"]
    print(o["why"])
    print("%s %d %s, stop %s, target %s; max loss %s, at target +%s" % (
        o["action"], o["qty"], o["contract"], fmt(o["stop_loss"], o["root"]), fmt(o["take_profit"], o["root"]),
        money(o["max_loss_usd"]), money(o["reward_usd"])))
    if not o.get("margin_usd") and not cfg["futures"].get("prop"):
        print("note: margin for %s is not in your config; risk will block until it is" % o["root"])
    if not a.no_write:
        store.write("orders.json", {"orders": [o]})
    return 0


def cmd_risk(a, store, cfg):
    now = now_et(a.now)
    orders = store.read("orders.json", {"orders": []})["orders"]
    if not orders:
        raise FutError("no orders in trader/futures/orders.json")
    rec = store.read("risk.json", {"verdicts": []})
    bad = 0
    for i, o in enumerate(orders, 1):
        latest = None
        if not a.no_price and not o.get("closes"):
            try:
                done = complete(parse_bars(fetch_chart(o["root"], a.offline)), now)
                latest = done[-1]["c"] if done else None
            except FutError as e:
                print("note: no fresh price (%s); risk measured from the signal" % e)
        reasons, notes = risk_check(o, cfg, store, now, latest)
        verdict = "BLOCK" if reasons else "PASS"
        bad += bool(reasons)
        print("%d. %s %s %d %s: %s" % (i, verdict, o["action"], o["qty"], o["contract"],
                                        "; ".join(reasons) if reasons else "within every limit"))
        for n in notes:
            print("   note: %s" % n)
        rec["verdicts"].append({"date": now.date().isoformat(), "time": now.strftime("%H:%M"),
                                "fingerprint": fingerprint(o), "verdict": verdict, "reasons": reasons})
    store.write("risk.json", rec)
    print("A PASS is a rules check, not a recommendation.")
    return 1 if bad else 0


def _log(store, entry):
    log = store.read("state.json", {"entries": []})
    log["entries"].append(entry)
    store.write("state.json", log)


def cmd_ticket(a, store, cfg):
    now = now_et(a.now)
    day = now.date().isoformat()
    orders = store.read("orders.json", {"orders": []})["orders"]
    if a.action == "log":
        for e in day_log(store, day):
            print("%s %s %s %s %s %s" % (e["time"], e["status"], e.get("action", ""), e.get("qty", ""),
                                         e.get("contract", ""), e.get("note", "")))
        return 0
    if a.action == "flatten":
        if not a.root or not a.qty:
            raise FutError("flatten needs --root and --qty (ask the broker how many contracts are open)")
        root = a.root.upper()
        fc = front_contract(root, now.date())
        o = {"root": root, "name": SPECS[root][0], "exchange": SPECS[root][1],
             "contract": fc["contract"] if fc else "%s front month" % root,
             "action": "SELL" if a.side == "long" else "BUY", "side": a.side, "qty": int(a.qty), "type": "MKT",
             "tif": "DAY", "closes": True, "date": day, "flat_by": cfg["flat_by"],
             "paper": bool(cfg.get("paper", True)), "broker": cfg["futures"]["broker"]}
        store.write("orders.json", {"orders": [o]})
        print("Wrote a %s %d %s market order that closes the position. Next: risk, then ticket show. Cancel the "
              "bracket's stop and target first or the broker may reject it." % (o["action"], o["qty"], o["contract"]))
        return 0
    if not orders:
        raise FutError("no orders in trader/futures/orders.json")
    if a.action == "show":
        for i, o in enumerate(orders, 1):
            st, _ = order_status(o, store, day)
            print(ticket_text(i, len(orders), o, st))
            if o.get("broker") == "tradingview":
                print(tradingview_text(o))
                continue
            print("  fields for the broker: %s" % json.dumps({k: o.get(k) for k in (
                "contract", "exchange", "action", "qty", "type", "tif", "stop_loss", "take_profit") if
                o.get(k) is not None}))
        return 0
    i = a.index
    if not i or not 1 <= i <= len(orders):
        raise FutError("--index 1..%d" % len(orders))
    o = orders[i - 1]
    st, ready = order_status(o, store, day)
    base = {"date": day, "time": now.strftime("%H:%M"), "fingerprint": fingerprint(o), "action": o["action"],
            "qty": o["qty"], "contract": o["contract"], "closes": o.get("closes", False),
            "max_loss_usd": o.get("max_loss_usd")}
    if a.action == "approve":
        if not ready:
            print("Not recorded: order %d is %s" % (i, st))
            return 1
        ok, why = yes_for(a.reply or "", o)
        if not ok:
            print("Not recorded: %s. Ask again, one order, yes or no." % why)
            return 1
        _log(store, dict(base, status="approved", reply=a.reply))
        print("Recorded your yes for order %d: %s %d %s. Send exactly the ticket's fields." % (
            i, o["action"], o["qty"], o["contract"]))
        return 0
    if a.action == "decline":
        _log(store, dict(base, status="declined", reply=a.reply))
        print("Recorded: no to order %d." % i)
        return 0
    if a.action == "result":
        if a.status not in ("placed", "denied", "failed"):
            raise FutError("--status placed, denied or failed")
        log = [e for e in day_log(store, day) if e["fingerprint"] == base["fingerprint"]]
        if a.status == "placed" and not (log and log[-1]["status"] == "approved"):
            raise FutError("no recorded yes for this order: it cannot have been placed by this flow")
        _log(store, dict(base, status=a.status, broker_id=a.broker_id, fill=a.fill_price, note=a.note))
        print("Recorded: order %d %s." % (i, a.status))
        return 0
    raise FutError("unknown ticket action")


def main(argv=None):
    ap = argparse.ArgumentParser(description="CME micro futures day trading: scan to ticket.")
    ap.add_argument("--dir", default="trader", help="the trader folder (default ./trader)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p, data=True):
        p.add_argument("--now", help='pin the clock, "YYYY-MM-DD HH:MM" New York')
        p.add_argument("--no-write", action="store_true")
        if data:
            p.add_argument("--offline", help="read DIR/<ROOT>.json instead of Yahoo")

    sub.add_parser("specs")
    p = sub.add_parser("scan"); common(p); p.add_argument("--symbols")
    p = sub.add_parser("check"); common(p); p.add_argument("root")
    p.add_argument("--side", choices=("long", "short"), default="long")
    p = sub.add_parser("plan"); common(p, False)
    p.add_argument("--stop", default="or-mid"); p.add_argument("--target", default="2R")
    p.add_argument("--entry", type=float)
    p = sub.add_parser("size"); common(p, False)
    p = sub.add_parser("risk"); common(p); p.add_argument("--no-price", action="store_true")
    p = sub.add_parser("ticket"); common(p, False)
    p.add_argument("action", choices=("show", "approve", "decline", "result", "flatten", "log"))
    p.add_argument("--index", type=int); p.add_argument("--reply")
    p.add_argument("--status"); p.add_argument("--broker-id"); p.add_argument("--fill-price", type=float)
    p.add_argument("--note"); p.add_argument("--root"); p.add_argument("--qty", type=int)
    p.add_argument("--side", choices=("long", "short"), default="long")
    a = ap.parse_args(argv)
    store = Store(a.dir)
    cfg = store.config()
    fn = {"specs": cmd_specs, "scan": cmd_scan, "check": cmd_check, "plan": cmd_plan, "size": cmd_size,
          "risk": cmd_risk, "ticket": cmd_ticket}[a.cmd]
    try:
        return fn(a, store, cfg) or 0
    except FutError as e:
        print(str(e))
        return 1


if __name__ == "__main__":
    sys.exit(main())
