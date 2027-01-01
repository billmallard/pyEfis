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

"""The control-bindings read side (docs/control_bindings.md, Phase 1), proven on
the moving map: a control writes a FIX key, the widget derives the setting.
MAPRANGE is the range in NM (MAPNM1, AER-6954): the map publishes its range
there and lands a write from outside on its nearest rung."""

import pytest

from pyefis.instruments.map import MovingMap


def _define(fix, key, dtype, mn, mx, value):
    fix.db.define_item(key, key, dtype, mn, mx, "", 50000, "")
    fix.db.set_value(key, value)
    item = fix.db.get_item(key)
    item.bad = False
    item.fail = False
    return item


@pytest.fixture
def bound_map(fix, qtbot):
    # fix-gateway database/custom.yaml: MAPRANGE, NM, float.
    _define(fix, "MAPRANGE", "float", 0.0, 5000.0, 10.0)
    _define(fix, "MAPORIENT", "int", 0, 1, 0)
    fix.db.define_item("MAPTERRAIN", "MAPTERRAIN", "bool",
                       None, None, "", 50000, "")
    fix.db.set_value("MAPTERRAIN", True)
    fix.db.get_item("MAPTERRAIN").bad = False
    fix.db.get_item("MAPTERRAIN").fail = False

    m = MovingMap(None)
    qtbot.addWidget(m)
    m.range_key = "MAPRANGE"
    m.orientation_key = "MAPORIENT"
    m.terrain_key = "MAPTERRAIN"
    m.init_live_bindings(m._live_binding_specs())
    return m, fix


def test_seed_writes_config_default_to_key(bound_map):
    """Phase 1 startup policy: the config default seeds the key, in NM."""
    m, fix = bound_map
    assert fix.db.get_item("MAPRANGE").value == 10.0
    assert m.range_nm == 10.0


@pytest.mark.parametrize("nm, rung", [
    (2.0, 2), (40.0, 40), (35.0, 40), (99.0, 80),
    (1000.0, 160),     # past the ladder -> the last rung
    (0.0, 2),          # short of it -> the first
])
def test_a_write_from_outside_lands_on_the_nearest_rung(bound_map, nm, rung):
    m, fix = bound_map
    fix.db.set_value("MAPRANGE", nm)
    assert m.range_nm == rung


def test_the_map_publishes_a_free_range_and_keeps_it(bound_map):
    # A knob or pinch zoom between rungs: the key carries it, and the
    # write coming back does not snap the map.
    m, fix = bound_map
    m.range_nm = 13.0
    assert fix.db.get_item("MAPRANGE").value == 13.0
    fix.db.set_value("MAPRANGE", 13.0)
    assert m.range_nm == 13.0


def test_a_step_walks_every_rung_and_stops_at_the_ends(bound_map):
    m, fix = bound_map
    fix.db.set_value("MAPRANGE", 2.0)
    seen = []
    for _ in range(8):
        seen.append(m.range_nm)
        assert m.edit_step_key("MAPRANGE", 1)
    assert seen == [2, 5, 10, 20, 40, 80, 160, 160]
    assert fix.db.get_item("MAPRANGE").value == 160.0
    m.edit_step_key("MAPRANGE", -9)
    assert m.range_nm == 2


def test_orientation_enum_binding(bound_map):
    m, fix = bound_map
    fix.db.set_value("MAPORIENT", 1)
    assert m.orientation == "north_up"
    fix.db.set_value("MAPORIENT", 0)
    assert m.orientation == "track_up"


def _late_map(fix, qtbot, orientation):
    # A map that binds MAPORIENT after the key was set: the FPL screen's map
    # binds on its first paint, long after a head may have pressed ORIENT.
    m = MovingMap(None)
    qtbot.addWidget(m)
    m.orientation = orientation
    m.orientation_key = "MAPORIENT"
    m.init_live_bindings(m._live_binding_specs())
    return m


def test_a_map_binding_late_adopts_north_up_set_by_a_head(fix, qtbot):
    """MAPORIENT1: a head set north up before this map bound.  The map takes
    north up, and does not seed its own track-up default over the key."""
    _define(fix, "MAPORIENT", "int", 0, 1, 1)
    m = _late_map(fix, qtbot, "track_up")
    assert m.orientation == "north_up"
    assert fix.db.get_item("MAPORIENT").value == 1


def test_a_map_orientation_seeds_a_key_still_at_its_initial(fix, qtbot):
    """MAPORIENT1: a key still at its initial (0, track up) was not written,
    so a north-up screen's default seeds it.  Known wrong case, as for the
    other bindings with an initial: a pilot's track up, chosen before a
    north-up map binds, is overwritten by that map's default."""
    _define(fix, "MAPORIENT", "int", 0, 1, 0)
    m = _late_map(fix, qtbot, "north_up")
    assert m.orientation == "north_up"
    assert fix.db.get_item("MAPORIENT").value == 1


def _late_nd_map(fix, qtbot, nd_mode):
    # A map that binds MAPNDMODE after the key was set, as _late_map does
    # for MAPORIENT.
    m = MovingMap(None)
    qtbot.addWidget(m)
    m.nd_mode = nd_mode
    m.nd_mode_key = "MAPNDMODE"
    m.init_live_bindings(m._live_binding_specs())
    return m


def test_a_map_binding_late_adopts_an_nd_mode_set_by_a_head(fix, qtbot):
    """TESSND1: a head set the ND to the arc before this map bound.  The map
    takes the arc, and does not seed its own ND-off default over the key."""
    _define(fix, "MAPNDMODE", "int", 0, 2, 1)
    m = _late_nd_map(fix, qtbot, "off")
    assert m.nd_mode == "expanded"
    assert fix.db.get_item("MAPNDMODE").value == 1


def test_a_map_nd_mode_seeds_a_key_still_at_its_initial(fix, qtbot):
    """TESSND1: a key still at its initial (0, off) was not written, so an
    ND screen's default seeds it.  Known wrong case, as for MAPORIENT: a
    pilot's ND off, chosen before an ND map binds, is overwritten by that
    map's default."""
    _define(fix, "MAPNDMODE", "int", 0, 2, 0)
    m = _late_nd_map(fix, qtbot, "expanded")
    assert m.nd_mode == "expanded"
    assert fix.db.get_item("MAPNDMODE").value == 1


def test_unbound_setting_stays_static(fix, qtbot):
    """No <x>_key set -> no subscription; the setting keeps its config value and
    is untouched by the (unrelated) key traffic."""
    m = MovingMap(None)
    qtbot.addWidget(m)
    m.init_live_bindings(m._live_binding_specs())
    assert m.range_nm == 10.0
    assert not m._live_binds
