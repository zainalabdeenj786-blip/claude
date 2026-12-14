"""The server that runs 24/7. Receives TradingView webhooks and Telegram taps.

Secrets come only from the host's secret settings (environment variables), never from code:
  WEBHOOK_SECRET      long random text; part of the TradingView webhook URL
  TELEGRAM_BOT_TOKEN  from Telegram's BotFather
  TELEGRAM_CHAT_ID    your chat id; messages from anyone else are ignored
  DATA_DIR            where the journal and Shield state are kept (a persistent disk)
  PUBLIC_URL          the server's web address, so Telegram knows where to send your taps
"""
from __future__ import annotations

import asyncio
import hmac
import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import PlainTextResponse

from .journal import Journal
from .paper import PaperBroker
from .pilot import Pilot
from .rules import NY, RulesError, load_rules
from .shield import Shield
from .team import Team

log = logging.getLogger("trading-team")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

RULES_PATH = Path(os.environ.get("RULES_PATH", Path(__file__).resolve().parent.parent / "my-rules.txt"))
DATA_DIR = Path(os.environ.get("DATA_DIR", "./data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


class Telegram:
    def __init__(self, token: str | None, chat_id: str | None):
        self.token, self.chat_id = token, chat_id

    def send(self, text: str, buttons: list[tuple[str, str]] | None = None) -> None:
        if not (self.token and self.chat_id):
            log.info("TELEGRAM (not configured): %s", text)
            return
        body: dict = {"chat_id": self.chat_id, "text": text}
        if buttons:
            body["reply_markup"] = {"inline_keyboard": [[{"text": t, "callback_data": d} for t, d in buttons]]}
        try:
            httpx.post(f"https://api.telegram.org/bot{self.token}/sendMessage", json=body, timeout=10)
        except httpx.HTTPError as e:
            log.error("Telegram send failed: %s", e)


telegram = Telegram(os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID"))
journal = Journal(str(DATA_DIR / "journal.db"))
try:
    rules = load_rules(RULES_PATH)
except RulesError as e:      # fail closed: no team, every webhook refused
    rules = None
    log.error("RULES PROBLEM - trading disabled: %s", e)
    telegram.send(f"Trading disabled: {e}. Fix my-rules.txt and restart.")

team = None
if rules:
    shield = Shield(rules, DATA_DIR / "shield_state.json")
    broker = None
    if os.environ.get("PILOT", "paper_sim") == "paper_sim" and rules.mode == "PAPER":
        broker = PaperBroker(commission=rules.commission)    # simulated paper account, no broker connection
    team = Team(rules, journal, shield, Pilot(broker=broker), telegram)

app = FastAPI()


def _check(secret: str, env: str) -> None:
    expected = os.environ.get(env, "")
    if not expected or not hmac.compare_digest(secret, expected):
        raise HTTPException(status_code=404)


@app.get("/health")
def health():
    return {"ok": team is not None, "time": now_utc().isoformat(), "halted": team.shield.s.halted if team else None}


@app.post("/tv/{secret}")
async def tradingview(secret: str, request: Request):
    _check(secret, "WEBHOOK_SECRET")
    raw = (await request.body()).decode("utf-8", "replace")
    if team is None:
        return PlainTextResponse("trading disabled (rules problem)", status_code=503)
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        journal.log(now_utc(), "Scout", "bad_alert", "alert was not valid JSON", raw=raw[:500])
        return PlainTextResponse("bad json", status_code=400)
    return PlainTextResponse(team.on_alert(payload, now_utc()))


@app.post("/telegram/{secret}")
async def telegram_hook(secret: str, request: Request):
    _check(secret, "WEBHOOK_SECRET")
    upd = await request.json()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "")
    if team is None:
        return {"ok": True}
    if "callback_query" in upd:
        cq = upd["callback_query"]
        if str(cq.get("message", {}).get("chat", {}).get("id")) != chat_id:
            return {"ok": True}           # not you: ignore
        action, _, order_id = str(cq.get("data", "")).partition(":")
        telegram.send(team.on_decision(order_id, action == "approve", now_utc()))
    elif "message" in upd:
        msg = upd["message"]
        their_id = str(msg.get("chat", {}).get("id"))
        if not chat_id:      # first-time setup: tell the user their id and nothing else
            Telegram(telegram.token, their_id).send(f"Your chat id is {their_id}. Put it in TELEGRAM_CHAT_ID on the server.")
            return {"ok": True}
        if their_id != chat_id:
            return {"ok": True}
        telegram.send(team.on_command(msg.get("text", ""), now_utc()))
    return {"ok": True}


@app.get("/journal.csv/{secret}")
def journal_csv(secret: str):
    _check(secret, "WEBHOOK_SECRET")
    return PlainTextResponse(journal.to_csv(), media_type="text/csv")


async def _loop():
    sent_report_for = ""
    while True:
        try:
            if team:
                n = now_utc()
                team.tick(n)
                ny = n.astimezone(NY)
                if ny.weekday() < 5 and ny.hour == 17 and sent_report_for != ny.date().isoformat():
                    telegram.send(team.daily_report(n))
                    sent_report_for = ny.date().isoformat()
        except Exception:                      # never let the watchdog die
            log.exception("loop error")
        await asyncio.sleep(30)


@app.on_event("startup")
async def _start():
    asyncio.create_task(_loop())
    public, secret = os.environ.get("PUBLIC_URL"), os.environ.get("WEBHOOK_SECRET")
    if telegram.token and public and secret:     # point Telegram at this server
        try:
            httpx.post(f"https://api.telegram.org/bot{telegram.token}/setWebhook",
                       json={"url": f"{public.rstrip('/')}/telegram/{secret}"}, timeout=10)
        except httpx.HTTPError as e:
            log.error("Telegram webhook setup failed: %s", e)
    if team:
        journal.log(now_utc(), "Coordinator", "startup", "bot started", mode=team.rules.mode)
        telegram.send("Bot started (PAPER). " + team.status(now_utc()))
