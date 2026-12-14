"""Estaciones de medición de WAQI (aqicn.org), opcionales: solo funcionan con WAQI_TOKEN en el worker.

Condiciones de uso (https://aqicn.org/api/): atribución obligatoria, datos sin validar, no se pueden archivar
ni revender. Por eso: solo valores «actuales» en la caché compartida (nunca en `Reading`), y la escala
AQI de EE. UU. se muestra como tal, sin mezclarla con el EAQI europeo.
"""
import logging
from math import asin, cos, radians, sin, sqrt

import httpx

from ..extensions import db
from ..models import ApiCache, utcnow

log = logging.getLogger(__name__)

API_URL = "https://api.waqi.info/map/bounds/"
BBOX = "39.38,-0.50,39.58,-0.27"  # Valencia ciudad y alrededores: lat1,lon1,lat2,lon2
CACHE_KEY = "waqi:valencia"
FRESH_MINUTES = 180  # pasado este tiempo no mostramos estaciones
MAX_KM = 6  # una estación más lejos que esto no representa al barrio

# AQI de EE. UU.: (límite superior, etiqueta, color)
US_AQI = ((50, "Buena", "#3fd0c4"), (100, "Moderada", "#f2c94c"), (150, "Dañina para grupos sensibles", "#f2994a"),
          (200, "Dañina", "#c0392b"), (300, "Muy dañina", "#7b2d8e"), (10**6, "Peligrosa", "#5a1a2b"))


def us_aqi_info(aqi: int) -> dict:
    _, label, color = next(t for t in US_AQI if aqi <= t[0])
    return {"aqi": aqi, "label": label, "color": color}


def fetch_stations(token: str, client=None) -> list[dict]:
    """Estaciones con medición actual dentro de BBOX. Lanza ValueError si la API responde con error."""
    resp = (client or httpx).get(API_URL, params={"token": token, "latlng": BBOX}, timeout=20)
    resp.raise_for_status()
    body = resp.json()
    if body.get("status") != "ok":
        raise ValueError(f"WAQI: {body.get('data')}")  # el mensaje de error no incluye el token
    out = []
    for row in body["data"]:
        try:
            out.append({"name": row["station"]["name"], "lat": float(row["lat"]), "lon": float(row["lon"]),
                        "aqi": int(row["aqi"]), "time": row["station"].get("time")})
        except (KeyError, TypeError, ValueError):  # aqi "-" (sin dato) o fila rara: se ignora
            continue
    return out


def refresh(token: str, client=None) -> int:
    """Worker: guarda las estaciones en la caché compartida. Devuelve cuántas."""
    stations = fetch_stations(token, client)
    db.session.merge(ApiCache(key=CACHE_KEY, payload=stations, fetched_at=utcnow()))
    db.session.commit()
    return len(stations)


def cached_stations() -> list[dict]:
    """Web: solo lectura. Lista vacía si no hay token/caché o está caducada."""
    row = db.session.get(ApiCache, CACHE_KEY)
    if row is None or (utcnow() - row.fetched_at).total_seconds() > FRESH_MINUTES * 60:
        return []
    return [{**s, **us_aqi_info(s["aqi"])} for s in row.payload]


def is_active() -> bool:
    """¿Hay estaciones recientes? (para mostrar la atribución). No carga el JSON."""
    fetched = db.session.query(ApiCache.fetched_at).filter_by(key=CACHE_KEY).scalar()
    return fetched is not None and (utcnow() - fetched).total_seconds() <= FRESH_MINUTES * 60


def km_between(lat1, lon1, lat2, lon2) -> float:
    a = sin(radians(lat2 - lat1) / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(radians(lon2 - lon1) / 2) ** 2
    return 12742 * asin(sqrt(a))


def nearest(stations: list[dict], lat: float, lon: float) -> dict | None:
    best = min(((km_between(lat, lon, s["lat"], s["lon"]), s) for s in stations), key=lambda t: t[0], default=None)
    return {**best[1], "km": round(best[0], 1)} if best and best[0] <= MAX_KM else None
