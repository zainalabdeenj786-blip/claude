"""Stress tests from the playbook. Uses a pretend broker (FakeBroker) - no real orders, no real prices.
The prices below are made-up test inputs to exercise the logic, not market data."""
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from bot.journal import Journal
from bot.pilot import BrokerTimeout, Fill, Pilot
from bot.rules import load_rules
from bot.shield import Shield
from bot.team import Team

RULES = Path(__file__).resolve().parent.parent / "my-rules.txt"
T0 = datetime(2026, 12, 10, 15, 0, tzinfo=timezone.utc)     # Thu 10:00 New York (winter)


class Inbox:
    def __init__(self): self.msgs = []
    def send(self, text, buttons=None): self.msgs.append((text, buttons))


class FakeBroker:
    is_paper = True
    def __init__(self, mode="ok"):
        self.mode, self.orders, self.flattened, self.resized = mode, {}, [], []
    def place_bracket(self, order_id, symbol, side, qty, stop, target):
        if self.mode == "timeout_but_placed":
            self.orders[order_id] = Fill(qty, 100.0, qty, True); raise BrokerTimeout()
        if self.mode == "timeout_nothing":
            raise BrokerTimeout()
        f = {"ok": Fill(qty, 100.0, qty, True), "partial": Fill(1, 100.0, qty, True),
             "stop_rejected": Fill(qty, 100.0, 0, False)}[self.mode]
        self.orders[order_id] = f
        return f
    def find_order(self, order_id): return self.orders.get(order_id)
    def resize_stop(self, order_id, qty): self.resized.append((order_id, qty)); return True
    def flatten(self, symbol): self.flattened.append(symbol)


@pytest.fixture
def make(tmp_path):
    def _make(broker=None, now=T0):
        rules = load_rules(RULES)
        shield = Shield(rules, tmp_path / "state.json")
        shield.heartbeat("MNQ", 21000, now)
        inbox = Inbox()
        team = Team(rules, Journal(str(tmp_path / "j.db")), shield, Pilot(broker), inbox)
        return team, inbox
    return _make


def setup(now=T0, symbol="MNQ", side="short", entry=21000.0, stop=21010.0, target=20980.0, age=2):
    ms = int((now - timedelta(seconds=age)).timestamp() * 1000)
    return {"type": "setup", "symbol": symbol, "side": side, "entry": entry, "stop": stop, "target": target,
            "level": "overnight high", "bar_close_ms": ms}


def test_rules_file_loads():
    r = load_rules(RULES)
    assert r.risk_per_trade == 125 and r.daily_stop == 750 and r.losses_in_row == 3
    assert r.symbols == ["MNQ", "MES"] and r.mode == "PAPER" and r.drawdown_assumed


def test_duplicate_order(make):
    team, inbox = make(FakeBroker())
    a = setup()
    assert team.on_alert(a, T0) == "awaiting approval"
    assert team.on_alert(a, T0) == "duplicate"
    team.on_decision(f"MNQ-short-{a['bar_close_ms']}", True, T0 + timedelta(seconds=20))
    assert team.on_alert(a, T0 + timedelta(seconds=30)) == "duplicate"     # even after it was approved
    assert len(team.pilot.broker.orders) == 1


def test_pilot_never_sends_same_id_twice():
    b = FakeBroker(); p = Pilot(b)
    assert p.send("X", "MNQ", "short", 2, 1, 0).status == "sent"
    assert p.send("X", "MNQ", "short", 2, 1, 0).status == "duplicate"


def test_missed_stop_closes_and_halts(make):
    team, _ = make(FakeBroker("stop_rejected"))
    a = setup(); team.on_alert(a, T0)
    msg = team.on_decision(f"MNQ-short-{a['bar_close_ms']}", True, T0 + timedelta(seconds=10))
    assert "closed at once" in msg
    assert team.pilot.broker.flattened == ["MNQ"] and team.shield.s.halted


