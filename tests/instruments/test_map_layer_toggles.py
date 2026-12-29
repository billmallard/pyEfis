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

"""DCLTR4 (CAP-217 section 4 item 2, billmallard/pyEfis#693): one-tap layer
toggles on the map, beside the declutter levels.

The LAYERS key opens a panel of toggles for the pilot-toggle layers; a tap
toggles the layer and publishes it to ``<layer_keys><ID>`` (MAPROADS); a key
write drives the layer from the FIX thread with no Qt call; a key value
restored before the map binds wins over the screen default (register 7.8
DL1). The paint tests reuse DCLTR1's stubs, so the assertions run the real
``_paint_layers`` path over every real layer id."""

import threading

import pytest
from pyefis.instruments import map as moving_map
from tests.instruments.test_map_declutter import (
    ALL_IDS, _new_map, _painted_ids, _stub_layers)

W, H = 320, 240

#: The panel's toggles, in order, and the key each binds (fix-gateway DCLTR8).
#: Traffic joined them with MAPCTL3 (MAP-DCL-001 as rewritten), last;
#: airspace with AIRSP4, second (MAPAIRSPACE); the glide ring with GLIDE5,
#: before traffic (MAPGLIDE); the VFR chart with CHARTSTYLE1, after traffic.
#: The chart has no key of its own: its row switches MAPSTYLE.
TOGGLES = ["airports", "airspace", "fixes", "navaids", "airways", "roads",
           "rivers", "glide", "traffic", "charts"]
KEYS = {lid: "MAP" + lid.upper() for lid in TOGGLES if lid != "charts"}
#: Each key's database initial: the layer's default_on (DCLTR8).
INITIAL = {"airports": True, "airspace": True, "fixes": False, "navaids": True,
           "airways": False, "roads": True, "rivers": True, "glide": False,
           "traffic": True}


def _define_keys(fix, **values):
    """The nine layer keys at their gateway initial, or at *values*."""
    for lid, key in KEYS.items():
        fix.db.define_item(key, key, "bool", 0, 1, "", 50000, "")
        fix.db.set_value(key, values.get(lid, INITIAL[lid]))
        item = fix.db.get_item(key)
        item.bad = item.fail = False


def _key(fix, lid):
    return fix.db.get_item(KEYS[lid]).value


def _layer(m, lid):
    layer, = [la for la in m._layers if la.id == lid]
    return layer


def _tap_toggle(m, lid):
    """Open the panel if needed and tap *lid*'s toggle where it is drawn."""
    if not m._layer_panel_open:
        m.grab()
        key = m.layer_panel_geometry()["key"].center()
        m._on_tap(key.x(), key.y())
    m.grab()                                   # records this frame's targets
    rect, = [r for la, r in m.layer_panel_geometry()["toggles"]
             if la.id == lid]
    m._on_tap(rect.center().x(), rect.center().y())


@pytest.fixture
def bound_map(fix, qtbot):
    _define_keys(fix)
    m = _new_map(qtbot, layer_keys="MAP", layer_panel=True)
    m.init_live_bindings(m._live_binding_specs())
    return m, fix


# --- what the panel offers ------------------------------------------------

def test_panel_offers_the_nine_layers_and_no_route_or_terrain(fix, qtbot):
    """MAP-DCL-001 (MAPCTL3): the route and terrain get no toggle; traffic
    does, and stays essential, so declutter still never hides it; the radar
    keeps its own control."""
    m = _new_map(qtbot, layer_panel=True)
    assert [la.id for la in m.pilot_toggle_layers()] == TOGGLES
    for layer in m._layers:
        if layer.id in ("flight_plan", "terrain", "nexrad", "range_rings"):
            assert not layer.pilot_toggle, layer.id
    traffic = _layer(m, "traffic")
    assert traffic.pilot_toggle and traffic.declutter_essential


def test_layer_keys_binds_one_key_per_toggle_layer(bound_map):
    m, _fix = bound_map
    bound = {b.attr: item.key for b, item, _slot in m._live_binds}
    assert bound == {"layer_" + lid: KEYS[lid] for lid in KEYS}


# --- a tap toggles the layer ----------------------------------------------

def test_a_tap_toggles_the_layer_and_publishes_it(bound_map):
    m, fix = bound_map
    painted = _stub_layers(m)
    _tap_toggle(m, "roads")
    assert not _layer(m, "roads").enabled
    assert _key(fix, "roads") is False
    assert "roads" not in _painted_ids(m, painted)
    _tap_toggle(m, "roads")
    assert _layer(m, "roads").enabled
    assert _key(fix, "roads") is True
    assert "roads" in _painted_ids(m, painted)
    # The other layers did not move.
    assert {la.id: la.enabled for la in m._layers
            if la.id in TOGGLES and la.id != "roads"} == {
        "airports": True, "airspace": True, "fixes": True, "navaids": True,
        "airways": True, "rivers": True, "glide": True, "traffic": True,
        "charts": True}


