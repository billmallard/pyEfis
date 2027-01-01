#  SPDX-License-Identifier: GPL-2.0-or-later
"""Fly the missed's ALT SEL decision (GOMISS5, billmallard/pyEfis#1158).

The rows are docs/going_missed_spike.md section 6: GM-11 (never while
descending), GM-4 (a pilot-set ALT SEL above the airplane is never changed),
GM-5 (the value said with its source). KTRI RNAV 09: MDA 2120, a climb to
2000, then right direct BOYVA and hold there at 4600.
"""

import pytest

from pyefis.flightplan import missed_altsel as ma
from pyefis.flightplan import model as fp_model

MDA = 2120.0


def _wp(ident, pt="TF", alt=""):
    return fp_model.Waypoint(id=ident, type="fix", lat=36.5, lon=-82.4, pt=pt, alt=alt)


RNAV09_MISSED = [_wp("", pt="CA", alt="+2000"), _wp("BOYVA", pt="DF"),
                 _wp("BOYVA", pt="HM", alt="+4600")]
TARGET = ma.MissedAltitude(4600, "BOYVA")


@pytest.mark.parametrize("packed,alts", [
    ("+4600", [4600]), ("-5000", [5000]), ("@1800", [1800]), ("B2900,4000", [2900, 4000]),
    ("", []), (None, []), ("4600", []), ("+FL", []),
])
def test_coded_altitudes_read_every_packed_form(packed, alts):
    assert ma.coded_altitudes(packed) == alts


def test_the_missed_altitude_is_the_highest_coded_not_the_first():
    # The first climb altitude ends its own leg; loading it would level the
    # airplane at 2000 and need a second press (the spike's m1 flight).
    assert ma.missed_approach_altitude(RNAV09_MISSED) == TARGET


def test_a_leg_that_ends_at_no_fix_names_no_fix():
    assert ma.missed_approach_altitude([_wp("", pt="CA", alt="+3000")]) == ma.MissedAltitude(3000, "")


def test_nothing_coded_is_none():
    assert ma.missed_approach_altitude([_wp("BOYVA", pt="DF")]) is None


# --- GM-11: never while the vertical mode is a descent -----------------------
def test_gm11_vs_minus_700_toward_the_mda_leaves_altsel_at_the_mda():
    """GM-11's test, the display's half: VS -700 toward ALT SEL = MDA,
    pressed at the MAP. ALT SEL is unchanged, so the VS law still captures
    the MDA (the level-off is fix-gateway's half: tests/plugins/guidance/
    test_guidance.py, the VS descent to the MDA)."""
    d = ma.decide(TARGET, MDA, MDA + 150, "VS", -700, -700)
    assert d == ma.DESCENDING
    assert ma.message(d, TARGET, MDA) == "Descending: ALT SEL left at 2120"


@pytest.mark.parametrize("vert,vssel,vs", [
    ("VS", -700, 300),      # the selected rate rules, not a momentary climb
    ("VS", None, 500),      # an unreadable selected rate counts as a descent
    ("GP", 0, 0), ("GS", 0, 0), ("VNAV", 0, 0),
    ("", None, -500),       # hand-flown, descending
    ("IAS", None, -400), ("PIT", None, -400),
    (None, None, -400),     # the mode cannot be read
])
def test_a_descent_never_fills(vert, vssel, vs):
    assert ma.decide(TARGET, MDA, MDA + 100, vert, vssel, vs) == ma.DESCENDING


@pytest.mark.parametrize("vert,vs", [("IAS", 0), ("PIT", 50), ("IAS", -100), (None, 0)])
def test_a_mode_that_captures_altsel_fills_only_in_a_climb(vert, vs):
    """IAS and PIT capture ALT SEL with no rate of their own: level or
    sinking slowly, the MDA is still their floor."""
    d = ma.decide(TARGET, MDA, MDA, vert, None, vs)
    assert d == ma.NOT_CLIMBING
    assert ma.message(d, TARGET, MDA) == "Not climbing: ALT SEL left at 2120"


