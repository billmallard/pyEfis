"""AIRSP4 (billmallard/pyEfis#757, CAP-204): the airspace pack reader.

The pack schema is makerplane-data's ``airspaces`` table (written by
``packtools/build/airspace_cifp.py`` and the openAIP builder). ``make_pack``
writes rows in that schema; the codes are the builder's.
"""
import json
import logging
import math
import sqlite3

import numpy as np
import pytest

from pyefis.instruments.map import airspace_db as adb

SCHEMA = """
CREATE TABLE airspaces (
    id TEXT PRIMARY KEY, name TEXT, type TEXT, icao_class TEXT,
    country TEXT NOT NULL, lower_limit TEXT, lower_limit_unit TEXT,
    lower_limit_reference TEXT, upper_limit TEXT, upper_limit_unit TEXT,
    upper_limit_reference TEXT, activity TEXT, remarks TEXT,
    geometry TEXT NOT NULL, source_updated_at TEXT,
    properties_json TEXT NOT NULL);
CREATE TABLE pack_meta (key TEXT PRIMARY KEY, value TEXT);
"""


def circle(lat0, lon0, r_nm, n=72):
    """A closed GeoJSON ring ([lon, lat] pairs) about a point."""
    out = []
    for i in range(n):
        a = 2 * math.pi * i / n
        out.append([lon0 + r_nm / 60.0 * math.sin(a)
                    / math.cos(math.radians(lat0)),
                    lat0 + r_nm / 60.0 * math.cos(a)])
    out.append(out[0])
    return out


def row(rid, ring, *, name="X", type_="0", icao_class="1", lower=("0", "1", "0"),
        upper=("10000", "1", "1"), designation=None, zero_height=False,
        holes=(), geometry=None):
    geom = geometry or json.dumps({"type": "Polygon",
                                   "coordinates": [ring, *holes]},
                                  separators=(",", ":"))
    props = {"designation": designation or name, "zero_height": zero_height,
             "records": ["verbatim " * 20]}
    return (rid, name, type_, icao_class, "US", *lower, *upper, None, None,
            geom, None, json.dumps(props))


def make_pack(path, rows, kind="airspace"):
    con = sqlite3.connect(path)
    con.executescript(SCHEMA)
    con.executemany("INSERT INTO airspaces VALUES (%s)" % ",".join("?" * 16),
                    rows)
    if kind is not None:
        con.execute("INSERT INTO pack_meta VALUES ('kind', ?)", (kind,))
    con.commit()
    con.close()
    return str(path)


LAT, LON = 34.0, -118.0


@pytest.fixture
def pack(tmp_path):
    rows = [
        # Class B: surface core inside a 2,000 ft full-disk shelf (the CIFP
        # convention: the lower floor sits on top, no hole in the shelf).
        row("B-A", circle(LAT, LON, 5), name="LA AREA A", designation="KLAX",
            lower=("0", "1", "0")),
        row("B-B", circle(LAT, LON, 10), name="LA AREA B", designation="KLAX",
            lower=("2000", "1", "1")),
        row("C-A", circle(LAT + 1, LON, 5), icao_class="2", designation="KSBA",
            upper=("4000", "1", "1")),
        row("D-A", circle(LAT - 1, LON, 4), icao_class="3", designation="KTOA",
            upper=("2999", "1", "1")),
        row("R-1", circle(LAT, LON + 2, 8), icao_class="8", type_="1",
            name="R-2501A", upper=("UNLTD", None, None)),
        row("M-1", circle(LAT, LON - 2, 8), icao_class="8", type_="0",
            name="BIRCH MOA", lower=("500", "1", "0"), upper=("17999", "1", "1")),
        row("HOLE", circle(LAT, LON + 2, 2), icao_class="8", type_="1",
            name="R-2501A", lower=("0", "1", "0"), upper=("0", "1", "0"),
            zero_height=True),
        row("E-1", circle(LAT, LON, 20), icao_class="4"),     # Class E: not drawn
    ]
    return make_pack(tmp_path / "airspace.sqlite", rows)


# --- open: construct never raises (PACKRD1) ----------------------------------

def test_a_good_pack_is_ready(pack):
    assert adb.AirspaceDB(pack).ready


@pytest.mark.parametrize("path", ["", None])
def test_no_path_is_not_ready(path):
    db = adb.AirspaceDB(path)
    assert not db.ready and db.sectors() == [] and db.in_box(-90, 90, -180, 180) == []


def test_a_missing_file_is_not_ready_and_is_not_created(tmp_path):
    p = tmp_path / "none.sqlite"
    db = adb.AirspaceDB(str(p))
    assert not db.ready and not p.exists()
    assert db.in_range(LAT, LON, 50) == []


