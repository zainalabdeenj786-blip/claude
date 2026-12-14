"""Simulated paper account. No broker involved.

Fills use the latest real TradingView price (1-minute candle close) plus slippage, and every fill and exit is
labelled SIMULATED in the journal. Exits are checked on each new 1-minute candle: if one candle touches both the
stop and the target, the stop is assumed first (pessimistic). Fees are taken from my-rules.txt.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from .pilot import Fill
from .rules import CONTRACTS


@dataclass
class PaperPosition:
    order_id: str
    symbol: str
    side: str
    qty: int
    entry: float
    stop: float
    target: float
    opened: datetime | None = None


@dataclass
class PaperBroker:
    commission: float = 1.0
    slip_ticks: int = 1
    is_paper: bool = True
    label: str = "SIMULATED paper fill at the TradingView price"
    last: dict = field(default_factory=dict)            # symbol -> (close, time)
    open: dict = field(default_factory=dict)            # order_id -> PaperPosition
    history: dict = field(default_factory=dict)         # order_id -> Fill

    def _slip(self, symbol: str) -> float:
        return self.slip_ticks * CONTRACTS[symbol]["tick"]

    def place_bracket(self, order_id, symbol, side, qty, stop, target) -> Fill:
        if symbol not in self.last:
            return Fill(0, 0.0, 0, True)                  # no live price yet: no fill
        px = self.last[symbol][0] + (self._slip(symbol) if side == "long" else -self._slip(symbol))
        self.open[order_id] = PaperPosition(order_id, symbol, side, qty, px, stop, target, self.last[symbol][1])
        f = Fill(qty, round(px, 2), qty, True)
        self.history[order_id] = f
        return f

    def find_order(self, order_id):
        return self.history.get(order_id)

    def resize_stop(self, order_id, qty):
        return True

    def _close(self, p: PaperPosition, px: float, why: str, when: datetime) -> dict:
        tv, tick = CONTRACTS[p.symbol]["tick_value"], CONTRACTS[p.symbol]["tick"]
        move = (px - p.entry) if p.side == "long" else (p.entry - px)
        pnl = round(move / tick * tv * p.qty - 2 * self.commission * p.qty, 2)
        self.open.pop(p.order_id, None)
        return dict(order_id=p.order_id, symbol=p.symbol, side=p.side, qty=p.qty, entry=round(p.entry, 2),
                    exit=round(px, 2), why=why, pnl=pnl, time=when.isoformat())

    def flatten(self, symbol, when: datetime | None = None, why: str = "flatten") -> list[dict]:
        out = []
        for p in list(self.open.values()):
            if p.symbol == symbol and symbol in self.last:
                px = self.last[symbol][0] + (-self._slip(symbol) if p.side == "long" else self._slip(symbol))
                out.append(self._close(p, px, why, when or self.last[symbol][1]))
        return out

    def on_bar(self, symbol, o, h, l, c, when: datetime) -> list[dict]:
        """A new finished 1-minute candle. Returns positions that closed on it."""
        out = []
        for p in list(self.open.values()):
            if p.symbol != symbol or (p.opened and when <= p.opened):
                continue
            s = self._slip(symbol)
            if p.side == "long":
                if l <= p.stop: out.append(self._close(p, min(o, p.stop) - s, "stop", when))
                elif h >= p.target: out.append(self._close(p, p.target, "target", when))
            else:
                if h >= p.stop: out.append(self._close(p, max(o, p.stop) + s, "stop", when))
                elif l <= p.target: out.append(self._close(p, p.target, "target", when))
        self.last[symbol] = (c, when)
        return out
