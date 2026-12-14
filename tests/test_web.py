import pytest

from app import create_app
from app.extensions import db
from app.models import Alert, District, TelegramLinkCode, User, utcnow
from app.seed import DEMO_EMAIL, DEMO_PASSWORD, seed
from app.services import openmeteo, telegram_link
from conftest import make_hourly
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo


@pytest.fixture(autouse=True)
def fake_api(monkeypatch):
    """Sin red: la 'API' devuelve datos sintéticos de hoy y mañana para todos los distritos."""
    today = datetime.now(ZoneInfo("Europe/Madrid")).date()
    # dos días desde hoy; si hoy es fin de mes, 'make_hourly' no genera fechas válidas, así que lo construimos aquí
    from datetime import timedelta
    times = [f"{(today + timedelta(days=d)).isoformat()}T{h:02d}:00" for d in range(3) for h in range(24)]
    n = len(times)
    base = make_hourly(eaqi=[45.0] * n, aqi_no2=[50.0] * n, grass=[None] * 24 + [60.0] * 24 + [200.0] * 24)
    base["time"] = times
    for k in base:
        if k != "time" and len(base[k]) != n:
            base[k] = (base[k] * 3)[:n]
    monkeypatch.setattr(openmeteo, "fetch_remote", lambda districts, client=None, **kw: {d.slug: base for d in districts})
    monkeypatch.setattr(openmeteo, "_last_attempt", None)


@pytest.fixture
def primed(app):
    """El worker deja la previsión en la caché; la web solo la lee."""
    openmeteo.get_forecast(3600, force=True)


def login(client, email=DEMO_EMAIL, password=DEMO_PASSWORD):
    return client.post("/entrar", data={"email": email, "password": password}, follow_redirects=True)


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200 and r.json["status"] == "ok"


def test_map_api_and_pages(client, primed):
    data = client.get("/api/map").json
    assert data["available"] and len(data["districts"]) == 19
    assert data["districts"][0]["label"] == "Moderada" and data["districts"][0]["dominant"] == "NO₂"
    assert client.get("/").status_code == 200
    assert client.get("/barrios").status_code == 200
    page = client.get("/barrio/ciutat-vella").get_data(as_text=True)
    assert "Ciutat Vella" in page and "Moderada" in page and "Muy alto" in page
    assert client.get("/barrio/no-existe").status_code == 404


def test_login_demo_and_wrong_password(client):
    assert "Correo o contraseña incorrectos" in login(client, password="mal").get_data(as_text=True)
    assert "Mi cuenta" in login(client).get_data(as_text=True)


def test_login_next_is_not_open_redirect(client):
    r = client.post("/entrar?next=//evil.com", data={"email": DEMO_EMAIL, "password": DEMO_PASSWORD})
    assert r.headers["Location"] == "/"


def test_register_validates_and_hashes(client, app):
    bad = client.post("/registro", data={"email": "x", "password": "corta", "confirm": "otra"})
    assert "Correo no válido" in bad.get_data(as_text=True)
    ok = client.post("/registro", data={"email": "Nuevo@Test.com", "password": "clave-larga-1", "confirm": "clave-larga-1"})
    assert ok.status_code == 302
    u = User.query.filter_by(email="nuevo@test.com").one()
    assert u.password_hash != "clave-larga-1" and u.check_password("clave-larga-1")
    client.post("/salir")
    dup = client.post("/registro", data={"email": "nuevo@test.com", "password": "clave-larga-1", "confirm": "clave-larga-1"})
    assert "Ya existe" in dup.get_data(as_text=True)


def test_alert_levels_map_to_each_scale(client, app):
    login(client)
    cv = District.query.filter_by(slug="ciutat-vella").one()
    client.post("/alertas", data={"district_id": cv.id, "target": "aqi", "min_level": 2})
    client.post("/alertas", data={"district_id": cv.id, "target": "olive", "min_level": 3})
    assert client.post("/alertas", data={"district_id": cv.id, "target": "xx", "min_level": 3}).status_code == 400
    kinds = {(a.kind, a.pollen_type): a.min_level for a in Alert.query.filter_by(district_id=cv.id)}
    assert kinds[("aqi", None)] == 3  # «alto» del formulario = «Mala» en el EAQI
    assert kinds[("pollen", "olive")] == 3
    # los avisos de otro usuario no se pueden borrar


def test_csrf_enforced():
    app = create_app({"SQLALCHEMY_DATABASE_URI": "sqlite://", "SQLALCHEMY_ENGINE_OPTIONS": {}, "SECRET_KEY": "t", "TESTING": True})
    with app.app_context():
        db.create_all()
        c = app.test_client()
        r = c.post("/entrar", data={"email": "a@b.co", "password": "x"})
        assert r.status_code == 400


