"""Bot de Telegram: /start, /vincular <código>, /estado y /desvincular."""
import asyncio
import logging

from telegram import Update
from telegram.error import Conflict
from telegram.ext import Application, CommandHandler, ContextTypes

from app.extensions import db
from app.models import User
from app.services import air, openmeteo, password_reset, telegram_link
from app.blueprints.main import aqi_info


def build(app) -> Application:
    token = app.config["TELEGRAM_TOKEN"]

    def vincular_sync(code, chat_id):
        with app.app_context():
            return telegram_link.consume_code(code, chat_id) is not None

    def estado_sync(chat_id):
        with app.app_context():
            user = User.query.filter_by(telegram_chat_id=chat_id).first()
            if not user:
                return None
            forecast = openmeteo.get_forecast(app.config["CACHE_TTL_SECONDS"], fetch=False) or {}
            lines = []
            for f in user.favorites:
                hourly = forecast.get(f.district.slug)
                if hourly:
                    cur = air.current(hourly)
                    lines.append(f"• {f.district.name}: {cur['eaqi']} ({aqi_info(cur['eaqi'])['label']})")
            return lines

    def desvincular_sync(chat_id):
        with app.app_context():
            n = User.query.filter_by(telegram_chat_id=chat_id).update({"telegram_chat_id": None})
            db.session.commit()
            return n > 0

    def clave_sync(chat_id):
        with app.app_context():
            user = User.query.filter_by(telegram_chat_id=chat_id).first()
            if not user:
                return None
            return f"{app.config['APP_URL']}/clave/{password_reset.make_token(user, app.config['SECRET_KEY'])}"

    async def start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
        await update.message.reply_text(
            "Hola 👋 Soy el bot de Respira.\n\n"
            f"1. Entra en {app.config['APP_URL']}/cuenta y pulsa «Generar código».\n"
            "2. Envíame: /vincular TUCÓDIGO\n\n"
            "Después te avisaré de los niveles previstos para mañana en los barrios que elijas.\n"
            "Comandos: /estado · /desvincular · /clave (cambiar la contraseña)")

    async def vincular(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
        if not ctx.args:
            await update.message.reply_text("Uso: /vincular TUCÓDIGO (lo generas en tu cuenta de la web).")
            return
        chat_id = update.effective_chat.id
        if telegram_link.blocked(chat_id):
            await update.message.reply_text("Demasiados intentos. Espera unos minutos y genera un código nuevo en la web.")
            return
        ok = await asyncio.to_thread(vincular_sync, ctx.args[0], chat_id)
        if not ok:
            telegram_link.record_fail(chat_id)
        await update.message.reply_text("✅ Cuenta vinculada. ¡Listo para recibir avisos!" if ok
                                        else "Código no válido o caducado. Genera uno nuevo en la web.")

    async def estado(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
        lines = await asyncio.to_thread(estado_sync, update.effective_chat.id)
        if lines is None:
            await update.message.reply_text("Aún no has vinculado tu cuenta. Usa /start.")
        else:
            await update.message.reply_text("\n".join(["Calidad del aire ahora (EAQI):", *lines]) if lines
                                            else "No tienes barrios favoritos todavía.")

    async def desvincular(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
        ok = await asyncio.to_thread(desvincular_sync, update.effective_chat.id)
        await update.message.reply_text("Cuenta desvinculada." if ok else "No había ninguna cuenta vinculada.")

    async def clave(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
        url = await asyncio.to_thread(clave_sync, update.effective_chat.id)
        await update.message.reply_text(
            f"Cambia tu contraseña aquí (un solo uso, caduca en 15 minutos):\n{url}" if url
            else "Solo puedo hacerlo si tu cuenta está vinculada. Usa /start para vincularla.")

    async def on_error(update, ctx: ContextTypes.DEFAULT_TYPE):
        # Conflict: dos instancias hacen polling a la vez (solapamiento de un redespliegue); PTB reintenta solo.
        if isinstance(ctx.error, Conflict):
            logging.getLogger("worker").warning("Telegram Conflict: otra instancia del bot está activa (transitorio en redespliegues)")
        else:
            logging.getLogger("worker").error("Error en el bot: %s", ctx.error)

    application = Application.builder().token(token).build()
    application.add_error_handler(on_error)
    for name, fn in (("start", start), ("vincular", vincular), ("estado", estado), ("desvincular", desvincular), ("clave", clave)):
        application.add_handler(CommandHandler(name, fn))
    return application