def test_wrong_size_wide_stop_blocked(make):
    team, inbox = make(FakeBroker())
    # 70-point stop on MNQ = 280 ticks x $0.50 = $140 for 1 contract > $125
    r = team.on_alert(setup(stop=21070.0, target=20860.0), T0)
    assert r.startswith("Blocked") and "$140.00" in r


def test_size_is_rounded_down_and_capped(make):
    team, _ = make()
    from bot.scout import check_setup
    card, _ = check_setup(setup(stop=21010.0), team.rules, T0)       # 40 ticks x $0.50 = $20/contract
    qty, risk = team.shield.size(card)
    assert qty == 5 and risk == 100     # floor(125/20)=6, capped at 5
    card, _ = check_setup(setup(symbol="MES", entry=6000, stop=6010, target=5980), team.rules, T0)  # 40 x 1.25 = $50
    assert team.shield.size(card) == (2, 100)


def test_stale_feed_halts(make):
    team, inbox = make()
    team.tick(T0 + timedelta(minutes=4))
    assert team.shield.s.halted and "HALT" in inbox.msgs[-1][0]
    assert team.on_alert(setup(now=T0 + timedelta(minutes=5)), T0 + timedelta(minutes=5)).startswith("Blocked: the bot is halted")


def test_stale_alert_rejected(make):
    team, _ = make()
    assert team.on_alert(setup(age=90), T0).startswith("STALE")


def test_api_timeout_no_blind_resend():
    b = FakeBroker("timeout_but_placed"); p = Pilot(b)
    assert p.send("Y", "MNQ", "short", 1, 1, 0).status == "sent"        # found it by looking, not by resending
    b2 = FakeBroker("timeout_nothing"); p2 = Pilot(b2)
    r = p2.send("Z", "MNQ", "short", 1, 1, 0)
    assert r.status == "unknown" and "Nothing resent" in r.message
    assert p2.send("Z", "MNQ", "short", 1, 1, 0).status == "duplicate"   # and never sent twice


@pytest.mark.parametrize("utc_hour,expected_ok", [(15, True), (14, False), (17, False)])
def test_timezone_winter(make, utc_hour, expected_ok):
    now = datetime(2026, 12, 10, utc_hour, 0, tzinfo=timezone.utc)   # 10:00, 09:00, 12:00 New York
    team, _ = make(now=now)
    r = team.on_alert(setup(now=now), now)
    assert (r == "awaiting approval") == expected_ok, r


def test_timezone_summer(make):
    now = datetime(2026, 7, 9, 14, 0, tzinfo=timezone.utc)            # 10:00 New York in summer time
    team, _ = make(now=now)
    assert team.on_alert(setup(now=now), now) == "awaiting approval"


def test_partial_fill_stop_matches(make):
    team, _ = make(FakeBroker("partial"))
    a = setup(); team.on_alert(a, T0)
    msg = team.on_decision(f"MNQ-short-{a['bar_close_ms']}", True, T0 + timedelta(seconds=10))
    assert "Partial fill" in msg and team.pilot.broker.resized[0][1] == 1


def test_late_approval_refused(make):
    team, _ = make(FakeBroker())
    a = setup(); team.on_alert(a, T0)
    msg = team.on_decision(f"MNQ-short-{a['bar_close_ms']}", True, T0 + timedelta(minutes=3))
    assert "expired" in msg and not team.pilot.broker.orders


def test_no_trade_without_tap(make):
    team, _ = make(FakeBroker())
    team.on_alert(setup(), T0)
    team.tick(T0 + timedelta(minutes=3))
    assert not team.pilot.broker.orders and not team.pending


def test_daily_loss_and_losing_streak_halt(make):
    team, _ = make()
    s = team.shield
    s.closed("MNQ", -100, T0); s.closed("MNQ", -100, T0)
    assert not s.s.halted
    s.closed("MNQ", -100, T0)
    assert s.s.halted and "3 losses" in s.s.halt_reason
    assert "Can't resume today" in s.resume(T0)
    assert s.resume(T0 + timedelta(days=1)) == "Resumed."