def test_a_tap_works_unbound_and_stays_map_local(fix, qtbot):
    m = _new_map(qtbot, layer_panel=True)
    m.init_live_bindings(m._live_binding_specs())
    assert not m._live_binds
    _tap_toggle(m, "airports")
    assert not _layer(m, "airports").enabled


def test_the_layers_key_opens_and_a_tap_away_closes_the_panel(fix, qtbot):
    m = _new_map(qtbot, layer_panel=True)
    m.grab()
    g = m.layer_panel_geometry()
    assert g["panel"] is None
    key = g["key"].center()
    m._on_tap(key.x(), key.y())
    assert m._layer_panel_open
    m.grab()
    # A tap on the map away from the panel closes it and places no pointer.
    m._on_tap(W - 20, 20)
    assert not m._layer_panel_open
    assert m._pointer is None


@pytest.mark.parametrize("size", [(320, 240), (800, 480), (1024, 600),
                                  (650, 1000)])
def test_every_toggle_fits_on_the_map_and_none_overlap(fix, qtbot, size):
    m = _new_map(qtbot, layer_panel=True)
    m.resize(*size)
    m.toggle_layer_panel(True)
    g = m.layer_panel_geometry()
    rects = [r for _la, r in g["toggles"]]
    assert len(rects) == len(TOGGLES)
    whole = m.rect().toRectF()
    for i, r in enumerate(rects):
        assert whole.contains(r), (size, r)
        assert g["panel"].contains(r)
        assert r.height() >= 36.0                    # touch-sized
        assert not r.intersects(g["key"])
        for other in rects[i + 1:]:
            assert not r.intersects(other)


# --- the level and the toggle stay separate (MAP-DCL-002) ------------------

def test_a_level_never_turns_a_layer_on(bound_map):
    """MAP-DCL-002: a layer turned off from the panel stays off through
    every level and back at 0, and the level never writes its key."""
    m, fix = bound_map
    painted = _stub_layers(m)
    _tap_toggle(m, "airports")
    for level in (1, 2, 3, 0, 2, 0):
        m.declutter = level
        assert "airports" not in _painted_ids(m, painted), level
        assert not _layer(m, "airports").enabled
        assert _key(fix, "airports") is False
    assert _painted_ids(m, painted) == ALL_IDS - {"airports"}


def test_a_layer_off_on_its_key_stays_off_at_level_0(bound_map, qtbot):
    m, fix = bound_map
    painted = _stub_layers(m)
    assert m.declutter == 0
    fix.db.set_value(KEYS["rivers"], False)
    qtbot.waitUntil(lambda: not _layer(m, "rivers").enabled, timeout=2000)
    assert _painted_ids(m, painted) == ALL_IDS - {"rivers"}


def test_a_layer_on_but_hidden_by_the_level_reads_as_such(bound_map):
    """Filled when on, dimmed when the level hides it, an outline when off:
    sampled inside each toggle, left of its label."""
    m, _fix = bound_map
    m.toggle_layer_panel(True)

    def fill(lid):
        img = m.grab().toImage()
        rect, = [r for la, r in m.layer_panel_geometry()["toggles"]
                 if la.id == lid]
        return img.pixelColor(int(rect.left() + 5), int(rect.center().y()))

    on = fill("roads")
    assert on == m._TOGGLE_ON
    assert not m.layer_hidden_by_declutter(_layer(m, "roads"))
    m.declutter = 1                         # hides roads and rivers
    assert m.layer_hidden_by_declutter(_layer(m, "roads"))
    assert fill("roads") == m._TOGGLE_HIDDEN
    assert fill("airports") == m._TOGGLE_ON  # level 1 leaves airports
    m.set_layer("roads", False)
    off = fill("roads")
    assert off not in (m._TOGGLE_ON, m._TOGGLE_HIDDEN)
    assert not m.layer_hidden_by_declutter(_layer(m, "roads"))


# --- the key side -----------------------------------------------------------

