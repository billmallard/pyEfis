#  SPDX-License-Identifier: GPL-2.0-or-later
"""Tests for pyefis.flightplan.airways -- PA2 (billmallard/pyEfis#235,
AER-1601).

Builds a fixture ``procedures.pack`` sqlite in-test, matching PA1's schema
(makerplane-data ``packtools/build/procedures.py``) byte-for-byte: the
``airways``/``airway_legs`` tables plus ``idx_awy_ident``,
``idx_awyleg_awy``, ``idx_awyleg_fix``.

AER-2151: the epic's original design-of-day scenario, "KSBA GVO V27 RZS
KSMX", was struck -- RZS is not on V27 in the published cycle-2609 data
(it sits on V12, adjacent to GVO but with nothing between them), so the
scenario only ever passed against a hand-invented fixture. The replacement
below (``KSBA GVO V27 ORCUT KSMX``) is real: GVO/AFOXY/ORCUT is a genuine
three-fix stretch of V27, decoded from a live cycle-2609 CIFP file with
``packtools.arinc424`` (cross-checked, not hand-invented), and ORCUT sits a
few miles off KSMX's doorstep so the geography still reads as "feeding an
approach into Santa Maria" the way the original scenario intended.

A315 and A509 below are a second, independent real-data fixture: both are
copied verbatim (ident, seq, fix, lat/lon, altitudes) from
makerplane-data's golden CIFP slice (``tests/fixtures/cifp/FAACIFP18``,
cycle 2609), decoded the same way. They exist to close a coverage gap the
brief chartered but nothing implemented: expansion of a *complete*
published airway, entry to exit, asserting the exact published order (see
the "published sequence" tests below) -- V27's own fixture only ever
covered a 3-fix slice.

V27's fixture is the real SXC..ORCUT stretch of FAA CIFP cycle 2611
(``_V27_LEGS``), decoded by makerplane-data's ``packtools.arinc424`` --
it pins RS5 (AER-5267): each expanded fix's type comes from the pack, and
each leg's MEA comes from the row of the fix that STARTS the leg in record
order, in both directions of travel (see the ``airways`` module docstring
for the sources).

V1's fixture (``_V1_LEGS``) is the real cycle-2611 KIMMY/INLET/PLANN
stretch, the case for RS6 (AER-5469): the INLET and PLANN rows carry a
second Minimum Altitude, the MEA for travel against record order.

A third airway (A1) carries a coded one-way (Direction Restriction) leg --
the real cycle-2609 golden fixture PA1 ships has none, so the
direction-enforcement path is only exercised here, deliberately, against a
constructed table.
"""

import sqlite3

import pytest

from pyefis.flightplan import model
from pyefis.flightplan import vocab
from pyefis.flightplan.airways import (
    AirwayDirectionError,
    AirwayError,
    AirwayGraph,
    AirwayNotFoundError,
    FixNotOnAirwayError,
)

_SCHEMA = """
CREATE TABLE airways (
    id      INTEGER PRIMARY KEY,
    ident   TEXT NOT NULL,
    cycle   TEXT NOT NULL
);
CREATE TABLE airway_legs (
    airway_id   INTEGER NOT NULL REFERENCES airways(id),
    seq         INTEGER NOT NULL,
    fix_id      TEXT NOT NULL,
    fix_lat     REAL,
    fix_lon     REAL,
    fix_type    TEXT,
    min_alt_ft  INTEGER,
    max_alt_ft  INTEGER,
    direction   TEXT
);
CREATE INDEX idx_awy_ident ON airways(ident);
CREATE INDEX idx_awyleg_awy ON airway_legs(airway_id, seq);
CREATE INDEX idx_awyleg_fix ON airway_legs(fix_id);
"""

