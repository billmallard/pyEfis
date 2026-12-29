#  SPDX-License-Identifier: GPL-2.0-or-later
"""CHARTSTYLE1 (billmallard/pyEfis#1101, CAP-206): a third map style, VFR,
on the STYLE key, and the VFR chart in the LAYERS panel.

``MAPSTYLE`` 2 is ``vfr``: the standard map with the chart layer on. The
chart is on exactly while the style is VFR, so its LAYERS row switches the
style (and publishes ``MAPSTYLE``) rather than owning a key of its own, and
the panel and the STYLE label always agree. A map that cannot draw a chart
(``layer_charts`` off, or no chart pack) offers no row and steps over VFR:
a write of 2 lands on standard and is written back."""

import threading

import pytest

from pyefis.instruments.map import layers as map_layers
from tests.instruments.test_map_chart_tiles import (CLEAR, K2, RED, solid,
                                                    write_pack)
from tests.instruments.test_map_declutter import (
    _new_map, _painted_ids, _stub_layers)


def _define_style_key(fix, value=0):
    # fix-gateway database/map.yaml: MAPSTYLE 0 to 2 (CHARTSTYLE1).
    fix.db.define_item("MAPSTYLE", "MAPSTYLE", "int", 0, 2, "index", 50000, "")
    fix.db.set_value("MAPSTYLE", value)
    item = fix.db.get_item("MAPSTYLE")
    item.bad = item.fail = False


def _style_key(fix):
    return fix.db.get_item("MAPSTYLE").value


def _charts(m):
    layer, = [la for la in m._layers if la.id == "charts"]
    return layer


def _no_chart(m):
    """Undo _new_map's stub: the chart layer draws only with a pack."""
    del _charts(m).can_draw
    assert not _charts(m).can_draw()


def _bound(qtbot, fix, value=0, chart=True, **opts):
    """A map whose style follows MAPSTYLE, with the LAYERS panel. *chart*
    False leaves it with no chart pack."""
    _define_style_key(fix, value)
    opts.setdefault("map_style", "standard")
    m = _new_map(qtbot, map_style_key="MAPSTYLE", layer_panel=True, **opts)
    if not chart:
        _no_chart(m)
    m.init_live_bindings(m._live_binding_specs())
    return m


def _tap_charts_row(m):
    if not m._layer_panel_open:
        m.toggle_layer_panel(True)
    m.grab()
    rect, = [r for la, r in m.layer_panel_geometry()["toggles"]
             if la.id == "charts"]
    m._on_tap(rect.center().x(), rect.center().y())


def _row_fill(m):
    m.toggle_layer_panel(True)
    img = m.grab().toImage()
    rect, = [r for la, r in m.layer_panel_geometry()["toggles"]
             if la.id == "charts"]
    return img.pixelColor(int(rect.left() + 5), int(rect.center().y()))


# --- the three styles -----------------------------------------------------

def test_vfr_is_the_third_style_on_the_standard_palette():
    assert map_layers.MAP_STYLES == ("standard", "nav_only", "vfr")
    assert map_layers.palette(type("O", (), {"map_style": "vfr"})) is (
        map_layers.STANDARD_PALETTE)


def test_the_chart_draws_exactly_in_the_vfr_style(fix, qtbot):
    """STD, NAV, VFR on the key: only VFR draws the chart. Terrain follows
    layer_terrain in VFR, as in standard."""
    m = _bound(qtbot, fix)
    painted = _stub_layers(m)
    seen = {}
    for value, style in ((1, "nav_only"), (2, "vfr"), (0, "standard")):
        fix.db.set_value("MAPSTYLE", value)
        qtbot.waitUntil(lambda style=style: m.map_style == style,
                        timeout=2000)
        ids = _painted_ids(m, painted)
        seen[style] = ("charts" in ids, _charts(m).enabled)
        if style == "vfr":
            assert "terrain" in ids and not m._layers[0]._flat
    assert seen == {"nav_only": (False, False), "vfr": (True, True),
                    "standard": (False, False)}


def test_a_style_write_off_the_gui_thread_makes_no_qt_call(fix, qtbot):
    m = _bound(qtbot, fix)
    calls = []
    m.update = lambda *a: calls.append(1)
    pose = m._clock_pose()
    (b, _item, _slot), = [e for e in m._live_binds
                          if e[0].attr == "map_style"]
    t = threading.Thread(target=m._apply_bind, args=(b, 2))
    t.start()
    t.join(5.0)
    assert m.map_style == "vfr" and calls == []
    assert m._clock_pose() != pose


# --- the skip when no chart can draw --------------------------------------

def test_a_map_with_no_chart_pack_steps_over_vfr(fix, qtbot):
    """VFR on the key over a map with no chart: the map takes standard and
    writes 0 back, so the STYLE key reads STD, and the panel has no row."""
    m = _bound(qtbot, fix, chart=False)
    assert m.available_styles() == ["standard", "nav_only"]
    fix.db.set_value("MAPSTYLE", 1)
    qtbot.waitUntil(lambda: m.map_style == "nav_only", timeout=2000)
    fix.db.set_value("MAPSTYLE", 2)
    qtbot.waitUntil(lambda: _style_key(fix) == 0, timeout=2000)
    assert m.map_style == "standard"
    m.grab()
    assert not _charts(m).enabled
    assert "charts" not in [la.id for la in m.pilot_toggle_layers()]


