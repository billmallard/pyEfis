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

"""MAPCTL3 (billmallard/pyEfis#756, CAP-401): the pilot's traffic toggle.

MAP-DCL-001 as rewritten: declutter still never hides traffic, but the pilot
may turn it off, from the layer panel, the TRAFFIC button or a head, through
``MAPTRAFFIC`` (``layer_keys: MAP``). While it is off the chip says
``TFC OFF`` (MAP-DCL-006), and an alerted target still draws, flashing, as
does ``TFC FAIL`` (MAP-DCL-007).

The map here is the real widget with the real traffic layer over a real
``TFC`` block (test_map_traffic's), painted through ``_paint_layers``."""

import threading

import pytest

from pyefis.instruments.map.layers import traffic as tfc_mod
from tests.instruments.test_map_declutter import _new_map
from tests.instruments.test_map_layer_toggles import _tap_toggle
from tests.instruments.test_map_traffic import (
    OWN_LAT, OWN_LON, _define_block, _write)

W, H = 400, 400
#: An alerted target 3 NM north and a normal one 3 NM south, both nose up.
ALERT_AT = (OWN_LAT + 0.05, OWN_LON)
NORMAL_AT = (OWN_LAT - 0.05, OWN_LON)


def _define_maptraffic(fix, value=True):
    """fix-gateway MAPCTL1's key: bool, initial on, persisted."""
    fix.db.define_item("MAPTRAFFIC", "MAPTRAFFIC", "bool", 0, 1, "", 50000, "")
    fix.db.set_value("MAPTRAFFIC", value)
    item = fix.db.get_item("MAPTRAFFIC")
    item.bad = item.fail = False


def _map(qtbot, **opts):
    """A map at OWN_LAT/OWN_LON, 10 NM, north up, with only the layers the
    test is about doing anything: no weather legends, no terrain."""
    m = _new_map(qtbot, **dict(dict(layer_nexrad=False,
                                    layer_flight_category=False,
                                    layer_terrain=False, layer_range_rings=False,
                                    orientation="north_up", range_nm=10.0,
                                    layer_panel=True), **opts))
    m.resize(W, H)
    m._lat, m._lon = OWN_LAT, OWN_LON
    return m


def _bound(qtbot, fix, value=True, **opts):
    _define_maptraffic(fix, value)
    m = _map(qtbot, layer_keys="MAP", **opts)
    m.init_live_bindings(m._live_binding_specs())
    return m


def _traffic(m):
    layer, = [la for la in m._layers if la.id == "traffic"]
    return layer


def _two_targets(fix):
    _define_block(fix)
    _write(fix, 1, 0xA1, lat=ALERT_AT[0], lon=ALERT_AT[1], trk=0.0, alrt=1)
    _write(fix, 2, 0xA2, lat=NORMAL_AT[0], lon=NORMAL_AT[1], trk=0.0)


def _inside(m, img, lat, lon):
    """A pixel inside a nose-up arrowhead, clear of its outline (as
    test_map_traffic's helper), on the frame's own transform."""
    x = m._layer_x
    s = max(7.0, x.w * 0.02)
    c = x.to_screen(lat, lon)
    return img.pixelColor(int(round(c.x())), int(round(c.y() - 0.3 * s)))


def _frame(m):
    m.update()
    return m.grab().toImage()


def _is_alert_yellow(c):
    return c.red() > 230 and c.green() > 180 and c.blue() < 60


def _is_white(c):
    return c.red() > 230 and c.green() > 230 and c.blue() > 230


def _bind(m, attr):
    (b, _item, _slot), = [e for e in m._live_binds if e[0].attr == attr]
    return b


# --- MAP-DCL-001: the toggle ----------------------------------------------

def test_layer_keys_binds_traffic_to_maptraffic(fix, qtbot):
    m = _bound(qtbot, fix)
    assert _bind(m, "layer_traffic").key_suffix == "TRAFFIC"
    assert {item.key for b, item, _slot in m._live_binds
            if b.attr == "layer_traffic"} == {"MAPTRAFFIC"}


