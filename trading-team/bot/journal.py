"""Journal: an append-only record of every event. No method edits or deletes a line."""
from __future__ import annotations

import csv
import io
import json
import sqlite3
import threading
from datetime import datetime
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")


class Journal:
    def __init__(self, path: str):
        self._lock = threading.Lock()
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY, ts_utc TEXT, ts_ny TEXT, "
            "agent TEXT, event TEXT, symbol TEXT, reason TEXT, details TEXT)"
        )
        # Refuse edits and deletes at the database level too.
        self._db.execute("CREATE TRIGGER IF NOT EXISTS no_update BEFORE UPDATE ON events BEGIN SELECT RAISE(ABORT, 'journal is append-only'); END")
        self._db.execute("CREATE TRIGGER IF NOT EXISTS no_delete BEFORE DELETE ON events BEGIN SELECT RAISE(ABORT, 'journal is append-only'); END")
        self._db.commit()

    def log(self, now: datetime, agent: str, event: str, reason: str, symbol: str = "", **details) -> None:
        with self._lock:
            self._db.execute(
                "INSERT INTO events (ts_utc, ts_ny, agent, event, symbol, reason, details) VALUES (?,?,?,?,?,?,?)",
                (now.isoformat(), now.astimezone(NY).strftime("%Y-%m-%d %H:%M:%S %Z"), agent, event, symbol, reason,
                 json.dumps(details, default=str)),
            )
            self._db.commit()

    def events(self, since: datetime | None = None, until: datetime | None = None, event: str | None = None) -> list[dict]:
        q, args = "SELECT ts_utc, ts_ny, agent, event, symbol, reason, details FROM events WHERE 1=1", []
        if since:
            q += " AND ts_utc >= ?"; args.append(since.isoformat())
        if until:
            q += " AND ts_utc < ?"; args.append(until.isoformat())
        if event:
            q += " AND event = ?"; args.append(event)
        with self._lock:
            rows = self._db.execute(q + " ORDER BY id", args).fetchall()
        keys = ["ts_utc", "ts_ny", "agent", "event", "symbol", "reason", "details"]
        out = []
        for r in rows:
            d = dict(zip(keys, r))
            d["details"] = json.loads(d["details"])
            out.append(d)
        return out

    def seen_order_id(self, order_id: str) -> bool:
        with self._lock:
            row = self._db.execute(
                "SELECT 1 FROM events WHERE event='setup_received' AND json_extract(details,'$.order_id')=? LIMIT 1",
                (order_id,),
            ).fetchone()
        return row is not None

    def to_csv(self) -> str:
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["time (New York)", "agent", "event", "contract", "reason", "details"])
        for e in self.events():
            w.writerow([e["ts_ny"], e["agent"], e["event"], e["symbol"], e["reason"], json.dumps(e["details"])])
        return buf.getvalue()
