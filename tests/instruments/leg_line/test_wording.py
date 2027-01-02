#  SPDX-License-Identifier: GPL-2.0-or-later
"""The leg line's words (GOMISS4, billmallard/pyEfis#1157): one test per path
terminator the engine flies, in the long and the short form, and the line as
a whole for the moments GOMISS1 flew (docs/going_missed_spike.md section 3).

Each expected string is a row of docs/leg_line_widget_spec.md section 3."""

import pytest

from pyefis.flightplan.fixbridge import RouteBlock, RouteSegment, RouteSlot
from pyefis.instruments.leg_line import wording
from pyefis.instruments.leg_line.wording import LONG, SHORT


def slot(pt, id="", crs=0.0, alt="", turn="", dst=0.0):
    return RouteSlot(id=id, lat=0.0, lon=0.0, type="fix", role="none", pt=pt,
                     crs=crs, alt=alt, turn=turn, dst=dst)


# (slot, turn passed in, long words, short words)
ROWS = {
    "IF": (slot("IF", "ZUNAK"), None, "TO ZUNAK", "TO ZUNAK"),
    "TF": (slot("TF", "GVO"), None, "TO GVO", "TO GVO"),
    "CF": (slot("CF", "RW09", crs=96.0), None, "096° TO RW09", "096° TO RW09"),
    "DF": (slot("DF", "BOYVA", turn="R"), "R",
           "RIGHT TURN DIRECT BOYVA", "R TURN DIRECT BOYVA"),
    "CA": (slot("CA", crs=96.0, alt="+2000"), None, "096° TO 2000 FT", "096° TO 2000 FT"),
    "FA": (slot("FA", "GVO", crs=270.0, alt="+3000"), None,
           "270° FROM GVO TO 3000 FT", "270° FROM GVO TO 3000 FT"),
    "VA": (slot("VA", crs=275.0, alt="+1500"), None, "HDG 275° TO 1500 FT",
           "HDG 275° TO 1500 FT"),
    "VM": (slot("VM", crs=180.0), None, "HDG 180° TO VECTORS", "HDG 180° TO VECTORS"),
    "VI": (slot("VI", crs=45.0), None, "HDG 045° TO INTERCEPT", "HDG 045° TO INTERCEPT"),
    "FM": (slot("FM", "GVO", crs=330.0), None, "330° FROM GVO TO VECTORS",
           "330° FROM GVO TO VECTORS"),
    "RF": (slot("RF", "ZOBUM", turn="L"), None, "LEFT ARC TO ZOBUM", "L ARC TO ZOBUM"),
    "AF": (slot("AF", "ZOBUM", turn="R"), None, "RIGHT DME ARC TO ZOBUM",
           "R DME ARC TO ZOBUM"),
    "HM": (slot("HM", "BOYVA", crs=276.0, turn="R"), None,
           "HOLD AT BOYVA, RIGHT TURNS", "HOLD AT BOYVA, R TURNS"),
    "HF": (slot("HF", "ZUNAK", crs=96.0, turn="L"), None,
           "HOLD ONCE AT ZUNAK, LEFT TURNS", "HOLD ONCE AT ZUNAK, L TURNS"),
    "HA": (slot("HA", "BOYVA", crs=276.0, alt="+6000", turn="R"), None,
           "HOLD AT BOYVA TO 6000 FT, RIGHT TURNS", "HOLD AT BOYVA TO 6000 FT, R TURNS"),
    "PI": (slot("PI", "ZUNAK", crs=96.0, turn="L"), None,
           "PROC TURN AT ZUNAK, 096° OUTBOUND, THEN LEFT", "PROC TURN ZUNAK, 096° OUT, THEN L"),
}


def test_every_row_has_a_test():
    assert set(ROWS) == set(wording.WORDING)


@pytest.mark.parametrize("pt", sorted(ROWS))
def test_path_terminator_words(pt):
    s, turn, long_words, short_words = ROWS[pt]
    assert wording.leg_words(s, LONG, turn) == long_words
    assert wording.leg_words(s, SHORT, turn) == short_words


def test_short_form_is_never_longer():
    for s, turn, _, _ in ROWS.values():
        assert len(wording.leg_words(s, SHORT, turn)) <= len(wording.leg_words(s, LONG, turn))


def test_df_with_no_turn_or_either_way_is_plain_direct():
    for turn in (None, "", "E"):
        assert wording.leg_words(slot("DF", "BOYVA"), LONG, turn) == "DIRECT BOYVA"


