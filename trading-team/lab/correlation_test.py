"""Lab: @shadow.intel.trades "gold / dollar correlation method" (TikTok, posted 2026-06-27).

What he says: gold and the dollar index (DXY) usually move opposite. Add TradingView's Correlation Coefficient
(gold vs DXY). When it's below zero AND gold is in a supply zone AND DXY is holding a demand zone -> sell gold
(and the mirror for buys). Undefined: what a "zone" is, the timeframe, stop, target.

Our version (tested on 1-hour and 15-minute candles):
- Correlation: Pearson correlation of the last 20 closes (TradingView's default length).
- Gold supply zone: the highest high of the previous 50 candles. "Tapping" = this candle's high reaches within
  0.25 x ATR of it, and the candle closes back below it. Demand = mirror with the lowest low.
- DXY "holding demand": same test on the dollar's lowest low (touched and closed back above).
- Entry at the next candle's open. Stop 0.25 x ATR beyond the zone. Target 2R or 1R. Exit after 24 candles if neither hit.
We compare four versions to see what each piece adds:
  A gold zone only | B + correlation below zero | C full method (+ DXY at the opposite zone) | D dollar zone + correlation only
Results are in R (1R = the amount risked) after costs: $1.00 per contract per side (PLACEHOLDER) + 1 tick slippage, MGC micro gold.
"""
from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path

from backtest import NY, load

DATA = Path(__file__).parent / "data"
TICK, TV = 0.10, 1.00
N, CC_LEN, TAP, BUF, MAX_HOLD = 50, 20, 0.25, 0.25, 24


def atr_series(b):
    out, a = [], None
    for i, (_, o, h, l, c) in enumerate(b):
        tr = h - l if i == 0 else max(h - l, abs(h - b[i - 1][4]), abs(l - b[i - 1][4]))
        a = tr if a is None else a + (tr - a) / 14
        out.append(a)
    return out


def corr(x, y):
    n = len(x); mx = sum(x) / n; my = sum(y) / n
    sxy = sum((a - mx) * (b - my) for a, b in zip(x, y))
    sx = math.sqrt(sum((a - mx) ** 2 for a in x)); sy = math.sqrt(sum((b - my) ** 2 for b in y))
    return sxy / (sx * sy) if sx and sy else 0.0


def zones(b, atr, i):
    prev = b[i - N:i]
    hi = max(x[2] for x in prev); lo = min(x[3] for x in prev)
    _, o, h, l, c = b[i]
    supply = h >= hi - TAP * atr[i] and c < hi
    demand = l <= lo + TAP * atr[i] and c > lo
    return supply, demand, hi, lo


