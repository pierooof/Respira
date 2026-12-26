"""Webhook de Telegram: permite que el bot viva en la web (que puede dormirse) sin un proceso haciendo polling."""
import asyncio
import hashlib
import hmac

from flask import Blueprint, abort, current_app, request
from telegram import Update

from ..extensions import csrf, limiter

bp = Blueprint("telegram", __name__)


def webhook_secret(secret_key: str) -> str:
    """Secreto que Telegram reenvía en cada petición; derivado de SECRET_KEY para no añadir otra variable."""
    return hmac.new(secret_key.encode(), b"telegram-webhook", hashlib.sha256).hexdigest()


async def _process(application, payload: dict) -> None:
    async with application:
        await application.process_update(Update.de_json(payload, application.bot))


@bp.post("/telegram/webhook")
@csrf.exempt
@limiter.exempt
def webhook():
    app = current_app._get_current_object()
    if not app.config["TELEGRAM_TOKEN"]:
        abort(404)
    sent = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
    if not hmac.compare_digest(sent.encode(), webhook_secret(app.config["SECRET_KEY"]).encode()):
        abort(403)
    from worker import bot

    asyncio.run(_process(bot.build(app), request.get_json(force=True)))
    return "", 200
