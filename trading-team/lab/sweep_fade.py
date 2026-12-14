"""Lab: @arlo.fx "A liquidity sweep strategy for gold. Five rules." (TikTok photo post, 2026-08-11).

Rule 1 Yesterday's high and low, marked before London opens.
Rule 2 Price pushes through one and CLOSES back inside = sweep. Closes outside and stays = breakout, leave it.
Rule 3 Trade the opposite direction.
Rule 4 Confirm on 5-minute: it breaks its own structure against the sweep. Stop above the sweep wick, with room.
Rule 5 One sweep per session; only the first one. Take it and stop.
Not stated (tested): the sweep candle's timeframe, the target, the stop room, which sessions.

Our version:
- "Yesterday" = the previous CME session (18:00-17:00 New York).
- Sessions: London 03:00-08:00 and New York 08:00-12:00 (New York time). Only the FIRST sweep in each session counts.
- Sweep candle: 15-minute (built from 5-minute) or 5-minute.
- Structure break: a 5-minute candle closes beyond the most recent 5-minute swing point (a low/high with 2 candles
  either side) formed before the sweep ended, within 12 five-minute candles (1 hour). If price closes beyond the
  sweep wick first, it's a breakout: cancelled.
- Entry: next 5-minute open. Stop: sweep wick + room (0.5 x 5-minute ATR). Target: 2R, 1R, or the other side of yesterday's range.
- Flat by 16:30. $125 risk, max 5 micros, $1.00/side fees (PLACEHOLDER) + 1 tick slippage, stop first if both hit.
"""
from __future__ import annotations

import itertools
import json
import math
from datetime import datetime, time, timedelta, timezone
from pathlib import Path

from backtest import NY, Trade, load, summary

SPEC = {"MGC": (0.10, 1.00), "MNQ": (0.25, 0.50), "MES": (0.25, 1.25)}
SESSIONS = {"london": (time(3, 0), time(8, 0)), "newyork": (time(8, 0), time(12, 0))}
BASE = dict(sweep_tf=15, target="2R", sessions=("london", "newyork"), room_atr=0.5, confirm_bars=12,
            risk=125.0, max_qty=5, commission=1.0, slip=1, flatten=time(16, 30))


