"""Lab data: downloads real futures candles from Yahoo Finance (continuous front-month MNQ=F / MES=F).
Saves the raw answer plus the time it was fetched. Yahoo limits: 5-minute ~60 days, 1-minute ~30 days (8 per request)."""
import json, sys, time, urllib.request
from datetime import datetime, timezone
from pathlib import Path

OUT = Path(__file__).parent / "data"
UA = {"User-Agent": "Mozilla/5.0"}

def get(symbol, interval, **params):
    q = "&".join(f"{k}={v}" for k, v in params.items())
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?interval={interval}&{q}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
        return json.load(r)

def bars(js):
    res = js["chart"]["result"][0]
    q = res["indicators"]["quote"][0]
    out = []
    for i, ts in enumerate(res.get("timestamp") or []):
        o, h, l, c = q["open"][i], q["high"][i], q["low"][i], q["close"][i]
        if None not in (o, h, l, c):
            out.append([ts, o, h, l, c])
    return out

import os
for sym in os.environ.get("SYMS", "MNQ=F,MES=F").split(","):
    fetched = datetime.now(timezone.utc).isoformat()
    b5 = bars(get(sym, "5m", range="60d"))
    b1 = {}
    end = int(time.time())
    for k in range(4):                          # 4 x 7 days of 1-minute candles
        p2 = end - k * 7 * 86400; p1 = p2 - 7 * 86400
        try:
            for row in bars(get(sym, "1m", period1=p1, period2=p2)):
                b1[row[0]] = row
        except Exception as e:
            print(sym, "1m chunk failed:", e, file=sys.stderr)
    for tf, data in (("5m", b5), ("1m", sorted(b1.values()))):
        f = OUT / f"{sym.replace('=F','')}_{tf}.json"
        f.write_text(json.dumps({"source": f"Yahoo Finance {sym} {tf}", "fetched_utc": fetched,
                                 "columns": ["ts_utc", "open", "high", "low", "close"], "bars": data}))
        first = datetime.fromtimestamp(data[0][0], timezone.utc) if data else None
        last = datetime.fromtimestamp(data[-1][0], timezone.utc) if data else None
        print(f"{f.name}: {len(data)} bars, {first} -> {last}")