def test_daily_stop_blocks_trade_that_would_cross_it(make):
    team, _ = make()
    team.shield.closed("MNQ", -700, T0)
    r = team.on_alert(setup(), T0)
    assert r.startswith("Blocked: today's loss")


def test_restart_remembers_halt(make, tmp_path):
    team, _ = make()
    team.shield.halt("test")
    again = Shield(team.rules, tmp_path / "state.json")
    assert again.s.halted and again.s.halt_reason == "test"


def test_journal_cannot_be_edited(make):
    team, _ = make()
    team.on_alert(setup(), T0)
    import sqlite3
    with pytest.raises(sqlite3.DatabaseError):
        team.journal._db.execute("DELETE FROM events")


def test_go_live_refused(make):
    team, _ = make()
    assert "stays in PAPER" in team.on_command("go live", T0)


def test_option_c_rules_loaded():
    r = load_rules(RULES)
    assert r.feed_stale_minutes == 3


def test_feed_not_stale_within_3_minutes(make):
    team, _ = make()
    team.tick(T0 + timedelta(minutes=2, seconds=30))
    assert not team.shield.s.halted


def test_paper_account_books_trade_end_to_end(make):
    from bot.paper import PaperBroker
    team, inbox = make(PaperBroker())
    ms = lambda t: int(t.timestamp() * 1000)
    hb = lambda t, o, h, l, c: {"type": "heartbeat", "symbol": "MNQ", "open": o, "high": h, "low": l, "close": c, "bar_close_ms": ms(t)}
    team.on_alert(hb(T0, 21000, 21001, 20999, 21000.0), T0)
    a = setup(); team.on_alert(a, T0)
    msg = team.on_decision(f"MNQ-short-{a['bar_close_ms']}", True, T0 + timedelta(seconds=5))
    assert "SIMULATED" in msg
    t1 = T0 + timedelta(minutes=1)
    team.on_alert(hb(t1, 21000, 21001, 20975, 20990), t1)          # low 20975 reaches target 20980
    closed = [e for e in team.journal.events() if e["event"] == "closed"]
    assert len(closed) == 1 and closed[0]["details"]["why"] == "target"
    # entry 21000 - 1 tick = 20999.75; target 20980 -> 79 ticks x $0.50 x 5 contracts - $10 fees
    assert closed[0]["details"]["pnl"] == round(79 * 0.5 * 5 - 10, 2)
    assert team.shield.s.pnl_today == closed[0]["details"]["pnl"] and not team.shield.s.open_positions


def test_paper_stop_first_when_both_touched(make):
    from bot.paper import PaperBroker
    team, _ = make(PaperBroker())
    ms = lambda t: int(t.timestamp() * 1000)
    team.on_alert({"type": "heartbeat", "symbol": "MNQ", "open": 21000, "high": 21000, "low": 21000, "close": 21000.0, "bar_close_ms": ms(T0)}, T0)
    a = setup(); team.on_alert(a, T0); team.on_decision(f"MNQ-short-{a['bar_close_ms']}", True, T0 + timedelta(seconds=5))
    t1 = T0 + timedelta(minutes=1)
    team.on_alert({"type": "heartbeat", "symbol": "MNQ", "open": 21000, "high": 21015, "low": 20970, "close": 21000, "bar_close_ms": ms(t1)}, t1)
    c = [e for e in team.journal.events() if e["event"] == "closed"][0]["details"]
    assert c["why"] == "stop" and c["pnl"] < 0


def test_roll_day_blocks_setups(make, tmp_path):
    from bot.rules import parse_rules
    text = RULES.read_text() + "\nNO TRADE 2026-12-10 contract roll\n"
    r = parse_rules(text)
    from bot.scout import check_setup
    card, reason = check_setup(setup(), r, T0)
    assert card is None and "no-trade day" in reason
