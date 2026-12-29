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

"""DCLTR1 (CAP-217, billmallard/pyEfis#684): the moving map's declutter
model. Four levels; each layer class declares the lowest level that hides
it; ``layer_visible`` is the one rule the paint, settle and hit paths use.

The paint tests swap each real layer's ``paint`` for a stub that records it
was called and fills a rect in its own colour, so the assertions run the
real ``_paint_layers`` path over every real layer id."""

import threading

import pytest
from PyQt6.QtCore import QRectF
from PyQt6.QtGui import QColor

from pyefis.instruments import map as moving_map
from pyefis.instruments.map import nd as map_nd

W, H = 320, 240

#: spec section 4, cumulative: the layer ids each level hides.
HIDDEN = {
    0: set(),
    1: {"roads", "rivers", "charts"},
    2: {"roads", "rivers", "charts", "airways"},
    3: {"roads", "rivers", "charts", "airways", "fixes"},
    4: {"roads", "rivers", "charts", "fixes", "airways", "navaids", "airports",
        "flight_category", "airspace", "glide"},
}
ALL_IDS = {"terrain", "charts", "rivers", "roads", "nexrad", "range_rings", "airways",
           "airports", "flight_category", "fixes", "navaids", "flight_plan",
           "traffic", "airspace", "glide"}
NEVER = {"flight_plan", "traffic", "terrain", "nexrad", "range_rings"}


class _Wp:
    def __init__(self, ident):
        self.id = ident
        self.type = "stub"


def _new_map(qtbot, **opts):
    m = moving_map.MovingMap(None)
    qtbot.addWidget(m)
    m.resize(W, H)
    m.layer_fixes = True          # off by default; on so every row is tested
    m.layer_airways = True
    m.layer_nexrad = True         # off by default too
    m.layer_flight_category = True
    m.layer_charts = True
    m.layer_glide = True          # GLIDE5: off by default too
    for k, v in opts.items():
        setattr(m, k, v)
    m._build_layers()
    # CHARTSTYLE1: the chart is on only in the VFR style, and only on a map
    # with a chart pack. No pack here: the chart is made drawable (its paint
    # is stubbed or draws nothing without tiles) and the map put in VFR, so
    # every row is tested. A test that names map_style keeps its own.
    for layer in m._layers:
        if layer.id == "charts":
            layer.can_draw = lambda: True
    if "map_style" not in opts:
        m.map_style = "vfr"
        m._sync_style()
    # The two FIS-B layers ask the gateway on worker threads; here there is
    # none, and when the refusal lands varies from paint to paint, so their
    # legends would differ between two renders. They never ask: each legend
    # stays at "waiting for gateway". Declutter, not the network, is under
    # test (AER-7156: the byte-identical test went red on CI this way).
    for layer in m._layers:
        if layer.id == "nexrad":
            layer._request = lambda key, x: None
        elif layer.id == "flight_category":
            layer._start = lambda: None
    return m


def _stub_layers(m):
    """Each layer paints a solid rect in its own colour and records the
    call; each answers a hit at any point with one object named after it."""
    painted = []
    for i, layer in enumerate(m._layers):
        col = QColor.fromHsv((i * 36) % 360, 255, 255)
        rect = QRectF(4 + 30 * i, 40, 24, 24)

        def paint(p, x, lid=layer.id, col=col, rect=rect):
            painted.append(lid)
            p.fillRect(rect, col)
        layer.paint = paint
        layer.hit = lambda x, px, py, tol, lid=layer.id: [(0.0, _Wp(lid))]
    return painted


def _painted_ids(m, painted):
    del painted[:]
    m.update()
    m.grab()
    return set(painted)


@pytest.fixture
def stub_map(fix, qtbot):
    m = _new_map(qtbot)
    assert {layer.id for layer in m._layers} == ALL_IDS
    return m, _stub_layers(m)


# --- the level table ------------------------------------------------------

@pytest.mark.parametrize("level", [0, 1, 2, 3, 4])
def test_each_level_hides_exactly_its_table_rows(stub_map, level):
    m, painted = stub_map
    m.declutter = level
    assert _painted_ids(m, painted) == ALL_IDS - HIDDEN[level]
    assert {layer.id for layer in m._layers
            if not m.layer_visible(layer)} == HIDDEN[level]


