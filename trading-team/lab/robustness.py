"""Robustness check for option c: nudge each setting and see whether the result survives."""
import json
from collections import Counter
from pathlib import Path
import backtest as B

DATA = Path(__file__).parent / "data"
bars = {s: B.load(DATA / f"{s}_1m.json", 1)[1] for s in ("MNQ", "MES")}

def go(**kw):
    p = dict(B.P, stop_mode="sweep", **kw)
    tr = [t for s in bars for t in B.run(s, bars[s], p)[0]]
    return len(tr), round(sum(t.pnl for t in tr), 2), tr

base_n, base_net, base_tr = go()
rows = [("baseline (draft rules)", base_n, base_net)]
for k, vals in {"rr": [1.5, 2.5, 3.0], "min_gap_ticks": [2, 6, 8], "max_bars_after": [5, 15, 20],
                "min_stop_ticks": [4, 12, 16], "slip_ticks": [2, 3], "commission": [1.5, 2.0]}.items():
    for v in vals:
        n, net, _ = go(**{k: v}); rows.append((f"{k} = {v}", n, net))
for r in rows: print(f"{r[0]:28s} trades {r[1]:3d}  net {r[2]:9.2f}")
days = Counter(t.signal_ny[:10] for t in base_tr)
by_day = {}
for t in base_tr: by_day[t.signal_ny[:10]] = round(by_day.get(t.signal_ny[:10], 0) + t.pnl, 2)
print("\nP&L by day (baseline):", dict(sorted(by_day.items())))
best = sorted(by_day.values(), reverse=True)[:2]
print("Net without the 2 best days:", round(base_net - sum(best), 2))
print("Trades by level:", Counter(t.level for t in base_tr), "| by side:", Counter(t.side for t in base_tr))
json.dump({"rows": rows, "by_day": by_day}, open(Path(__file__).parent / "robustness_results.json", "w"), indent=1)
