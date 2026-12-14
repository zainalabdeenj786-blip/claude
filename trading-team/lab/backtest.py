"""Lab backtest: same IFVG logic as tradingview/ifvg_scout.pine, run on real downloaded candles.

Costs: commission PLACEHOLDER $1.00 per contract per side (replace with your real Tradovate/Apex fee),
1 tick slippage on entries and stop exits. Entry at the NEXT candle's open (time to tap Approve).
If a candle touches both stop and target, we assume the stop hit first (pessimistic).
"""
from __future__ import annotations

import json
import math
import sys
from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")
SPEC = {"MNQ": (0.25, 0.50), "MES": (0.25, 1.25)}

P = dict(min_gap_ticks=4, max_bars_after=10, min_stop_ticks=8, rr=2.0, max_per_day=2,
         win=(time(9, 30), time(11, 30)), on=(time(18, 0), time(9, 30)), lon=(time(3, 0), time(8, 0)),
         flatten=time(15, 45), risk=125.0, max_qty=5, commission=1.00, slip_ticks=1,
         stop_mode="sweep", close_inside="none")   # close_inside: "none", "sweep_candle", "signal_candle"   # "sweep": 1 tick past the sweep extreme; "gap": 1 tick past the far side of the inverted gap


def in_sess(t: time, s: tuple[time, time]) -> bool:
    a, b = s
    return a <= t < b if a < b else (t >= a or t < b)


def load(path: Path, minutes: int):
    js = json.loads(path.read_text())
    bars = [b for b in js["bars"] if b[0] % (minutes * 60) == 0]       # drop the unfinished live candle
    return js, bars


@dataclass
class Trade:
    symbol: str; side: str; level: str; signal_ny: str; entry: float; stop: float; target: float
    qty: int; exit: float = 0.0; exit_ny: str = ""; why: str = ""; pnl: float = 0.0


def run(symbol: str, bars: list, p=P) -> tuple[list[Trade], int]:
    tick, tv = SPEC[symbol]
    ny = [datetime.fromtimestamp(b[0], timezone.utc).astimezone(NY) for b in bars]
    # CME session date: candles from 18:00 belong to the next day's session
    sess = [(d + timedelta(hours=6)).date() for d in ny]
    sess_hi, sess_lo = {}, {}
    for (ts, o, h, l, c), s in zip(bars, sess):
        sess_hi[s] = max(sess_hi.get(s, h), h); sess_lo[s] = min(sess_lo.get(s, l), l)
    order = sorted(sess_hi)
    prev = {s: order[i - 1] for i, s in enumerate(order) if i > 0}

    trades: list[Trade] = []
    signals = 0
    onH = onL = lonH = lonL = None
    st = {}
    pos: Trade | None = None
    pending = None
    prev_in = {"win": False, "on": False, "lon": False}
    hist = []
    for i, ((ts, o, h, l, c), d, s) in enumerate(zip(bars, ny, sess)):
        t = d.time()
        f_win, f_on, f_lon = in_sess(t, p["win"]) and d.weekday() < 5, in_sess(t, p["on"]), in_sess(t, p["lon"])
        # --- manage an open trade / fill a pending entry at this candle's open
        if pending:
            side, stop, target, qty, level, sig_ny = pending
            slip = p["slip_ticks"] * tick
            entry = o + slip if side == "long" else o - slip
            pos = Trade(symbol, side, level, sig_ny, entry, stop, target, qty)
            pending = None
        if pos:
            done = None
            if t >= p["flatten"] and t < time(17, 0) or (s != sess[i - 1] if i else False):
                done = (o, "flatten")
            elif pos.side == "long":
                if l <= pos.stop: done = (min(o, pos.stop) - p["slip_ticks"] * tick, "stop")
                elif h >= pos.target: done = (pos.target, "target")
            else:
                if h >= pos.stop: done = (max(o, pos.stop) + p["slip_ticks"] * tick, "stop")
                elif l <= pos.target: done = (pos.target, "target")
            if done:
                pos.exit, pos.why, pos.exit_ny = done[0], done[1], d.strftime("%Y-%m-%d %H:%M")
                move = (pos.exit - pos.entry) if pos.side == "long" else (pos.entry - pos.exit)
                pos.pnl = round(move / tick * tv * pos.qty - 2 * p["commission"] * pos.qty, 2)
                trades.append(pos); pos = None

        # --- levels
        pdh = sess_hi.get(prev.get(s)); pdl = sess_lo.get(prev.get(s))
        if f_on and not prev_in["on"]: onH, onL = h, l
        elif f_on: onH, onL = max(onH, h), min(onL, l)
        if f_lon and not prev_in["lon"]: lonH, lonL = h, l
        elif f_lon: lonH, lonL = max(lonH, h), min(lonL, l)
        if f_win and not prev_in["win"]:
            st = dict(n=0, used=set(), sA=False, lA=False, bullBot=None, bearTop=None, bullBar=None, bearBar=None, bullTop=None, bearBot=None)
        hist.append((h, l))
        # --- gaps (candles i-2, i-1, i)
        if st and i >= 2:
            h2, l2 = hist[-3]
            if l > h2 and (l - h2) >= p["min_gap_ticks"] * tick: st["bullBot"], st["bullTop"], st["bullBar"] = h2, l, i
            if h < l2 and (l2 - h) >= p["min_gap_ticks"] * tick: st["bearTop"], st["bearBot"], st["bearBar"] = l2, h, i
        if f_win and st:
            for name, lvl in (("previous day high", pdh), ("overnight high", onH), ("London high", lonH)):
                if name not in st["used"] and lvl is not None and h > lvl:
                    st["used"].add(name)
                    if p["close_inside"] == "sweep_candle" and c >= lvl:
                        break                      # closed outside: a breakout, not a sweep
                    if not st["sA"]: st.update(sA=True, sBar=i, sExt=h, sLvl=name, sPx=lvl)
                    break
            for name, lvl in (("previous day low", pdl), ("overnight low", onL), ("London low", lonL)):
                if name not in st["used"] and lvl is not None and l < lvl:
                    st["used"].add(name)
                    if p["close_inside"] == "sweep_candle" and c <= lvl:
                        break
                    if not st["lA"]: st.update(lA=True, lBar=i, lExt=l, lLvl=name, lPx=lvl)
                    break
        if st.get("sA"):
            st["sExt"] = max(st["sExt"], h)
            if i - st["sBar"] > p["max_bars_after"]: st["sA"] = False
        if st.get("lA"):
            st["lExt"] = min(st["lExt"], l)
            if i - st["lBar"] > p["max_bars_after"]: st["lA"] = False
        sig = None
        if f_win and st and st["n"] < p["max_per_day"]:
            if st["sA"] and st["bullBot"] is not None and st["bullBar"] >= st["sBar"] - p["max_bars_after"] and c < st["bullBot"]:
                stp = (st["bullTop"] if p["stop_mode"] == "gap" else st["sExt"]) + tick
                if (stp - c) / tick >= p["min_stop_ticks"] and not (p["close_inside"] == "signal_candle" and c >= st["sPx"]):
                    sig = ("short", stp, c - p["rr"] * (stp - c), st["sLvl"])
                st["sA"], st["bullBot"] = False, None
            if sig is None and st["lA"] and st["bearTop"] is not None and st["bearBar"] >= st["lBar"] - p["max_bars_after"] and c > st["bearTop"]:
                stp = (st["bearBot"] if p["stop_mode"] == "gap" else st["lExt"]) - tick
                if (c - stp) / tick >= p["min_stop_ticks"] and not (p["close_inside"] == "signal_candle" and c <= st["lPx"]):
                    sig = ("long", stp, c + p["rr"] * (c - stp), st["lLvl"])
                st["lA"], st["bearTop"] = False, None
        if sig:
            st["n"] += 1; signals += 1
            side, stp, tgt, lvl = sig
            qty = min(p["max_qty"], math.floor(p["risk"] / (abs(c - stp) / tick * tv)))
            if qty >= 1 and pos is None and i + 1 < len(bars):
                pending = (side, stp, tgt, qty, lvl, d.strftime("%Y-%m-%d %H:%M"))
        prev_in = {"win": f_win, "on": f_on, "lon": f_lon}
    return trades, signals


