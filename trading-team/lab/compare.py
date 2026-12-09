"""Lab comparison: option a (stop past sweep, 5m), b (stop past gap, 5m), c (stop past sweep, 1m), b+c (gap stop, 1m)."""
import json
from datetime import datetime, timezone
from pathlib import Path

import backtest as B

DATA = Path(__file__).parent / "data"
VARIANTS = [("a: stop past sweep, 5-min", "sweep", "5m", 5), ("b: stop past gap, 5-min", "gap", "5m", 5),
            ("c: stop past sweep, 1-min", "sweep", "1m", 1), ("b+c: stop past gap, 1-min", "gap", "1m", 1)]

def stats(tr):
    s = B.summary(tr)
    if tr:
        gw = sum(t.pnl for t in tr if t.pnl > 0); gl = -sum(t.pnl for t in tr if t.pnl <= 0)
        s["profit_factor"] = round(gw / gl, 2) if gl else None
        s["per_trade"] = round(sum(t.pnl for t in tr) / len(tr), 2)
        s["targets"] = sum(t.why == "target" for t in tr); s["stops"] = sum(t.why == "stop" for t in tr); s["flattened"] = sum(t.why == "flatten" for t in tr)
    return s

common_start = None
for sym in ("MNQ", "MES"):
    _, b1 = B.load(DATA / f"{sym}_1m.json", 1)
    st = datetime.fromtimestamp(b1[0][0], timezone.utc).astimezone(B.NY).strftime("%Y-%m-%d") 
    common_start = max(common_start or st, st)
# first full day after 1-minute data begins
common_from = common_start + " 23:59"

out = {}
for name, mode, tf, mins in VARIANTS:
    row = {}
    for sym in ("MNQ", "MES"):
        js, bars = B.load(DATA / f"{sym}_{tf}.json", mins)
        p = dict(B.P, stop_mode=mode)
        tr, sig = B.run(sym, bars, p)
        same = [t for t in tr if t.signal_ny > common_from]
        row[sym] = {"source": js["source"], "fetched_utc": js["fetched_utc"], "signals": sig,
                    "all_history": stats(tr), "same_weeks": stats(same), "trades": [t.__dict__ for t in tr]}
    both = [t for s in ("MNQ", "MES") for t in row[s]["trades"] if t["signal_ny"] > common_from]
    row["both_same_weeks_net"] = round(sum(t["pnl"] for t in both), 2)
    row["both_same_weeks_trades"] = len(both)
    out[name] = row
(Path(__file__).parent / "compare_results.json").write_text(json.dumps(out, indent=1, default=str))
print("Same weeks = signals after", common_from)
for name, row in out.items():
    print("\n==", name)
    for sym in ("MNQ", "MES"):
        r = row[sym]
        print(f" {sym} signals {r['signals']:3d} | ALL {r['all_history']} \n          SAME {r['same_weeks']}")
    print(" BOTH same weeks:", row["both_same_weeks_trades"], "trades, net", row["both_same_weeks_net"])
