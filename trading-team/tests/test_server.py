"""End-to-end check of the web server with a pretend webhook (no Telegram, no broker)."""
import importlib, json, os, time

from fastapi.testclient import TestClient


def test_server_smoke(tmp_path, monkeypatch):
    monkeypatch.setenv("WEBHOOK_SECRET", "s3cret-for-test")
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    import bot.app as appmod
    appmod = importlib.reload(appmod)
    c = TestClient(appmod.app)
    assert c.get("/health").json()["ok"] is True
    assert c.post("/tv/wrong", content="{}").status_code == 404          # wrong secret refused
    hb = {"type": "heartbeat", "symbol": "MNQ", "open": 1, "high": 2, "low": 0.5, "close": 1.5,
          "bar_close_ms": int(time.time() * 1000)}
    assert c.post("/tv/s3cret-for-test", content=json.dumps(hb)).text == "ok"
    assert c.post("/tv/s3cret-for-test", content="not json").status_code == 400
    assert "trades" in appmod.team.status(appmod.now_utc())
