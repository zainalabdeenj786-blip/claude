"""Scout: checks a TradingView setup message against the rules. It never trades."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from .rules import CONTRACTS, NY, Rules

MAX_AGE_SECONDS = 60
MAX_FUTURE_SECONDS = 5


@dataclass
class SetupCard:
    order_id: str
    symbol: str
    side: str
    entry: float
    stop: float
    target: float
    level: str
    bar_close: datetime
    source: str = "TradingView alert"

    @property
    def stop_ticks(self) -> float:
        return abs(self.entry - self.stop) / CONTRACTS[self.symbol]["tick"]


def bar_time(payload: dict) -> datetime:
    return datetime.fromtimestamp(int(payload["bar_close_ms"]) / 1000, tz=timezone.utc)


def in_window(rules: Rules, when: datetime) -> bool:
    t = when.astimezone(NY)
    return t.weekday() < 5 and rules.window_start <= t.time() < rules.window_end


def near_news(rules: Rules, when: datetime) -> datetime | None:
    buf = timedelta(minutes=rules.news_buffer_minutes)
    for n in rules.news_times:
        if abs(when - n) <= buf:
            return n
    return None


def check_setup(payload: dict, rules: Rules, now: datetime) -> tuple[SetupCard | None, str]:
    """Returns (card, "MATCH") or (None, reason)."""
    try:
        symbol = str(payload["symbol"]).upper()
        side = str(payload["side"]).lower()
        entry, stop, target = float(payload["entry"]), float(payload["stop"]), float(payload["target"])
        when = bar_time(payload)
    except (KeyError, TypeError, ValueError):
        return None, "INCOMPLETE: the alert is missing a contract, price or timestamp"
    if symbol not in rules.symbols:
        return None, f"NO MATCH: {symbol} isn't one of your contracts ({', '.join(rules.symbols)})"
    age = (now - when).total_seconds()
    if age > MAX_AGE_SECONDS:
        return None, f"STALE: the alert is {int(age)} seconds old (limit {MAX_AGE_SECONDS})"
    if age < -MAX_FUTURE_SECONDS:
        return None, "STALE: the alert's time is in the future - clock or timezone problem"
    if when.astimezone(NY).date() in rules.no_trade_days:
        return None, "NO MATCH: no-trade day (contract roll) in my-rules.txt"
    if not in_window(rules, when):
        return None, f"OUTSIDE HOURS: {when.astimezone(NY):%H:%M} New York time"
    n = near_news(rules, when)
    if n:
        return None, f"NO MATCH: within {rules.news_buffer_minutes} minutes of news at {n:%H:%M}"
    if side == "short" and not (stop > entry > target):
        return None, "NO MATCH: for a short, the stop must be above entry and the target below"
    if side == "long" and not (stop < entry < target):
        return None, "NO MATCH: for a long, the stop must be below entry and the target above"
    if side not in ("long", "short"):
        return None, "INCOMPLETE: side must be long or short"
    card = SetupCard(
        order_id=f"{symbol}-{side}-{payload['bar_close_ms']}",
        symbol=symbol, side=side, entry=entry, stop=stop, target=target,
        level=str(payload.get("level", "")), bar_close=when,
    )
    if card.stop_ticks < rules.min_stop_ticks:
        return None, f"NO MATCH: stop is {card.stop_ticks:g} ticks, smaller than your {rules.min_stop_ticks}"
    return card, "MATCH"