# Real cycle-2611 V27 rows SXC..ORCUT (AER-5267; GVO/AFOXY/ORCUT are the
# AER-2151 replacement for the struck GVO/POM/RZS scenario), decoded from
# FAACIFP18 (2026-10-29) by makerplane-data packtools.arinc424
# .iter_airway_legs -- the same reader the pack builder runs. min_alt is the
# raw row value: the MEA of the leg from this fix to the NEXT seq.
GVO = (34.53132, -120.09109)
ORCUT = (34.85474, -120.38915)
_V27_LEGS = [
    (140, "SXC",   (33.37506, -118.41991), "vor",      4000, 17500, None),
    (150, "PAROL", (33.59605, -118.60494), "waypoint", 4000, 17500, None),
    (160, "DOYLE", (33.74199, -118.73036), "waypoint", 4000, 17500, None),
    (170, "EXERT", (33.87776, -118.84609), "waypoint", 5000, 17500, None),
    (180, "VTU",   (34.11506, -119.04950), "vor",      5000, 17500, None),
    (190, "HENER", (34.33106, -119.22769), "waypoint", 5000, 17500, None),
    (200, "DEANO", (34.31666, -119.41645), "waypoint", 5000, 17500, None),
    (210, "KWANG", (34.30911, -119.51415), "waypoint", 4000, 17500, None),
    (220, "GOLET", (34.28135, -119.86437), "waypoint", 6400, 17500, None),
    (230, "GVO",   GVO,                    "vor",      6000, 17500, None),
    (240, "AFOXY", (34.60868, -120.16213), "waypoint", 6000, 17500, None),
    (250, "ORCUT", ORCUT,                  "waypoint", 4000, 17500, None),
]

# Real cycle-2609 A315 and A509 -- copied verbatim (ident, seq, fix,
# lat/lon, altitudes) from makerplane-data's golden CIFP fixture
# (tests/fixtures/cifp/FAACIFP18), decoded the same way. Both are complete
# airways end to end, used below to test published-sequence expansion
# against real data rather than a 3-fix hand-built slice.
_A315_LEGS = [
    (100, "ZBV",   (25.70392, -79.29364), "vor",      5000,  60000, None),
    (110, "SWIMM", (25.49978, -79.03836), "waypoint", 8000,  60000, None),
    (120, "TINKY", (24.98012, -78.39368), "waypoint", 12500, 60000, None),
    (130, "PEKRE", (24.73779, -78.09611), "waypoint", 14000, 60000, None),
    (140, "JAYEE", (24.43216, -77.72351), "waypoint", 7000,  60000, None),
    (150, "HODGY", (24.16050, -77.39478), "waypoint", 7000,  60000, None),
    (160, "AMBIS", (23.73163, -76.88019), "waypoint", 7000,  60000, None),
    (170, "DUNNO", (22.92841, -75.93128), "waypoint", 7000,  60000, None),
    (180, "ACMEE", (22.17438, -75.05638), "waypoint", 7000,  60000, None),
    (190, "KNSLY", (20.96139, -73.67750), "waypoint", 7000,  60000, None),
    (200, "JOSES", (20.14425, -73.21819), "waypoint", None,  None,  None),
]
_A509_LEGS = [
    (100, "URSUS", (24.00005, -79.06980), "waypoint", 16000, 60000, None),
    (110, "ELLEE", (24.88061, -79.69002), "waypoint", 16000, 60000, None),
    (120, "EONNS", (25.29672, -79.98684), "waypoint", 3000,  60000, None),
    (130, "JURER", (25.65126, -80.24163), "waypoint", 3000,  60000, None),
    (140, "DHP",   (25.79996, -80.34904), "vor",      8000,  60000, None),
    (150, "MARCI", (25.89107, -81.78399), "waypoint", None,  None,  None),
]


