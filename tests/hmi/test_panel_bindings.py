"""Panel controls act on every screen (DSP2).

A button acts on its TSBTN key only while it shows, so a Tessera key or a GPIO
button on that key did nothing on any other screen, and nothing at all for the
baro, heading-bug and CDI-source buttons, which no stock screen places. The
stock data bindings now carry each button's command on its key. These tests
load the real shipped files, not fixture copies.

The map page's keys are not stock (BINDPANEL1): a configurator panel carries
them in the panel layer, and the wiki lists the same entries for a hand-made
panel to copy.  The map pulse tests load that list as a panel layer.
"""
import glob
import os
from unittest import mock

import pytest
import yaml
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QWidget

import pyefis.hmi as hmi
from pyefis.hmi import data
from pyefis.instruments import button

CONFIG = "src/pyefis/config"
BINDINGS = os.path.join(CONFIG, "databindings/stock.yaml")
WIKI = "docs/wiki/Widgets-Text-and-Interactive.md"

# The keys fix-gateway's TESS1 spike page pulses (config/tessera/page.yaml,
# keys 2, 3, 5, 6, 7 and 9), with the key each press must change.  RANGE -
# and + (keys 11 and 12) step the showing map's ladder, so they act only with
# a map on screen (tests/screens/test_focus_action.py).
SPIKE_PAGE = {
    "TSBTN11": "BARO",
    "TSBTN12": "BARO",
    "TSBTN129": "HEADBUG",
    "TSBTN131": "HEADBUG",
    "TSBTN130": "HEADBUG",
    "TSBTN133": "NAVSRC",
}


#: The map's buttons (MAPCTL2), the map page's keys: slot -> (button file,
#: the key it writes); 62 is TRAFFIC (MAPCTL3), 63 AIRSPACE (AIRSP5), 66 the
#: orientation (MAPORIENT1), 67 the ND mode (TESSND1), 68 GLIDE (GLIDE5).
MAP_BUTTONS = {
    53: ("map-airports.yaml", "MAPAIRPORTS"),
    54: ("map-waypoints.yaml", "MAPFIXES"),
    55: ("map-navaids.yaml", "MAPNAVAIDS"),
    56: ("map-airways.yaml", "MAPAIRWAYS"),
    57: ("map-roads.yaml", "MAPROADS"),
    58: ("map-rivers.yaml", "MAPRIVERS"),
    59: ("map-style.yaml", "MAPSTYLE"),
    60: ("map-radar.yaml", "MAPRADAR"),
    61: ("map-metar.yaml", "MAPMETAR"),
    62: ("map-traffic.yaml", "MAPTRAFFIC"),
    63: ("map-airspace.yaml", "MAPAIRSPACE"),
    66: ("map-orientation.yaml", "MAPORIENT"),
    67: ("map-nd.yaml", "MAPNDMODE"),
    68: ("map-glide.yaml", "MAPGLIDE"),
}
#: Presses that bring a map key back to where it started: two for a toggle,
#: three for the ND's off, arc, centred and the style's STD, NAV, VFR.
MAP_CYCLE = {67: 3, 59: 3}
#: fix-gateway's initial for each map key (DCLTR8, MAPCTL1, AIRSP4,
#: map.yaml's MAPORIENT and MAPNDMODE, GLIDE2's MAPGLIDE).
MAP_KEY_INITIAL = {
    "MAPAIRPORTS": True, "MAPFIXES": False, "MAPNAVAIDS": True,
    "MAPAIRWAYS": False, "MAPROADS": True, "MAPRIVERS": True,
    "MAPSTYLE": 0, "MAPRADAR": False, "MAPMETAR": False, "MAPTRAFFIC": True,
    "MAPAIRSPACE": True, "MAPORIENT": 0, "MAPNDMODE": 0, "MAPGLIDE": False,
}


def _stock_bindings():
    with open(BINDINGS) as f:
        return yaml.safe_load(f)["items"]


