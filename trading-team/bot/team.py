"""The team wired together: Scout -> Shield -> your Approve tap -> Pilot, with Journal logging every step.

The Coordinator here builds messages from logged facts only. It never acts without your command.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Callable, Protocol

from .journal import Journal
from .pilot import Pilot
from .rules import NY, Rules
from .scout import SetupCard, bar_time, check_setup
from .shield import Decision, Shield


class Notifier(Protocol):
    def send(self, text: str, buttons: list[tuple[str, str]] | None = None) -> None: ...


@dataclass
class Pending:
    card: SetupCard
    decision: Decision
    created: datetime


class Team:
    def __init__(self, rules: Rules, journal: Journal, shield: Shield, pilot: Pilot, notifier: Notifier):
        self.rules, self.journal, self.shield, self.pilot, self.notify = rules, journal, shield, pilot, notifier
        self.pending: dict[str, Pending] = {}

    # ---- TradingView messages ----------------------------------------
    def on_alert(self, payload: dict, now: datetime) -> str:
        kind = payload.get("type")
        if kind == "heartbeat":
            try:
                when = bar_time(payload)
                self.shield.heartbeat(str(payload["symbol"]).upper(), float(payload["close"]), when)
                self.journal.log(now, "Scout", "price", "heartbeat", str(payload["symbol"]).upper(),
                                 open=payload.get("open"), high=payload.get("high"), low=payload.get("low"),
                                 close=payload.get("close"), bar_close=when.isoformat(), source="TradingView alert")
                broker = self.pilot.broker
                if broker is not None and hasattr(broker, "on_bar"):
                    sym = str(payload["symbol"]).upper()
                    for closed in broker.on_bar(sym, float(payload["open"]), float(payload["high"]),
                                                float(payload["low"]), float(payload["close"]), when):
                        self._booked(closed, now)
            except (KeyError, TypeError, ValueError):
                self.journal.log(now, "Scout", "bad_alert", "heartbeat missing fields", raw=payload)
            return "ok"
        if kind != "setup":
            self.journal.log(now, "Scout", "bad_alert", "unknown message type", raw=payload)
            return "ignored"

        card, reason = check_setup(payload, self.rules, now)
        if card is None:
            self.journal.log(now, "Scout", "no_match", reason, str(payload.get("symbol", "")), raw=payload)
            return reason
        if card.order_id in self.pending or self.journal.seen_order_id(card.order_id):
            self.journal.log(now, "Scout", "duplicate", "same setup received twice; ignored", card.symbol, order_id=card.order_id)
            return "duplicate"
        self.journal.log(now, "Scout", "setup_received", f"swept {card.level}", card.symbol, order_id=card.order_id,
                         side=card.side, entry=card.entry, stop=card.stop, target=card.target,
                         bar_close=card.bar_close.isoformat(), source=card.source)
        decision = self.shield.evaluate(card, now)
        self.journal.log(now, "Shield", "approved" if decision.approved else "blocked", decision.reason, card.symbol,
                         order_id=card.order_id, qty=decision.qty, risk=decision.risk_dollars)
        if not decision.approved:
            self.notify.send(f"Shield blocked a {card.symbol} {card.side} setup.\n{decision.reason}")
            return decision.reason
        self.pending[card.order_id] = Pending(card, decision, now)
        mins = self.rules.approval_minutes
        self.notify.send(
            f"SETUP: {card.symbol} {card.side.upper()} ({self.rules.mode})\n"
            f"Swept the {card.level}.\n"
            f"Entry {card.entry}  Stop {card.stop}  Target {card.target}\n"
            f"{decision.reason}\n"
            f"Price from {card.source}, candle closed {card.bar_close.astimezone(NY):%H:%M} New York.\n"
            f"Expires in {mins} minutes if you don't answer.",
            buttons=[("Approve", f"approve:{card.order_id}"), ("Reject", f"reject:{card.order_id}")],
        )
        return "awaiting approval"

    # ---- your taps ----------------------------------------------------
    def on_decision(self, order_id: str, approve: bool, now: datetime) -> str:
        p = self.pending.pop(order_id, None)
        if p is None:
            return "That setup is no longer open (already answered, expired or never existed)."
        if now - p.created > timedelta(minutes=self.rules.approval_minutes):
            self.journal.log(now, "Coordinator", "expired", "answer came after the time limit; skipped", p.card.symbol, order_id=order_id)
            return "Too late: that setup expired and was skipped."
        if not approve:
            self.journal.log(now, "Coordinator", "rejected", "you rejected it", p.card.symbol, order_id=order_id)
            return "Rejected. Nothing sent."
        recheck = self.shield.evaluate(p.card, now)     # things may have changed in the last 2 minutes
        if not recheck.approved:
            self.journal.log(now, "Shield", "blocked", recheck.reason, p.card.symbol, order_id=order_id)
            return recheck.reason
        self.journal.log(now, "Coordinator", "you_approved", "you tapped Approve", p.card.symbol, order_id=order_id, qty=recheck.qty)
        c = p.card
        res = self.pilot.send(order_id, c.symbol, c.side, recheck.qty, c.stop, c.target)
        self.journal.log(now, "Pilot", res.status, res.message, c.symbol, order_id=order_id,
                         fill=(res.fill.__dict__ if res.fill else None))
        if res.status == "stop_failed":
            self.shield.halt("a stop order was rejected by the broker")
        elif res.status in ("sent", "partial"):
            self.shield.opened(c.symbol, order_id, now)
        return res.message

    def expire_old(self, now: datetime) -> None:
        for oid, p in list(self.pending.items()):
            if now - p.created > timedelta(minutes=self.rules.approval_minutes):
                self.pending.pop(oid)
                self.journal.log(now, "Coordinator", "expired", "no answer in time; skipped", p.card.symbol, order_id=oid)
                self.notify.send(f"Skipped {p.card.symbol} {p.card.side}: no answer within {self.rules.approval_minutes} minutes.")

    def _booked(self, c: dict, now: datetime) -> None:
        """A paper position closed: book it with Shield, log it, tell the trader."""
        label = "SIMULATED" if getattr(self.pilot.broker, "is_paper", False) else "broker"
        halt = self.shield.closed(c["symbol"], c["pnl"], now)
        details = {k: v for k, v in c.items() if k != "symbol"}
        self.journal.log(now, "Pilot", "closed", f"{c['why']} ({label})", c["symbol"], **details)
        s = self.shield.s
        self.notify.send(f"CLOSED {c['symbol']} {c['side']} ({label}): {c['why']} at {c['exit']}. "
                         f"P&L ${c['pnl']:,.2f} after fees. Today ${s.pnl_today:,.2f}.")
        if halt:
            self.journal.log(now, "Shield", "halt", halt)
            self.notify.send(f"HALT: {halt}. No more trades today.")

    # ---- every 30 seconds ----------------------------------------------
    def tick(self, now: datetime) -> None:
        self.expire_old(now)
        broker = self.pilot.broker
        if broker is not None and hasattr(broker, "open") and broker.open:
            t = now.astimezone(NY)
            if t.time() >= self.rules.flatten_at:
                for sym in {p.symbol for p in broker.open.values()}:
                    for closed in broker.flatten(sym, now, "flatten time"):
                        self._booked(closed, now)
        reason = self.shield.check_feed(now)
        if reason:
            self.journal.log(now, "Shield", "halt", reason)
            self.notify.send(f"HALT: {reason}. No new trades. Type RESUME once the feed is back.")

    # ---- your messages (the coordinator) ---------------------------------
    def on_command(self, text: str, now: datetime) -> str:
        cmd = text.strip().lower()
        if cmd == "status":
            return self.status(now)
        if cmd == "report":
            return self.daily_report(now)
        if cmd == "halt":
            self.shield.halt("you typed HALT")
            self.journal.log(now, "Shield", "halt", "you typed HALT")
            return "Halted. No new trades until you type RESUME."
        if cmd == "resume":
            msg = self.shield.resume(now)
            self.journal.log(now, "Shield", "resume_request", msg)
            return msg
        if cmd == "go live":
            return ("Not available yet. Real money needs the final checklist done first, including at least 2 weeks "
                    "of paper trading after fees. The bot stays in PAPER.")
        return "Commands: STATUS, REPORT, HALT, RESUME."

    def status(self, now: datetime) -> str:
        s = self.shield.s
        pilot = "off - you place trades yourself"
        if self.pilot.enabled:
            pilot = "SIMULATED paper account" if hasattr(self.pilot.broker, "on_bar") else "on (broker paper)"
        lines = [f"Mode: {self.rules.mode}. Pilot: {pilot}.",
                 f"Halted: {'YES - ' + s.halt_reason if s.halted else 'no'}.",
                 f"Today: {s.trades_today} trades, P&L ${s.pnl_today:,.2f}, {s.losses_in_row} losses in a row.",
                 f"Open: {', '.join(s.open_positions) or 'none'}.",
                 f"Room above Apex drawdown line: ${self.shield.room_to_line:,.2f}"
                 + (" (drawdown figure ASSUMED - fill in your dashboard number)" if self.rules.drawdown_assumed else "") + ".",
                 f"Last price update: {s.last_heartbeat or 'none yet'}."]
        return "\n".join(lines)

    def daily_report(self, now: datetime) -> str:
        day_start = now.astimezone(NY).replace(hour=0, minute=0, second=0, microsecond=0)
        ev = self.journal.events(since=day_start)
        market = []
        for sym in self.rules.symbols:
            bars = [e["details"] for e in ev if e["event"] == "price" and e["symbol"] == sym]
            if bars:
                try:
                    hi = max(float(b["high"]) for b in bars); lo = min(float(b["low"]) for b in bars)
                    market.append(f"{sym}: open {bars[0]['open']}, high {hi}, low {lo}, last {bars[-1]['close']} (TradingView, last candle {bars[-1]['bar_close']})")
                except (KeyError, TypeError, ValueError):
                    market.append(f"{sym}: price data incomplete")
            else:
                market.append(f"{sym}: no price data received today")
        count = lambda agent, kinds: sum(1 for e in ev if e["agent"] == agent and e["event"] in kinds)
        blocked = [f"- {e['symbol']}: {e['reason']}" for e in ev if e["agent"] == "Shield" and e["event"] in ("blocked", "halt")]
        s = self.shield.s
        decision = "None today."
        if s.halted:
            decision = f"The bot is halted ({s.halt_reason}). Type RESUME to allow trading tomorrow, or leave it halted."
        elif self.rules.drawdown_assumed:
            decision = "Please copy your real trailing drawdown from the Apex dashboard into my-rules.txt (it is still an assumed $%s)." % f"{self.rules.trailing_drawdown:,.0f}"
        return "\n".join([
            f"DAILY REPORT {now.astimezone(NY):%a %d %b %Y} ({self.rules.mode})",
            "MARKET:", *market,
            "TEAM:",
            f"Scout: {count('Scout', {'setup_received'})} setups found, {count('Scout', {'no_match', 'duplicate'})} alerts rejected.",
            f"Shield: {count('Shield', {'approved'})} approved, {count('Shield', {'blocked'})} blocked, {count('Shield', {'halt'})} halts.",
            f"Pilot: {count('Pilot', {'sent', 'partial'})} orders filled, {count('Pilot', {'not_sent'})} not sent.",
            f"Journal: {len(ev)} events recorded.",
            "POSITIONS AND P&L:",
            f"Open: {', '.join(s.open_positions) or 'none'}. Today ${s.pnl_today:,.2f} after fees. Room above Apex line ${self.shield.room_to_line:,.2f}.",
            "BLOCKED:", *(blocked or ["Nothing."]),
            "DECISION NEEDED:", decision,
        ])
