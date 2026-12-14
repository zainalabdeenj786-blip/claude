"""Lab: the @tradewithpat "gold strategy" video (posted 2026-09-25), turned into testable rules.

What he says: higher-timeframe trend -> mark high/low of the 9:30 ET 15-minute candle -> on 5-minute,
wait for a candle to CLOSE outside the range in the trend direction -> enter on the retest (or right away
if it also broke a recent swing) -> target "demand".
What he does NOT say (we test choices): the stop, the exact trend rule, the exact target.

Costs: $1.00 per contract per side (PLACEHOLDER), 1 tick slippage on market and stop fills,
market entries at the next candle's open, stop assumed first if a candle hits both.
"""
from __future__ import annotations

import itertools
import json
import math
from datetime import datetime, time, timezone
from pathlib import Path

from backtest import NY, Trade, load, summary

SPEC = {"MGC": (0.10, 1.00), "MNQ": (0.25, 0.50), "MES": (0.25, 1.25)}
BASE = dict(risk=125.0, max_qty=5, commission=1.00, slip=1, last_entry=time(11, 30), flatten=time(15, 45),
            rr=2.0, entry="retest", stop="opposite", trend="ema50_1h")


def ema(vals, n):
    k, out, e = 2 / (n + 1), [], None
    for v in vals:
        e = v if e is None else e + k * (v - e)
        out.append(e)
    return out


def run(symbol: str, bars: list, p: dict):
    tick, tv = SPEC[symbol]
    ny = [datetime.fromtimestamp(b[0], timezone.utc).astimezone(NY) for b in bars]
    # 1-hour closes built from 5-minute candles (hour of the candle's start)
    hours, hclose = [], []
    for b, d in zip(bars, ny):
        key = d.replace(minute=0, second=0, microsecond=0)
        if hours and hours[-1] == key:
            hclose[-1] = b[4]
        else:
            hours.append(key); hclose.append(b[4])
    hema = dict(zip(hours, ema(hclose, 50)))
    hcl = dict(zip(hours, hclose))

    trades, days = [], {}
    for i, d in enumerate(ny):
        days.setdefault(d.date(), []).append(i)
    for day, idx in sorted(days.items()):
        if day.weekday() >= 5:
            continue
        rng = [i for i in idx if time(9, 30) <= ny[i].time() < time(9, 45)]
        if len(rng) != 3:
            continue
        hi = max(bars[i][2] for i in rng); lo = min(bars[i][3] for i in rng)
        # trend from the last finished hour before 9:30 (the 8:00-9:00 candle)
        bias = None
        if p["trend"] == "ema50_1h":
            k = ny[rng[0]].replace(hour=8, minute=0, second=0, microsecond=0)
            if k in hcl and k in hema:
                bias = "long" if hcl[k] > hema[k] else "short"
            else:
                continue
        after = [i for i in idx if ny[i].time() >= time(9, 45)]
        side = entry = stop = None; start = None; brk = None
        for j, i in enumerate(after):
            t = ny[i].time()
            if t >= p["last_entry"]:
                break
            c = bars[i][4]
            if brk is None:
                if c < lo and bias in (None, "short"): brk = ("short", j)
                elif c > hi and bias in (None, "long"): brk = ("long", j)
                if brk and p["entry"] == "close":
                    side = brk[0]
                    if j + 1 < len(after):
                        start = j + 1
                        o = bars[after[j + 1]][1]
                        entry = o - p["slip"] * tick if side == "short" else o + p["slip"] * tick
                    break
                continue
            # retest mode: limit order at the range edge, from the candle after the break
            side = brk[0]
            edge = lo if side == "short" else hi
            if (side == "short" and bars[i][2] >= edge) or (side == "long" and bars[i][3] <= edge):
                start, entry = j, edge
                break
        if entry is None:
            continue
        mid = (hi + lo) / 2
        if p["stop"] == "opposite":
            stop = hi + tick if side == "short" else lo - tick
        else:
            stop = mid + tick if side == "short" else mid - tick
        risk_pts = (stop - entry) if side == "short" else (entry - stop)
        if risk_pts <= 0:
            continue
        qty = min(p["max_qty"], math.floor(p["risk"] / (risk_pts / tick * tv)))
        if qty < 1:
            continue
        target = entry - p["rr"] * risk_pts if side == "short" else entry + p["rr"] * risk_pts
        tr = Trade(symbol, side, "opening range", ny[after[start]].strftime("%Y-%m-%d %H:%M"), entry, stop, target, qty)
        for i in after[start:]:
            o, h, l, c = bars[i][1:5]
            done = None
            if ny[i].time() >= p["flatten"]:
                done = (o, "flatten")
            elif side == "long":
                if l <= stop: done = (min(o, stop) - p["slip"] * tick, "stop")
                elif h >= target: done = (target, "target")
            else:
                if h >= stop: done = (max(o, stop) + p["slip"] * tick, "stop")
                elif l <= target: done = (target, "target")
            if done:
                tr.exit, tr.why, tr.exit_ny = done[0], done[1], ny[i].strftime("%Y-%m-%d %H:%M")
                break
        if not tr.why:
            continue
        move = (tr.exit - tr.entry) if side == "long" else (tr.entry - tr.exit)
        tr.pnl = round(move / tick * tv * qty - 2 * p["commission"] * qty, 2)
        trades.append(tr)
    return trades


def streak(tr):
    best = cur = 0
    for t in tr:
        cur = cur + 1 if t.pnl > 0 else 0; best = max(best, cur)
    return best


if __name__ == "__main__":
    data = Path(__file__).parent / "data"
    out = {}
    for sym in ("MGC", "MNQ", "MES"):
        js, bars = load(data / f"{sym}_5m.json", 5)
        first = datetime.fromtimestamp(bars[0][0], timezone.utc).astimezone(NY)
        last = datetime.fromtimestamp(bars[-1][0], timezone.utc).astimezone(NY)
        print(f"\n=== {sym}  {js['source']}  fetched {js['fetched_utc'][:16]}  {first:%Y-%m-%d} to {last:%Y-%m-%d}")
        for entry, stop, trend, rr in itertools.product(("retest", "close"), ("opposite", "middle"), ("ema50_1h", "none"), (2.0, 1.0)):
            p = dict(BASE, entry=entry, stop=stop, trend=trend, rr=rr)
            tr = run(sym, bars, p)
            s = summary(tr)
            name = f"entry={entry:6s} stop={stop:8s} trend={trend:8s} target={rr:g}R"
            s["longest_win_streak"] = streak(tr)
            out[f"{sym} {name}"] = {"source": js["source"], "fetched_utc": js["fetched_utc"], **s, "trades": [t.__dict__ for t in tr]}
            print(f"{name} | trades {s.get('trades',0):3d}  win {s.get('win_rate',0):5.1f}%  net {s.get('net_after_costs',0):9.2f}  "
                  f"drop {s.get('max_drawdown',0):8.2f}  win-streak {s['longest_win_streak']}")
    (Path(__file__).parent / "orb_results.json").write_text(json.dumps(out, indent=1, default=str))