def _map_page_bindings():
    """The entries the wiki's "The map page's keys" gives a hand-made panel
    to copy: the configurator's panel layer for a map following every key."""
    with open(WIKI) as f:
        text = f.read()
    section = text[text.index("#### The map page's keys\n"):]
    start = section.index("```yaml\n") + len("```yaml\n")
    return yaml.safe_load(section[start:section.index("```", start)])


def _button_command(path):
    """The (dbkey, [(action, args), ...], (delay, interval)) a button file runs
    on a click, its actions in order."""
    with open(path) as f:
        cfg = yaml.safe_load(f)
    for cond in cfg.get("conditions", []):
        if cond.get("when") == "CLICKED eq true":
            steps = [(action, str(args)) for a in cond["actions"]
                     for action, args in a.items()]
            timing = (None, None)
            if cfg.get("type") == "repeat":
                timing = (cfg.get("repeat_delay", 300), cfg.get("repeat_interval", 300))
            return cfg["dbkey"], steps, timing
    return None


def _pulse(key):
    # What fix-gateway's {pulse: KEY} writes: True, then False.
    fix_db = data.fix.db
    fix_db.set_value(key, True)
    fix_db.set_value(key, False)


@pytest.fixture
def panel_keys(fix):
    for n in (list(range(1, 12)) + list(range(27, 34))
              + [36, 37, 38, 39, 40, 41, 42, 43, 50] + list(MAP_BUTTONS)):
        for node in (1, 2):
            key = f"TSBTN{node}{n}"
            fix.db.define_item(key, "Touch Button", "bool", None, None, "", 0, "")
            fix.db.set_value(key, False)
            fix.db.get_item(key).bad = False
            fix.db.get_item(key).fail = False
    for key, lo, hi, val in (
        ("TRIMP", -100.0, 100.0, 0.0),
        ("TRIMR", -100.0, 100.0, 0.0),
        ("TRIMY", -100.0, 100.0, 0.0),
        ("DIM", 0.0, 100.0, 50.0),
        ("HEADBUG", 0.0, 360.0, 90.0),
        ("NAVSRC", 0.0, 3.0, 0.0),
    ):
        fix.db.define_item(key, key, "float", lo, hi, "", 50000, "")
        fix.db.set_value(key, val)
        fix.db.get_item(key).bad = False
        fix.db.get_item(key).fail = False
    # fix-gateway database/custom.yaml: the map's range, NM.
    fix.db.define_item("MAPRANGE", "MAPRANGE", "float", 0.0, 5000.0, "NM", 0, "")
    fix.db.set_value("MAPRANGE", 10.0)
    fix.db.get_item("MAPRANGE").bad = False
    fix.db.get_item("MAPRANGE").fail = False
    # fix-gateway database/custom.yaml: the map's declutter level (DCLTR2).
    fix.db.define_item("MAPDCLTR", "MAPDCLTR", "int", 0, 4, "index", 0, "")
    fix.db.set_value("MAPDCLTR", 0)
    fix.db.get_item("MAPDCLTR").bad = False
    fix.db.get_item("MAPDCLTR").fail = False
    # fix-gateway database/custom.yaml: the map's layer keys (DCLTR8) and
    # its style, radar and METAR keys (MAPCTL1), at their initials.
    for key, initial in MAP_KEY_INITIAL.items():
        if key == "MAPSTYLE":
            # fix-gateway database/map.yaml: 0 to 2, VFR (CHARTSTYLE1).
            fix.db.define_item(key, key, "int", 0, 2, "index", 0, "")
        elif key == "MAPORIENT":
            # fix-gateway database/map.yaml: 0 to 1, as shipped (BRF38).
            fix.db.define_item(key, key, "int", 0, 1, "index", 0, "")
        elif key == "MAPNDMODE":
            # fix-gateway database/map.yaml: 0 to 2, as shipped (BRF38).
            fix.db.define_item(key, key, "int", 0, 2, "index", 0, "")
        else:
            fix.db.define_item(key, key, "bool", None, None, "", 0, "")
        fix.db.set_value(key, initial)
        fix.db.get_item(key).bad = False
        fix.db.get_item(key).fail = False
    fix.db.set_value("HEAD", 123.0)
    return fix