def run(tf, rr, version):
    _, g = load(DATA / f"MGC_{tf}.json", 1)        # minute filter of 1 keeps every finished candle
    _, d = load(DATA / f"DXY_{tf}.json", 1)
    dmap = {x[0]: x for x in d}
    g = [x for x in g if x[0] in dmap]                 # same timestamps only
    d = [dmap[x[0]] for x in g]
    ga, da = atr_series(g), atr_series(d)
    out, i, neg = [], max(N, CC_LEN) + 1, 0
    checked = 0
    while i < len(g) - 1:
        cc = corr([x[4] for x in g[i - CC_LEN + 1:i + 1]], [x[4] for x in d[i - CC_LEN + 1:i + 1]])
        checked += 1; neg += cc < 0
        gs, gd, ghi, glo = zones(g, ga, i)
        ds, dd, _, _ = zones(d, da, i)
        side = None
        if version == "A":
            side = "short" if gs else "long" if gd else None
        elif version == "B":
            side = ("short" if gs else "long" if gd else None) if cc < 0 else None
        elif version == "C":
            side = "short" if (gs and dd and cc < 0) else "long" if (gd and ds and cc < 0) else None
        elif version == "D":
            side = "short" if (dd and cc < 0) else "long" if (ds and cc < 0) else None
        if not side:
            i += 1; continue
        entry = g[i + 1][1] + (TICK if side == "long" else -TICK)
        if version == "D":                              # no gold zone: stop 1 ATR away
            stop = entry - ga[i] if side == "long" else entry + ga[i]
        else:
            stop = glo - BUF * ga[i] if side == "long" else ghi + BUF * ga[i]
        risk = (entry - stop) if side == "long" else (stop - entry)
        if risk <= 2 * TICK:
            i += 1; continue
        tgt = entry + rr * risk if side == "long" else entry - rr * risk
        j, exit_px, why = i + 1, None, None
        while j < len(g) and j <= i + MAX_HOLD:
            _, o, h, l, c = g[j]
            if side == "long":
                if l <= stop: exit_px, why = min(o, stop) - TICK, "stop"
                elif h >= tgt: exit_px, why = tgt, "target"
            else:
                if h >= stop: exit_px, why = max(o, stop) + TICK, "stop"
                elif l <= tgt: exit_px, why = tgt, "target"
            if why: break
            j += 1
        if not why:
            if j >= len(g): break
            exit_px, why = g[j][1], "time"
        move = (exit_px - entry) if side == "long" else (entry - exit_px)
        risk_usd = risk / TICK * TV
        r_net = (move / TICK * TV - 2.0) / risk_usd                      # per contract, after $1/side
        qty = min(5, math.floor(125 / risk_usd))
        # did gold go the predicted way 4 candles later? (the "near certainty" claim)
        k = min(i + 4, len(g) - 1)
        right = (g[k][4] > g[i][4]) if side == "long" else (g[k][4] < g[i][4])
        out.append(dict(time_ny=datetime.fromtimestamp(g[i][0], timezone.utc).astimezone(NY).strftime("%Y-%m-%d %H:%M"),
                        side=side, r=round(r_net, 3), why=why, usd=round(r_net * risk_usd * qty, 2) if qty else None,
                        right_dir_4=right, cc=round(cc, 2)))
        i = j + 1
    return out, neg / max(checked, 1)


def stats(tr):
    if not tr: return {"trades": 0}
    rs = [t["r"] for t in tr]
    eq = pk = dd = 0.0
    for r in rs: eq += r; pk = max(pk, eq); dd = max(dd, pk - eq)
    sized = [t["usd"] for t in tr if t["usd"] is not None]
    cut = int(len(rs) * 0.7)
    return {"trades": len(tr), "win_rate": round(100 * sum(r > 0 for r in rs) / len(rs), 1),
            "avg_R": round(sum(rs) / len(rs), 3), "total_R": round(sum(rs), 2), "max_drop_R": round(dd, 2),
            "first70_R": round(sum(rs[:cut]), 2), "last30_R": round(sum(rs[cut:]), 2),
            "right_direction_4_candles_pct": round(100 * sum(t["right_dir_4"] for t in tr) / len(tr), 1),
            "usd_at_125_risk": round(sum(sized), 2), "usd_trades": len(sized)}


if __name__ == "__main__":
    res = {}
    for tf in ("1h", "15m"):
        js, g = load(DATA / f"MGC_{tf}.json", 1)
        print(f"\n=== {tf}: {js['source']} + DXY, fetched {js['fetched_utc'][:16]}, "
              f"{datetime.fromtimestamp(g[0][0], timezone.utc):%Y-%m-%d} to {datetime.fromtimestamp(g[-1][0], timezone.utc):%Y-%m-%d}")
        for rr in (2.0, 1.0):
            for v in "ABCD":
                tr, negshare = run(tf, rr, v)
                s = stats(tr); res[f"{tf} {rr}R {v}"] = {**s, "trades_list": tr}
                print(f"{rr:g}R {v} | trades {s.get('trades',0):4d} win {s.get('win_rate',0):5.1f}% avgR {s.get('avg_R',0):7.3f} "
                      f"totalR {s.get('total_R',0):7.2f} dropR {s.get('max_drop_R',0):6.2f} halves {s.get('first70_R',0)}/{s.get('last30_R',0)} "
                      f"right-dir {s.get('right_direction_4_candles_pct',0)}% | $ {s.get('usd_at_125_risk',0)} ({s.get('usd_trades',0)} sized)")
        print(f"share of time correlation was below zero: {negshare*100:.1f}%")
    (Path(__file__).parent / "correlation_results.json").write_text(json.dumps(res, indent=1))
