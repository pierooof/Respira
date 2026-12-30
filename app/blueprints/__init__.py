def register_blueprints(app):
    from .account import bp as account
    from .auth import bp as auth
    from .health import bp as health
    from .main import bp as main
    from .telegram import bp as telegram

    for bp in (health, main, auth, account, telegram):
        app.register_blueprint(bp)