def _start(node_id=1, panel=()):
    """Load the stock layer and, given *panel*, a panel layer on top of it."""
    bindings = [dict(b, layer="stock") for b in _stock_bindings()]
    bindings += [dict(b, layer="panel") for b in panel]
    hmi.initialize({"databindings": bindings, "main": {"nodeID": node_id}})


def _start_map_panel():
    # A panel whose map follows every map key, as config-pull writes it.
    _start(panel=_map_page_bindings())


def _button(qtbot, name, visible):
    parent = QWidget()
    parent.screenName = "PFD"
    parent.parent = mock.Mock()
    parent.parent.nodeID = 1
    w = button.Button(parent, config_file=os.path.join(CONFIG, "buttons", name))
    qtbot.addWidget(parent)
    w.resize(100, 80)
    if visible:
        parent.resize(200, 200)
        parent.show()
        w.show()
        qtbot.waitExposed(w)
    return w


def test_baro_pulse_changes_baro_with_the_pfd_hidden(panel_keys, qtbot):
    # The definition of done: the button exists on a screen that is not
    # showing, as on a PFD behind the EMS screen.
    _start()
    _button(qtbot, "baro-down-invisible.yaml", visible=False)
    _pulse("TSBTN11")
    assert panel_keys.db.get_item("BARO").value == pytest.approx(29.91)


def test_map_range_keys_leave_maprange_alone_with_no_map_showing(panel_keys):
    # MAPNM1 (AER-6954): MAPRANGE is NM and the rung is the showing map's,
    # so RANGE - and + are the map's step, not a delta on the key.  With no
    # map they do nothing, where a delta would have put 9 or 11 NM on it.
    _start()
    item = panel_keys.db.get_item("MAPRANGE")
    _pulse("TSBTN137")
    _pulse("TSBTN138")
    _pulse("TSBTN138")
    assert item.value == 10.0


@pytest.mark.parametrize("key, target", sorted(SPIKE_PAGE.items()))
def test_every_spike_page_press_changes_its_key_on_a_stock_config(
    panel_keys, key, target
):
    # No button anywhere: none of these files is on a stock screen.
    _start()
    before = panel_keys.db.get_item(target).value
    _pulse(key)
    assert panel_keys.db.get_item(target).value != before


@pytest.mark.parametrize("n", [1, 2])
def test_nav_standby_focus_buttons_and_bindings(n):
    # NAVR2: the Tessera NAV page's NAVn STANDBY key pulses 64 or 65, and the
    # button and its stock binding give the knob to NAVn's standby frequency.
    path = os.path.join(CONFIG, "buttons", "nav%d-standby-focus.yaml" % n)
    key = "TSBTN{id}%d" % (63 + n)
    assert _button_command(path) == (key, [("focus", "NAV%dSTDFREQ" % n)], (None, None))
    assert [(b["action"], b["args"]) for b in _stock_bindings()
            if b["key"] == key] == [("focus", "NAV%dSTDFREQ" % n)]


@pytest.mark.parametrize("n", [1, 2])
def test_nav_course_focus_buttons_and_bindings(n):
    # NAVCRS1: the Tessera NAV page's CRS key (TESSCRS1) pulses 69 or 70, and
    # the button and its stock binding give the knob to NAVn's course.
    path = os.path.join(CONFIG, "buttons", "nav%d-crs-focus.yaml" % n)
    key = "TSBTN{id}%d" % (68 + n)
    assert _button_command(path) == (key, [("focus", "NAV%dCRS" % n)], (None, None))
    assert [(b["action"], b["args"]) for b in _stock_bindings()
            if b["key"] == key] == [("focus", "NAV%dCRS" % n)]


