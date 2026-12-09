"""Offline tests for trader-futures on synthetic MES bars.

    python3 -m unittest discover -s .claude/skills/trader-futures/tests -v
"""
import contextlib
import datetime
import io
import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import futures as F  # noqa: E402

DAY = datetime.date(2026, 12, 9)      # a Wednesday, EST
PRIOR = datetime.date(2026, 12, 8)


def epoch(et):
    utc = et + datetime.timedelta(hours=5)    # December: New York is UTC-5
    return int((utc - datetime.datetime(1970, 1, 1)).total_seconds())


def chart(rows):
    return {"chart": {"result": [{"timestamp": [epoch(t) for t, *_ in rows],
                                  "indicators": {"quote": [{
                                      "open": [r[1] for r in rows], "high": [r[2] for r in rows],
                                      "low": [r[3] for r in rows], "close": [r[4] for r in rows],
                                      "volume": [100] * len(rows)}]}}]}}


def mes_rows(breakout=True):
    rows = []
    t = datetime.datetime.combine(PRIOR, datetime.time(9, 30))
    while t < datetime.datetime.combine(PRIOR, datetime.time(17, 0)):
        rows.append((t, 7200, 7210, 7190, 7205))
        t += datetime.timedelta(minutes=5)
    t = datetime.datetime.combine(PRIOR, datetime.time(18, 0))
    while t < datetime.datetime.combine(DAY, datetime.time(9, 30)):
        rows.append((t, 7205, 7215, 7195, 7208))
        t += datetime.timedelta(minutes=5)
    # opening range 9:30-9:45: high 7220, low 7200 -> mid 7210
    rows += [(datetime.datetime.combine(DAY, datetime.time(9, 30)), 7208, 7220, 7200, 7212),
             (datetime.datetime.combine(DAY, datetime.time(9, 35)), 7212, 7218, 7204, 7210),
             (datetime.datetime.combine(DAY, datetime.time(9, 40)), 7210, 7216, 7206, 7214),
             (datetime.datetime.combine(DAY, datetime.time(9, 45)), 7214, 7219, 7210, 7217)]
    c = 7222.0 if breakout else 7215.0
    rows += [(datetime.datetime.combine(DAY, datetime.time(9, 50)), 7217, 7223, 7215, c),
             (datetime.datetime.combine(DAY, datetime.time(9, 55)), c, c + 2, c - 1, c + 1)]
    return rows


def at(hm, day=DAY):
    return datetime.datetime.combine(day, F.hhmm(hm))