@pytest.mark.parametrize("vert,vssel,vs", [
    ("ALT", None, -300),    # holding the MDA; a gust is not a descent
    ("LVL", None, -300),
    ("VS", 700, -400),      # the climb just selected, the airplane still sinking
    ("VS", 0, 0),           # VS 0 holds the altitude it started at
    ("IAS", None, 600), ("PIT", None, 600),
    ("", None, 0),          # hand-flown, level at the MDA
    ("", None, 800),
])
def test_level_or_climbing_with_altsel_at_the_airplane_fills(vert, vssel, vs):
    d = ma.decide(TARGET, MDA, MDA, vert, vssel, vs)
    assert d == ma.FILL
    assert ma.message(d, TARGET, MDA) == "ALT SEL 4600: the missed approach altitude at BOYVA"


# --- GM-4: a pilot-set ALT SEL above the airplane is never changed ------------
@pytest.mark.parametrize("altsel", [MDA + 51, 3000.0, 4000.0, 5000.0, 4600.0])
@pytest.mark.parametrize("vert,vssel,vs", [("ALT", None, 0), ("VS", 700, 700), ("", None, 0)])
def test_gm4_a_pilot_set_altsel_above_the_airplane_is_never_changed(altsel, vert, vssel, vs):
    d = ma.decide(TARGET, altsel, MDA, vert, vssel, vs)
    assert d == ma.ABOVE
    assert ma.message(d, TARGET, altsel) == "ALT SEL left at %d: above the airplane" % altsel


@pytest.mark.parametrize("altsel", [MDA - 500, MDA, MDA + 50])
def test_altsel_at_or_below_the_airplane_fills(altsel):
    # Within ABOVE_FT ALT SEL is the altitude the airplane is at (the
    # guidance capture's done window), not one the pilot set for the climb.
    assert ma.decide(TARGET, altsel, MDA, "ALT", None, 0) == ma.FILL


# --- Nothing to decide on ----------------------------------------------------
@pytest.mark.parametrize("target,altsel,alt", [(None, MDA, MDA), (TARGET, None, MDA),
                                               (TARGET, MDA, None)])
def test_no_target_altsel_or_altitude_never_fills(target, altsel, alt):
    assert ma.decide(target, altsel, alt, "ALT", None, 0) == ma.NO_ALTITUDE


@pytest.mark.parametrize("vert", ["", "IAS", "PIT", None])
def test_judged_by_the_airplane_with_no_vs_reading_never_fills(vert):
    d = ma.decide(TARGET, MDA, MDA, vert, None, None)
    assert d == ma.NO_VS
    assert ma.message(d, TARGET, MDA) == "No vertical speed: ALT SEL left at 2120"


@pytest.mark.parametrize("vert,vssel", [("ALT", None), ("VS", 700)])
def test_a_mode_with_its_own_direction_needs_no_vs_reading(vert, vssel):
    assert ma.decide(TARGET, MDA, MDA, vert, vssel, None) == ma.FILL


def test_no_altitude_reading_says_so_and_nothing_coded_says_nothing():
    assert ma.message(ma.NO_ALTITUDE, TARGET, MDA) == "No altitude reading: ALT SEL left at 2120"
    assert ma.message(ma.NO_ALTITUDE, None, MDA) == ""
    assert ma.message(ma.NO_ALTITUDE, TARGET, None) == ""


# --- GM-5: the value said with its source -------------------------------------
def test_gm5_the_fill_says_the_value_and_where_it_came_from():
    assert ma.message(ma.FILL, TARGET, MDA) == "ALT SEL 4600: the missed approach altitude at BOYVA"
    assert (ma.message(ma.FILL, ma.MissedAltitude(3000, ""), MDA)
            == "ALT SEL 3000: the missed approach altitude")


@pytest.mark.parametrize("turn,line", [
    ("R", "Fly the missed: right turn, ALT SEL 4600"),
    ("L", "Fly the missed: left turn, ALT SEL 4600"),
    ("", "Fly the missed: straight ahead, ALT SEL 4600"),
    (None, "Fly the missed: ALT SEL 4600"),
])
def test_strip_words(turn, line):
    assert ma.strip_words(turn, TARGET) == line