def test_never_hidden_layers_draw_at_level_4(stub_map):
    m, painted = stub_map
    for layer in m._layers:
        assert (m.layer_declutter_level(layer) == 0) == (layer.id in NEVER)
    m.declutter = 4
    assert NEVER <= _painted_ids(m, painted)


def test_map_dcl_001_route_traffic_terrain_never_hidden(fix, qtbot):
    """MAP-DCL-001: the route, traffic and terrain (relief, water and the
    caution) stay at every level, even when a declutter_levels override
    tries to move them."""
    m = _new_map(qtbot, declutter_levels="flight_plan:1,traffic:1,"
                                         "terrain:1,roads:1")
    painted = _stub_layers(m)
    for level in range(4):
        m.declutter = level
        drawn = _painted_ids(m, painted)
        assert {"flight_plan", "traffic", "terrain"} <= drawn, level
        # Companion: the override and the level are live (roads moved to 1).
        assert ("roads" in drawn) == (level == 0), level
    m.terrain_mode = "caution"
    assert m.terrain_caution_wanted()


def test_map_dcl_002_declutter_never_enables_a_layer(stub_map):
    """MAP-DCL-002: a layer the pilot turned off stays off at every level,
    and declutter never writes layer.enabled."""
    m, painted = stub_map
    m.set_layer("airports", False)
    m.set_layer("traffic", False)
    before = {layer.id: layer.enabled for layer in m._layers}
    for n in (1, 1, 1, 1, -1, 2):
        m.declutter_step(n)
        drawn = _painted_ids(m, painted)
        assert "airports" not in drawn and "traffic" not in drawn
        assert {layer.id: layer.enabled for layer in m._layers} == before
    m.declutter = 0
    assert _painted_ids(m, painted) == ALL_IDS - {"airports", "traffic"}


def test_declutter_levels_override_moves_a_layer(fix, qtbot):
    m = _new_map(qtbot, declutter_levels="airports:1,roads:0, bad, x:y")
    painted = _stub_layers(m)
    m.declutter = 1
    drawn = _painted_ids(m, painted)
    assert "airports" not in drawn          # moved down to level 1
    assert "roads" in drawn                 # moved to never
    assert "rivers" not in drawn            # untouched row keeps its level
    # A YAML mapping works the same, and a level is clamped.
    m.declutter_levels = {"navaids": 9, "roads": "x"}
    navaids, = [la for la in m._layers if la.id == "navaids"]
    roads, = [la for la in m._layers if la.id == "roads"]
    assert m.layer_declutter_level(navaids) == 4
    assert m.layer_declutter_level(roads) == 1      # bad entry: class default


def test_a_hidden_layer_returns_nothing_from_hit(stub_map):
    m, _painted = stub_map
    hit = lambda: {wp.id for wp in m.hit_test(10, 10)}  # noqa: E731
    assert hit() == ALL_IDS
    m.declutter = 2
    assert hit() == ALL_IDS - HIDDEN[2]
    m.declutter = 0
    assert hit() == ALL_IDS


def test_a_hidden_layer_is_not_waited_on_for_settle(stub_map):
    m, _painted = stub_map
    for layer in m._layers:
        if layer.id == "roads":
            layer.is_settled = lambda x: False
    m._perf_last_gesture_ns = 1
    m._perf_settle_pending = True
    m.grab()
    assert m._perf_settle_pending               # level 0 waits for roads
    m.declutter = 1
    m.update()
    m.grab()
    assert not m._perf_settle_pending           # hidden: not waited on


def test_nd_option_list_follows_what_is_drawn(stub_map):
    m, _painted = stub_map
    assert {"airports", "fixes", "navaids"} <= map_nd.enabled_layers(m)
    m.declutter = 2                         # airways go first
    assert {"airports", "fixes", "navaids"} <= map_nd.enabled_layers(m)
    m.declutter = 3
    assert "fixes" not in map_nd.enabled_layers(m)
    assert {"airports", "navaids"} <= map_nd.enabled_layers(m)
    m.declutter = 4
    assert not {"airports", "fixes", "navaids"} & map_nd.enabled_layers(m)


# --- level 0 is today's map -----------------------------------------------