def test_each_binding_is_its_button_files_command():
    # A binding and the button file it stands for must not drift apart.
    commands = {}
    for path in glob.glob(os.path.join(CONFIG, "buttons", "*.yaml")):
        cmd = _button_command(path)
        if cmd and cmd[0].startswith("TSBTN{id}"):
            commands[cmd[0]] = cmd
    stock = _stock_bindings()
    # 29 one-action buttons (the COM standby focus pair is TESS6's), the six
    # two-action flight plan launchers (TESS7), the NAV standby focus pair
    # (NAVR2) and the NAV course focus pair (NAVCRS1): one binding per
    # action, in the file's order.  The map page's
    # fourteen (MAPCTL2, TRAFFIC from MAPCTL3, AIRSPACE from AIRSP5, the
    # orientation from MAPORIENT1, the ND from TESSND1 and GLIDE from GLIDE5)
    # are the wiki's list for a panel, held to their button files the same way.
    assert len(stock) == 29 + 6 * 2 + 2 + 2
    map_page = _map_page_bindings()
    assert len(map_page) == 14
    bindings = stock + map_page
    by_key = {}
    for b in bindings:
        by_key.setdefault(b["key"], []).append(b)
    for key, bs in by_key.items():
        dbkey, steps, (delay, interval) = commands[key]
        assert [(b["action"], b["args"]) for b in bs] == steps, key
        for b in bs:
            assert b["condition"] is True
            if b["action"] == "set value" or interval is None:
                assert "repeat_interval" not in b, b["key"]
            else:
                assert (b["repeat_delay"], b["repeat_interval"]) == (delay, interval)
    # Every invisible command button and the heading-bug, CDI-source,
    # baro-focus, map-range, autopilot target-focus, release-focus, flight
    # plan launcher, COM and NAV standby-focus and NAV course-focus buttons
    # have a binding.
    names = ("*-invisible.yaml", "heading-bug-*.yaml", "cdi-source.yaml",
             "baro-focus.yaml", "map-range-*.yaml", "altsel-focus.yaml",
             "*-target-focus.yaml", "release-focus.yaml", "fpl-launch-*.yaml",
             "map-declutter.yaml", "com*-standby-focus.yaml",
             "nav*-standby-focus.yaml", "nav*-crs-focus.yaml")
    expected = {
        _button_command(p)[0]
        for name in names
        for p in glob.glob(os.path.join(CONFIG, "buttons", name))
    }
    assert {b["key"] for b in stock} == expected
    assert [b["key"] for b in map_page] == \
        [_button_command(os.path.join(CONFIG, "buttons", name))[0]
         for _slot, (name, _key) in sorted(MAP_BUTTONS.items())]


def test_stock_binds_none_of_the_map_page_keys(panel_keys):
    # BINDPANEL1: a panel without a map carries no map page bindings, so the
    # stock layer alone leaves every one of those slots unbound, and a pulse
    # on it writes nothing.  Map range (37 to 39) and DCLTR (50) stay stock.
    stock_keys = {b["key"] for b in _stock_bindings()}
    assert not stock_keys & {"TSBTN{id}%d" % slot for slot in MAP_BUTTONS}
    assert {"TSBTN{id}%d" % n for n in (37, 38, 39, 50)} <= stock_keys
    _start()
    for slot in sorted(MAP_BUTTONS):
        assert not data.binds(f"TSBTN1{slot}"), slot
        before = _watched(panel_keys)
        _pulse(f"TSBTN1{slot}")
        assert _watched(panel_keys) == before, slot
    assert data.binds("TSBTN150")


def test_the_map_page_entries_are_the_old_stock_ones():
    # A hand-made panel that copies the wiki's list gets the commands stock
    # gave its keys up to BINDPANEL1: each of 53 to 63 as a stock release
    # before the split had it (66 to 68 came after it, and the button-file
    # test above holds them to their buttons). 59 changed after the split:
    # CHARTSTYLE1 added VFR, so STYLE steps "MAPSTYLE, 1, 3", which no stock
    # release had; the button-file test holds it to map-style.yaml.
    from pyefis.hmi.stock_bindings_history import STOCK_KEY_HISTORY
    changed = {"TSBTN{id}59"}
    for b in _map_page_bindings():
        if b["key"] in STOCK_KEY_HISTORY and b["key"] not in changed:
            assert [b] in STOCK_KEY_HISTORY[b["key"]], b["key"]
    assert sum(b["key"] in STOCK_KEY_HISTORY for b in _map_page_bindings()) == 11