def cfg(**fut):
    c = dict(F.DEFAULTS)
    f = dict(F.FUT_DEFAULTS)
    f.update(fut)
    c["futures"] = f
    return c


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.dir = os.path.join(self.tmp, "trader")
        self.off = os.path.join(self.tmp, "off")
        os.makedirs(self.off)
        os.makedirs(self.dir)
        self.write_bars(mes_rows())

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def write_bars(self, rows, root="MES"):
        with open(os.path.join(self.off, root + ".json"), "w") as f:
            json.dump(chart(rows), f)

    def write_cfg(self, **fut):
        c = dict(F.DEFAULTS)
        f = dict(F.FUT_DEFAULTS)
        f.update(fut)
        c["futures"] = f
        with open(os.path.join(self.dir, "config.json"), "w") as fh:
            json.dump(c, fh)

    def run_cli(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = F.main(["--dir", self.dir] + list(args))
        return code, out.getvalue()

    def bars(self):
        return F.parse_bars(chart(mes_rows()))


class TestBasics(unittest.TestCase):
    def test_fmt_ticks(self):
        self.assertEqual(F.fmt(7242.25, "MES"), "7242.25")
        self.assertEqual(F.fmt(50598, "MYM"), "50598")
        self.assertEqual(F.fmt(2716.0, "M2K"), "2716.0")
        self.assertEqual(F.fmt(82.5, "MCL"), "82.50")

    def test_round(self):
        self.assertEqual(F.rnd(7210.1, 0.25, "down"), 7210.0)
        self.assertEqual(F.rnd(7210.1, 0.25, "up"), 7210.25)
        self.assertEqual(F.rnd(7210.0, 0.25, "down"), 7210.0)

    def test_front_contract(self):
        fc = F.front_contract("MES", DAY)
        self.assertEqual((fc["contract"], fc["expires"], fc["roll"], fc["next"]),
                         ("MESZ6", "2026-12-18", "2026-12-10", "MESH7"))
        self.assertFalse(fc["rolling"])
        self.assertTrue(F.front_contract("MES", datetime.date(2026, 12, 11))["rolling"])
        self.assertEqual(F.front_contract("MNQ", datetime.date(2026, 12, 21))["contract"], "MNQH7")
        self.assertIsNone(F.front_contract("MGC", DAY))

    def test_globex(self):
        self.assertTrue(F.globex_open(at("10:00")))
        self.assertFalse(F.globex_open(at("17:30")))
        self.assertFalse(F.globex_open(datetime.datetime(2026, 12, 12, 12, 0)))   # Saturday
        self.assertFalse(F.globex_open(datetime.datetime(2026, 12, 13, 17, 0)))   # Sunday before 18:00
        self.assertTrue(F.globex_open(datetime.datetime(2026, 12, 13, 18, 0)))
        self.assertFalse(F.globex_open(datetime.datetime(2026, 12, 11, 17, 5)))   # Friday after close

    def test_dst(self):
        self.assertEqual(F.eastern_offset(datetime.datetime(2026, 7, 1, 12)), -4)
        self.assertEqual(F.eastern_offset(datetime.datetime(2026, 12, 1, 12)), -5)


class TestCheck(Base):
    def test_levels(self):
        lv, after = F.levels("MES", self.bars(), at("10:05"), 15)
        self.assertEqual((lv["or_high"], lv["or_low"], lv["or_mid"]), (7220, 7200, 7210))
        self.assertEqual((lv["prior_high"], lv["prior_low"], lv["prior_close"]), (7210, 7190, 7205))
        self.assertEqual((lv["on_high"], lv["on_low"]), (7215, 7195))

    def test_not_yet(self):
        r = F.check("MES", self.bars(), at("09:42"), cfg())
        self.assertEqual(r["status"], "not yet")

    def test_triggered_on_close_not_wick(self):
        # 9:45 bar's high 7219 < 7220; 9:50 closes 7222 > 7220
        r = F.check("MES", self.bars(), at("10:05"), cfg())
        self.assertEqual((r["status"], r["entry"], r["bar"]), ("triggered", 7222, "09:50"))

    def test_incomplete_bar_ignored(self):
        r = F.check("MES", self.bars(), at("09:54"), cfg())
        self.assertEqual(r["status"], "waiting")

    def test_waiting_and_expired(self):
        bars = F.parse_bars(chart(mes_rows(breakout=False)))
        self.assertEqual(F.check("MES", bars, at("10:05"), cfg())["status"], "waiting")
        self.assertEqual(F.check("MES", bars, at("15:31"), cfg())["status"], "expired")

    def test_short_side(self):
        r = F.check("MES", self.bars(), at("10:05"), cfg(), "short")
        self.assertEqual(r["status"], "waiting")


class TestPlanSize(Base):
    def entry(self):
        return F.check("MES", self.bars(), at("10:05"), cfg())

    def test_plan_or_mid_2r(self):
        p = F.make_plan(self.entry(), "or-mid", "2R", cfg())
        self.assertEqual((p["entry"], p["stop"], p["target"], p["risk_points"]), (7222, 7210, 7246, 12))
        self.assertEqual(p["risk_per_contract_usd"], 60)

    def test_plan_refuses_wrong_side_and_tight(self):
        with self.assertRaises(F.FutError):
            F.make_plan(self.entry(), "price:7230", "2R", cfg())
        with self.assertRaises(F.FutError):
            F.make_plan(self.entry(), "points:0.25", "2R", cfg())

    def test_size_refuses_too_wide(self):
        p = F.make_plan(self.entry(), "or-mid", "2R", cfg())     # 12 pts = $60 + $1.25 > $50
        with self.assertRaises(F.FutError) as e:
            F.size(p, cfg())
        self.assertIn("over your $50.00 max loss", str(e.exception))

    def test_size_fits(self):
        p = F.make_plan(self.entry(), "points:8", "2R", cfg())    # $40 + $1.25
        o = F.size(p, cfg(max_contracts=3))
        self.assertEqual((o["qty"], o["contract"], o["stop_loss"], o["take_profit"], o["max_loss_usd"]),
                         (1, "MESZ6", 7214, 7238, 41.25))
        self.assertEqual(o["decided_by"], "max loss")

    def test_size_margin_bound(self):
        p = F.make_plan(self.entry(), "points:2", "2R", cfg())    # $11.25 each -> 4 by loss
        o = F.size(p, cfg(max_contracts=10, margin_usd={"MES": 1500}))
        self.assertEqual((o["qty"], o["decided_by"]), (3, "margin"))  # 4500 // 1500


class TestRiskTicket(Base):
    def prepare(self, now="2026-12-09 10:05", stop="points:8", **fut):
        fut.setdefault("margin_usd", {"MES": 2000})
        self.write_cfg(**fut)
        self.assertEqual(self.run_cli("check", "MES", "--now", now, "--offline", self.off)[0], 0)
        self.assertEqual(self.run_cli("plan", "--stop", stop, "--target", "2R")[0], 0)
        return self.run_cli("size")

    def test_full_flow(self):
        self.prepare()
        code, out = self.run_cli("risk", "--now", "2026-12-09 10:05", "--offline", self.off)
        self.assertEqual(code, 0, out)
        self.assertIn("PASS", out)
        code, out = self.run_cli("ticket", "show", "--now", "2026-12-09 10:05")
        self.assertIn("READY", out)
        self.assertIn("BUY 1 MESZ6", out)
        for bad in ("yes to all", "sure", "yes 2", "yes MNQ", "yes but wait"):
            code, out = self.run_cli("ticket", "approve", "--index", "1", "--reply", bad,
                                     "--now", "2026-12-09 10:06")
            self.assertEqual(code, 1, bad)
            self.assertIn("Not recorded", out)
        code, out = self.run_cli("ticket", "approve", "--index", "1", "--reply", "Yes, 1 MES",
                                 "--now", "2026-12-09 10:06")
        self.assertEqual(code, 0, out)
        code, out = self.run_cli("ticket", "result", "--index", "1", "--status", "placed",
                                 "--now", "2026-12-09 10:06")
        self.assertEqual(code, 0, out)
        code, out = self.run_cli("risk", "--now", "2026-12-09 10:07", "--offline", self.off)
        self.assertIn("already placed today", out)

    def test_placed_needs_yes(self):
        self.prepare()
        self.run_cli("risk", "--now", "2026-12-09 10:05", "--offline", self.off)
        code, out = self.run_cli("ticket", "result", "--index", "1", "--status", "placed",
                                 "--now", "2026-12-09 10:06")
        self.assertEqual(code, 1)
        self.assertIn("no recorded yes", out)

    def test_not_ready_without_risk(self):
        self.prepare()
        code, out = self.run_cli("ticket", "approve", "--index", "1", "--reply", "yes",
                                 "--now", "2026-12-09 10:06")
        self.assertEqual(code, 1)
        self.assertIn("NOT READY", out)

    def test_margin_required(self):
        self.prepare(margin_usd={})
        code, out = self.run_cli("risk", "--now", "2026-12-09 10:05", "--offline", self.off)
        self.assertEqual(code, 1)
        self.assertIn("margin for MES is unknown", out)

    def test_window_and_closed(self):
        self.prepare()
        st = F.Store(self.dir)
        o = st.read("orders.json")["orders"][0]
        c = st.config()
        r, _ = F.risk_check(o, c, st, at("15:40"))
        self.assertTrue(any("after 15:30" in x for x in r))
        r, _ = F.risk_check(o, c, st, at("17:20"))
        self.assertTrue(any("Globex is closed" in x for x in r))

    def test_fresh_price_moves_risk(self):
        self.prepare()
        st = F.Store(self.dir)
        o = st.read("orders.json")["orders"][0]
        r, notes = F.risk_check(o, st.config(), st, at("10:05"), latest=7224)   # 10 pts -> $51.25
        self.assertTrue(any("max loss" in x for x in r))

    def test_full_size_and_short_blocked(self):
        self.prepare()
        st = F.Store(self.dir)
        o = dict(st.read("orders.json")["orders"][0])
        c = st.config()
        r, _ = F.risk_check(dict(o, root="ES"), c, st, at("10:05"))
        self.assertTrue(any("full-size" in x for x in r))
        short = dict(o, action="SELL", stop_loss=7230, take_profit=7206)
        r, _ = F.risk_check(short, c, st, at("10:05"))
        self.assertTrue(any("short futures are off" in x for x in r))

    def test_daily_limit_counts_once(self):
        self.prepare(max_contracts=1)
        st = F.Store(self.dir)
        o = st.read("orders.json")["orders"][0]
        fp = F.fingerprint(o)
        log = {"entries": [
            {"date": "2026-12-09", "fingerprint": "a", "status": "approved", "max_loss_usd": 50},
            {"date": "2026-12-09", "fingerprint": "a", "status": "placed", "max_loss_usd": 50},
            {"date": "2026-12-09", "fingerprint": "b", "status": "placed", "max_loss_usd": 50}]}
        st.write("state.json", log)
        r, _ = F.risk_check(o, st.config(), st, at("10:05"))
        self.assertFalse(any("daily loss" in x for x in r), r)     # 100 + 41.25 <= 150
        log["entries"].append({"date": "2026-12-09", "fingerprint": "c", "status": "placed",
                               "max_loss_usd": 20})
        st.write("state.json", log)
        r, _ = F.risk_check(o, st.config(), st, at("10:05"))
        self.assertTrue(any("daily loss" in x for x in r), r)
        self.assertTrue(any("already 3 trades" in x for x in r), r)
        self.assertNotEqual(fp, "a")

    def test_flatten_not_blocked_by_window(self):
        self.write_cfg(margin_usd={"MES": 2000})
        self.run_cli("ticket", "flatten", "--root", "MES", "--qty", "1", "--now", "2026-12-09 15:56")
        st = F.Store(self.dir)
        o = st.read("orders.json")["orders"][0]
        self.assertEqual((o["action"], o["closes"]), ("SELL", True))
        r, _ = F.risk_check(o, st.config(), st, at("15:56"))
        self.assertEqual(r, [])


class TestPropTradingView(Base):
    def prepare(self, prop, stop="points:8"):
        self.write_cfg(prop=prop, broker="tradingview", margin_usd={}, max_contracts=5)
        self.run_cli("check", "MES", "--now", "2026-12-09 10:05", "--offline", self.off)
        self.run_cli("plan", "--stop", stop, "--target", "2R")
        return self.run_cli("size")

    def test_needs_drawdown(self):
        self.prepare({"firm": "Apex", "drawdown_left_usd": None})
        code, out = self.run_cli("risk", "--now", "2026-12-09 10:05", "--offline", self.off)
        self.assertEqual(code, 1)
        self.assertIn("drawdown left is unknown", out)
        self.assertNotIn("margin", out)

    def test_pass_and_tradingview_ticket(self):
        self.prepare({"firm": "Apex", "drawdown_left_usd": 2500, "max_contracts_firm": 10})
        code, out = self.run_cli("risk", "--now", "2026-12-09 10:05", "--offline", self.off)
        self.assertEqual(code, 0, out)
        code, out = self.run_cli("ticket", "show", "--now", "2026-12-09 10:05")
        self.assertIn("MESZ2026", out)
        self.assertIn("Buy, Market, Quantity 1", out)
        self.assertIn("Take profit, price 7238.00 (about 64 ticks)", out)
        self.assertIn("Stop loss, price 7214.00 (about 32 ticks)", out)

    def test_drawdown_breach_blocks(self):
        self.prepare({"firm": "Apex", "drawdown_left_usd": 40})
        code, out = self.run_cli("risk", "--now", "2026-12-09 10:05", "--offline", self.off)
        self.assertIn("breach your Apex drawdown", out)

    def test_firm_cap_sizes(self):
        self.prepare({"firm": "Apex", "drawdown_left_usd": 2500, "max_contracts_firm": 2}, stop="points:2")
        o = F.Store(self.dir).read("orders.json")["orders"][0]
        self.assertEqual((o["qty"], o["decided_by"]), (2, "firm contract limit"))

    def test_daily_limit_prop(self):
        self.prepare({"firm": "Apex", "drawdown_left_usd": 2500, "daily_loss_limit_usd": 30})
        code, out = self.run_cli("risk", "--now", "2026-12-09 10:05", "--offline", self.off)
        self.assertIn("Apex daily loss limit", out)


if __name__ == "__main__":
    unittest.main()