def _dev_rule(monkeypatch):
    """The rule on dev before DCLTR1: a layer draws when it is enabled."""
    monkeypatch.setattr(moving_map.MovingMap, "layer_visible",
                        lambda self, layer: bool(layer.enabled))


@pytest.mark.parametrize("stubbed", [False, True])
def test_level_0_renders_byte_identical_to_the_enabled_rule(
        fix, qtbot, monkeypatch, stubbed):
    """A screen with no declutter options draws exactly what the
    enabled-only rule drew: real layers (background and range rings with
    no data packs) and stubs that paint for every layer id."""
    def render():
        m = _new_map(qtbot)
        if stubbed:
            _stub_layers(m)
        return m.grab().toImage()
    new = render()
    with monkeypatch.context() as mp:
        _dev_rule(mp)
        old = render()
    assert new == old
    # Companion: the comparison can see a difference.
    m = _new_map(qtbot)
    _stub_layers(m)
    m.declutter = 4
    assert stubbed is False or m.grab().toImage() != new


def test_returning_to_level_0_keeps_the_layer_cache(stub_map):
    """Declutter does not touch a layer: no reconfigure, no rebuild, the
    same objects (and so the same render caches) come back."""
    m, painted = stub_map
    layers = list(m._layers)
    m.declutter = 4
    assert "airports" not in _painted_ids(m, painted)
    m.declutter = 0
    assert m._layers == layers
    assert _painted_ids(m, painted) == ALL_IDS


# --- the level value --------------------------------------------------------

@pytest.mark.parametrize("raw, want", [
    (-5, 0), (0, 0), (2, 2), (4, 4), (5, 4), (99, 4), (3.6, 4), ("1", 1)])
def test_a_value_outside_0_to_4_is_clamped(fix, qtbot, raw, want):
    m = _new_map(qtbot)
    m.declutter = raw
    assert m.declutter == want


def test_a_non_number_is_ignored(fix, qtbot):
    m = _new_map(qtbot)
    m.declutter = 2
    m.declutter = "busy"
    m.declutter = None
    assert m.declutter == 2


def test_declutter_step_wraps(fix, qtbot):
    m = _new_map(qtbot)
    seen = []
    for _ in range(6):
        m.declutter_step(1)
        seen.append(m.declutter)
    assert seen == [1, 2, 3, 4, 0, 1]
    m.declutter_step(-2)
    assert m.declutter == 4
    m.declutter_step(7)
    assert m.declutter == 1


def test_the_frame_clock_sees_a_level_change(fix, qtbot):
    m = _new_map(qtbot)
    before = m._clock_pose()
    m._apply_declutter_key(2)
    assert m._clock_pose() != before


# --- the key binding --------------------------------------------------------

@pytest.fixture
def bound_map(fix, qtbot):
    fix.db.define_item("MAPDCLTR", "MAPDCLTR", "int", -10, 10, "", 50000, "")
    fix.db.set_value("MAPDCLTR", 0)
    item = fix.db.get_item("MAPDCLTR")
    item.bad = item.fail = False
    m = _new_map(qtbot, declutter_key="MAPDCLTR")
    m.init_live_bindings(m._live_binding_specs())
    return m, fix


def test_a_bound_key_write_sets_the_level_without_a_qt_call(bound_map,
                                                             qtbot):
    """FIX callbacks arrive off the GUI thread (live_binding.py): the bound
    slot, run on a worker thread as the FIX client runs it, sets the level
    and makes no update() call (the frame clock repaints from its pose)."""
    m, fix = bound_map
    calls = []
    m.update = lambda *a: calls.append(threading.get_ident())
    (b, _item, _slot), = [e for e in m._live_binds
                          if e[0].attr == "declutter"]
    pose = m._clock_pose()
    # What the bound slot runs for a key value of 2 (LiveBindingMixin).
    t = threading.Thread(target=m._apply_bind, args=(b, 2))
    t.start()
    t.join(5.0)
    assert m.declutter == 2
    assert calls == []
    assert m._clock_pose() != pose      # the frame clock will repaint
    # The same through the bus, however the signal is delivered.
    fix.db.set_value("MAPDCLTR", 3)
    qtbot.waitUntil(lambda: m.declutter == 3, timeout=2000)
    assert calls == []


