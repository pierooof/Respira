"""Genera app/data/valencia_districts.json (siluetas SVG de los 19 distritos) a partir del GeoJSON del Ajuntament.

Fuente: «Distritos» (Ajuntament de València, CC BY 4.0)
  https://geoportal.valencia.es/server/rest/services/OPENDATA/UrbanismoEInfraestructuras/MapServer/225/query?where=1=1&outFields=*&outSR=4326&geometryPrecision=6&f=geojson
Uso:  python scripts/build_district_map.py distritos.geojson [tolerancia_en_unidades_svg]
El código del distrito (`coddistrit`, 1-19) coincide con el orden de app/seed.py. Se simplifica (Douglas-Peucker) y se
proyecta con una equirrectangular corregida por la latitud, a un viewBox de 1000 de ancho.
"""
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.seed import DISTRICTS  # noqa: E402

WIDTH = 1000.0
# Encuadre (x, y, ancho, alto) en unidades del viewBox: el casco urbano. El municipio completo mide 1000x2370 por la Albufera
# y las pedanías; recortado, los distritos exteriores se ven «continuar» más allá del borde (la web los difumina con una máscara).
CROP = (0, 240, 860, 990)
# Rótulo de distritos cuyo mejor punto cae fuera del encuadre
LABELS = {"pobles-del-sud": (330, 1108)}


def simplify(pts, tol):
    if len(pts) < 4:
        return pts
    (x1, y1), (x2, y2) = pts[0], pts[-1]
    dx, dy = x2 - x1, y2 - y1
    norm = math.hypot(dx, dy) or 1e-12
    idx, dmax = 0, 0.0
    for i in range(1, len(pts) - 1):
        d = abs(dy * pts[i][0] - dx * pts[i][1] + x2 * y1 - y2 * x1) / norm
        if d > dmax:
            idx, dmax = i, d
    if dmax <= tol:
        return [pts[0], pts[-1]]
    return simplify(pts[: idx + 1], tol)[:-1] + simplify(pts[idx:], tol)


def simplify_ring(ring, tol):
    """Los anillos son cerrados (primer punto = último): Douglas-Peucker se aplica a dos mitades."""
    far = max(range(len(ring)), key=lambda i: math.hypot(ring[i][0] - ring[0][0], ring[i][1] - ring[0][1]))
    return simplify(ring[: far + 1], tol)[:-1] + simplify(ring[far:], tol)


def area(ring):
    return sum(ring[i][0] * ring[(i + 1) % len(ring)][1] - ring[(i + 1) % len(ring)][0] * ring[i][1] for i in range(len(ring))) / 2


def label_point(ring):
    """Punto interior lo más alejado posible de los bordes (aprox. del polo de inaccesibilidad)."""
    xs, ys = [p[0] for p in ring], [p[1] for p in ring]
    best, bd = (sum(xs) / len(xs), sum(ys) / len(ys)), -1.0
    n = 48
    for i in range(1, n):
        for j in range(1, n):
            x, y = min(xs) + (max(xs) - min(xs)) * i / n, min(ys) + (max(ys) - min(ys)) * j / n
            inside = False
            for k in range(len(ring)):
                (a, b), (c, d) = ring[k], ring[(k + 1) % len(ring)]
                if (b > y) != (d > y) and x < (c - a) * (y - b) / (d - b) + a:
                    inside = not inside
            if not inside:
                continue
            dist = min(math.hypot(x - ring[k][0], y - ring[k][1]) for k in range(len(ring)))
            if dist > bd:
                best, bd = (x, y), dist
    return best


def main(src, tol=0.7):
    feats = json.load(open(src))["features"]
    lons = [c[0] for f in feats for r in f["geometry"]["coordinates"] for c in r]
    lats = [c[1] for f in feats for r in f["geometry"]["coordinates"] for c in r]
    lon0, lat1 = min(lons), max(lats)
    k = WIDTH / ((max(lons) - lon0) * math.cos(math.radians((lat1 + min(lats)) / 2)))
    cosl = math.cos(math.radians((lat1 + min(lats)) / 2))
    proj = lambda c: ((c[0] - lon0) * cosl * k, (lat1 - c[1]) * k)  # noqa: E731
    by_code = {}
    for f in feats:
        by_code.setdefault(int(f["properties"]["coddistrit"]), []).append(f["geometry"]["coordinates"])
    out = {}
    for code, (slug, name, _, _) in enumerate(DISTRICTS, start=1):
        rings = [simplify_ring([proj(c) for c in ring], tol) for polys in by_code[code] for ring in polys[:1]]  # solo el anillo exterior
        rings = [r for r in rings if len(r) >= 3]
        big = max(rings, key=lambda r: abs(area(r)))
        lx, ly = label_point(big)
        d = "".join("M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in r) + "Z" for r in rings)
        lx, ly = LABELS.get(slug, (lx, ly))
        out[slug] = {"d": d, "x": round(lx, 1), "y": round(ly, 1), "area": round(sum(abs(area(r)) for r in rings))}
    data = {"viewBox": list(CROP), "districts": out,
            "source": "Ajuntament de València, dataset «Distritos» (CC BY 4.0)"}
    dest = Path(__file__).resolve().parent.parent / "app/data/valencia_districts.json"
    dest.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")))
    print(f"{dest} {dest.stat().st_size // 1024} KB, viewBox {data['viewBox']}")


if __name__ == "__main__":
    main(sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 0.7)
