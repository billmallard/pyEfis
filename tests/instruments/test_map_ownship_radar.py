#  SPDX-License-Identifier: GPL-2.0-or-later
"""Ownship and symbols over the NEXRAD radar (WXD4a, #656).

While the radar layer is on, ownship gets an opaque dark ring outside its
arrow, so it stands out on every radar colour. The ring is outside the
symbol, never a filled underlay: ownship's own fill must come out
byte-identical with the radar on and off, even when a panel sets
``symbol_color`` translucent. And the radar draws under every symbol layer.
"""

import pytest
from PyQt6.QtCore import QPointF
from PyQt6.QtGui import QColor, QImage, QPolygonF

from pyefis.instruments import map as moving_map
from pyefis.instruments.map import layers as map_layers

LAT0, LON0 = 34.5, -120.0


def _map(qtbot, color, radar):
    m = moving_map.MovingMap()
    qtbot.addWidget(m)
    m.resize(800, 480)                 # ownship s = 20 px, as on the panel
    m.orientation = "north_up"
    m._lat, m._lon = LAT0, LON0
    m.range_nm = 10.0
    m.symbol_color = color
    m._stale = lambda key: False        # a good position and track
    m._track_stale = lambda: False
    m._build_layers()
    for layer in m._layers:
        if layer.id == "nexrad":
            layer._request = lambda key, x: None     # no gateway in a test
        layer.enabled = layer.id == "nexrad" and radar
    return m


def _render(m):
    img = QImage(m.width(), m.height(), QImage.Format.Format_ARGB32)
    m.render(img)
    return img


def _interior(a, b):
    """Pixels fully inside ownship: they differ between two fill colours,
    and so does every pixel within 2 px (the outline and its anti-aliased
    edge, which the arrow's concave notch makes 2 px deep, are excluded)."""
    w, h = a.width(), a.height()
    diff = {(x, y) for y in range(h) for x in range(w)
            if a.pixel(x, y) != b.pixel(x, y)}
    return [(x, y) for x, y in diff
            if all((x + dx, y + dy) in diff
                   for dx in range(-2, 3) for dy in range(-2, 3))]


@pytest.mark.parametrize("color", ["#ffff00", "#80ffff00"])
def test_ownship_interior_is_unchanged_by_the_radar_halo(fix, qtbot, color):
    """The compositing rule: opaque and translucent fills alike."""
    off = _render(_map(qtbot, color, radar=False))
    on = _render(_map(qtbot, color, radar=True))
    other = _render(_map(qtbot, "#0000ff", radar=False))
    inside = _interior(off, other)
    assert len(inside) > 100
    assert [on.pixel(x, y) for x, y in inside] == \
        [off.pixel(x, y) for x, y in inside]


def test_radar_on_draws_a_dark_ring_round_ownship(fix, qtbot):
    m_on = _map(qtbot, "#ffff00", radar=True)
    off = _render(_map(qtbot, "#ffff00", radar=False))
    on = _render(m_on)
    s = max(8.0, m_on.width() * 0.025)
    own = m_on._transform().to_screen(LAT0, LON0)
    # The arrow's nose points north (track 0, north-up): just above the tip
    # is ground with the radar off and the ring with it on.
    tip = (int(round(own.x())), int(round(own.y() - s - 2)))
    assert QColor(off.pixel(*tip)) != m_on._OWNSHIP_RADAR_HALO
    assert QColor(on.pixel(*tip)) == m_on._OWNSHIP_RADAR_HALO


def test_no_ring_while_the_radar_is_off(fix, qtbot):
    m = _map(qtbot, "#ffff00", radar=False)
    assert not m._radar_drawn()
    m2 = _map(qtbot, "#ffff00", radar=True)
    assert m2._radar_drawn()


def test_halo_ring_lies_wholly_outside_the_arrow():
    s = 20.0
    arrow = QPolygonF([QPointF(0, -s), QPointF(s * 0.6, s * 0.8),
                       QPointF(0, s * 0.35), QPointF(-s * 0.6, s * 0.8)])
    ring = moving_map.MovingMap.ownship_halo_ring(arrow, s)
    inner = QPolygonF([QPointF(p.x() * 0.98, p.y() * 0.98) for p in arrow])
    for pt in inner:
        assert not ring.contains(pt)
    assert ring.contains(QPointF(0, -s - 2.0))       # beyond the nose
    assert not ring.contains(QPointF(0, -s - 4.0))   # 3 px wide at s = 20


# --- layer order: the radar is under every symbol ---------------------------

#: The layers the radar sits over: background imagery, not symbols.
UNDER_RADAR = {"terrain", "charts", "rivers", "roads"}


def _registry():
    m = moving_map.MovingMap()      # its _build_layers imports every layer
    m._build_layers()
    return dict(map_layers.LAYER_REGISTRY)


def test_radar_draws_under_every_symbol_layer(qtbot):
    """WXD4a: range rings, airways, airports, fixes, navaids, the flight
    plan and traffic all paint over the radar. A new layer must either sit
    above the radar or be added to UNDER_RADAR on purpose."""
    reg = _registry()
    radar_z = reg["nexrad"].z
    symbols = {lid: cls.z for lid, cls in reg.items()
               if lid not in UNDER_RADAR | {"nexrad"}}
    assert {"range_rings", "airports", "navaids", "flight_plan",
            "traffic"} <= set(symbols)
    assert all(z > radar_z for z in symbols.values()), symbols
    assert all(reg[lid].z < radar_z for lid in UNDER_RADAR)


def test_built_paint_order_puts_radar_before_the_symbols(qtbot):
    m = moving_map.MovingMap()
    qtbot.addWidget(m)
    m._build_layers()
    order = [layer.id for layer in m._layers]
    i = order.index("nexrad")
    assert set(order[:i]) == UNDER_RADAR
