"""BRF10 (pyEfis#791, audit SM9): the airports layer runs its near-band
query once.

It used to read the pack twice per collect, once through an all-surfaces
db and once through a paved-only db, only to learn which airports have a
hard runway. That is derivable from the first read. These tests count
the sqlite statements a 40 NM collect issues on a 300-airport pack, and
pin that the snapshot is what the two-query version built.
"""
import random
import sqlite3

import pytest

from pyefis.instruments.ai.airport_db import NASRAirportDB
from pyefis.instruments.map.layers.airports import (AirportsLayer,
                                                    surface_class)
from tests.instruments.test_map_airports_true_size import SCHEMA

LAT0, LON0 = 39.0, -117.0
_DEG_PER_FT = 1.0 / (6076.12 * 60.0)
_SURFACES = ("ASPH", "CONC", "TURF", "GRVL", "ASPH-TURF", "WATER", "DIRT")


def _mkdb(path, n=300, seed=7):
    """*n* airports scattered within ~45 NM, 1-3 runways each, of mixed
    surfaces (some airports have no hard runway at all)."""
    rnd = random.Random(seed)
    con = sqlite3.connect(path)
    con.executescript(SCHEMA)
    for i in range(n):
        site = str(i)
        icao = "K%03d" % i
        lat = LAT0 + rnd.uniform(-0.75, 0.75)
        lon = LON0 + rnd.uniform(-0.95, 0.95)
        con.execute("INSERT INTO airports VALUES (?,?,?,?,?,?,?,?,?)",
                    (site, icao, icao, lat, lon, 5000, 0, "NV", "City"))
        for j in range(rnd.randint(1, 3)):
            rid = "%02d/%02d" % (j + 1, j + 19)
            length = rnd.choice((1800, 3000, 4500, 5200, 7000, 9000))
            half = length / 2.0 * _DEG_PER_FT
            rlon = lon + j * 0.002
            con.execute("INSERT INTO runways VALUES (?,?,?,?,?,?)",
                        (site, rid, length, 75, rnd.choice(_SURFACES),
                         "MED"))
            for end_id, elat in (("%02d" % (j + 1), lat - half),
                                 ("%02d" % (j + 19), lat + half)):
                con.execute(
                    "INSERT INTO runway_ends VALUES "
                    "(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (site, rid, end_id, 0, elat, rlon, 5000, None, None, 0,
                     None, "", "", "", "", "", None, None))
    con.commit()
    con.close()


class _Owner:
    perf = None

    def __init__(self, path):
        self.nasr_db_path = str(path)

    def update(self):
        pass


@pytest.fixture(scope="module")
def pack(tmp_path_factory):
    p = tmp_path_factory.mktemp("apt") / "airports.sqlite"
    _mkdb(p)
    return p


def _layer(pack):
    lay = AirportsLayer()
    lay.configure(_Owner(pack))
    assert lay._db_all.ready
    return lay


def _collect(lay, range_nm):
    return lay._collect((None, LAT0, LON0, range_nm))


def _trace(lay):
    """Record every statement on every pack connection the layer holds."""
    statements = []
    cons = {id(v._con): v._con for v in vars(lay).values()
            if isinstance(v, NASRAirportDB) and v.ready}
    for con in cons.values():
        con.set_trace_callback(statements.append)
    return statements


def test_a_40nm_collect_reads_the_pack_once(pack):
    lay = _layer(pack)
    statements = _trace(lay)
    kept = _collect(lay, 40.0)
    assert kept
    # One read: the bounding-box query, then per airport inside the
    # radius its runways and its runway ends.
    bbox = [s for s in statements if "FROM airports" in s]
    per_airport = [s for s in statements if "FROM airports" not in s]
    assert len(bbox) == 1
    assert len(per_airport) % 2 == 0 and per_airport
    assert len(statements) == 1 + len(per_airport)


def test_the_statement_count_is_half_the_two_query_collect(pack):
    """The DoD figure: at 40 NM the collect issues half the statements
    the paved-db second pass made it issue (331 + 331 in the audit)."""
    lay = _layer(pack)
    one = _trace(lay)
    _collect(lay, 40.0)
    n_one = len(one)

    # The paved reader shares the pack's connection; trace it from here.
    paved = NASRAirportDB(str(pack), paved_only=True)
    two = []
    paved._con.set_trace_callback(two.append)
    list(paved.airports_in_range(LAT0, LON0, 40.0 * 2.2))
    paved._con.set_trace_callback(None)
    # The second pass the old collect made was this read, statement for
    # statement: dropping it halves the collect.
    assert len(two) == n_one
    assert n_one > 300


def _two_query_reference(pack, range_nm, far_min_rwy_ft, far):
    """What the collect built before BRF10: airports from the all-surfaces
    db (paved db in the far band), "hard" from paved-db membership."""
    radius = range_nm * 2.2
    all_db = NASRAirportDB(str(pack), paved_only=False)
    paved_db = NASRAirportDB(str(pack), paved_only=True)
    if far:
        source = list(paved_db.airports_in_range(LAT0, LON0, radius))
        hard_ids = None
    else:
        source = list(all_db.airports_in_range(LAT0, LON0, radius))
        hard_ids = {a.icao for a in
                    paved_db.airports_in_range(LAT0, LON0, radius)}
    out = {}
    for a in source:
        far_ok = any(surface_class(r.surface) == "hard"
                     and r.length_ft >= far_min_rwy_ft for r in a.runways)
        if far and not far_ok:
            continue
        out[a.icao] = {
            "hard": hard_ids is None or a.icao in hard_ids,
            "far_ok": far_ok,
            "longest": max((r.length_ft for r in a.runways), default=0.0),
            "rwys": [(r.thr1_lat, r.thr1_lon, r.thr2_lat, r.thr2_lon)
                     for r in a.runways][:4],
            "kinds": sorted(surface_class(r.surface) for r in a.runways),
        }
    return out


@pytest.mark.parametrize("range_nm", [40.0, 120.0])
def test_the_snapshot_matches_the_two_query_collect(pack, range_nm):
    lay = _layer(pack)
    far = lay._far(range_nm)
    ref = _two_query_reference(pack, range_nm, lay._far_min_rwy_ft, far)
    # The declutter that follows keeps at most two per grid cell; compare
    # every airport it kept against the reference row for that airport.
    kept = _collect(lay, range_nm)
    assert kept
    if far:
        assert all(a["far_ok"] for a in kept)
    else:
        assert any(not a["hard"] for a in kept)
        assert any(a["hard"] for a in kept)
    for a in kept:
        r = ref[a["wp"].id]
        assert a["hard"] is r["hard"], a["wp"].id
        assert a["far_ok"] is r["far_ok"], a["wp"].id
        assert a["longest"] == r["longest"], a["wp"].id
        assert a["rwys"] == r["rwys"], a["wp"].id
        assert sorted(rw["kind"] for rw in a["runways"]) == r["kinds"]
