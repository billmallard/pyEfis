#  SPDX-License-Identifier: GPL-2.0-or-later
"""The `leg_line` widget on a real FIX database (GOMISS4, billmallard/
pyEfis#1157): the route written slot by slot as the editor writes it, the
engine's keys as the engine writes them, and what the line then says.

GOMISS1 hazard GM-1 (docs/going_missed_spike.md section 6): the line must
never show a leg the engine is not flying. Its tests here: a changed slot
table changes the line; a refused commit (FPLLDSEQ behind FPLSEQ) blanks it;
an old or bad key it was read from greys it; a failed one is a red XXX."""

import pytest
from PyQt6.QtGui import QColor, QImage

from pyefis.flightplan import fixbridge, vocab
from pyefis.instruments import leg_line
from pyefis.instruments.leg_line import wording
from pyefis.screens import screenbuilder_factory as factory

_WIDE = {"float": (-1e9, 1e9), "int": (-1_000_000, 1_000_000),
         "bool": (None, None), "str": (None, None)}
_ENGINE = {
    "FPLSTATE": "int", "FPLACTLEG": "int", "FPLPHASE": "str", "FPLAPR": "int",
    "FPLINTEG": "bool", "CDISCALE": "float", "FPLCRS": "float", "FPLXTK": "float",
    "FPLCDI": "float", "FPLTF": "int", "FPLFRLAT": "float", "FPLFRLON": "float",
    "WPNAME": "str", "WPLAT": "float", "WPLON": "float", "WPFROM": "str",
    "WPNEXT": "str", "WPDIS": "float", "WPETE": "int", "FPLREMDIS": "float",
    "FPLREMETE": "int", "FPLALERT": "bool", "GPSSRC": "int",
    "FPLACTSEG": "int", "FPLSEGREM": "float",
    "FPLSUSPMAP": "int", "FPLLDSEQ": "int", "FPLTURN": "str", "FPLMSG": "str",
}
_BLANK = {"int": 0, "float": 0.0, "bool": False, "str": ""}

MISSED = "MISSED: 096° TO 2000 FT > RIGHT TURN DIRECT BOYVA > HOLD, 4600 FT"


def _define(fix, key, dtype, value):
    mn, mx = _WIDE[dtype]
    fix.db.define_item(key, key, dtype, mn, mx, "", 0, "")
    fix.db.set_value(key, value)
    item = fix.db.get_item(key)
    item.old = item.bad = item.fail = False


@pytest.fixture
def bus(fix):
    for key, dtype, blank in fixbridge.route_key_specs():
        _define(fix, key, dtype, blank)
    for key, dtype in _ENGINE.items():
        _define(fix, key, dtype, _BLANK[dtype])
    return fix


# KTRI RNAV (GPS) RWY 9 as the bench's pack codes it (GOMISS1 section 1.1).
KTRI09 = [("ZUNAK", "IF", 0.0, "", ""), ("VEXOX", "TF", 0.0, "", ""),
          ("RW09", "TF", 0.0, "", ""), ("", "CA", 96.0, "+2000", ""),
          ("BOYVA", "DF", 0.0, "+4600", "R"), ("BOYVA", "HM", 276.0, "", "R")]
SEGMENTS = [(vocab.SEGMENT_KINDS.index("approach"), "R09", 1, 3),
            (vocab.SEGMENT_KINDS.index("missed"), "R09", 4, 6)]


def commit(fix, legs=KTRI09, segments=SEGMENTS, seq=None, loaded=True):
    """Write the route as the editor does (slots, FPLCOUNT, the segment
    table, FPLSEQ last) and, with *loaded*, the engine's FPLLDSEQ answer."""
    for n, (ident, pt, crs, alt, turn) in enumerate(legs, 1):
        for name, value in (("ID", ident), ("PT", pt), ("CRS", crs), ("ALT", alt),
                            ("TURN", turn)):
            fix.db.set_value("FPL%d%s" % (n, name), value)
    fix.db.set_value("FPLCOUNT", len(legs))
    for k, (kind, ident, first, last) in enumerate(segments, 1):
        for name, value in (("KIND", kind), ("ID", ident), ("FIRST", first), ("LAST", last)):
            fix.db.set_value("FPLS%d%s" % (k, name), value)
    fix.db.set_value("FPLSEGCNT", len(segments))
    seq = seq if seq is not None else fix.db.get_item("FPLSEQ").value + 1
    fix.db.set_value("FPLSEQ", seq)
    if loaded:
        fix.db.set_value("FPLLDSEQ", seq)
    return seq


def engine(fix, **values):
    for key, value in values.items():
        fix.db.set_value(key, value)


@pytest.fixture
def line(qtbot, bus):
    widget = leg_line.LegLine()
    qtbot.addWidget(widget)
    widget.resize(690, 40)
    return widget


def said(widget, form=wording.LONG):
    ln, state = widget.model(form)
    return ln.now, ln.then, state


def test_no_plan_says_nothing(line):
    assert line.available
    assert said(line) == ("", "", "ok")