def test_declutter_pulse_cycles_every_level_with_no_map_showing(panel_keys):
    # DCLTR3: the Tessera map page's DECLUTTER key pulses TSBTN150, and the
    # level steps 0 -> 1 -> 2 -> 3 -> 4 -> 0 on any screen, with the
    # binding's explicit span 5 (MAPDCLTR runs 0 to 4).
    _start()
    level = panel_keys.db.get_item("MAPDCLTR")
    seen = []
    for _ in range(5):
        _pulse("TSBTN150")
        seen.append(level.value)
    assert seen == [1, 2, 3, 4, 0]


def test_declutter_binding_is_skipped_on_a_gateway_without_slot_50(fix, caplog):
    # A fix-gateway older than DCLTR2 has 49 touchscreen slots: the binding
    # is skipped with a log line, and the rest still load.
    for key in ("TSBTN138",):
        fix.db.define_item(key, "Touch Button", "bool", None, None, "", 0, "")
    _start()
    assert not data.binds("TSBTN150")
    assert data.binds("TSBTN138")
    assert "Data binding on TSBTN150 skipped" in caplog.text


#: Every value key the panel fixture defines: a press must leave all of them
#: but its own key alone.
WATCHED = ("TRIMP", "TRIMR", "TRIMY", "DIM", "HEADBUG", "NAVSRC", "BARO",
           "MAPRANGE", "MAPDCLTR") + tuple(MAP_KEY_INITIAL)


def _watched(fix):
    return {k: fix.db.get_item(k).value for k in WATCHED}


def _changed(before, after):
    return {k for k in before if before[k] != after[k]}


@pytest.mark.parametrize("slot", sorted(MAP_BUTTONS))
def test_each_map_pulse_toggles_only_its_key(panel_keys, slot):
    # MAPCTL2: a head pulses TSBTN1<slot> on any screen, with no map and no
    # button showing; the press writes its own key and nothing else, and the
    # rest of its cycle (a second press for a toggle) puts it back.
    _name, key = MAP_BUTTONS[slot]
    _start_map_panel()
    before = _watched(panel_keys)
    _pulse(f"TSBTN1{slot}")
    after = _watched(panel_keys)
    assert _changed(before, after) == {key}
    for _ in range(MAP_CYCLE.get(slot, 2) - 1):
        _pulse(f"TSBTN1{slot}")
    assert _watched(panel_keys) == before


@pytest.mark.parametrize("slot", sorted(MAP_BUTTONS))
def test_each_map_button_file_writes_only_its_key(panel_keys, qtbot, slot):
    # A touch on the stock button file itself, with no bindings loaded: it
    # writes only its key (never a layer attribute; there is no map here).
    name, key = MAP_BUTTONS[slot]
    hmi.initialize({"main": {"nodeID": 1}})
    w = _button(qtbot, name, visible=True)
    before = _watched(panel_keys)
    qtbot.mouseClick(w._button, Qt.MouseButton.LeftButton)
    assert _changed(before, _watched(panel_keys)) == {key}


def test_style_pulse_cycles_standard_nav_only_and_vfr(panel_keys):
    # CHARTSTYLE1: MAPSTYLE runs 0 to 2; the explicit span 3 steps STD,
    # NAV, VFR and back to STD.
    _start_map_panel()
    style = panel_keys.db.get_item("MAPSTYLE")
    seen = []
    for _ in range(4):
        _pulse("TSBTN159")
        seen.append(style.value)
    assert seen == [1, 2, 0, 1]


def test_style_button_names_the_style_set(panel_keys, qtbot):
    # CHARTSTYLE1: the glass button reads the style the key holds, as the
    # Tessera STYLE key does: STD, NAV, VFR.
    hmi.initialize({"main": {"nodeID": 1}})
    w = _button(qtbot, "map-style.yaml", visible=True)
    style = panel_keys.db.get_item("MAPSTYLE")
    for value, text in ((1, "NAV"), (2, "VFR"), (0, "STD")):
        style.value = value
        style.output_value()
        assert w._button.text() == text