def test_north_is_360_and_every_altitude_says_ft():
    assert wording.leg_words(slot("CF", "X", crs=0.0)) == "360° TO X"
    assert wording.leg_words(slot("CA", crs=359.6, alt="+500")) == "360° TO 500 FT"


@pytest.mark.parametrize("packed, feet", [
    ("+2000", 2000), ("-2000", 2000), ("@2000", 2000), ("B2900,4000", 2900),
    ("", None), ("X12", None), ("+abc", None)])
def test_end_altitude_reads_as_the_engine_does(packed, feet):
    # The engine ends a CA/FA/HA on the floor of a window (CALEG1).
    assert wording.end_altitude(packed) == feet


def test_an_altitude_leg_with_no_altitude_says_so():
    assert wording.leg_words(slot("CA", crs=96.0)) == "096° TO --- FT"


def test_a_path_terminator_with_no_row_is_named_as_coded():
    assert wording.leg_words(slot("FC", "GVO")) == "FC LEG TO GVO"
    assert wording.leg_words(slot("VD")) == "VD LEG"


# -- the line, at KTRI RNAV (GPS) RWY 9 (GOMISS1 m1) -------------------------
def ktri09():
    """KTRI RNAV 09 as the bench's pack codes it: ...FAF, MAP, then the
    missed CA 096 +2000, DF BOYVA +4600 turn R, HM BOYVA."""
    wps = [slot("IF", "ZUNAK"), slot("TF", "VEXOX"), slot("TF", "RW09"),
           slot("CA", crs=96.0, alt="+2000"),
           slot("DF", "BOYVA", alt="+4600", turn="R"),
           slot("HM", "BOYVA", crs=276.0, turn="R", dst=4.0)]
    segs = [RouteSegment("approach", "R09", "ZUNAK", "", 1, 3),
            RouteSegment("missed", "R09", "", "", 4, 6)]
    return RouteBlock(name="KTRI", seq=7, waypoints=wps, segments=segs)


def eng(state=1, act=1, **kw):
    values = {"FPLSTATE": state, "FPLACTLEG": act}
    values.update(kw)
    return values


MISSED = "MISSED: 096° TO 2000 FT > RIGHT TURN DIRECT BOYVA > HOLD, 4600 FT"


def test_on_final_the_missed_is_in_one_line():
    assert tuple(wording.line(ktri09(), eng(act=3))) == ("TO RW09", MISSED)


def test_on_final_short_form_shortens_the_missed_too():
    _, then = wording.line(ktri09(), eng(act=3), SHORT)
    assert then == "MISSED: 096° TO 2000 FT > R TURN DIRECT BOYVA > HOLD, 4600 FT"


def test_at_the_map_suspend_it_says_straight_ahead_on_the_engines_course():
    line = wording.line(ktri09(), eng(state=3, act=3, FPLSUSPMAP=1, FPLCRS=96.0))
    assert tuple(line) == ("STRAIGHT AHEAD 096°", MISSED)
    assert "FPLCRS" in line.keys and "FPLSUSPMAP" in line.keys


def test_a_pilot_suspend_keeps_the_leg():
    line = wording.line(ktri09(), eng(state=3, act=3, FPLSUSPMAP=0, FPLCRS=96.0))
    assert line.now == "TO RW09"


def test_an_older_gateway_without_fplsuspmap_keeps_the_leg():
    assert wording.line(ktri09(), eng(state=3, act=3, FPLCRS=96.0)).now == "TO RW09"


def test_flying_the_missed_from_below_the_climb_altitude():
    assert tuple(wording.line(ktri09(), eng(act=4))) == (
        "096° TO 2000 FT", "then RIGHT TURN DIRECT BOYVA, 4600 FT")


def test_the_turn_word_on_the_active_df_is_the_engines():
    # m1: the climb leg ended at once and the turn is being flown.
    assert tuple(wording.line(ktri09(), eng(act=5, FPLTURN="R"))) == (
        "RIGHT TURN DIRECT BOYVA", "then HOLD AT BOYVA, RIGHT TURNS, 4600 FT")
    # The turn done (or not flown, after a direct-to): direct, no turn.
    assert wording.line(ktri09(), eng(act=5, FPLTURN="")).now == "DIRECT BOYVA"
    # An older gateway with no FPLTURN: no turn word, never one from the slot.
    assert wording.line(ktri09(), eng(act=5)).now == "DIRECT BOYVA"