def test_a_key_write_sets_the_layer_without_a_qt_call(bound_map, qtbot):
    """FIX callbacks arrive off the GUI thread: the bound slot sets
    layer.enabled only, makes no update() call, and the frame clock's pose
    carries the change."""
    m, fix = bound_map
    calls = []
    m.update = lambda *a: calls.append(threading.get_ident())
    (b, _item, _slot), = [e for e in m._live_binds
                          if e[0].attr == "layer_navaids"]
    pose = m._clock_pose()
    t = threading.Thread(target=m._apply_bind, args=(b, False))
    t.start()
    t.join(5.0)
    assert not _layer(m, "navaids").enabled
    assert calls == []
    assert m._clock_pose() != pose
    # The same through the bus, however the signal is delivered.
    fix.db.set_value(KEYS["navaids"], False)
    m._apply_bind(b, True)
    fix.db.set_value(KEYS["navaids"], True)
    qtbot.waitUntil(lambda: _layer(m, "navaids").enabled, timeout=2000)
    fix.db.set_value(KEYS["navaids"], False)
    qtbot.waitUntil(lambda: not _layer(m, "navaids").enabled, timeout=2000)
    assert calls == []


def test_the_state_survives_a_restart(fix, qtbot):
    """The pilot turns roads off and fixes on; the key carries it (the
    gateway persists it, DCLTR8). A new map on the same bus, as after a
    restart, comes up with the pilot's state, not the screen's."""
    _define_keys(fix)
    first = _new_map(qtbot, layer_keys="MAP", layer_panel=True,
                     layer_fixes=False)
    first.init_live_bindings(first._live_binding_specs())
    _tap_toggle(first, "roads")
    _tap_toggle(first, "fixes")
    assert (_key(fix, "roads"), _key(fix, "fixes")) == (False, True)
    first.close()

    again = _new_map(qtbot, layer_keys="MAP", layer_panel=True,
                     layer_fixes=False)
    again.init_live_bindings(again._live_binding_specs())
    assert not _layer(again, "roads").enabled
    assert _layer(again, "fixes").enabled
    assert (_key(fix, "roads"), _key(fix, "fixes")) == (False, True)


def test_a_restored_value_survives_the_first_paint(fix, qtbot):
    """Register 7.8 DL1: state_persist restores MAPROADS = False before the
    map's first paint. The first paint wires the bindings; the screen
    default (roads on) must not overwrite the restored value, and the
    layer must come up off."""
    _define_keys(fix, roads=False)
    m = moving_map.MovingMap(None)
    qtbot.addWidget(m)
    m.resize(W, H)
    m.layer_keys = "MAP"
    m.grab()                                  # first paint, binds on idle
    qtbot.waitUntil(lambda: getattr(m, "_live_binds_ready", False),
                    timeout=2000)
    assert _key(fix, "roads") is False
    assert not _layer(m, "roads").enabled
    # Keys still at their initial take the screen default as before.
    assert _key(fix, "airports") is True and _layer(m, "airports").enabled


def test_a_key_at_its_initial_is_seeded_from_the_screen(fix, qtbot):
    """Nothing restored (every key at its gateway initial): the screen's
    layer_<id> options seed the keys, so other readers see them."""
    _define_keys(fix)
    m = _new_map(qtbot, layer_keys="MAP", layer_airports=False)
    m.layer_fixes = False
    m.init_live_bindings(m._live_binding_specs())
    assert _key(fix, "airports") is False
    assert not _layer(m, "airports").enabled
    assert _key(fix, "roads") is True


# --- guardrail: level 0, every toggle on, draws as before ------------------

def test_bound_and_unbound_maps_draw_the_same_at_level_0(fix, qtbot):
    _define_keys(fix, fixes=True, airways=True)

    def render(**opts):
        m = _new_map(qtbot, **opts)
        _stub_layers(m)
        m.init_live_bindings(m._live_binding_specs())
        return m.grab().toImage()
    assert render(layer_keys="MAP") == render()


def test_the_closed_panel_adds_only_the_layers_key(fix, qtbot):
    def render(**opts):
        m = _new_map(qtbot, **opts)
        _stub_layers(m)
        return m, m.grab().toImage()
    m, with_key = render(layer_panel=True)
    _m, without = render()
    key = m.layer_panel_geometry()["key"].toAlignedRect().adjusted(
        -1, -1, 1, 1)
    differ = [(x, y) for y in range(H) for x in range(W)
              if with_key.pixel(x, y) != without.pixel(x, y)]
    assert differ                                   # the key is drawn
    assert all(key.contains(x, y) for x, y in differ)


def test_the_layers_key_steps_aside_for_a_pointer_banner(fix, qtbot):
    m = _new_map(qtbot, layer_panel=True)
    m.place_pointer(W / 2, H / 2)
    m.grab()
    targets = [r for r, cb in m._ui_targets
               if cb == m.toggle_layer_panel]
    assert targets == []
    # Opening the panel drops the pointer.
    m.toggle_layer_panel(True)
    assert m._pointer is None