def test_a_maptraffic_write_turns_traffic_off_and_on(fix, qtbot):
    _two_targets(fix)
    m = _bound(qtbot, fix)
    assert _traffic(m).enabled
    fix.db.set_value("MAPTRAFFIC", False)
    assert not _traffic(m).enabled
    img = _frame(m)
    assert not _is_white(_inside(m, img, *NORMAL_AT))
    fix.db.set_value("MAPTRAFFIC", True)
    assert _traffic(m).enabled
    img = _frame(m)
    assert _is_white(_inside(m, img, *NORMAL_AT))


def test_a_maptraffic_write_off_the_gui_thread_makes_no_qt_call(fix, qtbot):
    """The apply sets the plain ``enabled`` only; the frame clock's pose
    carries it, so the clock repaints."""
    m = _bound(qtbot, fix)
    calls = []
    m.update = lambda *a: calls.append(1)
    pose = m._clock_pose()
    t = threading.Thread(target=m._apply_bind,
                         args=(_bind(m, "layer_traffic"), False))
    t.start()
    t.join(5.0)
    assert not t.is_alive()
    assert not _traffic(m).enabled
    assert calls == []
    assert m._clock_pose() != pose


def test_a_tap_on_the_traffic_toggle_publishes_maptraffic(fix, qtbot):
    m = _bound(qtbot, fix)
    _tap_toggle(m, "traffic")
    assert not _traffic(m).enabled
    assert fix.db.get_item("MAPTRAFFIC").value is False
    _tap_toggle(m, "traffic")
    assert _traffic(m).enabled
    assert fix.db.get_item("MAPTRAFFIC").value is True


def test_a_restored_traffic_off_wins_over_the_screen(fix, qtbot):
    """MAPTRAFFIC off at boot (state_persist restored it) beats the screen's
    layer_traffic, which is on by default (MAP-DCL-005)."""
    m = _bound(qtbot, fix, value=False)
    assert not _traffic(m).enabled
    assert fix.db.get_item("MAPTRAFFIC").value is False


@pytest.mark.parametrize("level", [1, 2, 3, 4])
def test_declutter_still_never_hides_traffic(fix, qtbot, level):
    m = _map(qtbot, declutter_levels="traffic:1")
    m.declutter = level
    assert m.layer_visible(_traffic(m))
    assert not m.layer_hidden_by_declutter(_traffic(m))


# --- MAP-DCL-006: TFC OFF on the chip -------------------------------------

def test_map_dcl_006_tfc_off_on_the_chip_while_traffic_is_off(fix, qtbot):
    m = _bound(qtbot, fix)
    assert "TFC OFF" not in m._status_chip_text(False)
    fix.db.set_value("MAPTRAFFIC", False)
    assert "TFC OFF" in m._status_chip_text(False)
    fix.db.set_value("MAPTRAFFIC", True)
    assert "TFC OFF" not in m._status_chip_text(False)


def test_map_dcl_006_a_screen_with_traffic_off_says_so(fix, qtbot):
    m = _map(qtbot, layer_traffic=False)
    assert m._status_chip_text(False).endswith("TFC OFF")


def test_map_dcl_006_tfc_off_goes_before_dcltr(fix, qtbot):
    """A chip clipped by a narrow map loses the declutter readback first."""
    m = _map(qtbot, layer_traffic=False)
    m.declutter = 2
    chip = m._status_chip_text(True)
    assert chip.endswith("NO POS  TFC OFF  DCLTR -2")


def test_map_dcl_006_the_chip_is_painted(fix, qtbot):
    """The painted chip differs only by the TFC OFF text: the frame with
    traffic off differs from the frame with it on in the chip's row."""
    m = _map(qtbot)
    on = _frame(m)
    _traffic(m).enabled = False
    off = _frame(m)
    chip_h = max(9, int(W * 0.03)) + 6
    differs = [(x, y) for y in range(4, 4 + chip_h) for x in range(W)
               if on.pixel(x, y) != off.pixel(x, y)]
    assert differs


