#  Copyright (c) 2026 Bill Mallard
#
#  This program is free software; you can redistribute it and/or modify
#  it under the terms of the GNU General Public License as published by
#  the Free Software Foundation; either version 2 of the License, or
#  (at your option) any later version.
#
#  This program is distributed in the hope that it will be useful,
#  but WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#  GNU General Public License for more details.
#
#  You should have received a copy of the GNU General Public License
#  along with this program; if not, write to the Free Software
#  Foundation, Inc., 59 Temple Place - Suite 330, Boston, MA 02111-1307, USA.

"""MAPCTL2 (billmallard/pyEfis#755, CAP-217): the map follows MAPSTYLE,
MAPRADAR and MAPMETAR live.

``map_style_key`` binds the style (an index into ``map_layers.MAP_STYLES``),
``nexrad_key`` the radar and ``flight_category_key`` the METAR dots. A write
arrives on the FIX thread and touches plain attributes only: the style is
applied to the layers on the next paint (``_sync_style``), and the two
weather layers go through ``on_toggle``, which wakes their workers. The
RADAR key drawn on the map publishes to MAPRADAR, so the glass and a head
agree. The keys and their initials are fix-gateway MAPCTL1's."""

import threading

import pytest

from pyefis.instruments import map as moving_map
from pyefis.instruments.map import layers as map_layers
from tests.instruments.test_map_declutter import (
    _new_map, _painted_ids, _stub_layers)

W, H = 320, 240

#: fix-gateway MAPCTL1: (type, initial) of each key.
KEYS = {"MAPSTYLE": ("int", 0), "MAPRADAR": ("bool", False),
        "MAPMETAR": ("bool", False)}
BOUND = {"map_style_key": "MAPSTYLE", "nexrad_key": "MAPRADAR",
         "flight_category_key": "MAPMETAR"}


def _define_keys(fix, **values):
    for key, (typ, initial) in KEYS.items():
        if typ == "int":
            fix.db.define_item(key, key, "int", 0, 2, "index", 50000, "")
        else:
            fix.db.define_item(key, key, "bool", 0, 1, "", 50000, "")
        fix.db.set_value(key, values.get(key, initial))
        item = fix.db.get_item(key)
        item.bad = item.fail = False


def _layer(m, lid):
    layer, = [la for la in m._layers if la.id == lid]
    return layer


def _bound(qtbot, fix, values=None, **opts):
    """A map bound to the three keys, at their initials or at *values*. The
    weather layers start off, as on a stock screen."""
    _define_keys(fix, **(values or {}))
    opts.setdefault("map_style", "standard")
    m = _new_map(qtbot, layer_nexrad=False, layer_flight_category=False,
                 **dict(BOUND, **opts))
    m.init_live_bindings(m._live_binding_specs())
    return m


def _off_thread(fn, *args):
    t = threading.Thread(target=fn, args=args)
    t.start()
    t.join(5.0)
    assert not t.is_alive()


def _bind(m, attr):
    (b, _item, _slot), = [e for e in m._live_binds if e[0].attr == attr]
    return b


