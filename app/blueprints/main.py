from datetime import date, datetime
from zoneinfo import ZoneInfo

from flask import Blueprint, Response, current_app, g, jsonify, render_template, request, url_for
from flask_login import current_user

from ..models import POLLEN_KINDS, Alert, District, Favorite, Reading
from ..services import advice, air, districtmap, levels, openmeteo

bp = Blueprint("main", __name__)

WEEKDAYS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
MONTHS = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")
POLLUTANT_UNITS = "µg/m³"


STALE_MINUTES = 180  # a partir de aquí avisamos de que los datos no están al día


def forecast_data():
    # La web nunca llama a Open-Meteo: lee lo que haya dejado el worker.
    return openmeteo.get_forecast(current_app.config["CACHE_TTL_SECONDS"], fetch=False)


@bp.app_context_processor
def page_air():
    """El «aire» de la página (color y ritmo de respiración) cuelga de <html>; cada vista lo fija en g.air."""
    return {"air": g.get("air") or aqi_info(None)}


@bp.app_context_processor
def data_freshness():
    age = openmeteo.cache_age_minutes()
    return {"stale_minutes": age if age is not None and age >= STALE_MINUTES else None}


@bp.app_template_filter("as_of")
def as_of_label(stamp: str) -> str:
    """'2026-12-14T00:00' → '00:00 del 14/12'."""
    return f"{stamp[-5:]} del {stamp[8:10]}/{stamp[5:7]}"


def cacheable(resp, seconds: int):
    """Respuestas públicas, iguales para todos: que las guarden el navegador y Cloudflare."""
    resp.cache_control.public = True
    resp.cache_control.max_age = seconds
    return resp


def aqi_info(eaqi):
    idx = levels.aqi_level(eaqi)
    if idx is None:
        return {"idx": None, "label": "Sin datos", "color": "#b9b4a8", "on": "#0b1f24", "breath": 5, "amp": 1.04}
    breath, amp = levels.BREATH[idx]
    return {"idx": idx, "label": levels.AQI_LABELS[idx], "color": levels.AQI_COLORS[idx], "on": levels.AQI_TEXT[idx],
            "breath": breath, "amp": amp}


def pollen_rows(pollen: dict):
    rows = []
    for kind in POLLEN_KINDS:
        v = pollen.get(kind)
        idx = levels.pollen_level(kind, v)
        rows.append({
            "kind": kind, "name": levels.POLLEN_NAMES[kind], "value": v, "idx": idx,
            "label": "Sin datos" if idx is None else levels.POLLEN_LABELS[idx],
            "color": "#b9b4a8" if idx is None else levels.POLLEN_COLORS[idx],
        })
    return rows


def pollutant_row(kind, value):
    idx = levels.pollutant_level(kind, value)
    return {"name": levels.POLLUTANT_NAMES[kind], "value": value, "idx": idx,
            "label": "Sin datos" if idx is None else levels.AQI_LABELS[idx],
            "color": "#b9b4a8" if idx is None else levels.AQI_COLORS[idx]}


def day_label(d: date, today: date) -> str:
    if d == today:
        return "Hoy"
    if (d - today).days == 1:
        return "Mañana"
    return f"{WEEKDAYS[d.weekday()].capitalize()} {d.day}"


def district_items(order_by):
    forecast = forecast_data()
    items = []
    for d in District.query.order_by(order_by).all():
        cur = air.current(forecast[d.slug]) if forecast and d.slug in forecast else None
        eaqi = cur["eaqi"] if cur else None
        items.append({"d": d, "aqi": aqi_info(eaqi), "eaqi": eaqi, "cur": cur})
    return items, forecast is not None


@bp.get("/")
def index():
    items, available = district_items(District.id)
    shapes = districtmap.load()
    for i, it in enumerate(items):
        it["shape"], it["i"] = shapes["districts"][it["d"].slug], i
    items_by_size = sorted(items, key=lambda it: -it["shape"]["area"])  # los grandes primero: los pequeños se dibujan encima
    known = [it["eaqi"] for it in items if it["eaqi"] is not None]
    city = round(sum(known) / len(known)) if known else None
    g.air = aqi_info(city)
    ranking = sorted(items, key=lambda it: -1 if it["eaqi"] is None else it["eaqi"], reverse=True)
    as_of = next((it["cur"]["as_of"] for it in items if it["cur"] and it["cur"].get("as_of")), None)
    return render_template("index.html", as_of=as_of, shapes=items_by_size, view_box=shapes["viewBox"], ranking=ranking, city=city, available=available,
                           advice=advice.advice(g.air["idx"], None), scale_colors=levels.AQI_COLORS)


@bp.get("/barrios")
def districts():
    items, _ = district_items(District.name)
    return render_template("districts.html", items=items)