def test_in_the_hold_at_the_end_nothing_comes_next():
    assert tuple(wording.line(ktri09(), eng(act=6))) == ("HOLD AT BOYVA, RIGHT TURNS", "")


def test_direct_to_names_the_engines_fix():
    assert tuple(wording.line(ktri09(), eng(state=2, act=2, WPNAME="VEXOX"))) == (
        "DIRECT VEXOX", MISSED)
    assert tuple(wording.line(None, eng(state=2, act=0, WPNAME="KTRI"))) == ("DIRECT KTRI", "")


def test_obs():
    assert tuple(wording.line(ktri09(), eng(state=4, act=2, FPLCRS=91.0, WPNAME="VEXOX"))) == (
        "OBS 091° TO VEXOX", "")


@pytest.mark.parametrize("state", [0, None, 9])
def test_no_active_leg_says_nothing(state):
    assert tuple(wording.line(ktri09(), eng(state=state, act=3))) == ("", "")


def test_an_active_leg_outside_the_plan_says_nothing():
    assert tuple(wording.line(ktri09(), eng(act=7))) == ("", "")
    assert tuple(wording.line(ktri09(), eng(act=0))) == ("", "")


def test_enroute_it_is_the_next_leg():
    wps = [slot("TF", "KSBA"), slot("TF", "GVO"), slot("TF", "RZS")]
    route = RouteBlock(name="", seq=1, waypoints=wps,
                       segments=[RouteSegment("waypoint", "", "", "", n, n) for n in (1, 2, 3)])
    assert tuple(wording.line(route, eng(act=2))) == ("TO GVO", "then TO RZS")


def test_an_approach_with_no_missed_shows_the_next_leg():
    route = ktri09()
    route.segments = route.segments[:1]
    route.waypoints = route.waypoints[:3]
    assert tuple(wording.line(route, eng(act=2))) == ("TO VEXOX", "then TO RW09")


def test_a_straight_missed_ktri05():
    """KTRI RNAV 05: CA 049 +1698, DF BUYBA, HM BUYBA, climb to 5200."""
    wps = [slot("TF", "RW05"), slot("CA", crs=49.0, alt="+1698"),
           slot("DF", "BUYBA", alt="+5200"), slot("HM", "BUYBA", crs=229.0, turn="L")]
    route = RouteBlock(name="", seq=1, waypoints=wps,
                       segments=[RouteSegment("approach", "R05", "", "", 1, 1),
                                 RouteSegment("missed", "R05", "", "", 2, 4)])
    assert wording.line(route, eng(act=1)).then == (
        "MISSED: 049° TO 1698 FT > DIRECT BUYBA > HOLD, 5200 FT")


def test_the_line_names_the_slots_it_was_read_from():
    line = wording.line(ktri09(), eng(act=5, FPLTURN="R"))
    assert set(line.slots) == {4, 5, 6} and "FPLTURN" in line.keys
    assert wording.line(ktri09(), eng(act=3)).slots == (3, 4, 5, 6)


# -- a heading to join the next course (MISSHDG2, billmallard/pyEfis#1219) ---
def khky24():
    """KHKY ILS RWY 24's missed as cycle 2613 codes it (fix-gateway's encoder,
    tests/flightplan/fixtures/heading_legs.json): CA 241 +1700, VI 340 turn
    R, CF BZM 094 turn R +4000, HM BZM 183 left turns +4000."""
    wps = [slot("CF", "RW24", crs=241.0), slot("CA", crs=241.4, alt="+1700"),
           slot("VI", crs=340.0, turn="R"), slot("CF", "BZM", crs=94.0, alt="+4000", turn="R"),
           slot("HM", "BZM", crs=183.0, alt="+4000", turn="L", dst=1.5)]
    segs = [RouteSegment("approach", "I24", "", "", 1, 1),
            RouteSegment("missed", "I24", "", "", 2, 5)]
    return RouteBlock(name="KHKY", seq=3, waypoints=wps, segments=segs)


def khsa18():
    """KHSA ILS RWY 18, the left-turn missed (the same fixture): CA 182 +700,
    VI 010 turn L, CF STENN 256.7 turn L +2000, HM STENN 182 right turns."""
    wps = [slot("CF", "RW18", crs=182.0), slot("CA", crs=182.2, alt="+700"),
           slot("VI", crs=10.0, turn="L"), slot("CF", "STENN", crs=256.7, alt="+2000", turn="L"),
           slot("HM", "STENN", crs=182.2, alt="+2000", turn="R", dst=1.5)]
    segs = [RouteSegment("approach", "I18", "", "", 1, 1),
            RouteSegment("missed", "I18", "", "", 2, 5)]
    return RouteBlock(name="KHSA", seq=4, waypoints=wps, segments=segs)