def run(symbol, bars, p, why=None):
    why = why if why is not None else {}
    note = lambda k: why.__setitem__(k, why.get(k, 0) + 1)
    tick, tv = SPEC[symbol]
    ny = [datetime.fromtimestamp(b[0], timezone.utc).astimezone(NY) for b in bars]
    sess = [(d + timedelta(hours=6)).date() for d in ny]
    hi, lo = {}, {}
    for b, s in zip(bars, sess):
        hi[s] = max(hi.get(s, b[2]), b[2]); lo[s] = min(lo.get(s, b[3]), b[3])
    order = sorted(hi); prev = {s: order[k - 1] for k, s in enumerate(order) if k}
    # 5-minute ATR(14)
    atr, a = [], None
    for k, b in enumerate(bars):
        tr = b[2] - b[3] if k == 0 else max(b[2] - b[3], abs(b[2] - bars[k - 1][4]), abs(b[3] - bars[k - 1][4]))
        a = tr if a is None else a + (tr - a) / 14; atr.append(a)

    trades, busy_until = [], -1
    by_sess = {}
    for k, s in enumerate(sess):
        by_sess.setdefault(s, []).append(k)
    for s, idx in sorted(by_sess.items()):
        if s not in prev or ny[idx[0]].weekday() == 5:
            continue
        pdh, pdl = hi[prev[s]], lo[prev[s]]
        for name in p["sessions"]:
            a0, a1 = SESSIONS[name]
            win = [k for k in idx if a0 <= ny[k].time() < a1]
            if not win or win[0] <= busy_until:
                continue
            # sweep candles: group 5-minute candles into the sweep timeframe
            step = p["sweep_tf"] // 5
            groups = [win[j:j + step] for j in range(0, len(win), step) if len(win[j:j + step]) == step]
            setup = None
            for g in groups:
                gh = max(bars[k][2] for k in g); gl = min(bars[k][3] for k in g); gc = bars[g[-1]][4]
                if gh > pdh and gc < pdh:
                    setup = ("short", gh, g[-1]); break
                if gl < pdl and gc > pdl:
                    setup = ("long", gl, g[-1]); break
                if gc > pdh or gc < pdl:          # closed outside = breakout, not a sweep: leave this session
                    break
            if not setup:
                continue
            note("1 sweep found")
            side, wick, end = setup
            # most recent 5-minute swing point before the sweep ended
            swing = None
            for k in range(end - 2, max(end - 40, 2), -1):
                if side == "short" and bars[k][3] < min(bars[k - 1][3], bars[k - 2][3], bars[k + 1][3], bars[k + 2][3]):
                    swing = bars[k][3]; break
                if side == "long" and bars[k][2] > max(bars[k - 1][2], bars[k - 2][2], bars[k + 1][2], bars[k + 2][2]):
                    swing = bars[k][2]; break
            if swing is None:
                note("x no 5m swing point"); continue
            entry_k = None
            for k in range(end + 1, min(end + 1 + p["confirm_bars"], len(bars) - 1)):
                c = bars[k][4]
                if (side == "short" and c > wick) or (side == "long" and c < wick):
                    note("x closed past the wick (breakout)"); break
                if (side == "short" and c < swing) or (side == "long" and c > swing):
                    entry_k = k + 1; break
            if entry_k is None or ny[entry_k].time() >= p["flatten"]:
                note("x no structure break within 1 hour" if entry_k is None else "x too late"); continue
            o = bars[entry_k][1]
            entry = o - p["slip"] * tick if side == "short" else o + p["slip"] * tick
            room = p["room_atr"] * atr[end]
            stop = wick + room if side == "short" else wick - room
            r = (stop - entry) if side == "short" else (entry - stop)
            if r <= 0:
                continue
            if p["target"] == "other_side":
                tgt = pdl if side == "short" else pdh
                if ((entry - tgt) if side == "short" else (tgt - entry)) < r:
                    continue                       # less than 1R of room: skip
            else:
                m = 2.0 if p["target"] == "2R" else 1.0
                tgt = entry - m * r if side == "short" else entry + m * r
            qty = min(p["max_qty"], math.floor(p["risk"] / (r / tick * tv)))
            if qty < 1:
                note("x stop too wide for $125"); continue
            note("2 traded")
            t = Trade(symbol, side, f"{name}: swept {'yesterday high' if side == 'short' else 'yesterday low'}",
                      ny[entry_k].strftime("%Y-%m-%d %H:%M"), entry, stop, tgt, qty)
            for k in range(entry_k, len(bars)):
                bo, bh, bl = bars[k][1], bars[k][2], bars[k][3]
                done = None
                if ny[k].time() >= p["flatten"] or sess[k] != s:
                    done = (bo, "flatten")
                elif side == "long":
                    if bl <= stop: done = (min(bo, stop) - p["slip"] * tick, "stop")
                    elif bh >= tgt: done = (tgt, "target")
                else:
                    if bh >= stop: done = (max(bo, stop) + p["slip"] * tick, "stop")
                    elif bl <= tgt: done = (tgt, "target")
                if done:
                    t.exit, t.why, t.exit_ny = done[0], done[1], ny[k].strftime("%Y-%m-%d %H:%M")
                    busy_until = k
                    break
            if not t.why:
                continue
            mv = (t.exit - t.entry) if side == "long" else (t.entry - t.exit)
            t.pnl = round(mv / tick * tv * qty - 2 * p["commission"] * qty, 2)
            trades.append(t)
    return trades


def streak(tr):
    b = c = 0
    for t in tr:
        c = c + 1 if t.pnl > 0 else 0; b = max(b, c)
    return b


if __name__ == "__main__":
    data = Path(__file__).parent / "data"
    out = {}
    for sym in ("MGC", "MNQ", "MES"):
        js, bars = load(data / f"{sym}_5m.json", 5)
        print(f"\n=== {sym}: {js['source']} fetched {js['fetched_utc'][:16]}, "
              f"{datetime.fromtimestamp(bars[0][0], timezone.utc):%Y-%m-%d} to {datetime.fromtimestamp(bars[-1][0], timezone.utc):%Y-%m-%d}")
        for tf, tgt, sessions in itertools.product((15, 5), ("2R", "1R", "other_side"),
                                                   (("london", "newyork"), ("london",), ("newyork",))):
            p = dict(BASE, sweep_tf=tf, target=tgt, sessions=sessions)
            tr = run(sym, bars, p)
            s = summary(tr); cut = int(len(tr) * 0.7)
            s["halves"] = (summary(tr[:cut]).get("net_after_costs", 0), summary(tr[cut:]).get("net_after_costs", 0))
            s["longest_win_streak"] = streak(tr)
            name = f"sweep {tf:2d}m target {tgt:10s} sessions {'+'.join(sessions)}"
            out[f"{sym} {name}"] = {**s, "trades": [t.__dict__ for t in tr]}
            print(f"{name:52s} | trades {s.get('trades',0):3d} win {s.get('win_rate',0):5.1f}% net {s.get('net_after_costs',0):9.2f} "
                  f"drop {s.get('max_drawdown',0):8.2f} | halves {s['halves'][0]:.2f} / {s['halves'][1]:.2f}")
    (Path(__file__).parent / "sweep_fade_results.json").write_text(json.dumps(out, indent=1, default=str))
