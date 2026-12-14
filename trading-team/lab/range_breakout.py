"""Lab: @joe_tradess "simple gold breakout strategy, 75% win rate" (TikTok, posted 2026-01-28).

What he says: find a range (support + resistance, not choppy) -> wait for a 30-minute candle to break out ->
enter, stop below the breakout candle's low -> first target = highs to the left, then move stop to break even
and let the rest run.
What he doesn't define (we test choices): how to find the range, what "highs to the left" are, when he trades.

Our version: 30-minute candles built from real 5-minute candles.
Range = the last N candles, only if its height is no more than K x the average candle size (ATR 14) - "not choppy".
Breakout = a candle CLOSES outside the range. Entry at the next candle's open. Stop 1 tick past the breakout candle.
Targets: "2R" single target, or "1R+BE": half off at 1R, stop to break even, rest aims for 3R.
Costs: $1.00 per contract per side (PLACEHOLDER) + 1 tick slippage; stop assumed first if a candle hits both.
"""
from __future__ import annotations

import itertools
import json
import math
from datetime import datetime, time, timezone
from pathlib import Path

from backtest import NY, Trade, load, summary

TICK, TV = 0.10, 1.00          # MGC: $1 per 0.10
BASE = dict(n=8, k=3.0, plan="2R", hours="all", risk=125.0, max_qty=5, commission=1.0, slip=1, max_per_day=2)


def to_30m(bars5):
    out = {}
    for ts, o, h, l, c in bars5:
        d = datetime.fromtimestamp(ts, timezone.utc).astimezone(NY)
        key = d.replace(minute=0 if d.minute < 30 else 30, second=0, microsecond=0)
        if key in out:
            b = out[key]; b[2] = max(b[2], h); b[3] = min(b[3], l); b[4] = c
        else:
            out[key] = [key, o, h, l, c]
    return [out[k] for k in sorted(out)]


def allowed(t: time, hours: str) -> bool:
    if hours == "london_ny":
        return time(3, 0) <= t < time(12, 0)
    return not (time(16, 0) <= t < time(18, 0))      # avoid the daily close/reopen