@pytest.mark.parametrize("raw, want", [(7, 4), (-3, 0), (1, 1), (4, 4)])
def test_a_bound_key_value_outside_0_to_4_is_clamped(bound_map, raw, want):
    m, fix = bound_map
    fix.db.set_value("MAPDCLTR", raw)
    assert m.declutter == want


def test_seed_and_step_publish_the_level(fix, qtbot):
    fix.db.define_item("MAPDCLTR", "MAPDCLTR", "int", 0, 4, "", 50000, "")
    fix.db.set_value("MAPDCLTR", 0)                 # the key's initial
    m = _new_map(qtbot, declutter_key="MAPDCLTR", declutter=1)
    m.init_live_bindings(m._live_binding_specs())
    assert fix.db.get_item("MAPDCLTR").value == 1   # config default seeds
    m.declutter_step(1)
    assert fix.db.get_item("MAPDCLTR").value == 2
    assert m.declutter == 2


def test_brf3_a_restored_level_beats_the_screen_default(fix, qtbot):
    """BRF3: state_persist restored MAPDCLTR to 3 before the map bound. The
    key is off its initial (0), so the map adopts 3 instead of seeding its
    screen default (1) over the pilot's level."""
    fix.db.define_item("MAPDCLTR", "MAPDCLTR", "int", 0, 4, "", 50000, "")
    fix.db.set_value("MAPDCLTR", 3)                 # the restore
    m = _new_map(qtbot, declutter_key="MAPDCLTR", declutter=1)
    m.init_live_bindings(m._live_binding_specs())
    assert fix.db.get_item("MAPDCLTR").value == 3
    assert m.declutter == 3


def test_unbound_declutter_stays_static(fix, qtbot):
    m = _new_map(qtbot)
    m.init_live_bindings(m._live_binding_specs())
    assert not m._live_binds
    assert m.declutter == 0


# --- the chip readback (DCLTR3) ---------------------------------------------

@pytest.mark.parametrize("level", [0, 1, 2, 3, 4])
def test_map_dcl_003_a_nonzero_level_is_on_the_chip(fix, qtbot, level):
    """MAP-DCL-003: while the level is not 0 the status chip says DCLTR -n,
    so a layer the level hides is never a surprise; at 0 it says nothing."""
    m = _new_map(qtbot, declutter=level)
    chip = m._status_chip_text(False)
    assert chip.startswith("10 NM")
    if level:
        assert chip.endswith("  DCLTR -%d" % level)
    else:
        assert "DCLTR" not in chip


def test_map_dcl_003_chip_follows_the_key(fix, qtbot):
    """A write to the bound key (the glass button or the Tessera head) shows
    on the chip; the cautions stay ahead of it."""
    fix.db.define_item("MAPDCLTR", "MAPDCLTR", "int", 0, 4, "", 50000, "")
    m = _new_map(qtbot, declutter_key="MAPDCLTR")
    m.init_live_bindings(m._live_binding_specs())
    fix.db.set_value("MAPDCLTR", 2)
    assert m._status_chip_text(True).endswith("NO POS  DCLTR -2")
    fix.db.set_value("MAPDCLTR", 0)
    assert "DCLTR" not in m._status_chip_text(True)


# --- the shipped screens (DCLTR3) ---------------------------------------------

def test_screens_with_range_buttons_bind_declutter_and_place_its_button():
    """Every shipped screen whose map is driven by MAPRANGE also follows
    MAPDCLTR and places the declutter button."""
    import pathlib
    import yaml
    root = pathlib.Path(moving_map.__file__).resolve().parents[2] / "config"
    found = []
    for p in sorted((root / "screens").glob("*.yaml")):
        for screen in (yaml.safe_load(p.read_text()) or {}).values():
            if not isinstance(screen, dict):
                continue
            insts = screen.get("instruments") or []
            maps = [i for i in insts if i.get("type") == "moving_map"]
            if not any((i.get("options") or {}).get("range_key") == "MAPRANGE"
                       for i in maps):
                continue
            found.append(p.name)
            assert all((i.get("options") or {}).get("declutter_key")
                       == "MAPDCLTR" for i in maps), p.name
            assert any((i.get("options") or {}).get("config")
                       == "buttons/map-declutter.yaml"
                       for i in insts if i.get("type") == "button"), p.name
    assert found == ["map-controls-test.yaml"]
