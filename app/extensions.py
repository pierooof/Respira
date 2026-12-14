from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_login import LoginManager
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy
from flask_wtf import CSRFProtect

db = SQLAlchemy()
migrate = Migrate()
csrf = CSRFProtect()
login_manager = LoginManager()
login_manager.login_view = "auth.login"
login_manager.login_message = "Inicia sesión para continuar."
# ponytail: contadores en memoria de cada worker de gunicorn (2 → el límite real es ~2x). Redis si hace falta exactitud.
limiter = Limiter(key_func=get_remote_address, storage_uri="memory://")
