"""Cartograma hexagonal: cada distrito ocupa un hexágono, colocado donde le toca por su latitud y longitud.

Con una fuente de ≈11 km de resolución un mapa con fronteras exactas sugiere una precisión que no existe;
el cartograma da a cada barrio el mismo peso, es táctil y no depende de teselas externas.
Rejilla «pointy-top»: las filas impares se desplazan media celda a la derecha.
"""
COLS = 7


def layout(items, cols: int = COLS):
    """items: [(clave, lat, lon)] → {clave: (x2, fila)}, con x2 = 2*columna + (fila % 2) en medias celdas."""
    n = len(items)
    rows = -(-n // cols) + 1
    lats = [lat for _, lat, _ in items]
    lons = [lon for _, _, lon in items]

    def spread(v, vs):
        # mezcla lineal y por rango: los 16 barrios del centro no se amontonan en una esquina
        lin = (v - min(vs)) / ((max(vs) - min(vs)) or 1)
        rank = sorted(vs).index(v) / ((len(vs) - 1) or 1)
        return 0.5 * lin + 0.5 * rank

    want = {k: (spread(lon, lons) * (cols - 1.5) + 0.25, (1 - spread(lat, lats)) * (rows - 1)) for k, lat, lon in items}
    cells = [(c, r) for r in range(rows) for c in range(cols - (1 if r % 2 else 0))]
    center = (sum(x for x, _ in want.values()) / n, sum(y for _, y in want.values()) / n)
    taken, out = set(), {}

    def pos(cell):
        c, r = cell
        return c + (0.5 if r % 2 else 0), r * 0.866  # centro en unidades de celda

    # primero los más alejados del centro: conservan su sitio y los céntricos se reparten alrededor
    order = sorted(want, key=lambda k: -((want[k][0] - center[0]) ** 2 + (want[k][1] - center[1]) ** 2))
    for k in order:
        wx, wy = want[k][0], want[k][1] * 0.866
        best = min((c for c in cells if c not in taken), key=lambda c: (pos(c)[0] - wx) ** 2 + (pos(c)[1] - wy) ** 2)
        taken.add(best)
        out[k] = (2 * best[0] + best[1] % 2, best[1])
    return out