def _background(m):
    """A pixel no layer stub, chip, ring or legend covers."""
    m.update()
    return m.grab().toImage().pixelColor(W - 10, H // 2)


def test_each_option_binds_its_key(fix, qtbot):
    m = _bound(qtbot, fix)
    assert {b.attr: item.key for b, item, _slot in m._live_binds} == {
        "map_style": "MAPSTYLE", "layer_nexrad": "MAPRADAR",
        "layer_flight_category": "MAPMETAR"}


def test_unbound_the_three_settings_stay_screen_options(fix, qtbot):
    _define_keys(fix)
    m = _new_map(qtbot)
    m.init_live_bindings(m._live_binding_specs())
    assert not m._live_binds


# --- MAPSTYLE ---------------------------------------------------------------

def test_a_style_write_restyles_the_map_without_a_reload(fix, qtbot):
    """Standard -> nav only -> standard on the key, with the same widget:
    the background, the terrain layer's mode and the road colour follow."""
    m = _bound(qtbot, fix)
    _stub_layers(m)
    terrain, roads = _layer(m, "terrain"), _layer(m, "roads")
    std_bg = map_layers.qcolor(map_layers.STANDARD_PALETTE["background"])
    nav_bg = map_layers.qcolor(map_layers.NAV_ONLY_PALETTE["background"])
    assert std_bg != nav_bg
    assert _background(m) == std_bg
    assert not terrain._flat
    std_road = roads._color

    fix.db.set_value("MAPSTYLE", 1)
    qtbot.waitUntil(lambda: m.map_style == "nav_only", timeout=2000)
    assert _background(m) == nav_bg
    assert terrain._flat
    assert roads._color == map_layers.NAV_ONLY_PALETTE["road_default"]
    assert roads._color != std_road

    fix.db.set_value("MAPSTYLE", 0)
    qtbot.waitUntil(lambda: m.map_style == "standard", timeout=2000)
    assert _background(m) == std_bg
    assert not terrain._flat
    assert roads._color == std_road


def test_a_style_write_off_the_gui_thread_makes_no_qt_call(fix, qtbot):
    """The slot sets the plain attribute only; the frame clock's pose
    carries the style, so the clock repaints and the paint restyles."""
    m = _bound(qtbot, fix)
    calls = []
    m.update = lambda *a: calls.append(1)
    pose = m._clock_pose()
    _off_thread(m._apply_bind, _bind(m, "map_style"), 1)
    assert m.map_style == "nav_only"
    assert not _layer(m, "terrain")._flat    # the layers wait for a paint
    assert calls == []
    assert m._clock_pose() != pose


def test_nav_only_terrain_follows_layer_water_and_standard_layer_terrain(
        fix, qtbot):
    """As at build (G12): under nav only the terrain layer draws water
    only, so it follows layer_water; back on standard, layer_terrain."""
    m = _bound(qtbot, fix, layer_water=False)
    painted = _stub_layers(m)
    assert "terrain" in _painted_ids(m, painted)
    m._apply_bind(_bind(m, "map_style"), 1)
    assert "terrain" not in _painted_ids(m, painted)
    m._apply_bind(_bind(m, "map_style"), 0)
    assert "terrain" in _painted_ids(m, painted)


def test_the_road_window_key_carries_the_colour(fix, qtbot):
    """Road colours are painted into the window image, so an image drawn in
    one style is never blitted as the other's."""
    m = _bound(qtbot, fix)
    roads = _layer(m, "roads")
    x = m._transform()
    before = roads._key(x)
    m._apply_bind(_bind(m, "map_style"), 1)
    m.grab()
    assert roads._key(m._transform()) != before


def test_a_restored_style_wins_over_the_screen(fix, qtbot):
    """MAPSTYLE restored to nav only before the map binds: the map adopts
    it, and the key keeps it."""
    m = _bound(qtbot, fix, values={"MAPSTYLE": 1})
    assert m.map_style == "nav_only"
    m.grab()
    assert _layer(m, "terrain")._flat
    assert fix.db.get_item("MAPSTYLE").value == 1


def test_a_style_key_at_its_initial_is_seeded_from_the_screen(fix, qtbot):
    m = _bound(qtbot, fix, map_style="nav_only")
    assert fix.db.get_item("MAPSTYLE").value == 1
    assert m.map_style == "nav_only"


# --- MAPRADAR and MAPMETAR ---------------------------------------------------

@pytest.mark.parametrize("key, lid, attr", [
    ("MAPRADAR", "nexrad", "layer_nexrad"),
    ("MAPMETAR", "flight_category", "layer_flight_category")])
def test_a_weather_key_drives_its_layer_and_wakes_its_worker(
        fix, qtbot, key, lid, attr):
    """Off the GUI thread: on_toggle sets ``enabled`` and wakes the worker,
    no Qt call, and the frame clock's pose carries it."""
    m = _bound(qtbot, fix)
    painted = _stub_layers(m)
    layer = _layer(m, lid)
    assert not layer.enabled and lid not in _painted_ids(m, painted)
    calls = []
    real_update = m.update
    m.update = lambda *a: calls.append(1)
    layer._wake.clear()
    pose = m._clock_pose()
    _off_thread(m._apply_bind, _bind(m, attr), True)
    assert layer.enabled
    assert layer._wake.is_set()
    assert calls == []
    assert m._clock_pose() != pose
    m.update = real_update
    assert lid in _painted_ids(m, painted)
    # The same through the bus (the direct apply left the key False).
    fix.db.set_value(key, True)
    fix.db.set_value(key, False)
    qtbot.waitUntil(lambda: not layer.enabled, timeout=2000)
    assert lid not in _painted_ids(m, painted)
    fix.db.set_value(key, True)
    qtbot.waitUntil(lambda: layer.enabled, timeout=2000)


def test_a_restored_radar_comes_up_on(fix, qtbot):
    m = _bound(qtbot, fix, values={"MAPRADAR": True})
    assert _layer(m, "nexrad").enabled
    assert not _layer(m, "flight_category").enabled


def test_the_radar_key_on_the_map_writes_mapradar(fix, qtbot):
    """The glass RADAR key and a head's RADAR button write one key, so the
    two agree (MAPCTL2 scope, WX-RADAR-010)."""
    m = _bound(qtbot, fix, nexrad_control=True)
    radar = _layer(m, "nexrad")

    def tap_radar():
        m.update()
        m.grab()                                  # records the targets
        rect, = [r for r, cb in m._ui_targets
                 if getattr(cb, "__self__", None) is radar]
        m._on_tap(rect.center().x(), rect.center().y())

    tap_radar()                                   # RADAR OFF -> on
    assert radar.enabled
    assert fix.db.get_item("MAPRADAR").value is True
    tap_radar()                                   # the legend -> off
    assert not radar.enabled
    assert fix.db.get_item("MAPRADAR").value is False


def test_set_layer_publishes_the_metar_dots_too(fix, qtbot):
    m = _bound(qtbot, fix)
    m.set_layer("flight_category", True)
    assert fix.db.get_item("MAPMETAR").value is True
    # The write is not read back as a command: the layer stays as set.
    assert _layer(m, "flight_category").enabled


def test_moving_map_module_exposes_the_options(fix, qtbot):
    m = moving_map.MovingMap(None)
    qtbot.addWidget(m)
    assert (m.map_style_key, m.nexrad_key, m.flight_category_key) == (
        "", "", "")


def test_a_head_pulse_reaches_the_map_through_the_panel_bindings(fix, qtbot):
    """End to end: a head pulses the STYLE and RADAR slots (what
    fix-gateway's ``{pulse: KEY}`` writes); the panel's data bindings (the
    map page's entries, BINDPANEL1) toggle the keys over the stock layer,
    and the bound map follows both."""
    import yaml
    import pyefis.hmi as hmi
    from tests.hmi.test_panel_bindings import _map_page_bindings
    m = _bound(qtbot, fix)
    for slot in (59, 60):
        key = "TSBTN1%d" % slot
        fix.db.define_item(key, "Touch Button", "bool", None, None, "", 0, "")
        fix.db.set_value(key, False)
    with open("src/pyefis/config/databindings/stock.yaml") as f:
        bindings = [dict(b, layer="stock") for b in yaml.safe_load(f)["items"]]
    bindings += [dict(b, layer="panel") for b in _map_page_bindings()]
    hmi.initialize({"databindings": bindings, "main": {"nodeID": 1}})
    for key in ("TSBTN159", "TSBTN160"):
        fix.db.set_value(key, True)
        fix.db.set_value(key, False)
    qtbot.waitUntil(lambda: m.map_style == "nav_only"
                    and _layer(m, "nexrad").enabled, timeout=2000)
    assert fix.db.get_item("MAPSTYLE").value == 1
    assert fix.db.get_item("MAPRADAR").value is True