def test_orientation_pulse_steps_track_up_and_north_up(panel_keys):
    # MAPORIENT1: the Tessera map page's ORIENT key pulses TSBTN166, and
    # the map steps track up (0), north up (1), track up.  MAPORIENT's max
    # is 1 in fix-gateway (BRF38; 2 before it); the span 2 keeps the press
    # off 2, which no map draws, whatever max a gateway gives the key.
    _start_map_panel()
    orient = panel_keys.db.get_item("MAPORIENT")
    seen = []
    for _ in range(4):
        _pulse("TSBTN166")
        seen.append(orient.value)
    assert seen == [1, 0, 1, 0]


def test_orientation_binding_is_skipped_on_a_gateway_without_slot_66(
        fix, caplog):
    # A fix-gateway older than MAPORIENT1 has 65 touchscreen slots: the
    # orientation binding is skipped with a log line, and the other map
    # bindings still load.
    for n in range(53, 66):
        fix.db.define_item(f"TSBTN1{n}", "Touch Button", "bool", None, None, "", 0, "")
    _start_map_panel()
    assert data.binds("TSBTN163") and data.binds("TSBTN165")
    assert not data.binds("TSBTN166")
    assert "Data binding on TSBTN166 skipped" in caplog.text


def test_nd_pulse_steps_off_arc_and_centred(panel_keys):
    # TESSND1: the Tessera map page's ND key pulses TSBTN167, and the ND
    # steps off (0), expanded (1), ctr (2), off.  MAPNDMODE's max is 2 in
    # fix-gateway (BRF38; 3 before it); the span 3 keeps the press off 3,
    # which is no mode, whatever max a gateway gives the key.
    _start_map_panel()
    nd = panel_keys.db.get_item("MAPNDMODE")
    seen = []
    for _ in range(4):
        _pulse("TSBTN167")
        seen.append(nd.value)
    assert seen == [1, 2, 0, 1]


def test_nd_button_names_the_mode_set(panel_keys, qtbot):
    # TESSND1: the glass button reads the mode the key holds, as the
    # Tessera ND key does: ND OFF, ND ARC, ND CTR.
    hmi.initialize({"main": {"nodeID": 1}})
    w = _button(qtbot, "map-nd.yaml", visible=True)
    nd = panel_keys.db.get_item("MAPNDMODE")
    for mode, text in ((1, "ND ARC"), (2, "ND CTR"), (0, "ND OFF")):
        nd.value = mode
        nd.output_value()
        assert w._button.text() == text


def _set(db, key, value):
    item = db.get_item(key)
    item.value = value
    item.output_value()


def test_nd_pulse_skips_the_arc_in_north_up(panel_keys):
    # NDNUP1: in north up a map draws the arc as the centred rose, so the
    # Tessera ND key's pulse steps off (0), ctr (2), off.
    _start_map_panel()
    _set(panel_keys.db, "MAPORIENT", 1)
    nd = panel_keys.db.get_item("MAPNDMODE")
    seen = []
    for _ in range(4):
        _pulse("TSBTN167")
        seen.append(nd.value)
    assert seen == [2, 0, 2, 0]


def test_nd_pulse_keeps_a_held_arc_across_an_orientation_flip(panel_keys):
    # NDNUP1: a held arc is not rewritten when the map turns north up
    # (MAPORIENT2 draws it as the rose); the next pulse goes to ctr.  Back in
    # track up an arc held through north up still steps on to ctr, and the
    # cycle runs through the arc again.
    _start_map_panel()
    db = panel_keys.db
    nd = db.get_item("MAPNDMODE")
    _pulse("TSBTN167")
    assert nd.value == 1
    _pulse("TSBTN166")                       # the ORIENT key: north up
    assert db.get_item("MAPORIENT").value == 1 and nd.value == 1
    _pulse("TSBTN167")
    assert nd.value == 2
    _set(db, "MAPNDMODE", 1)                 # an arc set before the flip
    _pulse("TSBTN166")                       # track up
    assert db.get_item("MAPORIENT").value == 0 and nd.value == 1
    seen = []
    for _ in range(3):
        _pulse("TSBTN167")
        seen.append(nd.value)
    assert seen == [2, 0, 1]


