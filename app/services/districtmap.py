"""Siluetas SVG de los 19 distritos (generadas por scripts/build_district_map.py a partir de los límites oficiales)."""
import json
from functools import cache
from pathlib import Path

FILE = Path(__file__).resolve().parent.parent / "data" / "valencia_districts.json"


@cache
def load() -> dict:
    """{'viewBox': [x, y, w, h], 'districts': {slug: {'d': trazado, 'x': .., 'y': .., 'area': ..}}, 'source': ..}"""
    return json.loads(FILE.read_text(encoding="utf-8"))