def summary(trades: list[Trade]) -> dict:
    if not trades:
        return {"trades": 0}
    wins = [t.pnl for t in trades if t.pnl > 0]; losses = [t.pnl for t in trades if t.pnl <= 0]
    eq = peak = dd = streak = worst = 0.0
    for t in trades:
        eq += t.pnl; peak = max(peak, eq); dd = max(dd, peak - eq)
        streak = streak + 1 if t.pnl <= 0 else 0; worst = max(worst, streak)
    return {"trades": len(trades), "win_rate": round(len(wins) / len(trades) * 100, 1),
            "avg_win": round(sum(wins) / len(wins), 2) if wins else 0, "avg_loss": round(sum(losses) / len(losses), 2) if losses else 0,
            "net_after_costs": round(sum(t.pnl for t in trades), 2), "max_drawdown": round(dd, 2), "worst_losing_streak": int(worst)}


if __name__ == "__main__":
    data = Path(__file__).parent / "data"
    report = {}
    for tf, mins in (("5m", 5), ("1m", 1)):
        for sym in ("MNQ", "MES"):
            js, bars = load(data / f"{sym}_{tf}.json", mins)
            trades, signals = run(sym, bars)
            first = datetime.fromtimestamp(bars[0][0], timezone.utc).astimezone(NY)
            last = datetime.fromtimestamp(bars[-1][0], timezone.utc).astimezone(NY)
            cut = int(len(trades) * 0.7)
            report[f"{sym} {tf}"] = {
                "source": js["source"], "fetched_utc": js["fetched_utc"],
                "range_ny": f"{first:%Y-%m-%d %H:%M} to {last:%Y-%m-%d %H:%M}",
                "signals": signals, "all": summary(trades),
                "build_first_70pct": summary(trades[:cut]), "judge_last_30pct": summary(trades[cut:]),
                "trades": [t.__dict__ for t in trades],
            }
    out = Path(__file__).parent / "results.json"
    out.write_text(json.dumps(report, indent=1))
    for k, v in report.items():
        print(k, "|", v["range_ny"], "| signals", v["signals"], "|", v["all"], "| judge:", v["judge_last_30pct"])
