from datetime import datetime

from app.blueprints.telegram import webhook_secret
from worker import cron


def test_webhook_requires_token_and_secret(app, client, monkeypatch):
    assert client.post("/telegram/webhook", json={}).status_code == 404
    app.config["TELEGRAM_TOKEN"] = "123456:TEST"
    assert client.post("/telegram/webhook", json={}).status_code == 403

    seen = []

    async def fake(application, payload):
        seen.append(payload)

    monkeypatch.setattr("app.blueprints.telegram._process", fake)
    headers = {"X-Telegram-Bot-Api-Secret-Token": webhook_secret("test")}
    assert client.post("/telegram/webhook", json={"update_id": 1}, headers=headers).status_code == 200
    assert seen == [{"update_id": 1}]


def test_cron_sends_alerts_only_from_alert_hour(app, monkeypatch):
    calls = []
    monkeypatch.setattr(cron, "create_app", lambda: app)
    monkeypatch.setattr(cron.jobs, "wait_for_schema", lambda *a, **k: True)
    for name in ("refresh", "backfill", "send_alerts"):
        monkeypatch.setattr(cron.jobs, name, lambda a, _n=name: calls.append(_n))
    cron.main(now=datetime(2026, 12, 27, 18))
    assert calls == ["refresh", "backfill"]
    calls.clear()
    cron.main(now=datetime(2026, 12, 27, 19))
    assert calls == ["refresh", "backfill", "send_alerts"]
