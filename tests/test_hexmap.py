from app.seed import DISTRICTS
from app.services import hexmap

ITEMS = [(slug, lat, lon) for slug, _, lat, lon in DISTRICTS]


def test_every_district_gets_its_own_cell_inside_the_grid():
    pos = hexmap.layout(ITEMS)
    assert set(pos) == {s for s, _, _ in ITEMS}
    assert len(set(pos.values())) == 19  # ningún hexágono se solapa con otro
    assert all(0 <= x2 <= 2 * hexmap.COLS and y >= 0 and x2 % 2 == y % 2 for x2, y in pos.values())  # filas impares, media celda a la derecha


def test_layout_keeps_the_geography_and_is_deterministic():
    pos = hexmap.layout(ITEMS)
    assert pos == hexmap.layout(list(reversed(ITEMS)))
    assert pos["pobles-del-nord"][1] < pos["pobles-del-sud"][1]  # norte arriba, sur abajo
    assert pos["pobles-de-l-oest"][0] < pos["poblats-maritims"][0]  # oeste a la izquierda, mar a la derecha