KHKY_MISSED = ("MISSED: 241° TO 1700 FT > RIGHT TURN HEADING 340°, THEN JOIN 094° TO BZM"
               " > HOLD, 4000 FT")


def test_khky_on_final_the_missed_reads_the_heading_and_the_join():
    assert tuple(wording.line(khky24(), eng(act=1))) == ("241° TO RW24", KHKY_MISSED)
    assert wording.line(khky24(), eng(act=1), SHORT).then == (
        "MISSED: 241° TO 1700 FT > R TURN HDG 340°, JOIN 094° TO BZM > HOLD, 4000 FT")


def test_khky_in_the_climb_the_heading_and_join_come_next():
    line = wording.line(khky24(), eng(act=2))
    assert tuple(line) == ("241° TO 1700 FT",
                           "then RIGHT TURN HEADING 340°, THEN JOIN 094° TO BZM, 4000 FT")
    assert {3, 4} <= set(line.slots)


def test_khky_on_the_340_leg_the_turn_word_is_the_engines():
    # 241 to 340 right is the short way: the engine owes no turn the long way
    # and writes FPLTURN "" from the start (MISSHDG1's k1 flight logged it so),
    # so the line names no turn while the airplane turns right to 340.
    heading = eng(act=3, FPLPHASE="HEADING", FPLTURN="", FPLCRS=340.0)
    line = wording.line(khky24(), heading)
    assert tuple(line) == ("HEADING 340°, THEN JOIN 094° TO BZM",
                           "then HOLD AT BZM, LEFT TURNS, 4000 FT")
    assert "FPLPHASE" in line.keys and "FPLTURN" in line.keys
    assert set(line.slots) == {2, 3, 4, 5}
    assert wording.line(khky24(), heading, SHORT).now == "HDG 340°, JOIN 094° TO BZM"
    # Were the turn owed the long way, the engine's word would show.
    heading["FPLTURN"] = "R"
    assert wording.line(khky24(), heading).now == "RIGHT TURN HEADING 340°, THEN JOIN 094° TO BZM"


def test_khky_at_the_join_the_course_leg_is_worded_as_any_cf():
    assert tuple(wording.line(khky24(), eng(act=4))) == (
        "094° TO BZM", "then HOLD AT BZM, LEFT TURNS, 4000 FT")


def test_khsa_the_left_turn_missed():
    # 182 to 010 left is 172 deg the coded way, past 150: the engine owes the
    # turn on FPLTURN until the short way is the coded way.
    assert wording.line(khsa18(), eng(act=1)).then == (
        "MISSED: 182° TO 700 FT > LEFT TURN HEADING 010°, THEN JOIN 257° TO STENN"
        " > HOLD, 2000 FT")
    line = wording.line(khsa18(), eng(act=3, FPLPHASE="HEADING", FPLTURN="L"))
    assert tuple(line) == ("LEFT TURN HEADING 010°, THEN JOIN 257° TO STENN",
                           "then HOLD AT STENN, RIGHT TURNS, 2000 FT")
    assert wording.line(khsa18(), eng(act=3, FPLPHASE="HEADING", FPLTURN="L"), SHORT).now == (
        "L TURN HDG 010°, JOIN 257° TO STENN")
    assert wording.line(khsa18(), eng(act=3, FPLPHASE="HEADING", FPLTURN="")).now == (
        "HEADING 010°, THEN JOIN 257° TO STENN")


