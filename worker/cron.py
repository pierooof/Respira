"""Ejecución única para un Cron de Railway: `python -m worker.cron` cada hora.

Refresca los datos, envía los avisos si ya es la hora y termina. El bot entra por webhook en la web.
"""
import logging
import os
from datetime import datetime
from zoneinfo import ZoneInfo

import httpx

from app import create_app
from app.blueprints.telegram import webhook_secret
from app.services import openmeteo
from worker import jobs

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
log = logging.getLogger("cron")
# La URL de Telegram lleva el token del bot: nunca debe llegar a los logs.
for noisy in ("httpx", "httpcore"):
    logging.getLogger(noisy).setLevel(logging.WARNING)


def register_webhook(app) -> None:
    """Idempotente. Solo en producción: en local el bot sigue usando polling (worker.main)."""
    token = app.config["TELEGRAM_TOKEN"]
    if not token or not app.config["IS_PROD"]:
        return
    try:
        r = httpx.post(f"https://api.telegram.org/bot{token}/setWebhook", timeout=15, json={
            "url": f"{app.config['APP_URL']}/telegram/webhook",
            "secret_token": webhook_secret(app.config["SECRET_KEY"]),
            "allowed_updates": ["message"],
        })
        if r.status_code != 200:
            log.error("setWebhook respondió %s", r.status_code)
    except httpx.HTTPError as exc:
        log.error("setWebhook falló: %s", type(exc).__name__)


def main(now: datetime | None = None) -> None:
    app = create_app()
    now = now or datetime.now(ZoneInfo(openmeteo.TZ))
    register_webhook(app)
    if not jobs.wait_for_schema(app, timeout=120):
        raise SystemExit("La base de datos no tiene distritos: ¿se ejecutaron migraciones y seed en la web?")
    jobs.refresh(app)
    jobs.backfill(app)
    # Desde la hora de aviso hasta medianoche: cada aviso sale una sola vez por día objetivo, así que repetir es reintentar.
    if now.hour >= int(os.getenv("ALERT_HOUR", "19")):
        jobs.send_alerts(app)


if __name__ == "__main__":
    main()