def test_on_final(line, bus):
    commit(bus)
    engine(bus, FPLSTATE=1, FPLACTLEG=3)
    assert said(line) == ("TO RW09", MISSED, "ok")


def test_at_the_map_then_flying_the_missed(line, bus):
    commit(bus)
    engine(bus, FPLSTATE=3, FPLACTLEG=3, FPLSUSPMAP=1, FPLCRS=96.2)
    assert said(line) == ("STRAIGHT AHEAD 096°", MISSED, "ok")
    engine(bus, FPLSUSPMAP=0, FPLSTATE=1, FPLACTLEG=5, FPLTURN="R")
    assert said(line) == ("RIGHT TURN DIRECT BOYVA",
                          "then HOLD AT BOYVA, RIGHT TURNS, 4600 FT", "ok")


def test_a_changed_slot_table_changes_the_line(line, bus):
    """GM-1: the words come from the slots on the bus, read again on every
    commit, never from a copy of the route the line made earlier."""
    commit(bus)
    engine(bus, FPLSTATE=1, FPLACTLEG=4)
    assert said(line)[:2] == ("096° TO 2000 FT", "then RIGHT TURN DIRECT BOYVA, 4600 FT")
    legs = list(KTRI09)
    legs[3] = ("", "CA", 91.0, "+2500", "")
    legs[4] = ("BOYVA", "DF", 0.0, "+4600", "L")
    commit(bus, legs)
    assert said(line)[:2] == ("091° TO 2500 FT", "then LEFT TURN DIRECT BOYVA, 4600 FT")
    legs[3] = ("", "VA", 91.0, "+2500", "")
    commit(bus, legs)
    assert said(line)[0] == "HDG 091° TO 2500 FT"


def test_a_refused_commit_blanks_the_line(line, bus):
    """The slots on the bus are not the route the engine flies while
    FPLLDSEQ is behind FPLSEQ (PA8)."""
    seq = commit(bus)
    engine(bus, FPLSTATE=1, FPLACTLEG=4)
    assert said(line)[0] == "096° TO 2000 FT"
    commit(bus, seq=seq + 1, loaded=False)
    assert said(line) == ("", "", "ok")
    bus.db.set_value("FPLLDSEQ", seq + 1)
    assert said(line)[0] == "096° TO 2000 FT"


@pytest.mark.parametrize("flag", ["old", "bad"])
@pytest.mark.parametrize("key", ["FPLSTATE", "FPLACTLEG", "FPL4PT", "FPL5TURN", "FPL6ID"])
def test_an_old_or_bad_key_it_was_read_from_greys_it(line, bus, key, flag):
    commit(bus)
    engine(bus, FPLSTATE=1, FPLACTLEG=4)
    setattr(bus.db.get_item(key), flag, True)
    assert said(line)[2] == "stale"


def test_a_key_it_was_not_read_from_does_not_grey_it(line, bus):
    commit(bus)
    engine(bus, FPLSTATE=1, FPLACTLEG=4)
    bus.db.get_item("FPL1ID").bad = True       # behind the active leg
    bus.db.get_item("FPLCRS").bad = True       # not used on a CA leg
    assert said(line)[2] == "ok"


def test_the_turn_key_greys_only_a_df(line, bus):
    commit(bus)
    engine(bus, FPLSTATE=1, FPLACTLEG=5, FPLTURN="R")
    bus.db.get_item("FPLTURN").old = True
    assert said(line)[2] == "stale"
    engine(bus, FPLACTLEG=6)
    assert said(line)[2] == "ok"


@pytest.mark.parametrize("key", ["FPLSTATE", "FPLACTLEG", "FPL4ALT"])
def test_a_failed_key_is_a_red_xxx(line, bus, key):
    commit(bus)
    engine(bus, FPLSTATE=1, FPLACTLEG=4)
    bus.db.get_item(key).fail = True
    assert said(line) == (leg_line.FAIL_TEXT, "", "fail")


def test_a_nan_course_is_a_failed_course(line, bus):
    commit(bus)
    engine(bus, FPLSTATE=3, FPLACTLEG=3, FPLSUSPMAP=1, FPLCRS=float("nan"))
    assert said(line)[2] == "fail"


def test_a_gateway_without_flight_plan_keys_leaves_it_blank(qtbot, fix):
    widget = leg_line.LegLine()
    qtbot.addWidget(widget)
    assert not widget.available
    assert said(widget) == ("", "", "ok")
    widget.resize(400, 30)
    widget.render(QImage(widget.size(), QImage.Format.Format_ARGB32))


def test_a_write_repaints(line, bus, qtbot, monkeypatch):
    calls = []
    monkeypatch.setattr(line, "update", lambda *a: calls.append(1))
    engine(bus, FPLACTLEG=2)
    assert calls
    calls.clear()
    bus.db.set_value("WPDIS", 3.0)              # a readout it does not show
    assert not calls


