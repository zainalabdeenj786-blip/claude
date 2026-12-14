"""Pilot: sends exactly what Shield approved and the trader tapped Approve on. Nothing else.

There is no real broker connection yet. Tradovate paper is added once you have demo API access.
Until then Pilot is OFF: an approved setup is sent to you to place yourself, and nothing is sent anywhere.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


class BrokerTimeout(Exception):
    pass


@dataclass
class Fill:
    filled_qty: int
    avg_price: float
    stop_qty: int          # contracts the stop order covers at the broker
    stop_accepted: bool


class Broker(Protocol):
    is_paper: bool
    def place_bracket(self, order_id: str, symbol: str, side: str, qty: int, stop: float, target: float) -> Fill: ...
    def find_order(self, order_id: str) -> Fill | None: ...
    def resize_stop(self, order_id: str, qty: int) -> bool: ...
    def flatten(self, symbol: str) -> None: ...


@dataclass
class PilotResult:
    status: str     # sent, duplicate, not_sent, partial, stop_failed, unknown
    message: str
    fill: Fill | None = None


class Pilot:
    def __init__(self, broker: Broker | None, live_allowed: bool = False):
        self.broker = broker
        self.live_allowed = live_allowed
        self.sent_ids: set[str] = set()

    @property
    def enabled(self) -> bool:
        return self.broker is not None

    def send(self, order_id: str, symbol: str, side: str, qty: int, stop: float, target: float) -> PilotResult:
        if self.broker is None:
            return PilotResult("not_sent", "Pilot is off: place this trade yourself if you want it.")
        if not self.broker.is_paper and not self.live_allowed:
            return PilotResult("not_sent", "Refused: broker is not in paper mode and you haven't typed 'go live'.")
        if order_id in self.sent_ids or self.broker.find_order(order_id) is not None:
            return PilotResult("duplicate", f"Already sent {order_id}; not sending again.")
        self.sent_ids.add(order_id)
        try:
            fill = self.broker.place_bracket(order_id, symbol, side, qty, stop, target)
        except BrokerTimeout:
            # Never resend blindly: look first.
            found = self.broker.find_order(order_id)
            if found is None:
                return PilotResult("unknown", "Broker didn't answer and shows no such order. Nothing resent. Check the platform.")
            fill = found
        if fill.filled_qty > 0 and not fill.stop_accepted:
            self.broker.flatten(symbol)
            return PilotResult("stop_failed", "The stop was rejected, so the position was closed at once.", fill)
        if 0 < fill.filled_qty < qty:
            if fill.stop_qty != fill.filled_qty:
                self.broker.resize_stop(order_id, fill.filled_qty)
                fill.stop_qty = fill.filled_qty
            return PilotResult("partial", f"Partial fill: {fill.filled_qty} of {qty} at {fill.avg_price}. Stop covers {fill.filled_qty}.", fill)
        if fill.filled_qty == 0:
            self.sent_ids.discard(order_id)
            return PilotResult("not_sent", "Order not filled (no live price yet).", fill)
        label = getattr(self.broker, "label", "broker report")
        return PilotResult("sent", f"Filled {fill.filled_qty} at {fill.avg_price} ({label}).", fill)