@pytest.fixture()
def pack_path(tmp_path):
    path = tmp_path / "procedures-conus.pack"
    con = sqlite3.connect(str(path))
    con.executescript(_SCHEMA)

    def insert_airway(ident, legs):
        cur = con.execute("INSERT INTO airways (ident, cycle) VALUES (?, ?)",
                           (ident, "2609"))
        airway_id = cur.lastrowid
        for seq, fix_id, (lat, lon), fix_type, min_alt, max_alt, direction in legs:
            con.execute(
                "INSERT INTO airway_legs (airway_id, seq, fix_id, fix_lat, fix_lon, "
                "fix_type, min_alt_ft, max_alt_ft, direction) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (airway_id, seq, fix_id, lat, lon, fix_type, min_alt, max_alt, direction))

    # V27: real rows, no direction restriction (see _V27_LEGS).
    insert_airway("V27", _V27_LEGS)
    # A1: a one-way (forward-only) restriction on the WOODY->WISKI leg --
    # synthetic; see module docstring for why.
    insert_airway("A1", [
        (100, "ALPHA", (35.0, -118.0), "waypoint", 3000, 17000, None),
        (110, "WOODY", (35.5, -118.2), "waypoint", 4000, 17000, None),
        (120, "WISKI", (36.0, -118.4), "waypoint", 5000, 17000, "F"),
        (130, "ZULUU", (36.5, -118.6), "waypoint", 5000, 17000, "B"),
    ])
    # A315 and A509: real, complete published airways (see module docstring).
    insert_airway("A315", _A315_LEGS)
    insert_airway("A509", _A509_LEGS)

    con.commit()
    con.close()
    return path


@pytest.fixture()
def graph(pack_path):
    g = AirwayGraph(pack_path)
    yield g
    # AER-2158: a connection that has executed a query is part of a
    # reference cycle (sqlite3's statement cache references it back) and
    # won't be reclaimed by refcounting alone -- close explicitly so ~25
    # connections a session don't pile up for the cyclic GC to sweep at an
    # unpredictable later point (a full-suite run showed exactly this:
    # ResourceWarning for an unclosed database attributed to unrelated
    # tests' code, because that's simply whatever was executing when the
    # collector finally ran).
    g.close()


# ---------------------------------------------------------------------------
# Construct-never-raises / readiness
# ---------------------------------------------------------------------------
def test_missing_pack_is_not_ready(tmp_path):
    g = AirwayGraph(tmp_path / "does_not_exist.pack")
    assert g.ready is False


def test_no_path_is_not_ready():
    assert AirwayGraph(None).ready is False


def test_unreadable_file_is_not_ready(tmp_path):
    bogus = tmp_path / "bogus.pack"
    bogus.write_text("not a sqlite file")
    assert AirwayGraph(bogus).ready is False


def test_missing_pack_queries_answer_empty_or_raise(tmp_path):
    g = AirwayGraph(tmp_path / "does_not_exist.pack")
    assert g.airways_through_fix("GVO") == []
    assert g.legs("V27") == []
    with pytest.raises(AirwayNotFoundError):
        g.expand("V27", "GVO", "ORCUT")


def test_ready_when_pack_present(graph):
    assert graph.ready is True


# ---------------------------------------------------------------------------
# Lookup
# ---------------------------------------------------------------------------
def test_airways_through_fix(graph):
    assert graph.airways_through_fix("AFOXY") == ["V27"]
    assert graph.airways_through_fix("gvo") == ["V27"]  # case-insensitive


def test_airways_through_fix_unknown_fix_is_empty(graph):
    assert graph.airways_through_fix("ZZZZZ") == []


def test_legs_are_published_order(graph):
    legs = graph.legs("v27")  # case-insensitive
    assert [leg.fix_id for leg in legs] == [r[1] for r in _V27_LEGS]
    assert [leg.seq for leg in legs] == [r[0] for r in _V27_LEGS]


def test_segments_are_every_airways_consecutive_leg_pairs(graph):
    # BRF26 (AER-8967): the map's airways layer draws these.
    want = []
    for ident in ("V27", "A1", "A315", "A509"):
        legs = graph.legs(ident)
        want += [(ident, a.lat, a.lon, b.lat, b.lon)
                 for a, b in zip(legs, legs[1:])]
    assert [tuple(s) for s in graph.segments()] == want


def test_segments_not_ready_is_empty(tmp_path):
    assert AirwayGraph(tmp_path / "does_not_exist.pack").segments() == []


def test_legs_unknown_ident_is_empty(graph):
    assert graph.legs("V9999") == []


# ---------------------------------------------------------------------------
# Expansion -- the KSBA GVO V27 ORCUT KSMX scenario (AER-2151)
# ---------------------------------------------------------------------------
def test_expand_forward_yields_published_sequence(graph):
    wps = graph.expand("V27", "GVO", "ORCUT")
    assert [wp.id for wp in wps] == ["GVO", "AFOXY", "ORCUT"]
    assert wps[0].lat == pytest.approx(GVO[0])
    assert wps[0].lon == pytest.approx(GVO[1])
    assert wps[-1].lat == pytest.approx(ORCUT[0])
    assert wps[-1].lon == pytest.approx(ORCUT[1])


def test_expand_reverse_yields_reversed_sequence(graph):
    wps = graph.expand("V27", "ORCUT", "GVO")
    assert [wp.id for wp in wps] == ["ORCUT", "AFOXY", "GVO"]


# ---------------------------------------------------------------------------
# RS5 (AER-5267): fix type from the pack, MEA from the row that starts the leg
# ---------------------------------------------------------------------------
def test_expand_types_each_fix_from_the_pack(graph):
    # VTU and SXC are VORs inside the expansion; before RS5 every expanded
    # fix was "fix" and they went on the bus as FPLfTYPE 4, not 2.
    wps = graph.expand("V27", "GVO", "SXC")
    assert {wp.id: wp.type for wp in wps} == {
        "GVO": "vor", "GOLET": "fix", "KWANG": "fix", "DEANO": "fix",
        "HENER": "fix", "VTU": "vor", "EXERT": "fix", "DOYLE": "fix",
        "PAROL": "fix", "SXC": "vor"}
    assert vocab.TYPE_TO_FPLTYPE[wps[5].type] == 2  # VTU


def test_expand_fix_type_fallback_is_fix(tmp_path):
    path = tmp_path / "types.pack"
    con = sqlite3.connect(str(path))
    con.executescript(_SCHEMA)
    awy_id = con.execute("INSERT INTO airways (ident, cycle) VALUES ('B2', '2611')").lastrowid
    for seq, fix, ftype in [(100, "NDBX", "ndb"), (110, "RWYX", "runway"),
                            (120, "BLNK", None), (130, "KAPT", "airport")]:
        con.execute("INSERT INTO airway_legs (airway_id, seq, fix_id, fix_lat, fix_lon, "
                    "fix_type, min_alt_ft, max_alt_ft, direction) "
                    "VALUES (?, ?, ?, 35.0, -118.0, ?, NULL, NULL, NULL)",
                    (awy_id, seq, fix, ftype))
    con.commit()
    con.close()
    g = AirwayGraph(path)
    assert [wp.type for wp in g.expand("B2", "NDBX", "KAPT")] == ["ndb", "fix", "fix", "airport"]
    g.close()


# Published MEA of each V27 leg, keyed by its two fixes (NASR AWY_SEG_ALT,
# cycle 2611, which agrees with the lower-seq row of each pair in CIFP).
_V27_LEG_MEA = {
    ("SXC", "PAROL"): 4000, ("PAROL", "DOYLE"): 4000, ("DOYLE", "EXERT"): 4000,
    ("EXERT", "VTU"): 5000, ("VTU", "HENER"): 5000, ("HENER", "DEANO"): 5000,
    ("DEANO", "KWANG"): 5000, ("KWANG", "GOLET"): 4000, ("GOLET", "GVO"): 6400,
    ("GVO", "AFOXY"): 6000, ("AFOXY", "ORCUT"): 6000,
}


def _leg_mea(a, b):
    return _V27_LEG_MEA.get((a, b), _V27_LEG_MEA.get((b, a)))


@pytest.mark.parametrize("entry, exit_", [("SXC", "ORCUT"), ("ORCUT", "SXC")])
def test_expand_mea_is_the_leg_flown_in_both_directions(graph, entry, exit_):
    wps = graph.expand("V27", entry, exit_)
    assert wps[0].alt == ""  # the leg into the entry fix is not on the airway
    for prev, wp in zip(wps, wps[1:]):
        assert wp.alt == f"+{_leg_mea(prev.id, wp.id)}", (prev.id, wp.id)


def test_expand_gvo_golet_kwang_mountain_leg(graph):
    # The case fix-gateway#145 found: GVO->GOLET crosses the Santa Ynez
    # range at MEA 6,400; GOLET->KWANG runs the coast at 4,000.
    wps = graph.expand("V27", "GVO", "KWANG")
    assert [(wp.id, wp.alt) for wp in wps] == [
        ("GVO", ""), ("GOLET", "+6400"), ("KWANG", "+4000")]
    wps = graph.expand("V27", "KWANG", "GVO")
    assert [(wp.id, wp.alt) for wp in wps] == [
        ("KWANG", ""), ("GOLET", "+4000"), ("GVO", "+6400")]


def test_altitude_range_counts_only_the_legs_flown(graph):
    # KWANG->GOLET (4,000) only: GOLET's own 6,400 is the leg beyond it.
    assert graph.altitude_range("V27", "KWANG", "GOLET") == (4000, 17500)
    assert graph.altitude_range("V27", "GOLET", "KWANG") == (4000, 17500)
    assert graph.altitude_range("V27", "GOLET", "GVO") == (6400, 17500)


def test_expand_returns_insertable_waypoints(graph):
    wps = graph.expand("V27", "GVO", "ORCUT")
    for wp in wps:
        assert isinstance(wp, model.Waypoint)


def test_expand_unknown_airway_raises(graph):
    with pytest.raises(AirwayNotFoundError):
        graph.expand("V9999", "GVO", "ORCUT")


def test_expand_fix_not_on_airway_raises(graph):
    with pytest.raises(FixNotOnAirwayError):
        graph.expand("V27", "ZULUU", "ORCUT")
    with pytest.raises(FixNotOnAirwayError):
        graph.expand("V27", "GVO", "ZULUU")


def test_expand_same_entry_and_exit_raises(graph):
    with pytest.raises(AirwayError):
        graph.expand("V27", "GVO", "GVO")


# ---------------------------------------------------------------------------
# Direction restriction enforcement (brief section 3.4 decision 3)
# ---------------------------------------------------------------------------
def test_expand_forward_only_leg_permits_forward_travel(graph):
    wps = graph.expand("A1", "WOODY", "WISKI")
    assert [wp.id for wp in wps] == ["WOODY", "WISKI"]


def test_expand_forward_only_leg_rejects_backward_travel(graph):
    with pytest.raises(AirwayDirectionError):
        graph.expand("A1", "WISKI", "WOODY")


def test_expand_backward_only_leg_permits_backward_travel(graph):
    wps = graph.expand("A1", "ZULUU", "WISKI")
    assert [wp.id for wp in wps] == ["ZULUU", "WISKI"]


def test_expand_backward_only_leg_rejects_forward_travel(graph):
    with pytest.raises(AirwayDirectionError):
        graph.expand("A1", "WISKI", "ZULUU")


def test_expand_spanning_both_restrictions_rejects_either_direction(graph):
    # ALPHA -> ZULUU forward crosses both the F leg (fine) and the B leg
    # (forbidden going forward) -- must reject.
    with pytest.raises(AirwayDirectionError):
        graph.expand("A1", "ALPHA", "ZULUU")
    with pytest.raises(AirwayDirectionError):
        graph.expand("A1", "ZULUU", "ALPHA")


def test_unrestricted_leg_permits_both_directions(graph):
    assert [wp.id for wp in graph.expand("V27", "GVO", "AFOXY")] == ["GVO", "AFOXY"]
    assert [wp.id for wp in graph.expand("V27", "AFOXY", "GVO")] == ["AFOXY", "GVO"]


# ---------------------------------------------------------------------------
# Altitude range (brief section 3.4: min/max become enforced validation)
# ---------------------------------------------------------------------------
def test_altitude_range_is_the_binding_min_and_max(graph):
    # Legs GVO->AFOXY (6000) and AFOXY->ORCUT (6000): binding min is 6000.
    # ORCUT's own row (4000) is the leg beyond the exit. All share max 17500.
    lo, hi = graph.altitude_range("V27", "GVO", "ORCUT")
    assert (lo, hi) == (6000, 17500)


def test_altitude_range_reverse_is_direction_independent(graph):
    assert graph.altitude_range("V27", "ORCUT", "GVO") == (6000, 17500)


def test_altitude_range_partial_segment(graph):
    # GVO -> AFOXY only: binding min is max(6000, 6000) = 6000.
    assert graph.altitude_range("V27", "GVO", "AFOXY") == (6000, 17500)


def test_altitude_range_missing_data_is_none(tmp_path):
    path = tmp_path / "no_alt.pack"
    con = sqlite3.connect(str(path))
    con.executescript(_SCHEMA)
    cur = con.execute("INSERT INTO airways (ident, cycle) VALUES (?, ?)", ("B1", "2609"))
    awy_id = cur.lastrowid
    con.execute("INSERT INTO airway_legs (airway_id, seq, fix_id, fix_lat, fix_lon, "
                "fix_type, min_alt_ft, max_alt_ft, direction) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (awy_id, 100, "FOO", 35.0, -118.0, "waypoint", None, None, None))
    con.execute("INSERT INTO airway_legs (airway_id, seq, fix_id, fix_lat, fix_lon, "
                "fix_type, min_alt_ft, max_alt_ft, direction) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (awy_id, 110, "BAR", 35.5, -118.5, "waypoint", None, None, None))
    con.commit()
    con.close()
    g = AirwayGraph(path)
    assert g.altitude_range("B1", "FOO", "BAR") == (None, None)
    g.close()


def test_altitude_range_same_errors_as_expand(graph):
    with pytest.raises(AirwayNotFoundError):
        graph.altitude_range("V9999", "GVO", "ORCUT")
    with pytest.raises(FixNotOnAirwayError):
        graph.altitude_range("V27", "ZULUU", "ORCUT")
    with pytest.raises(AirwayError):
        graph.altitude_range("V27", "GVO", "GVO")


# ---------------------------------------------------------------------------
# Reverse-direction MEA (RS6, AER-5469)
# ---------------------------------------------------------------------------
# Real cycle-2611 V1 rows KIMMY/INLET/PLANN, verbatim from makerplane-data
# tests/fixtures/cifp/FAACIFP18 (ER cols 84-88 / 89-93 / 94-98; lat/lon from
# the matching EA records):
#   ...0240KIMMY... 05000     17500
#   ...0250INLET... 021000500017500
#   ...0260PLANN... 021000500017500
# (seq, fix, (lat, lon), fix_type, min_alt, max_alt, direction, min_alt2)
_V1_LEGS = [
    (240, "KIMMY", (33.27310, -79.50260), "waypoint", 5000, 17500, None, None),
    (250, "INLET", (33.39275, -79.33183), "waypoint", 2100, 17500, None, 5000),
    (260, "PLANN", (33.55845, -79.09407), "waypoint", 2100, 17500, None, 5000),
]


def _v1_pack(tmp_path, with_min_alt2):
    """A pack holding only V1. *with_min_alt2* False builds the pre-#193
    shape: no ``min_alt2_ft`` column at all."""
    path = tmp_path / ("v1-new.pack" if with_min_alt2 else "v1-old.pack")
    con = sqlite3.connect(str(path))
    con.executescript(_SCHEMA)
    if with_min_alt2:
        con.execute("ALTER TABLE airway_legs ADD COLUMN min_alt2_ft INTEGER")
    awy_id = con.execute("INSERT INTO airways (ident, cycle) VALUES ('V1', '2611')").lastrowid
    for seq, fix_id, (lat, lon), fix_type, lo, hi, direction, lo2 in _V1_LEGS:
        con.execute("INSERT INTO airway_legs (airway_id, seq, fix_id, fix_lat, fix_lon, "
                    "fix_type, min_alt_ft, max_alt_ft, direction) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (awy_id, seq, fix_id, lat, lon, fix_type, lo, hi, direction))
        if with_min_alt2:
            con.execute("UPDATE airway_legs SET min_alt2_ft = ? WHERE seq = ?", (lo2, seq))
    con.commit()
    con.close()
    return path


@pytest.fixture()
def v1_graph(tmp_path):
    g = AirwayGraph(_v1_pack(tmp_path, with_min_alt2=True))
    yield g
    g.close()


@pytest.fixture()
def v1_old_graph(tmp_path):
    g = AirwayGraph(_v1_pack(tmp_path, with_min_alt2=False))
    yield g
    g.close()


def test_v1_inlet_plann_mea_follows_direction_of_travel(v1_graph):
    # North-east bound (with seq) the INLET->PLANN leg is 2,100; south-west
    # bound (against seq) it is 5,000, the INLET row's second MEA.
    assert [(wp.id, wp.alt) for wp in v1_graph.expand("V1", "INLET", "PLANN")] == [
        ("INLET", ""), ("PLANN", "+2100")]
    assert [(wp.id, wp.alt) for wp in v1_graph.expand("V1", "PLANN", "INLET")] == [
        ("PLANN", ""), ("INLET", "+5000")]


def test_v1_blank_second_mea_applies_forward_mea_both_ways(v1_graph):
    # KIMMY's row leaves the second MEA blank: KIMMY<->INLET is 5,000 either way.
    assert [(wp.id, wp.alt) for wp in v1_graph.expand("V1", "PLANN", "KIMMY")] == [
        ("PLANN", ""), ("INLET", "+5000"), ("KIMMY", "+5000")]
    assert [(wp.id, wp.alt) for wp in v1_graph.expand("V1", "KIMMY", "PLANN")] == [
        ("KIMMY", ""), ("INLET", "+5000"), ("PLANN", "+2100")]


def test_v1_altitude_range_follows_direction_of_travel(v1_graph):
    assert v1_graph.altitude_range("V1", "INLET", "PLANN") == (2100, 17500)
    assert v1_graph.altitude_range("V1", "PLANN", "INLET") == (5000, 17500)
    assert v1_graph.altitude_range("V1", "KIMMY", "PLANN") == (5000, 17500)


def test_v1_legs_carry_second_mea(v1_graph):
    assert [leg.min_alt2_ft for leg in v1_graph.legs("V1")] == [None, 5000, 5000]


def test_old_shape_pack_without_column_uses_forward_mea(v1_old_graph):
    # A pack built before makerplane-data#193 has no min_alt2_ft column: it
    # still loads, and backward travel falls back to min_alt_ft.
    assert v1_old_graph.ready
    assert [leg.min_alt2_ft for leg in v1_old_graph.legs("V1")] == [None, None, None]
    assert [(wp.id, wp.alt) for wp in v1_old_graph.expand("V1", "PLANN", "INLET")] == [
        ("PLANN", ""), ("INLET", "+2100")]
    assert v1_old_graph.altitude_range("V1", "PLANN", "INLET") == (2100, 17500)


# ---------------------------------------------------------------------------
# Published-sequence expansion against a REAL, complete airway (PA2's
# chartered test, AER-2151) -- see module docstring for A315/A509's
# provenance.
# ---------------------------------------------------------------------------
_A315_IDENTS = ["ZBV", "SWIMM", "TINKY", "PEKRE", "JAYEE", "HODGY",
                "AMBIS", "DUNNO", "ACMEE", "KNSLY", "JOSES"]


def test_expand_forward_yields_full_published_airway(graph):
    wps = graph.expand("A315", "ZBV", "JOSES")
    assert [wp.id for wp in wps] == _A315_IDENTS
    assert wps[0].lat == pytest.approx(_A315_LEGS[0][2][0])
    assert wps[0].lon == pytest.approx(_A315_LEGS[0][2][1])
    assert wps[-1].lat == pytest.approx(_A315_LEGS[-1][2][0])
    assert wps[-1].lon == pytest.approx(_A315_LEGS[-1][2][1])


def test_expand_reverse_yields_full_published_airway_reversed(graph):
    wps = graph.expand("A315", "JOSES", "ZBV")
    assert [wp.id for wp in wps] == list(reversed(_A315_IDENTS))


def test_expand_a509_published_sequence(graph):
    wps = graph.expand("A509", "URSUS", "MARCI")
    assert [wp.id for wp in wps] == ["URSUS", "ELLEE", "EONNS", "JURER", "DHP", "MARCI"]


# ---------------------------------------------------------------------------
# Which place an entry ident names (FPA5, AER-6544)
# ---------------------------------------------------------------------------
# Real cycle-2611 AR23 (procedures pack; the ICAO regions are the ER records'
# own, read with makerplane-data packtools.arinc424.iter_airway_legs from
# FAACIFP18 2026-10-29), which passes
# through the Freeport VOR/DME. NASR also has the Freeport NDB of the same
# ident 4.5 nm away, in the same country: the one ambiguous ident on any
# airway in cycle 2611.
ZFP_VOR = (26.55534722, -78.69784722)
ZFP_NDB = (26.51839166, -78.77506666)
_AR23_LEGS = [
    (100, "URSUS", (24.00005278, -79.0698), "waypoint", 24000, 60000, None, "K"),
    (110, "ZFP",   ZFP_VOR,                 "vor",      24000, 60000, None, "MY"),
    (120, "CANIT", (29.56250556, -78.42585), "waypoint", 24000, 60000, None, "K"),
    (130, "OZENA", (30.41943889, -78.34834167), "waypoint", None, None, None, "K"),
]
# Synthetic: the airway's DUPEE is in California, a fix of the same ident
# in Colorado is not on it.
DUPEE_CA = (34.30, -119.80)
DUPEE_CO = (39.90, -105.10)
_T999_LEGS = [
    (100, "DUPEE", DUPEE_CA,         "waypoint", 5000, 17500, None, "K2"),
    (110, "KWANG", (34.30911, -119.51415), "waypoint", 4000, 17500, None, "K2"),
]


@pytest.fixture(params=[True, False], ids=["fix_region", "pre_fpa5"])
def region_graph(request, tmp_path):
    """The same airways in a pack with ``airway_legs.fix_region`` and in one
    built before it: the position check needs neither."""
    with_region = request.param
    path = tmp_path / "procedures-fpa5.pack"
    con = sqlite3.connect(str(path))
    schema = _SCHEMA
    if with_region:
        schema = schema.replace("    direction   TEXT\n",
                                "    direction   TEXT,\n    fix_region  TEXT\n")
    con.executescript(schema)
    for ident, legs in (("AR23", _AR23_LEGS), ("T999", _T999_LEGS)):
        airway_id = con.execute("INSERT INTO airways (ident, cycle) VALUES (?, '2611')",
                                (ident,)).lastrowid
        for seq, fix_id, (lat, lon), fix_type, mn, mx, direction, region in legs:
            con.execute(
                "INSERT INTO airway_legs (airway_id, seq, fix_id, fix_lat, fix_lon, "
                "fix_type, min_alt_ft, max_alt_ft, direction) VALUES (?,?,?,?,?,?,?,?,?)",
                (airway_id, seq, fix_id, lat, lon, fix_type, mn, mx, direction))
            if with_region:
                con.execute("UPDATE airway_legs SET fix_region = ? WHERE rowid = "
                            "last_insert_rowid()", (region,))
    con.commit()
    con.close()
    g = AirwayGraph(path)
    g.with_region = with_region
    yield g
    g.close()


def test_airways_through_fix_only_where_the_picked_place_is(region_graph):
    assert region_graph.airways_through_fix("ZFP", at=ZFP_VOR) == ["AR23"]
    # Before FPA5 the Freeport NDB offered AR23 too, an airway it is not on.
    assert region_graph.airways_through_fix("ZFP", at=ZFP_NDB) == []
    assert region_graph.airways_through_fix("DUPEE", at=DUPEE_CO) == []
    assert region_graph.airways_through_fix("DUPEE", at=DUPEE_CA) == ["T999"]
    # No position: by ident, as before.
    assert region_graph.airways_through_fix("ZFP") == ["AR23"]


def test_expand_refuses_an_entry_of_the_same_ident_elsewhere(region_graph):
    with pytest.raises(FixNotOnAirwayError, match="not on airway AR23"):
        region_graph.expand("AR23", "ZFP", "OZENA", entry_at=ZFP_NDB)
    with pytest.raises(FixNotOnAirwayError, match="not on airway T999"):
        region_graph.expand("T999", "DUPEE", "KWANG", entry_at=DUPEE_CO)
    assert [w.id for w in region_graph.expand("AR23", "ZFP", "OZENA", entry_at=ZFP_VOR)] == [
        "ZFP", "CANIT", "OZENA"]


def test_insert_airway_from_a_same_named_fix_elsewhere_is_refused(region_graph):
    """The plan's DUPEE is the Colorado one. Before FPA5 the airway was
    spliced on after it, from the California DUPEE, 870 nm away."""
    plan = model.FlightPlan(name="T", waypoints=[
        model.Waypoint(id="DUPEE", type="fix", lat=DUPEE_CO[0], lon=DUPEE_CO[1])])
    with pytest.raises(model.FlightPlanError, match="not on airway T999"):
        plan.insert_airway(0, "T999", "KWANG", region_graph)
    assert [w.id for w in plan.waypoints] == ["DUPEE"]

    plan = model.FlightPlan(name="T", waypoints=[
        model.Waypoint(id="DUPEE", type="fix", lat=DUPEE_CA[0], lon=DUPEE_CA[1])])
    plan.insert_airway(0, "T999", "KWANG", region_graph)
    assert [w.id for w in plan.waypoints] == ["DUPEE", "KWANG"]


def test_legs_carry_the_fix_region_where_the_pack_has_it(region_graph):
    regions = [leg.fix_region for leg in region_graph.legs("AR23")]
    assert regions == (["K", "MY", "K", "K"] if region_graph.with_region else [None] * 4)