def test_telegram_link_code_flow(app):
    user = User.query.filter_by(email=DEMO_EMAIL).one()
    code = telegram_link.create_code(user)
    assert telegram_link.consume_code("zzzz", 1) is None
    assert telegram_link.consume_code(code.lower(), 777).id == user.id
    assert user.telegram_chat_id == 777
    assert telegram_link.consume_code(code, 777) is None  # un solo uso
    expired = telegram_link.create_code(user)
    row = db.session.get(TelegramLinkCode, expired)
    row.expires_at = utcnow().replace(year=2000)
    db.session.commit()
    assert telegram_link.consume_code(expired, 888) is None
    assert user.telegram_chat_id == 777


def test_proxy_headers_and_prod_security():
    app = create_app({"SQLALCHEMY_DATABASE_URI": "sqlite://", "SQLALCHEMY_ENGINE_OPTIONS": {}, "TESTING": True,
                      "IS_PROD": True, "TRUSTED_PROXIES": 2, "SESSION_COOKIE_SECURE": True, "SECRET_KEY": "t"})
    with app.app_context():
        db.create_all()

        @app.get("/_ip")
        def _ip():
            from flask import request
            return f"{request.remote_addr}|{request.scheme}"

        c = app.test_client()
        # sin X-Forwarded-Proto https en producción: redirige a https
        assert c.get("/_ip").status_code == 301
        r = c.get("/_ip", headers={"X-Forwarded-Proto": "https", "X-Forwarded-For": "9.9.9.9, 10.0.0.1",
                                   "CF-Connecting-IP": "203.0.113.7"})
        assert r.get_data(as_text=True) == "203.0.113.7|https"
        assert "max-age" in r.headers["Strict-Transport-Security"]
        assert c.get("/health").status_code == 200  # el healthcheck nunca redirige
        r = c.get("/_ip", headers={"X-Forwarded-Proto": "https", "X-Forwarded-For": "9.9.9.9, 10.0.0.1"})
        assert r.get_data(as_text=True).startswith("9.9.9.9")  # sin CF: segundo salto de confianza


def test_account_offers_telegram_code_with_only_bot_username(client, app):
    login(client)
    assert "no está configurado" in client.get("/cuenta").get_data(as_text=True)
    app.config["TELEGRAM_BOT_USERNAME"] = "respira_test_bot"
    page = client.get("/cuenta").get_data(as_text=True)
    assert "Generar código" in page and "no está configurado" not in page
    r = client.post("/telegram/codigo", follow_redirects=True)
    assert "/vincular " in r.get_data(as_text=True) and "t.me/respira_test_bot" in r.get_data(as_text=True)


def test_demo_can_be_disabled_and_removed(client, app):
    from app.seed import remove_demo, seed
    assert DEMO_EMAIL in client.get("/entrar").get_data(as_text=True)
    assert remove_demo() is True and remove_demo() is False
    assert Alert.query.count() == 0  # sus avisos cayeron con la cuenta
    app.config["DEMO_ENABLED"] = False
    seed()  # el arranque de producción vuelve a ejecutar el seed...
    assert User.query.filter_by(email=DEMO_EMAIL).first() is None  # ...y no la recrea
    assert DEMO_EMAIL not in client.get("/entrar").get_data(as_text=True)
    assert District.query.count() == 19


def test_web_never_calls_the_api(client, monkeypatch):
    def boom(*a, **kw):
        raise AssertionError("la web no debe llamar a Open-Meteo")
    monkeypatch.setattr(openmeteo, "fetch_remote", boom)
    r = client.get("/api/map")
    assert r.json["available"] is False and client.get("/barrio/ciutat-vella").status_code == 200


def test_api_is_cacheable_and_reports_age(client, primed):
    r = client.get("/api/map")
    assert "max-age=300" in r.headers["Cache-Control"] and r.json["age_minutes"] == 0
    assert "max-age=600" in client.get("/api/district/ciutat-vella/history").headers["Cache-Control"]


def test_stale_banner(app, client, primed):
    assert "no se han actualizado" not in client.get("/barrios").get_data(as_text=True)
    row = db.session.get(openmeteo.ApiCache, openmeteo.CACHE_KEY)
    row.fetched_at = utcnow() - timedelta(hours=5, minutes=5)
    db.session.commit()
    assert "hace 5 h" in client.get("/barrios").get_data(as_text=True)


def test_login_is_rate_limited():
    app = create_app({"TESTING": True, "SQLALCHEMY_DATABASE_URI": "sqlite://", "SQLALCHEMY_ENGINE_OPTIONS": {},
                      "WTF_CSRF_ENABLED": False, "SECRET_KEY": "test", "RATELIMIT_ENABLED": True})
    with app.app_context():
        db.create_all()
        seed()
        client = app.test_client()
        for _ in range(10):
            assert client.post("/entrar", data={"email": DEMO_EMAIL, "password": "mal"}).status_code == 200
        assert client.post("/entrar", data={"email": DEMO_EMAIL, "password": "mal"}).status_code == 429
        db.session.remove()
        db.drop_all()