# KHKY ILS RWY 24's missed (cycle 2613): CA 241 +1700, VI 340 R, CF BZM 094,
# HM BZM (MISSHDG2, billmallard/pyEfis#1219).
KHKY24 = [("RW24", "CF", 241.0, "", ""), ("", "CA", 241.4, "+1700", ""),
          ("", "VI", 340.0, "", "R"), ("BZM", "CF", 94.0, "+4000", "R"),
          ("BZM", "HM", 183.0, "+4000", "L")]
KHKY_SEGMENTS = [(vocab.SEGMENT_KINDS.index("approach"), "I24", 1, 1),
                 (vocab.SEGMENT_KINDS.index("missed"), "I24", 2, 5)]


def test_the_heading_leg_is_read_off_the_engines_phase_turn_and_verdict(line, bus):
    commit(bus, KHKY24, KHKY_SEGMENTS)
    engine(bus, FPLSTATE=1, FPLACTLEG=3, FPLPHASE="HEADING", FPLCRS=340.0, FPLTURN="")
    assert said(line) == ("HEADING 340°, THEN JOIN 094° TO BZM",
                          "then HOLD AT BZM, LEFT TURNS, 4000 FT", "ok")
    # A turn owed the long way is the engine's word.
    engine(bus, FPLTURN="R")
    assert said(line)[0] == "RIGHT TURN HEADING 340°, THEN JOIN 094° TO BZM"
    # FPLTURN old greys it: the turn word came from it.
    bus.db.get_item("FPLTURN").old = True
    assert said(line)[2] == "stale"
    bus.db.get_item("FPLTURN").old = False
    # The engine's verdict: it will not meet the course, and the leg is vectors.
    engine(bus, FPLSTATE=3, FPLPHASE="VECTORS", FPLMSG="HDG 340 NO INTERCEPT BZM: PAST FIX")
    assert said(line)[0] == "HEADING 340° WILL NOT JOIN 094° TO BZM: MEETS IT PAST BZM"


def test_a_phase_or_verdict_write_repaints_the_line(line, bus, monkeypatch):
    commit(bus, KHKY24, KHKY_SEGMENTS)
    calls = []
    monkeypatch.setattr(line, "update", lambda *a: calls.append(1))
    bus.db.set_value("FPLMSG", "HDG 340 NO INTERCEPT BZM: PAST FIX")
    assert calls
    calls.clear()
    bus.db.set_value("FPLPHASE", "HEADING")
    assert calls


# -- fit --------------------------------------------------------------------
def _layout(widget, w, h):
    image = QImage(int(w), int(h), QImage.Format.Format_ARGB32)
    return widget.layout(image, w, h)


def test_long_words_at_the_bench_pfds_width(line, bus):
    """The Beelink PFD's strip: 72 of 200 columns at 1920 px, 4 of 110 rows
    at 1080 px (691 x 39). The approach line is the longest the line says."""
    commit(bus)
    engine(bus, FPLSTATE=1, FPLACTLEG=5, FPLTURN="R")
    px, now, then, state = _layout(line, 691, 39)
    assert (now, then) == ("RIGHT TURN DIRECT BOYVA", "then HOLD AT BOYVA, RIGHT TURNS, 4600 FT")


def test_narrow_goes_short_then_smaller_then_cuts_what_is_next(line, bus):
    commit(bus)
    engine(bus, FPLSTATE=1, FPLACTLEG=3)
    full = _layout(line, 2000, 39)
    assert full[1:3] == ("TO RW09", MISSED)
    px, now, then, _ = _layout(line, 300, 39)
    assert now == "TO RW09"
    assert then.endswith("…") and then != MISSED
    assert px >= full[0] * leg_line._MIN_SHRINK - 1


def test_the_leg_is_never_cut(line, bus):
    commit(bus)
    engine(bus, FPLSTATE=1, FPLACTLEG=5, FPLTURN="R")
    px, now, then, _ = _layout(line, 120, 39)
    assert now == "R TURN DIRECT BOYVA" and then == ""


def test_show_next_off_draws_the_leg_alone(line, bus):
    commit(bus)
    engine(bus, FPLSTATE=1, FPLACTLEG=3)
    line.show_next = False
    assert _layout(line, 691, 39)[1:3] == ("TO RW09", "")


def test_it_paints_the_leg_in_the_active_colour(line, bus):
    commit(bus)
    engine(bus, FPLSTATE=1, FPLACTLEG=5, FPLTURN="R")
    image = QImage(line.size(), QImage.Format.Format_ARGB32)
    image.fill(0)
    line.render(image)
    colours = {image.pixelColor(x, y).name() for x in range(0, 200) for y in range(40)}
    assert "#ff00ff" in colours


def test_the_record_builds_the_widget(qtbot, bus):
    spec = factory.REGISTRY["leg_line"]
    widget = spec.builder(None, {})
    qtbot.addWidget(widget)
    assert isinstance(widget, leg_line.LegLine)
    for prop in spec.properties:
        assert getattr(widget, prop.name) == prop.default
