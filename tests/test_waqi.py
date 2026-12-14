import logging
from datetime import timedelta

import httpx
import pytest

from app.extensions import db
from app.models import ApiCache, Reading, utcnow
from app.services import waqi
from worker import jobs

TOKEN = "token-secreto-123"
BODY = {"status": "ok", "data": [
    {"lat": 39.4745, "lon": -0.3770, "uid": 1, "aqi": "52", "station": {"name": "Plaça de l'Ajuntament", "time": "2026-12-14T19:00:00+01:00"}},
    {"lat": 39.50, "lon": -0.40, "uid": 2, "aqi": "-", "station": {"name": "Sin dato"}},  # sin medición: se ignora
    {"lat": 39.40, "lon": -0.30, "uid": 3, "aqi": "130", "station": {"name": "Lejana"}},
]}


class FakeClient:
    def __init__(self, body=BODY, status=200):
        self.body, self.status, self.calls = body, status, []

    def get(self, url, params=None, timeout=None):
        self.calls.append(params)
        req = httpx.Request("GET", url, params=params)
        return httpx.Response(self.status, json=self.body, request=req)


def test_fetch_parses_and_skips_stations_without_reading():
    client = FakeClient()
    st = waqi.fetch_stations(TOKEN, client)
    assert [s["name"] for s in st] == ["Plaça de l'Ajuntament", "Lejana"] and st[0]["aqi"] == 52
    assert client.calls[0]["token"] == TOKEN and client.calls[0]["latlng"] == waqi.BBOX
    with pytest.raises(ValueError, match="Over quota"):
        waqi.fetch_stations(TOKEN, FakeClient({"status": "error", "data": "Over quota"}))


def test_us_aqi_scale_and_nearest():
    assert waqi.us_aqi_info(50)["label"] == "Buena" and waqi.us_aqi_info(51)["label"] == "Moderada"
    assert waqi.us_aqi_info(400)["label"] == "Peligrosa"
    stations = [{"name": "A", "lat": 39.4745, "lon": -0.377}, {"name": "B", "lat": 39.40, "lon": -0.30}]
    near = waqi.nearest(stations, 39.4750, -0.3765)
    assert near["name"] == "A" and near["km"] < 0.2
    assert waqi.nearest(stations, 39.60, -0.60) is None  # demasiado lejos: no representa al barrio
    assert waqi.nearest([], 39.47, -0.37) is None


def test_cache_is_current_only_and_expires(app):
    assert waqi.cached_stations() == [] and not waqi.is_active()
    assert waqi.refresh(TOKEN, FakeClient()) == 2
    assert waqi.is_active() and waqi.cached_stations()[0]["label"] == "Moderada"
    assert Reading.query.count() == 0  # las condiciones de WAQI prohíben archivar: nunca va al histórico
    db.session.get(ApiCache, waqi.CACHE_KEY).fetched_at = utcnow() - timedelta(hours=4)
    db.session.commit()
    assert waqi.cached_stations() == [] and not waqi.is_active()


def test_worker_without_token_does_nothing_and_never_logs_the_token(app, monkeypatch, caplog):
    called = []
    monkeypatch.setattr(waqi, "refresh", lambda *a, **kw: called.append(1) or 0)
    jobs.refresh_stations(app)
    assert not called  # sin WAQI_TOKEN no se llama a nadie
    app.config["WAQI_TOKEN"] = TOKEN

    def fail(token, client=None):
        raise httpx.HTTPStatusError(f"500 for url https://api.waqi.info/?token={token}", request=None,
                                    response=httpx.Response(500))
    monkeypatch.setattr(waqi, "refresh", fail)
    with caplog.at_level(logging.INFO):
        jobs.refresh_stations(app)
    assert "waqi: no disponible" in caplog.text and TOKEN not in caplog.text