def test_a_map_with_layer_charts_off_steps_over_vfr(fix, qtbot):
    """A chart that could draw, but the screen does not allow it."""
    m = _bound(qtbot, fix, layer_charts=False)
    assert _charts(m).can_draw()
    assert not m.style_available("vfr")
    fix.db.set_value("MAPSTYLE", 2)
    qtbot.waitUntil(lambda: _style_key(fix) == 0, timeout=2000)
    assert m.map_style == "standard"
    assert "charts" not in [la.id for la in m.pilot_toggle_layers()]


@pytest.mark.parametrize("chart, want", [(True, [1, 2, 0, 1]),
                                         (False, [1, 0, 1, 0])])
def test_the_style_button_skips_vfr_on_a_map_with_no_chart(
        fix, qtbot, chart, want):
    """End to end, as a head pulses STYLE: the panel's binding on TSBTN159
    steps STD, NAV, VFR, STD over a map with a chart, and STD, NAV, STD
    over one without, which steps over VFR."""
    import yaml
    import pyefis.hmi as hmi
    from tests.hmi.test_panel_bindings import _map_page_bindings
    m = _bound(qtbot, fix, chart=chart)
    fix.db.define_item("TSBTN159", "Touch Button", "bool", None, None, "",
                       0, "")
    fix.db.set_value("TSBTN159", False)
    with open("src/pyefis/config/databindings/stock.yaml") as f:
        bindings = [dict(b, layer="stock") for b in yaml.safe_load(f)["items"]]
    bindings += [dict(b, layer="panel") for b in _map_page_bindings()]
    hmi.initialize({"databindings": bindings, "main": {"nodeID": 1}})
    seen = []
    for _ in range(4):
        fix.db.set_value("TSBTN159", True)
        fix.db.set_value("TSBTN159", False)
        seen.append(_style_key(fix))
    assert seen == want
    assert m.map_style == map_layers.MAP_STYLES[want[-1]]


def test_a_configured_vfr_style_with_no_chart_is_standard(fix, qtbot):
    m = _new_map(qtbot, map_style="vfr", layer_charts=False)
    assert m.map_style == "standard" and not _charts(m).enabled


def test_a_restored_vfr_on_a_map_with_no_chart_is_written_back(fix, qtbot):
    _define_style_key(fix, 2)
    m = _new_map(qtbot, map_style_key="MAPSTYLE", map_style="standard")
    _no_chart(m)
    m.init_live_bindings(m._live_binding_specs())
    assert m.map_style == "standard" and _style_key(fix) == 0


def test_a_restored_vfr_wins_over_the_screen(fix, qtbot):
    m = _bound(qtbot, fix, value=2)
    assert m.map_style == "vfr"
    m.grab()
    assert _charts(m).enabled and _style_key(fix) == 2


# --- the LAYERS row ---------------------------------------------------------

def test_the_chart_row_is_last_and_has_no_key_of_its_own(fix, qtbot):
    m = _bound(qtbot, fix, layer_keys="MAP")
    ids = [la.id for la in m.pilot_toggle_layers()]
    assert ids[-1] == "charts"
    assert "MAPCHARTS" not in {item.key for _b, item, _s in m._live_binds}


def test_the_chart_row_switches_the_style_and_publishes_it(fix, qtbot):
    """From nav only: on is VFR (MAPSTYLE 2), off is back to nav only."""
    m = _bound(qtbot, fix, value=1)
    assert m.map_style == "nav_only"
    _tap_charts_row(m)
    assert m.map_style == "vfr" and _charts(m).enabled
    assert _style_key(fix) == 2
    _tap_charts_row(m)
    assert m.map_style == "nav_only" and not _charts(m).enabled
    assert _style_key(fix) == 1
    # From standard the way back is standard.
    fix.db.set_value("MAPSTYLE", 0)
    qtbot.waitUntil(lambda: m.map_style == "standard", timeout=2000)
    m.grab()
    _tap_charts_row(m)
    assert _style_key(fix) == 2
    _tap_charts_row(m)
    assert m.map_style == "standard" and _style_key(fix) == 0


def test_the_chart_row_works_with_no_style_key(fix, qtbot):
    m = _new_map(qtbot, layer_panel=True, map_style="standard")
    m.init_live_bindings(m._live_binding_specs())
    _tap_charts_row(m)
    assert m.map_style == "vfr" and _charts(m).enabled


def test_the_chart_row_reads_what_the_style_set(fix, qtbot):
    """The row is filled while STYLE says VFR, an outline otherwise."""
    m = _bound(qtbot, fix)
    assert _row_fill(m) != m._TOGGLE_ON
    fix.db.set_value("MAPSTYLE", 2)
    qtbot.waitUntil(lambda: m.map_style == "vfr", timeout=2000)
    assert _row_fill(m) == m._TOGGLE_ON
    fix.db.set_value("MAPSTYLE", 1)
    qtbot.waitUntil(lambda: m.map_style == "nav_only", timeout=2000)
    assert _row_fill(m) != m._TOGGLE_ON


# --- a real chart pack ------------------------------------------------------

def test_a_map_with_a_chart_pack_offers_vfr(fix, qtbot, tmp_path):
    """The positive control for the skip: the same map with a pack opened
    keeps VFR on the key and turns the chart on."""
    pack = write_pack(tmp_path / "p.pack",
                      {("sec", 2) + K2: solid(1, [CLEAR, RED])})
    m = _bound(qtbot, fix, charts_path=str(pack))
    del _charts(m).can_draw                  # the real check, on the pack
    assert _charts(m).can_draw() and _charts(m).tiles.ready
    assert m.available_styles() == ["standard", "nav_only", "vfr"]
    fix.db.set_value("MAPSTYLE", 2)
    qtbot.waitUntil(lambda: m.map_style == "vfr", timeout=2000)
    m.grab()
    assert _charts(m).enabled and _style_key(fix) == 2