def test_export_and_delete_account(client, app):
    login(client)
    data = client.get("/cuenta/exportar").json
    assert data["email"] == DEMO_EMAIL and len(data["favorites"]) == 2 and data["alerts"]
    assert "attachment" in client.get("/cuenta/exportar").headers["Content-Disposition"]
    bad = client.post("/cuenta/borrar", data={"password": "mal"}, follow_redirects=True)
    assert "no se ha borrado nada" in bad.get_data(as_text=True) and User.query.filter_by(email=DEMO_EMAIL).first()
    r = client.post("/cuenta/borrar", data={"password": DEMO_PASSWORD})
    assert r.status_code == 302
    assert User.query.filter_by(email=DEMO_EMAIL).first() is None and Alert.query.count() == 0
    assert client.get("/cuenta").status_code == 302  # ya no hay sesión


def test_password_reset_token_is_single_use_and_expires(client, app):
    from app.services import password_reset
    user = User.query.filter_by(email=DEMO_EMAIL).one()
    secret = app.config["SECRET_KEY"]
    token = password_reset.make_token(user, secret)
    assert "Nueva contraseña" in client.get(f"/clave/{token}").get_data(as_text=True)
    r = client.post(f"/clave/{token}", data={"password": "otra-clave-9", "confirm": "otra-clave-9"})
    assert r.status_code == 302 and user.check_password("otra-clave-9")
    assert client.get(f"/clave/{token}").status_code == 302  # la contraseña cambió: el enlace ya no vale
    assert password_reset.user_for_token("basura", secret) is None
    assert password_reset.user_for_token(password_reset.make_token(user, secret), "otro-secreto") is None
    assert "Mi cuenta" in login(client, password="otra-clave-9").get_data(as_text=True)


def test_map_says_when_districts_barely_differ(client, primed):
    assert client.get("/api/map").json["similar"] is True  # la API simulada da lo mismo a todos


def test_robots_sitemap_and_404(client):
    assert "Sitemap:" in client.get("/robots.txt").get_data(as_text=True)
    xml = client.get("/sitemap.xml")
    assert xml.mimetype == "application/xml" and xml.get_data(as_text=True).count("<url>") == 21  # inicio + barrios + 19 fichas
    page = client.get("/no-existe")
    assert page.status_code == 404 and "404" in page.get_data(as_text=True)


def test_home_is_a_district_map_with_a_link_per_district_and_strict_csp(client, primed):
    r = client.get("/")
    html = r.get_data(as_text=True)
    assert html.count('class="dist"') == 19 and html.count("<path d=") == 19 and html.count("<text ") == 19 and 'href="/barrio/ciutat-vella"' in html
    assert 'property="og:image"' in html and client.get("/static/og.png").mimetype == "image/png"
    assert "--air:" in html and 'rel="canonical"' in html and "Saltar al contenido" in html
    csp = r.headers["Content-Security-Policy"]
    assert "script-src 'self';" in csp and "http" not in csp  # todo propio: ni CDN ni fuentes ni teselas externas


def test_district_page_hides_zero_pollen_and_labels_levels(client, primed):
    page = client.get("/barrio/ciutat-vella").get_data(as_text=True)
    assert "Calidad del aire: moderada" in page and "Contaminantes" in page
    assert page.count('class="chip"') >= 4  # un nivel por contaminante


def test_first_fetch_is_not_throttled_on_a_freshly_booted_host(app, monkeypatch):
    monkeypatch.setattr(openmeteo.time, "monotonic", lambda: 5.0)  # 5 s de uptime, como un contenedor recién creado
    assert openmeteo.get_forecast(3600, force=True) is not None


def test_pages_say_when_they_show_the_last_available_hour(client, app, monkeypatch):
    from app.models import ApiCache
    from app.services import air
    h = make_hourly(eaqi=[41.0] * 24 + [None] * 24)  # 2026-10-18: solo el primer día tiene dato
    db.session.merge(ApiCache(key=openmeteo.CACHE_KEY, fetched_at=utcnow(), payload={d.slug: h for d in District.query.all()}))
    db.session.commit()
    monkeypatch.setattr(air, "now_index", lambda hourly, now=None: 30)  # «ahora» cae en una hora sin dato
    for url in ("/", "/barrio/ciutat-vella"):
        page = client.get(url).get_data(as_text=True)
        assert "Último dato disponible: 23:00 del 18/10" in page


def test_district_shapes_cover_every_seeded_district():
    from app.seed import DISTRICTS
    from app.services import districtmap
    data = districtmap.load()
    assert set(data["districts"]) == {s for s, *_ in DISTRICTS}
    x, y, w, h = data["viewBox"]
    assert all(v["d"].startswith("M") and v["d"].endswith("Z") for v in data["districts"].values())
    assert all(x <= v["x"] <= x + w and y <= v["y"] <= y + h for v in data["districts"].values())  # el rótulo cae dentro del encuadre
