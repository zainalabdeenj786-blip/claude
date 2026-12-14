"""Reads my-rules.txt (plain English) into the numbers the team uses.

If a required line can't be read, loading fails and the bot refuses to trade (fail closed).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")


class RulesError(Exception):
    pass


# CME contract specs: price step (tick) and dollars per tick.
CONTRACTS = {
    "MNQ": {"tick": 0.25, "tick_value": 0.50},
    "MES": {"tick": 0.25, "tick_value": 1.25},
}


@dataclass
class Rules:
    mode: str
    symbols: list[str]
    window_start: time
    window_end: time
    flatten_at: time
    risk_per_trade: float
    daily_stop: float
    losses_in_row: int
    trailing_drawdown: float
    drawdown_assumed: bool
    drawdown_buffer: float
    apex_daily_limit: float | None
    apex_max_contracts: int | None
    my_max_contracts: int
    max_open_positions: int
    max_trades_per_day: int
    min_stop_ticks: int
    approval_minutes: int
    feed_stale_minutes: int
    news_buffer_minutes: int
    news_times: list[datetime] = field(default_factory=list)
    account_size: float = 25000.0
    commission: float = 1.0
    no_trade_days: list = field(default_factory=list)

    @property
    def effective_daily_stop(self) -> float:
        if self.apex_daily_limit is not None:
            return min(self.daily_stop, self.apex_daily_limit)
        return self.daily_stop

    @property
    def max_contracts(self) -> int:
        if self.apex_max_contracts is not None:
            return min(self.my_max_contracts, self.apex_max_contracts)
        return self.my_max_contracts


def _find(text: str, pattern: str, what: str) -> re.Match:
    m = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
    if not m:
        raise RulesError(f"Couldn't read '{what}' in my-rules.txt")
    return m


def _money(s: str) -> float:
    return float(s.replace(",", ""))


def _hm(h: str, m: str) -> time:
    return time(int(h), int(m))


def parse_rules(text: str) -> Rules:
    mode = _find(text, r"^Mode:\s*(PAPER|LIVE)", "Mode").group(1).upper()
    syms = _find(text, r"^Contracts:.*?-\s*(.+)$", "Contracts").group(1)
    symbols = [s for s in CONTRACTS if re.search(rf"\b{s}\b", syms)]
    if not symbols:
        raise RulesError("No known contract (MNQ or MES) in 'Contracts'")
    w = _find(text, r"^Trading hours:\s*(\d{1,2}):(\d{2})\s*to\s*(\d{1,2}):(\d{2})", "Trading hours")
    fl = _find(text, r"^Flatten everything by:\s*(\d{1,2}):(\d{2})", "Flatten everything by")
    dd = _find(text, r"^Trailing drawdown:\s*\$?([\d,]+)(.*)$", "Trailing drawdown")
    apex_daily = _find(text, r"^Daily loss limit from Apex:\s*(\$?[\d,]+|none)", "Daily loss limit from Apex").group(1)
    apex_max = re.search(r"^Max contracts allowed by Apex:\s*(\d+)", text, re.MULTILINE)
    news_buf = _find(text, r"NEWS TIMES \(no new trades (\d+) minutes", "News buffer")
    news = []
    for m in re.finditer(r"^(\d{4}-\d{2}-\d{2}) (\d{1,2}):(\d{2})\b", text, re.MULTILINE):
        d = datetime.strptime(m.group(1), "%Y-%m-%d")
        news.append(datetime(d.year, d.month, d.day, int(m.group(2)), int(m.group(3)), tzinfo=NY))
    no_trade = [datetime.strptime(m.group(1), "%Y-%m-%d").date()
                for m in re.finditer(r"^NO TRADE (\d{4}-\d{2}-\d{2})", text, re.MULTILINE)]
    return Rules(
        mode=mode,
        symbols=symbols,
        window_start=_hm(w.group(1), w.group(2)),
        window_end=_hm(w.group(3), w.group(4)),
        flatten_at=_hm(fl.group(1), fl.group(2)),
        risk_per_trade=_money(_find(text, r"^Risk per trade:.*?\$([\d,]+)", "Risk per trade").group(1)),
        daily_stop=_money(_find(text, r"^Stop the whole day at:.*?-\$([\d,]+)", "Stop the whole day at").group(1)),
        losses_in_row=int(_find(text, r"^Stop the whole day after:\s*(\d+)", "Stop the whole day after").group(1)),
        trailing_drawdown=_money(dd.group(1)),
        drawdown_assumed="ASSUMED" in dd.group(2).upper(),
        drawdown_buffer=_money(_find(text, r"^Never trade within:\s*\$([\d,]+)", "Never trade within").group(1)),
        apex_daily_limit=None if apex_daily.lower() == "none" else _money(apex_daily.lstrip("$")),
        apex_max_contracts=int(apex_max.group(1)) if apex_max else None,
        my_max_contracts=int(_find(text, r"^My max contracts per trade:\s*(\d+)", "My max contracts per trade").group(1)),
        max_open_positions=int(_find(text, r"^Max open positions:\s*(\d+)", "Max open positions").group(1)),
        max_trades_per_day=int(_find(text, r"^Max trades per day:\s*(\d+)", "Max trades per day").group(1)),
        min_stop_ticks=int(_find(text, r"the stop is smaller than (\d+) ticks", "smallest stop").group(1)),
        approval_minutes=int(_find(text, r"^A setup I don't answer within:\s*(\d+) minutes", "approval time").group(1)),
        feed_stale_minutes=int(_find(text, r"^Halt if no price update for:\s*(\d+) minutes", "feed halt").group(1)),
        news_buffer_minutes=int(news_buf.group(1)),
        news_times=news,
        no_trade_days=no_trade,
        account_size=_money(_find(text, r"^Account size:\s*\$([\d,]+)", "Account size").group(1)),
        commission=float(_find(text, r"^Commission per contract per side:\s*\$([\d.]+)", "Commission").group(1)),
    )


def load_rules(path: str | Path) -> Rules:
    return parse_rules(Path(path).read_text(encoding="utf-8"))