# --- MAP-DCL-007: an alert still draws ------------------------------------

def test_map_dcl_007_an_alerted_target_draws_with_traffic_off(fix, qtbot):
    _two_targets(fix)
    m = _bound(qtbot, fix)
    img = _frame(m)
    assert _is_alert_yellow(_inside(m, img, *ALERT_AT))
    assert _is_white(_inside(m, img, *NORMAL_AT))

    fix.db.set_value("MAPTRAFFIC", False)
    img = _frame(m)
    assert _is_alert_yellow(_inside(m, img, *ALERT_AT))
    normal = _inside(m, img, *NORMAL_AT)
    assert not _is_white(normal) and not _is_alert_yellow(normal)


def test_map_dcl_007_a_new_alert_draws_with_traffic_off(fix, qtbot):
    """Traffic off, a quiet target, then its report carries an alert: it
    appears without the pilot turning traffic back on."""
    _define_block(fix)
    m = _bound(qtbot, fix, value=False)
    _write(fix, 1, 0xA1, lat=ALERT_AT[0], lon=ALERT_AT[1], trk=0.0)
    assert not _is_alert_yellow(_inside(m, _frame(m), *ALERT_AT))
    _write(fix, 1, 0xA1, lat=ALERT_AT[0], lon=ALERT_AT[1], trk=0.0, alrt=1)
    assert _is_alert_yellow(_inside(m, _frame(m), *ALERT_AT))


def test_map_dcl_007_the_alert_flashes_with_traffic_off(fix, qtbot):
    """The flash timer keeps the frame moving while the layer is off."""
    _two_targets(fix)
    m = _bound(qtbot, fix, value=False)
    layer = _traffic(m)
    m._frame_dirty = False
    layer._tick()
    assert m._frame_dirty
    layer._flash_on = False
    img = _frame(m)
    assert not _is_alert_yellow(_inside(m, img, *ALERT_AT))


@pytest.mark.parametrize("on", [True, False])
def test_map_dcl_007_off_only_an_alert_keeps_the_flash_running(
        fix, qtbot, monkeypatch, on):
    """A quiet target stale past the cap repaints the map once to drop it,
    but only while the layer is on: off, it was never drawn."""
    _define_block(fix)
    _write(fix, 2, 0xA2, lat=NORMAL_AT[0], lon=NORMAL_AT[1], trk=0.0)
    fix.db.get_item("TFC2TGT").old = True        # stale from now
    m = _bound(qtbot, fix, value=on)
    later = tfc_mod.time.monotonic() + tfc_mod.STALE_HIDE_S + 1.0
    monkeypatch.setattr(tfc_mod.time, "monotonic", lambda: later)
    m._frame_dirty = False
    _traffic(m)._tick()
    assert m._frame_dirty is on


def test_map_dcl_007_tfc_fail_shows_with_traffic_off(fix, qtbot):
    """A failed source raises no alert, so the map says so even with the
    layer off."""
    _define_block(fix)
    m = _bound(qtbot, fix, value=False)
    calls = []
    layer = _traffic(m)
    layer._paint_fail = lambda p, x, f: calls.append(1)
    _frame(m)
    assert calls == []
    fix.db.get_item("TFCCOUNT").fail = True
    _frame(m)
    assert calls == [1]


def test_map_dcl_007_declutter_never_reaches_paint_off(fix, qtbot):
    """paint_off is for a layer the pilot turned off, never for one a level
    hides: an enabled, decluttered chart layer draws nothing."""
    m = _map(qtbot, layer_fixes=True)
    called = []
    for layer in m._layers:
        layer.paint_off = lambda p, x, lid=layer.id: called.append(lid)
    m.declutter = 4
    _frame(m)
    assert "fixes" not in called and "airports" not in called
    _traffic(m).enabled = False
    _frame(m)
    assert "traffic" in called
