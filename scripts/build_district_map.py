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
# Rótulo de distritos cuyo mejor punto cae fuera del encuadre (Pobles del Sud: su centro está en la Albufera)
LABELS = {"pobles-del-sud": (420, 1115)}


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


def seg_dist(px, py, a, b):
    (x1, y1), (x2, y2) = a, b
    dx, dy = x2 - x1, y2 - y1
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / ((dx * dx + dy * dy) or 1e-12)))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


def signed_dist(x, y, ring):
    """Distancia al borde: positiva dentro del anillo, negativa fuera."""
    inside, best = False, float("inf")
    for k in range(len(ring)):
        a, b = ring[k], ring[(k + 1) % len(ring)]
        if (a[1] > y) != (b[1] > y) and x < (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1]) + a[0]:
            inside = not inside
        best = min(best, seg_dist(x, y, a, b))
    return best if inside else -best


def label_point(ring, precision=0.5):
    """Polo de inaccesibilidad (algoritmo polylabel): el punto interior más alejado de todos los bordes. Devuelve (x, y, radio)."""
    import heapq
    xs, ys = [p[0] for p in ring], [p[1] for p in ring]
    minx, miny = min(xs), min(ys)
    size = min(max(xs) - minx, max(ys) - miny)
    h = size / 2
    heap, n = [], 0

    def cell(x, y, h):
        d = signed_dist(x, y, ring)
        return (-(d + h * math.sqrt(2)), n, x, y, h, d)

    for x in [minx + h * (1 + 2 * i) for i in range(int((max(xs) - minx) / size) + 1)]:
        for y in [miny + h * (1 + 2 * j) for j in range(int((max(ys) - miny) / size) + 1)]:
            n += 1
            heapq.heappush(heap, cell(x, y, h))
    best = max(heap, key=lambda c: c[5])
    while heap:
        c = heapq.heappop(heap)
        if c[5] > best[5]:
            best = c
        if -c[0] - best[5] <= precision:
            continue
        h2 = c[4] / 2
        for dx in (-h2, h2):
            for dy in (-h2, h2):
                n += 1
                heapq.heappush(heap, cell(c[2] + dx, c[3] + dy, h2))
    return best[2], best[3], best[5]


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
        lx, ly, r = label_point(big)
        d = "".join("M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in r) + "Z" for r in rings)
        if slug in LABELS:  # rótulo fijado a mano: el radio libre alrededor se mide igualmente
            lx, ly = LABELS[slug]
            r = max(signed_dist(lx, ly, ring) for ring in rings)
        fs = max(14, min(27, round(r * 0.8)))  # el número se ajusta al hueco: ni más grande que el distrito ni ilegible
        out[slug] = {"d": d, "x": round(lx, 1), "y": round(ly, 1), "r": round(r, 1), "fs": fs, "area": round(sum(abs(area(g)) for g in rings))}
    data = {"viewBox": list(CROP), "districts": out,
            "source": "Ajuntament de València, dataset «Distritos» (CC BY 4.0)"}
    dest = Path(__file__).resolve().parent.parent / "app/data/valencia_districts.json"
    dest.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")))
    print(f"{dest} {dest.stat().st_size // 1024} KB, viewBox {data['viewBox']}")


if __name__ == "__main__":
    main(sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 0.7)