def run(bars, p):
    trs, atr = [], None
    trades_on = {}
    i = p["n"] + 1
    pos = None
    while i < len(bars):
        d, o, h, l, c = bars[i]
        # ATR(14) of 30-minute candles
        tr = max(h - l, abs(h - bars[i - 1][4]), abs(l - bars[i - 1][4]))
        atr = tr if atr is None else atr + (tr - atr) / 14
        if pos:
            done = []
            flat = d.time() >= time(16, 30) and d.time() < time(18, 0)
            if flat:
                done.append((o, pos["left"], "flatten"))
            elif pos["side"] == "long":
                if l <= pos["stop"]:
                    done.append((min(o, pos["stop"]) - p["slip"] * TICK, pos["left"], "stop"))
                else:
                    if not pos["tp1_done"] and h >= pos["tp1"]:
                        done.append((pos["tp1"], pos["q1"], "tp1")); pos["tp1_done"] = True
                    if h >= pos["tp2"] and pos["left"] - (pos["q1"] if done else 0) > 0:
                        done.append((pos["tp2"], pos["left"] - (pos["q1"] if done else 0), "target"))
            else:
                if h >= pos["stop"]:
                    done.append((max(o, pos["stop"]) + p["slip"] * TICK, pos["left"], "stop"))
                else:
                    if not pos["tp1_done"] and l <= pos["tp1"]:
                        done.append((pos["tp1"], pos["q1"], "tp1")); pos["tp1_done"] = True
                    if l <= pos["tp2"] and pos["left"] - (pos["q1"] if done else 0) > 0:
                        done.append((pos["tp2"], pos["left"] - (pos["q1"] if done else 0), "target"))
            for px, q, why in done:
                mv = (px - pos["entry"]) if pos["side"] == "long" else (pos["entry"] - px)
                pos["pnl"] += mv / TICK * TV * q - 2 * p["commission"] * q
                pos["left"] -= q; pos["why"] = why; pos["exit_ny"] = d.strftime("%Y-%m-%d %H:%M")
            if p["plan"] != "2R" and pos["tp1_done"] and pos["left"] > 0 and pos["stop"] != pos["entry"]:
                pos["stop"] = pos["entry"]                                     # break even after first target
            if pos["left"] <= 0:
                t = pos["trade"]; t.pnl = round(pos["pnl"], 2); t.why = pos["why"]; t.exit_ny = pos["exit_ny"]
                trs.append(t); pos = None
        # signal on this candle's close, enter next candle's open
        if pos is None and i + 1 < len(bars) and allowed(d.time(), p["hours"]) and trades_on.get(d.date(), 0) < p["max_per_day"]:
            win = bars[i - p["n"]:i]
            rh = max(b[2] for b in win); rl = min(b[3] for b in win)
            if atr and (rh - rl) <= p["k"] * atr:
                side = "long" if c > rh else "short" if c < rl else None
                if side:
                    nxt = bars[i + 1]
                    entry = nxt[1] + (p["slip"] * TICK if side == "long" else -p["slip"] * TICK)
                    stop = (l - TICK) if side == "long" else (h + TICK)
                    r = (entry - stop) if side == "long" else (stop - entry)
                    if r > 0:
                        qty = min(p["max_qty"], math.floor(p["risk"] / (r / TICK * TV)))
                        if qty >= 1:
                            if p["plan"] == "2R":
                                tp1 = tp2 = entry + 2 * r if side == "long" else entry - 2 * r; q1 = 0
                            else:
                                tp1 = entry + r if side == "long" else entry - r
                                tp2 = entry + 3 * r if side == "long" else entry - 3 * r
                                q1 = max(1, qty // 2)
                            t = Trade("MGC", side, f"{p['n']}-candle range", nxt[0].strftime("%Y-%m-%d %H:%M"), entry, stop, tp2, qty)
                            pos = dict(side=side, entry=entry, stop=stop, tp1=tp1, tp2=tp2, q1=q1, left=qty,
                                       tp1_done=(p["plan"] == "2R"), pnl=0.0, trade=t, why="", exit_ny="")
                            trades_on[d.date()] = trades_on.get(d.date(), 0) + 1
                            i += 1          # the entry candle is managed on the next loop pass
                            continue
        i += 1
    return trs


def streak(tr):
    b = c = 0
    for t in tr:
        c = c + 1 if t.pnl > 0 else 0; b = max(b, c)
    return b


if __name__ == "__main__":
    js, b5 = load(Path(__file__).parent / "data" / "MGC_5m.json", 5)
    bars = to_30m(b5)
    print(f"{js['source']} fetched {js['fetched_utc'][:16]} -> {len(bars)} thirty-minute candles, "
          f"{bars[0][0]:%Y-%m-%d} to {bars[-1][0]:%Y-%m-%d}")
    out = {}
    for n, k, plan, hours in itertools.product((6, 10), (2.0, 3.0), ("2R", "1R+BE"), ("all", "london_ny")):
        p = dict(BASE, n=n, k=k, plan=plan, hours=hours)
        tr = run(bars, p)
        s = summary(tr); s["longest_win_streak"] = streak(tr)
        cut = int(len(tr) * 0.7)
        s["first70_net"] = summary(tr[:cut]).get("net_after_costs", 0); s["last30_net"] = summary(tr[cut:]).get("net_after_costs", 0)
        name = f"range={n:2d} candles  height<={k:g}xATR  plan={plan:5s}  hours={hours}"
        out[name] = {**s, "trades": [t.__dict__ for t in tr]}
        print(f"{name} | trades {s.get('trades',0):3d} win {s.get('win_rate',0):5.1f}% net {s.get('net_after_costs',0):9.2f} "
              f"drop {s.get('max_drawdown',0):8.2f} streak {s['longest_win_streak']:2d} | halves {s['first70_net']:.2f} / {s['last30_net']:.2f}")
    (Path(__file__).parent / "range_breakout_results.json").write_text(json.dumps(out, indent=1, default=str))
