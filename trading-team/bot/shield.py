"""Shield: hard risk limits in plain code. No AI decides anything here.

State is saved to disk after every change, so a crash or restart never forgets a halt or today's losses.
Only the trader can lift a halt (RESUME). A new day resets the counters but NOT a halt.
"""
from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from .rules import CONTRACTS, NY, Rules
from .scout import SetupCard, in_window


@dataclass
class Decision:
    approved: bool
    qty: int
    risk_dollars: float
    reason: str


@dataclass
class ShieldState:
    day: str = ""
    pnl_today: float = 0.0
    losses_in_row: int = 0
    trades_today: int = 0
    open_positions: dict = field(default_factory=dict)   # symbol -> order_id
    halted: bool = False
    halt_reason: str = ""
    equity: float = 0.0
    peak_equity: float = 0.0
    last_heartbeat: str = ""       # ISO time of last price update
    last_price: dict = field(default_factory=dict)


class Shield:
    def __init__(self, rules: Rules, state_path: str | Path):
        self.rules = rules
        self.path = Path(state_path)
        if self.path.exists():
            self.s = ShieldState(**json.loads(self.path.read_text()))
        else:
            self.s = ShieldState(equity=rules.account_size, peak_equity=rules.account_size)
            self._save()

    # ---- persistence -------------------------------------------------
    def _save(self) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(self.s), indent=2))
        tmp.replace(self.path)

    def _roll_day(self, now: datetime) -> None:
        d = now.astimezone(NY).date().isoformat()
        if self.s.day != d:
            self.s.day, self.s.pnl_today, self.s.losses_in_row, self.s.trades_today = d, 0.0, 0, 0
            self._save()

    # ---- numbers -----------------------------------------------------
    @property
    def drawdown_line(self) -> float:
        return self.s.peak_equity - self.rules.trailing_drawdown

    @property
    def room_to_line(self) -> float:
        return self.s.equity - self.drawdown_line

    def size(self, card: SetupCard) -> tuple[int, float]:
        tv = CONTRACTS[card.symbol]["tick_value"]
        per_contract = card.stop_ticks * tv
        qty = min(self.rules.max_contracts, math.floor(self.rules.risk_per_trade / per_contract)) if per_contract > 0 else 0
        return max(qty, 0), qty * per_contract if qty > 0 else per_contract

    # ---- decisions ---------------------------------------------------
    def evaluate(self, card: SetupCard, now: datetime) -> Decision:
        self._roll_day(now)
        r = self.rules
        if self.s.halted:
            return Decision(False, 0, 0, f"Blocked: the bot is halted ({self.s.halt_reason}). Only you can type RESUME.")
        if not in_window(r, now):
            return Decision(False, 0, 0, "Blocked: outside your trading hours.")
        if len(self.s.open_positions) >= r.max_open_positions:
            return Decision(False, 0, 0, f"Blocked: already in a position ({', '.join(self.s.open_positions)}).")
        if self.s.trades_today >= r.max_trades_per_day:
            return Decision(False, 0, 0, f"Blocked: already {self.s.trades_today} trades today (max {r.max_trades_per_day}).")
        if self.s.losses_in_row >= r.losses_in_row:
            return Decision(False, 0, 0, f"Blocked: {self.s.losses_in_row} losses in a row today.")
        qty, risk = self.size(card)
        if qty < 1:
            return Decision(False, 0, risk, f"Blocked: the stop is {card.stop_ticks:g} ticks away, so even 1 {card.symbol} "
                                            f"risks ${risk:,.2f}, over your ${r.risk_per_trade:,.0f} limit.")
        loss_so_far = max(0.0, -self.s.pnl_today)
        if loss_so_far + risk > r.effective_daily_stop:
            return Decision(False, 0, risk, f"Blocked: today's loss ${loss_so_far:,.2f} plus this trade's ${risk:,.2f} "
                                            f"would pass your ${r.effective_daily_stop:,.0f} daily stop.")
        if self.room_to_line - risk < r.drawdown_buffer:
            return Decision(False, 0, risk, f"Blocked: a loss would leave ${self.room_to_line - risk:,.2f} above the Apex "
                                            f"drawdown line, less than your ${r.drawdown_buffer:,.0f} buffer.")
        if self.price_is_stale(now):
            return Decision(False, 0, risk, "Blocked: the price feed is stale.")
        left = r.effective_daily_stop - loss_so_far - risk
        return Decision(True, qty, risk, f"Approved: {qty} {card.symbol}, ${risk:,.2f} at risk, "
                                         f"${left:,.2f} of today's loss allowance left after this trade.")

    # ---- events ------------------------------------------------------
    def heartbeat(self, symbol: str, close: float, when: datetime) -> None:
        self.s.last_heartbeat = when.isoformat()
        self.s.last_price[symbol] = close
        self._save()

    def price_is_stale(self, now: datetime) -> bool:
        if not in_window(self.rules, now):
            return False
        t = now.astimezone(NY)
        window_open = t.replace(hour=self.rules.window_start.hour, minute=self.rules.window_start.minute, second=0, microsecond=0)
        ref = window_open
        if self.s.last_heartbeat:
            ref = max(ref, datetime.fromisoformat(self.s.last_heartbeat))
        return now - ref > timedelta(minutes=self.rules.feed_stale_minutes)

    def check_feed(self, now: datetime) -> str | None:
        """Called every 30 seconds. Returns a halt reason if it just halted."""
        if not self.s.halted and self.price_is_stale(now):
            return self.halt(f"no price update for over {self.rules.feed_stale_minutes} minutes")
        return None

    def opened(self, symbol: str, order_id: str, now: datetime) -> None:
        self._roll_day(now)
        self.s.open_positions[symbol] = order_id
        self.s.trades_today += 1
        self._save()

    def closed(self, symbol: str, pnl_after_fees: float, now: datetime) -> str | None:
        self._roll_day(now)
        self.s.open_positions.pop(symbol, None)
        self.s.pnl_today += pnl_after_fees
        self.s.equity += pnl_after_fees
        self.s.peak_equity = max(self.s.peak_equity, self.s.equity)
        self.s.losses_in_row = self.s.losses_in_row + 1 if pnl_after_fees < 0 else 0
        self._save()
        if -self.s.pnl_today >= self.rules.effective_daily_stop:
            return self.halt(f"daily loss ${-self.s.pnl_today:,.2f} reached the ${self.rules.effective_daily_stop:,.0f} stop")
        if self.s.losses_in_row >= self.rules.losses_in_row:
            return self.halt(f"{self.s.losses_in_row} losses in a row")
        if self.room_to_line < self.rules.drawdown_buffer:
            return self.halt("too close to the Apex drawdown line")
        return None

    def halt(self, reason: str) -> str:
        self.s.halted, self.s.halt_reason = True, reason
        self._save()
        return reason

    def resume(self, now: datetime) -> str:
        self._roll_day(now)
        if not self.s.halted:
            return "Not halted."
        if -self.s.pnl_today >= self.rules.effective_daily_stop or self.s.losses_in_row >= self.rules.losses_in_row:
            return "Can't resume today: a daily limit was hit. Try again tomorrow."
        self.s.halted, self.s.halt_reason = False, ""
        self._save()
        return "Resumed."