@bp.get("/robots.txt")
def robots():
    return Response(f"User-agent: *\nAllow: /\nSitemap: {current_app.config['APP_URL']}/sitemap.xml\n", mimetype="text/plain")


@bp.get("/sitemap.xml")
def sitemap():
    base = current_app.config["APP_URL"]
    paths = [url_for("main.index"), url_for("main.districts")]
    paths += [url_for("main.district", slug=d.slug) for d in District.query.order_by(District.id)]
    urls = "".join(f"<url><loc>{base}{p}</loc></url>" for p in paths)
    xml = f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>'
    return Response(xml, mimetype="application/xml")


@bp.get("/api/map")
def api_map():
    forecast = forecast_data()
    out = []
    for d in District.query.order_by(District.id).all():
        cur = air.current(forecast[d.slug]) if forecast and d.slug in forecast else None
        info = aqi_info(cur["eaqi"] if cur else None)
        out.append({
            "slug": d.slug, "name": d.name, "lat": d.lat, "lon": d.lon,
            "eaqi": cur["eaqi"] if cur else None, "label": info["label"], "color": info["color"],
            "dominant": levels.POLLUTANT_NAMES.get(cur["dominant"]) if cur else None,
        })
    eaqis = [d["eaqi"] for d in out if d["eaqi"] is not None]
    # La fuente tiene ≈11 km de resolución: si apenas hay diferencia entre barrios, la interfaz lo dice.
    similar = len(eaqis) > 1 and max(eaqis) - min(eaqis) <= 5
    return cacheable(jsonify(districts=out, available=forecast is not None, similar=similar,
                             age_minutes=openmeteo.cache_age_minutes()), 300)


@bp.get("/barrio/<slug>")
def district(slug):
    d = District.query.filter_by(slug=slug).first_or_404()
    forecast = forecast_data()
    hourly = forecast.get(slug) if forecast else None
    ctx = {"d": d, "available": hourly is not None}
    if hourly:
        today = datetime.now(ZoneInfo(openmeteo.TZ)).date()
        cur = air.current(hourly)
        pollen = pollen_rows(cur["pollen"])
        top_pollen = air.max_pollen_level(cur["pollen"])
        days = [x for x in air.daily_summaries(hourly) if x["date"] >= today]
        ctx.update(
            cur=cur, aqi=aqi_info(cur["eaqi"]), pollen=pollen,
            active_pollen=[r for r in pollen if r["value"]],
            dominant=levels.POLLUTANT_NAMES.get(cur["dominant"]),
            pollutants=[pollutant_row(k, cur[k]) for k in levels.POLLUTANT_NAMES],
            advice=advice.advice(levels.aqi_level(cur["eaqi"]), top_pollen),
            has_pollen=any(r["value"] is not None for r in pollen),
            days=[{
                "label": day_label(x["date"], today), "aqi": aqi_info(x["eaqi"]), "eaqi": x["eaqi"],
                "pollen": {r["kind"]: r for r in pollen_rows(x["pollen"])},
            } for x in days],
        )
    g.air = ctx.get("aqi") or aqi_info(None)
    if hourly:  # solo los tipos de polen que algún día llegan a «moderado»: seis filas de «Bajo» son ruido
        ctx["forecast_pollen"] = [(k, n) for k, n in levels.POLLEN_NAMES.items()
                                  if any((day["pollen"][k]["idx"] or 0) >= 1 for day in ctx["days"])]
    is_fav, alerts = False, []
    if current_user.is_authenticated:
        is_fav = Favorite.query.filter_by(user_id=current_user.id, district_id=d.id).first() is not None
        alerts = Alert.query.filter_by(user_id=current_user.id, district_id=d.id).all()
    return render_template("district.html", is_fav=is_fav, alerts=alerts,
                           pollen_names=levels.POLLEN_NAMES, **ctx)


@bp.get("/api/district/<slug>/history")
def api_history(slug):
    d = District.query.filter_by(slug=slug).first_or_404()
    days = min(max(request.args.get("days", 30, type=int), 1), 365)
    rows = (Reading.query.filter_by(district_id=d.id).order_by(Reading.date.desc()).limit(days).all())[::-1]
    return cacheable(jsonify(
        dates=[r.date.isoformat() for r in rows],
        eaqi=[r.eaqi for r in rows], pm10=[r.pm10 for r in rows], pm2_5=[r.pm2_5 for r in rows],
        no2=[r.no2 for r in rows], o3=[r.o3 for r in rows],
        pollen={k: [getattr(r, f"{k}_pollen") for r in rows] for k in POLLEN_KINDS},
        pollen_names=levels.POLLEN_NAMES,
        aqi_bounds=levels.AQI_BOUNDS, aqi_colors=levels.AQI_COLORS,
    ), 600)