@pytest.mark.parametrize("why, long_words, short_words", [
    ("PAST FIX", "HEADING 010° WILL NOT JOIN 257° TO STENN: MEETS IT PAST STENN",
     "HDG 010° NO JOIN 257° TO STENN: PAST STENN"),
    ("DIVERGING", "HEADING 010° WILL NOT JOIN 257° TO STENN: NOT CLOSING",
     "HDG 010° NO JOIN 257° TO STENN: NOT CLOSING"),
    ("TOO WIDE", "HEADING 010° WILL NOT JOIN 257° TO STENN: INTERCEPT TOO WIDE",
     "HDG 010° NO JOIN 257° TO STENN: TOO WIDE"),
    ("WRONG TURN", "HEADING 010° WILL NOT JOIN 257° TO STENN: WRONG WAY TO JOIN",
     "HDG 010° NO JOIN 257° TO STENN: WRONG WAY"),
    # An engine newer than this display: its reason as it came.
    ("LOW FUEL", "HEADING 010° WILL NOT JOIN 257° TO STENN: LOW FUEL",
     "HDG 010° NO JOIN 257° TO STENN: LOW FUEL"),
])
def test_the_engines_no_intercept_verdict_in_words(why, long_words, short_words):
    # KHSA at 80 kt in 25 kt from the east (fix-gateway MISSHDG1's matrix).
    e = eng(state=3, act=3, FPLPHASE="VECTORS", FPLMSG="HDG 010 NO INTERCEPT STENN: " + why)
    line = wording.line(khsa18(), e)
    assert line.now == long_words and "FPLMSG" in line.keys
    assert wording.line(khsa18(), e, SHORT).now == short_words


def test_a_verdict_from_another_leg_is_not_read():
    for msg in ("HDG 340 NO INTERCEPT BZM: PAST FIX", "HDG 020 NO INTERCEPT STENN: PAST FIX",
                "SEQ ALT -> SLOT2", ""):
        e = eng(state=3, act=3, FPLPHASE="VECTORS", FPLMSG=msg)
        line = wording.line(khsa18(), e)
        assert line.now == "HEADING 010°, THEN JOIN 257° TO STENN"
        assert "FPLMSG" not in line.keys


def test_an_older_gateway_without_heading_reads_the_join_with_no_turn():
    # No FPLPHASE HEADING (a gateway before MISSHDG1): the words, no turn word.
    assert wording.line(khky24(), eng(state=3, act=3, FPLPHASE="VECTORS")).now == (
        "HEADING 340°, THEN JOIN 094° TO BZM")


def test_a_vi_outside_a_missed_or_not_before_a_cf_keeps_its_row():
    route = khky24()
    route.segments = [RouteSegment("approach", "I24", "", "", 1, 5)]
    assert wording.line(route, eng(act=3, FPLPHASE="VECTORS")).now == "HDG 340° TO INTERCEPT"
    route = khky24()
    route.waypoints[3] = slot("DF", "BZM", turn="R")
    assert wording.line(route, eng(act=3)).now == "HDG 340° TO INTERCEPT"


def test_vm_and_fm_in_the_missed_read_as_before():
    wps = [slot("TF", "RW24"), slot("CA", crs=241.0, alt="+1700"),
           slot("VM", crs=340.0, turn="R"), slot("FM", "BZM", crs=94.0)]
    route = RouteBlock(name="", seq=1, waypoints=wps,
                       segments=[RouteSegment("approach", "I24", "", "", 1, 1),
                                 RouteSegment("missed", "I24", "", "", 2, 4)])
    assert wording.line(route, eng(act=1)).then == (
        "MISSED: 241° TO 1700 FT > HDG 340° TO VECTORS > 094° FROM BZM TO VECTORS, 1700 FT")
    e = eng(state=3, act=3, FPLPHASE="VECTORS", FPLTURN="R")
    assert tuple(wording.line(route, e)) == ("HDG 340° TO VECTORS",
                                             "then 094° FROM BZM TO VECTORS, 1700 FT")
    assert wording.line(route, eng(state=3, act=4, FPLPHASE="VECTORS")).now == (
        "094° FROM BZM TO VECTORS")


def test_an_active_va_flown_as_a_heading_takes_the_engines_turn():
    wps = [slot("TF", "RW24"), slot("VA", crs=340.0, alt="+1700", turn="R"),
           slot("CF", "BZM", crs=94.0, alt="+3000")]
    route = RouteBlock(name="", seq=1, waypoints=wps,
                       segments=[RouteSegment("approach", "I24", "", "", 1, 1),
                                 RouteSegment("missed", "I24", "", "", 2, 3)])
    assert wording.line(route, eng(act=2, FPLPHASE="HEADING", FPLTURN="R")).now == (
        "RIGHT TURN HDG 340° TO 1700 FT")
    assert wording.line(route, eng(act=2, FPLPHASE="HEADING", FPLTURN="")).now == (
        "HDG 340° TO 1700 FT")
    # VECTORS (not flown): never a turn word.
    assert wording.line(route, eng(state=3, act=2, FPLPHASE="VECTORS", FPLTURN="R")).now == (
        "HDG 340° TO 1700 FT")
