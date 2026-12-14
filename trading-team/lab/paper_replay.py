"""Paper replay: feeds REAL 1-minute candles through the actual bot (Scout -> Shield -> tap -> Pilot paper -> Journal),
minute by minute, as if TradingView were sending them live. The "tap" is automatic, 10 seconds after each alert.
Setups come from Lab's option c logic (the same logic as the TradingView script). Usage: python3 paper_replay.py FROM TO
"""
import json
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import backtest as B
from bot.journal import Journal
from bot.paper import PaperBroker
from bot.pilot import Pilot
from bot.rules import load_rules
from bot.shield import Shield
from bot.team import Team

FROM, TO = (sys.argv[1], sys.argv[2]) if len(sys.argv) > 2 else ("2026-12-10", "2026-12-14")
DATA = Path(__file__).parent / "data_fresh"


class Inbox:
    def __init__(self): self.msgs = []
    def send(self, text, buttons=None): self.msgs.append(text)


rules = load_rules(Path(__file__).resolve().parent.parent / "my-rules.txt")
tmp = Path(tempfile.mkdtemp())
inbox = Inbox()
team = Team(rules, Journal(str(tmp / "j.db")), Shield(rules, tmp / "s.json"), Pilot(PaperBroker(commission=rules.commission)), inbox)

events = []           # (time, kind, symbol, payload)
for sym in ("MNQ", "MES"):
    js, bars = B.load(DATA / f"{sym}_1m.json", 1)
    by_open = {b[0]: b for b in bars}
    trades, _ = B.run(sym, bars, dict(B.P))
    for b in bars:
        close_t = datetime.fromtimestamp(b[0] + 60, timezone.utc)
        events.append((close_t, 0, sym, {"type": "heartbeat", "symbol": sym, "open": b[1], "high": b[2], "low": b[3],
                                         "close": b[4], "bar_close_ms": (b[0] + 60) * 1000}))
    for t in trades:
        sig_open = int(datetime.strptime(t.signal_ny, "%Y-%m-%d %H:%M").replace(tzinfo=B.NY).timestamp())
        sig = by_open[sig_open]                              # Trade.signal_ny is the signal candle's start time
        entry_open = sig_open + 60                           # the alert arrives when that candle closes
        events.append((datetime.fromtimestamp(entry_open, timezone.utc), 1, sym,
                       {"type": "setup", "symbol": sym, "side": t.side, "entry": sig[4], "stop": t.stop,
                        "target": t.target, "level": t.level, "bar_close_ms": entry_open * 1000}))
events.sort(key=lambda e: (e[0], e[1]))

lo = datetime.fromisoformat(FROM).replace(tzinfo=B.NY); hi = datetime.fromisoformat(TO).replace(tzinfo=B.NY) + timedelta(days=1)
for when, kind, sym, payload in events:
    if not (lo <= when < hi):
        continue
    now = when + timedelta(seconds=2)                        # webhook arrives ~2 seconds after the candle closes
    r = team.on_alert(payload, now)
    if kind == 1 and r == "awaiting approval":
        oid = f"{sym}-{payload['side']}-{payload['bar_close_ms']}"
        team.on_decision(oid, True, now + timedelta(seconds=10))
    team.tick(now)

closed = [e for e in team.journal.events() if e["event"] == "closed"]
print(f"PAPER REPLAY {FROM} to {TO} (real Yahoo 1-minute candles, SIMULATED fills)")
for e in team.journal.events():
    if e["event"] in ("setup_received", "approved", "blocked", "sent", "closed", "halt"):
        d = e["details"]
        extra = f"P&L ${d['pnl']}" if e["event"] == "closed" else (f"fill {d.get('fill', {}).get('avg_price')}" if e["event"] == "sent" else "")
        print(f"{e['ts_ny'][:16]} {e['agent']:7s} {e['event']:15s} {e['symbol']:4s} {e['reason'][:80]} {extra}")
print("TOTAL booked:", round(sum(e["details"]["pnl"] for e in closed), 2), "from", len(closed), "trades")
print("Shield:", team.status(datetime.now(timezone.utc)).replace("\n", " | "))