ND_CYAN, ND_GREY = "#00ffff", "#6e7681"


def _nd_look(w):
    return w._button.text(), w._style["fg"].name()


@pytest.mark.parametrize("orient, cycle", [
    (0, [("ND ARC", ND_CYAN), ("ND CTR", ND_CYAN), ("ND OFF", ND_CYAN),
         ("ND ARC", ND_CYAN)]),
    (1, [("ND CTR", ND_CYAN), ("ND OFF", ND_CYAN), ("ND CTR", ND_CYAN),
         ("ND OFF", ND_CYAN)]),
], ids=["track-up", "north-up"])
def test_nd_button_touch_cycles_by_orientation(panel_keys, qtbot, orient, cycle):
    # NDNUP1: a touch on the glass button steps as the Tessera key's pulse
    # does: off, arc, ctr in track up; off, ctr in north up.  With the
    # panel's binding live the touch acts once.
    _start_map_panel()
    _set(panel_keys.db, "MAPORIENT", orient)
    w = _button(qtbot, "map-nd.yaml", visible=True)
    seen = []
    for _ in range(4):
        qtbot.mouseClick(w._button, Qt.MouseButton.LeftButton)
        seen.append(_nd_look(w))
    assert seen == cycle


def test_nd_button_greys_a_held_arc_in_north_up(panel_keys, qtbot):
    # NDNUP1: a held arc in north up still reads ND ARC (the mode set) but
    # grey, as the Tessera ND key does; OFF and CTR, and the arc in track
    # up, keep the button's cyan.  Each flip of either key restyles it.
    hmi.initialize({"main": {"nodeID": 1}})
    w = _button(qtbot, "map-nd.yaml", visible=True)
    db = panel_keys.db
    _set(db, "MAPNDMODE", 1)
    assert _nd_look(w) == ("ND ARC", ND_CYAN)
    _set(db, "MAPORIENT", 1)
    assert _nd_look(w) == ("ND ARC", ND_GREY)
    for mode, text in ((2, "ND CTR"), (0, "ND OFF")):
        _set(db, "MAPNDMODE", mode)
        assert _nd_look(w) == (text, ND_CYAN)
    _set(db, "MAPNDMODE", 1)
    assert _nd_look(w) == ("ND ARC", ND_GREY)
    _set(db, "MAPORIENT", 0)
    assert _nd_look(w) == ("ND ARC", ND_CYAN)


def test_nd_binding_is_skipped_on_a_gateway_without_slot_67(fix, caplog):
    # A fix-gateway older than TESSND1 has 66 touchscreen slots: the ND
    # binding is skipped with a log line, and the orientation's still loads.
    for n in range(53, 67):
        fix.db.define_item(f"TSBTN1{n}", "Touch Button", "bool", None, None, "", 0, "")
    _start_map_panel()
    assert data.binds("TSBTN166")
    assert not data.binds("TSBTN167")
    assert "Data binding on TSBTN167 skipped" in caplog.text


def test_map_bindings_are_skipped_on_a_gateway_without_their_slots(fix, caplog):
    # A fix-gateway older than MAPCTL2's slot bump has 52 touchscreen slots:
    # the panel's map bindings are skipped with a log line, the rest still
    # load.
    fix.db.define_item("TSBTN138", "Touch Button", "bool", None, None, "", 0, "")
    _start_map_panel()
    assert data.binds("TSBTN138")
    for slot in MAP_BUTTONS:
        assert not data.binds(f"TSBTN1{slot}")
    assert "Data binding on TSBTN153 skipped" in caplog.text


