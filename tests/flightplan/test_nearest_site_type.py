#  SPDX-License-Identifier: GPL-2.0-or-later
"""``WaypointIndex.nearest(exclude_site_types=...)`` leaves airport records
of the given pack facility types off the result (NRSTHELI1, AER-7887).

The facility type is the airports pack's ``site_type`` column (NASR
SITE_TYPE_CODE, written by ``tools/build_airport_db.py``). The rows below are
real NASR 2612 records around KSBA, with each one's longest runway or pad.
"""

import sqlite3

import pytest

from pyefis.flightplan.waypoints import WaypointIndex

POS = (34.393, -119.841)  # just south of KSBA, where the #836 bench run parked

# (site_no, icao, name, lat, lon, site_type, longest runway/pad ft)
SITES = [
    ("01", "SBA",  "SANTA BARBARA MUNI",             34.42619, -119.84149, "A", 6052),
    ("02", "3CN2", "SANTA BARBARA COTTAGE HOSPITAL", 34.42982, -119.72408, "H", 48),
    ("03", "33CN", "PLATFORM HILLHOUSE",             34.33111, -119.60431, "H", 40),
    ("04", "IZA",  "SANTA YNEZ/KUNKLE FLD",          34.60682, -120.07555, "A", 2803),
    ("05", "0CA4", "SHEPHERD FARM",                  34.62221, -120.06542, "A", 3600),
    ("06", "CA97", "CHRISTY AIRSTRIP",               34.01973, -119.85291, "A", 2507),
]


def _pack(path, with_site_type=True):
    con = sqlite3.connect(str(path))
    cols = "site_no TEXT PRIMARY KEY, icao TEXT, name TEXT, lat REAL, lon REAL, elev_ft REAL"
    if with_site_type:
        cols += ", site_type TEXT"
    con.executescript(f"CREATE TABLE airports ({cols});"
                      "CREATE TABLE runways (site_no TEXT, rwy_id TEXT, length_ft REAL);")
    for site_no, icao, name, lat, lon, site_type, rwy in SITES:
        row = (site_no, icao, name, lat, lon, 0.0) + ((site_type,) if with_site_type else ())
        con.execute(f"INSERT INTO airports VALUES ({','.join('?' * len(row))})", row)
        con.execute("INSERT INTO runways VALUES (?,?,?)", (site_no, "1", rwy))
    con.commit()
    con.close()
    return path


def _index(tmp_path, **kw):
    idx = WaypointIndex(str(_pack(tmp_path / "airports.sqlite", **kw)), None,
                        user_file=str(tmp_path / "user.json"),
                        recent_file=str(tmp_path / "recent.json"))
    assert idx.wait_ready(timeout=5) is True
    return idx


def _ids(results):
    return [r[0].id for r in results]


def test_no_exclusion_lists_heliports(tmp_path):
    idx = _index(tmp_path)
    assert _ids(idx.nearest(*POS, types={"airport"})) == [
        "KSBA", "3CN2", "33CN", "KIZA", "0CA4", "CA97"]


def test_heliports_left_off(tmp_path):
    idx = _index(tmp_path)
    got = idx.nearest(*POS, types={"airport"}, exclude_site_types={"H"})
    assert _ids(got) == ["KSBA", "KIZA", "0CA4", "CA97"]
    assert [r[3] for r in got] == [6052, 2803, 3600, 2507]


def test_limit_applies_after_the_exclusion(tmp_path):
    """The list still fills: three rows are three airports, not KSBA and the
    two heliports that would have taken the next places."""
    idx = _index(tmp_path)
    got = idx.nearest(*POS, types={"airport"}, limit=3, exclude_site_types={"H"})
    assert _ids(got) == ["KSBA", "KIZA", "0CA4"]


def test_pack_without_the_column_lists_everything(tmp_path):
    """A pack built before ``site_type`` cannot tell a heliport, so nothing is
    left off: the list is the one it was."""
    idx = _index(tmp_path, with_site_type=False)
    assert _ids(idx.nearest(*POS, types={"airport"}, exclude_site_types={"H"})) == [
        "KSBA", "3CN2", "33CN", "KIZA", "0CA4", "CA97"]


def test_user_waypoint_is_never_left_off(tmp_path):
    idx = _index(tmp_path)
    idx.user.add(34.40, -119.84, id="PAD1")
    got = _ids(idx.nearest(*POS, exclude_site_types={"H"}))
    assert "PAD1" in got
    assert "3CN2" not in got


@pytest.mark.parametrize("empty", [None, set(), frozenset()])
def test_an_empty_exclusion_leaves_nothing_off(tmp_path, empty):
    idx = _index(tmp_path)
    assert len(idx.nearest(*POS, types={"airport"}, exclude_site_types=empty)) == 6