def test_a_truncated_pack_is_refused(pack, tmp_path, caplog):
    data = open(pack, "rb").read()
    cut = tmp_path / "cut.sqlite"
    cut.write_bytes(data[: len(data) // 2])
    with caplog.at_level(logging.WARNING):
        db = adb.AirspaceDB(str(cut))
    assert not db.ready
    assert "AirspaceDB: refusing" in caplog.text


def test_a_pack_of_another_kind_is_refused(tmp_path, caplog):
    p = make_pack(tmp_path / "x.sqlite",
                  [row("B-A", circle(LAT, LON, 5))], kind="navaids")
    with caplog.at_level(logging.WARNING):
        assert not adb.AirspaceDB(p).ready
    assert "pack kind 'navaids'" in caplog.text


def test_a_pack_without_the_table_is_refused(tmp_path):
    p = tmp_path / "t.sqlite"
    con = sqlite3.connect(p)
    con.execute("CREATE TABLE other (x)")
    con.commit()
    con.close()
    assert not adb.AirspaceDB(str(p)).ready


def test_a_pack_without_pack_meta_is_accepted(tmp_path):
    """An openAIP pack built by hand has the same table and may carry no
    pack_meta: PACKRD1 accepts a pack that predates it."""
    p = make_pack(tmp_path / "o.sqlite", [row("B-A", circle(LAT, LON, 5))],
                  kind=None)
    db = adb.AirspaceDB(p)
    assert db.ready and [s.id for s in db.sectors()] == ["B-A"]


# --- what is drawn -----------------------------------------------------------

def test_categories_and_what_is_dropped(pack):
    cats = {s.id: s.category for s in adb.AirspaceDB(pack).sectors()}
    assert cats == {"B-A": adb.CLASS_B, "B-B": adb.CLASS_B, "C-A": adb.CLASS_C,
                    "D-A": adb.CLASS_D, "R-1": adb.SUA_BLUE,
                    "M-1": adb.SUA_MAGENTA}
    # the zero-height hole marker and Class E are not drawn


@pytest.mark.parametrize("icao_class, type_, want", [
    ("1", "0", adb.CLASS_B), ("2", "0", adb.CLASS_C), ("3", "0", adb.CLASS_D),
    ("8", "1", adb.SUA_BLUE),       # restricted
    ("8", "3", adb.SUA_BLUE),       # prohibited
    ("8", "18", adb.SUA_BLUE),      # warning
    ("8", "2", adb.SUA_BLUE),       # danger
    ("8", "17", adb.SUA_MAGENTA),   # alert
    ("8", "0", adb.SUA_MAGENTA),    # MOA, unspecified
    ("0", "0", None), ("4", "0", None), (None, None, None),
])
def test_category(icao_class, type_, want):
    assert adb.category(icao_class, type_) == want


@pytest.mark.parametrize("value, unit, ref, ceiling, want", [
    ("0", "1", "0", False, "SFC"),
    ("2000", "1", "1", False, "20"),
    ("10000", "1", "1", True, "100"),
    ("2999", "1", "1", True, "-30"),      # up to but not including 3,000
    ("1001", "1", "1", False, "10"),      # above 1,000
    ("17999", "1", "1", True, "-180"),
    ("180", "6", "2", True, "FL180"),
    ("UNLTD", None, None, True, "UNL"),
    ("500", "1", "0", False, "500 AGL"),
    (None, None, None, True, ""),
    ("junk", "1", "1", True, ""),
])
def test_limit_text(value, unit, ref, ceiling, want):
    assert adb.limit_text(value, unit, ref, ceiling) == want


def test_sector_limits_from_the_pack(pack):
    s = {s.id: s for s in adb.AirspaceDB(pack).sectors()}
    assert (s["B-B"].ceiling_text, s["B-B"].floor_text) == ("100", "20")
    assert s["D-A"].ceiling_text == "-30"
    assert (s["R-1"].ceiling_text, s["R-1"].floor_text) == ("UNL", "SFC")
    assert s["M-1"].floor_text == "500 AGL"
    assert s["B-A"].floor_ft < s["B-B"].floor_ft


def test_in_box_and_in_range(pack):
    db = adb.AirspaceDB(pack)
    near = {s.id for s in db.in_range(LAT, LON, 12)}
    assert near == {"B-A", "B-B"}
    assert {s.id for s in db.in_range(LAT, LON, 12,
                                      categories=(adb.CLASS_D,))} == set()
    wide = {s.id for s in db.in_range(LAT, LON, 200)}
    assert wide == {"B-A", "B-B", "C-A", "D-A", "R-1", "M-1"}
    assert db.in_box(10, 11, 10, 11) == []


def test_rings_are_closed_lat_lon(pack):
    s = next(s for s in adb.AirspaceDB(pack).sectors() if s.id == "B-A")
    lat, lon = s.rings[0]
    assert lat[0] == lat[-1] and lon[0] == lon[-1]
    assert abs(lat.mean() - LAT) < 0.01 and abs(lon.mean() - LON) < 0.01


def test_fast_ring_parse_matches_json():
    ring = circle(LAT, LON, 3, n=11)
    hole = circle(LAT, LON, 1, n=7)
    text = json.dumps({"type": "Polygon", "coordinates": [ring, hole]},
                      separators=(",", ":"))
    fast = adb._polygon_rings_fast(text)
    ref = [adb._ring_arrays(r) for r in json.loads(text)["coordinates"]]
    assert len(fast) == 2
    for (a_lat, a_lon), (b_lat, b_lon) in zip(fast, ref):
        assert np.array_equal(a_lat, b_lat) and np.array_equal(a_lon, b_lon)


def test_spaced_and_multipolygon_geometry_still_parse():
    ring = circle(LAT, LON, 3, n=9)
    spaced = json.dumps({"type": "Polygon", "coordinates": [ring]})
    multi = json.dumps({"type": "MultiPolygon", "coordinates": [[ring]]})
    for text in (spaced, multi):
        rings = adb._rings(text)
        assert len(rings) == 1 and rings[0][0].shape[0] == 10


def test_an_open_ring_is_closed_and_bad_geometry_is_skipped(tmp_path, caplog):
    open_ring = circle(LAT, LON, 3)[:-1]
    p = make_pack(tmp_path / "g.sqlite", [
        row("OPEN", open_ring),
        row("BAD", None, geometry='{"type":"Point","coordinates":[1,2]}'),
        row("JUNK", None, geometry="not json"),
    ])
    with caplog.at_level(logging.WARNING):
        sectors = adb.AirspaceDB(p).sectors()
    assert [s.id for s in sectors] == ["OPEN"]
    lat, lon = sectors[0].rings[0]
    assert lat[0] == lat[-1] and lon[0] == lon[-1]
    assert "2 sectors with unusable geometry" in caplog.text


# --- label placement ---------------------------------------------------------

def _inside(rings, lat, lon):
    return len([1 for a, b in adb._scan(rings, lat) if a <= lon <= b]) == 1


def test_label_point_is_inside_an_arc_shelf():
    """A C-shaped shelf (an arc sector): its centroid is in the hole."""
    outer = circle(LAT, LON, 10)
    inner = circle(LAT, LON, 5)
    s = adb.Sector("S", "", "S", adb.CLASS_C, 1500, "15", "40",
                   adb._rings(json.dumps({"type": "Polygon",
                                          "coordinates": [outer, inner]})))
    lat, lon = adb.label_point(s)
    r = math.hypot((lat - LAT) * 60,
                   (lon - LON) * 60 * math.cos(math.radians(LAT)))
    assert 5.0 < r < 10.0


def test_label_point_avoids_the_lower_floor_sectors_of_its_airspace(pack):
    db = adb.AirspaceDB(pack)
    sectors = db.sectors()
    shelf = next(s for s in sectors if s.id == "B-B")
    cover = adb.covering_sectors(shelf, sectors)
    assert [c.id for c in cover] == ["B-A"]
    lat, lon = adb.label_point(shelf, cover)
    r = math.hypot((lat - LAT) * 60,
                   (lon - LON) * 60 * math.cos(math.radians(LAT)))
    assert 5.0 < r < 10.0           # in the shelf, off the surface core
    core = cover[0]
    assert adb.covering_sectors(core, sectors) == []
    lat, lon = adb.label_point(core)
    assert _inside(core.rings, lat, lon)


def test_label_point_none_for_a_degenerate_sector():
    flat = np.array([LAT, LAT, LAT, LAT])
    s = adb.Sector("F", "", "F", adb.CLASS_D, 0, "SFC", "25",
                   [(flat, np.array([LON, LON + 0.1, LON + 0.2, LON]))])
    assert adb.label_point(s) is None


def test_a_surface_areas_label_is_off_its_airport():
    """Found on the bench glass (AER-7590, KBUR): the widest chord of a
    surface area runs through its airport, where the airport symbol and,
    on the field, ownship cover the label. A chord nearly as wide, a third
    of the way in, comes first."""
    s = adb.Sector("A", "", "KBUR", adb.CLASS_C, 0, "SFC", "48",
                   adb._rings(json.dumps({"type": "Polygon",
                                          "coordinates": [circle(LAT, LON, 5)]})))
    lat, lon = adb.label_points(s)[0]
    off_nm = math.hypot((lat - LAT) * 60,
                        (lon - LON) * 60 * math.cos(math.radians(LAT)))
    assert 1.0 < off_nm < 4.0
    assert _inside(s.rings, lat, lon)