def test_visible_button_and_binding_step_once_per_press(panel_keys, qtbot):
    _start()
    w = _button(qtbot, "baro-up-invisible.yaml", visible=True)
    _pulse("TSBTN12")
    assert panel_keys.db.get_item("BARO").value == pytest.approx(29.93)
    # A touch on the button still acts, once.
    qtbot.mouseClick(w._button, Qt.MouseButton.LeftButton)
    assert panel_keys.db.get_item("BARO").value == pytest.approx(29.94)


def test_visible_button_without_a_binding_still_acts_on_its_key(panel_keys, qtbot):
    # An install whose bindings file predates DSP2 keeps today's behaviour:
    # the showing button acts on its key, once per pulse (AER-6675).
    hmi.initialize({"main": {"nodeID": 1}})
    _button(qtbot, "baro-up-invisible.yaml", visible=True)
    _pulse("TSBTN12")
    assert panel_keys.db.get_item("BARO").value == pytest.approx(29.93)


def test_held_key_repeats_like_the_button_and_stops_on_release(panel_keys, qtbot):
    _start()
    headbug = panel_keys.db.get_item("HEADBUG")
    panel_keys.db.set_value("TSBTN131", True)
    assert headbug.value == 91.0          # the press itself
    qtbot.wait(250)                      # inside repeat_delay (300 ms)
    assert headbug.value == 91.0
    qtbot.waitUntil(lambda: headbug.value >= 93.0, timeout=2000)
    panel_keys.db.set_value("TSBTN131", False)
    held = headbug.value
    qtbot.wait(200)
    assert headbug.value == held


def test_bindings_follow_the_display_node_id(panel_keys):
    # A second display (nodeID 2) answers its own keys, not display 1's, so a
    # node-1 panel press does not step BARO once per display.
    _start(node_id=2)
    baro = panel_keys.db.get_item("BARO")
    _pulse("TSBTN11")
    assert baro.value == pytest.approx(29.92)
    _pulse("TSBTN21")
    assert baro.value == pytest.approx(29.91)
    assert data.binds("TSBTN21") and not data.binds("TSBTN11")


def test_a_toggle_on_a_bound_key_switches_the_binding_off(panel_keys, qtbot, caplog):
    # The configurator hands out TSBTN{id}1.. for its own buttons.  A toggle
    # left on holds its key true; when that value arrives from the gateway
    # (a reconnect, or a boot with the toggle on), the baro binding would read
    # it as a press held forever and run BARO down every 100 ms.
    _start()
    parent = QWidget()
    parent.screenName = "PFD"
    parent.parent = mock.Mock()
    parent.parent.nodeID = 1
    w = button.Button(parent, config={"type": "toggle", "text": "LIGHTS",
                                      "dbkey": "TSBTN{id}1"})
    qtbot.addWidget(parent)
    parent.resize(200, 200)
    parent.show()
    w.resize(100, 80)
    w.show()
    qtbot.waitExposed(w)
    assert "TSBTN11 switched off: a toggle button uses it (LIGHTS)" in caplog.text
    assert not data.binds("TSBTN11")
    panel_keys.db.set_value("TSBTN11", True)   # the gateway's value arrives
    assert w._button.isChecked()               # the toggle still follows it
    qtbot.wait(500)
    assert panel_keys.db.get_item("BARO").value == pytest.approx(29.92)
    # The other bindings still act.
    _pulse("TSBTN12")
    assert panel_keys.db.get_item("BARO").value == pytest.approx(29.93)


def test_bound_repeat_button_still_draws_pressed_while_its_key_is_held(panel_keys, qtbot):
    # Before DSP2 a held key pressed the showing button, which drew its
    # pressed look.  The binding now acts; the button must still look the
    # same, without acting a second time.
    _start()
    w = _button(qtbot, "heading-bug-up.yaml", visible=True)
    headbug = panel_keys.db.get_item("HEADBUG")
    rest = w.grab().toImage()
    panel_keys.db.set_value("TSBTN131", True)
    assert w._button.isDown()
    assert w.grab().toImage() != rest
    assert headbug.value == 91.0
    panel_keys.db.set_value("TSBTN131", False)
    assert not w._button.isDown()
    assert w.grab().toImage() == rest
    assert headbug.value == 91.0
