"""Recuperar contraseña sin correo: el bot de Telegram (cuenta ya vinculada) entrega un enlace de un solo uso."""
from itsdangerous import BadSignature, URLSafeTimedSerializer

from ..extensions import db
from ..models import User

MAX_AGE = 900  # 15 min


def _serializer(secret: str) -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(secret, salt="password-reset")


def make_token(user: User, secret: str) -> str:
    # el final del hash va dentro del token: al cambiar la contraseña deja de valer (un solo uso)
    return _serializer(secret).dumps({"id": user.id, "h": user.password_hash[-12:]})


def user_for_token(token: str, secret: str) -> User | None:
    try:
        data = _serializer(secret).loads(token, max_age=MAX_AGE)
    except BadSignature:  # incluye caducado
        return None
    user = db.session.get(User, data["id"]) if isinstance(data, dict) and "id" in data else None
    return user if user and user.password_hash[-12:] == data.get("h") else None
