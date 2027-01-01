"""PACKRD1 (AER-7291, pyEfis #727): a pack reader refuses a bad pack at open.

A truncated or wrong-kind sqlite pack must leave the reader ``ready`` False,
with no raise at construction or at query time. Before the shared opener,
``NASRAirportDB`` and ``ObstacleDB`` reported ``ready`` on any file and raised
``OperationalError`` on every query -- inside the SVS GL draw that counts as a
GL failure, and three of them take the SVS down for the session.
"""
import logging
import os
import sqlite3
from types import SimpleNamespace

import pytest

from pyefis.common import pack_reader
from pyefis.instruments.ai.airport_db import NASRAirportDB
from pyefis.instruments.ai.highway_db import HighwayDB
from pyefis.instruments.ai.obstacle_db import ObstacleDB
from pyefis.instruments.ai.water_db import WaterDB

LAT, LON = 32.9, -97.0

# One table per reader, the columns its open probe or range query touches.
SCHEMAS = {
    "airports": """
        CREATE TABLE airports (site_no TEXT PRIMARY KEY, icao TEXT, name TEXT,
          lat REAL, lon REAL, elev_ft REAL, pad BLOB);
        CREATE TABLE runways (site_no TEXT, rwy_id TEXT, length_ft REAL,
          width_ft REAL, surface TEXT);
        CREATE TABLE runway_ends (site_no TEXT, rwy_id TEXT, end_id TEXT,
          lat REAL, lon REAL);""",
    "obstacles": """
        CREATE TABLE obstacles (oas_no TEXT, lat REAL, lon REAL, amsl_ft REAL,
          agl_ft REAL, type TEXT, lighting TEXT, quantity INTEGER, city TEXT,
          state TEXT, pad BLOB);""",
    "water": """
        CREATE TABLE water_polygons (id INTEGER PRIMARY KEY, min_lat REAL,
          max_lat REAL, min_lon REAL, max_lon REAL, kind TEXT, elev_ft REAL,
          vertices BLOB, pad BLOB);""",
    "highways": """
        CREATE TABLE highway_lines (id INTEGER PRIMARY KEY, fclass TEXT,
          verts BLOB, pad BLOB);""",
}
INSERT = {
    "airports": "INSERT INTO airports VALUES (?, 'KABC', 'X', ?, ?, 500, ?)",
    "obstacles": "INSERT INTO obstacles VALUES (?, ?, ?, 900, 400, 'TOWER',"
                 " 'R', 1, '', '', ?)",
    "water": "INSERT INTO water_polygons VALUES (?, ?, ?, ?, ?, 'water', 0,"
             " x'', ?)",
    "highways": "INSERT INTO highway_lines VALUES (?, 'motorway', x'', ?)",
}
READERS = {
    "airports": NASRAirportDB,
    "obstacles": ObstacleDB,
    "water": WaterDB,
    "highways": HighwayDB,
}
# makerplane-data's pack_meta kind for each (packtools/sources.py).
KIND = {"airports": "navdata", "obstacles": "obstacles", "water": "water",
        "highways": "highways"}


def _rows(what, n):
    for i in range(n):
        pad = os.urandom(200)
        if what == "airports":
            yield (str(i), LAT, LON, pad)
        elif what == "obstacles":
            yield (str(i), LAT, LON, pad)
        elif what == "water":
            yield (i, LAT, LAT + .1, LON, LON + .1, pad)
        else:
            yield (i, pad)


def make_pack(path, what, *, kind="same", rows=2000):
    """A pack of type *what*; ``kind`` is its pack_meta kind ("same" for the
    right one, None for a pre-pack_meta pack)."""
    con = sqlite3.connect(str(path))
    con.executescript(SCHEMAS[what])
    con.executemany(INSERT[what], _rows(what, rows))
    if kind is not None:
        con.execute("CREATE TABLE pack_meta (key TEXT PRIMARY KEY, value TEXT)")
        con.execute("INSERT INTO pack_meta VALUES ('kind', ?)",
                    (KIND[what] if kind == "same" else kind,))
    con.commit()
    con.close()
    return path


def _truncate(path, keep=0.5):
    size = path.stat().st_size
    with open(path, "r+b") as f:
        f.truncate(int(size * keep))
    return path


def _query(db):
    """Run the reader's range query to exhaustion; must not raise."""
    if isinstance(db, NASRAirportDB):
        return list(db.airports_in_range(LAT, LON, 30))
    if isinstance(db, ObstacleDB):
        return list(db.obstacles_in_range(LAT, LON, 30, min_agl_ft=0))
    if isinstance(db, WaterDB):
        return list(db.polygons_in_range(LAT, LON, 30))
    return list(db.polylines_in_range(LAT, LON, 30))


def _other(what):
    return {"airports": "obstacles", "obstacles": "airports",
            "water": "highways", "highways": "water"}[what]


@pytest.mark.parametrize("what", sorted(READERS))
def test_a_good_pack_is_ready(tmp_path, what):
    db = READERS[what](make_pack(tmp_path / "p.sqlite", what))
    assert db.ready


def test_highway_open_logs_the_highest_id_without_a_count(tmp_path, caplog):
    """PIBOOT2: the open reads max(rowid), not count(*), which read every
    page of a 403 MB pack at each start. The fixture's ids run 0..1999, so a
    count would log 2000."""
    with caplog.at_level(logging.INFO, logger="pyefis.instruments.ai.highway_db"):
        db = HighwayDB(make_pack(tmp_path / "highways.sqlite", "highways"))
    assert db.ready
    assert "highways.sqlite open, polyline ids up to 1999" in caplog.text


@pytest.mark.parametrize("what", sorted(READERS))
def test_a_pack_without_pack_meta_is_still_read(tmp_path, what):
    """Packs published before pack_meta existed carry no header."""
    db = READERS[what](make_pack(tmp_path / "p.sqlite", what, kind=None))
    assert db.ready


@pytest.mark.parametrize("what", sorted(READERS))
def test_another_readers_pack_is_refused(tmp_path, what):
    """A pack of another kind (no expected table) -- e.g. obstacles.sqlite
    named in nasr_db_path."""
    db = READERS[what](make_pack(tmp_path / "p.sqlite", _other(what)))
    assert not db.ready
    assert _query(db) == []


@pytest.mark.parametrize("what", sorted(READERS))
def test_a_pack_whose_header_names_another_kind_is_refused(tmp_path, what):
    db = READERS[what](make_pack(tmp_path / "p.sqlite", what,
                                 kind="airspace"))
    assert not db.ready
    assert _query(db) == []


@pytest.mark.parametrize("keep", [0.5, 0.95])
@pytest.mark.parametrize("what", sorted(READERS))
def test_a_truncated_pack_is_refused(tmp_path, what, keep, caplog):
    """Cut in half, or only the tail lost (an interrupted copy) -- where
    the first pages, and so a probe query, still read fine."""
    path = _truncate(make_pack(tmp_path / "p.sqlite", what), keep)
    with caplog.at_level(logging.WARNING):
        db = READERS[what](path)
    assert not db.ready
    assert _query(db) == []
    # The message names the cause (not just "malformed"); the tmp path
    # itself contains "truncated", so match the format.
    assert any("truncated (" in r.getMessage() for r in caplog.records)


@pytest.mark.parametrize("what", sorted(READERS))
def test_a_file_that_is_not_sqlite_is_refused(tmp_path, what):
    path = tmp_path / "p.sqlite"
    path.write_bytes(b"<html>503 Service Unavailable</html>" * 50)
    db = READERS[what](path)
    assert not db.ready
    assert _query(db) == []


@pytest.mark.parametrize("what", sorted(READERS))
def test_a_missing_pack_is_not_created(tmp_path, what):
    path = tmp_path / "absent.sqlite"
    db = READERS[what](path)
    assert not db.ready
    assert not path.exists()


def test_the_reader_cannot_write_the_pack(tmp_path):
    db = ObstacleDB(make_pack(tmp_path / "p.sqlite", "obstacles"))
    with pytest.raises(sqlite3.OperationalError, match="readonly"):
        db._con.execute("DELETE FROM obstacles")


def test_a_refused_pack_logs_one_line(tmp_path, caplog):
    path = make_pack(tmp_path / "p.sqlite", "obstacles", kind="water")
    with caplog.at_level(logging.DEBUG, logger=pack_reader.__name__):
        ObstacleDB(path)
    lines = [r for r in caplog.records if r.name == pack_reader.__name__]
    assert len(lines) == 1
    assert "pack kind 'water'" in lines[0].getMessage()


def test_a_path_with_uri_characters_opens(tmp_path):
    """The path goes into a file: URI; '?' and '#' must not cut it."""
    d = tmp_path / "a b?c#d"
    d.mkdir()
    assert ObstacleDB(make_pack(d / "p.sqlite", "obstacles")).ready


# --- the SVS: a corrupt airports pack must not count as a GL failure -------

@pytest.mark.parametrize("corrupt", ["truncated", "wrong_kind"])
def test_near_airport_on_a_corrupt_pack_keeps_the_svs(tmp_path, monkeypatch,
                                                      corrupt):
    """The GL draw calls ``near_airport`` every frame (svs_gl.py
    ``_near_airport``). On a corrupt pack that query raised inside the draw,
    ``_gl_draw_failures`` advanced, and after three frames the SVS showed
    UNAVAIL for the rest of the session."""
    from PyQt6.QtGui import QImage, QPainter

    import pyefis.instruments.ai.svs_gl as svs_gl
    from pyefis.instruments.ai.svs import SVSRenderer

    if corrupt == "truncated":
        pack = _truncate(make_pack(tmp_path / "airports.sqlite", "airports"))
    else:
        pack = make_pack(tmp_path / "airports.sqlite", "obstacles")

    class NearAirportGL:
        """The real renderer's per-frame airport query, without GL."""
        def __init__(self, parent):
            self._parent = parent

        def draw(self, p, w, h, lat, lon, *a, **kw):
            self._parent.near_airport(lat, lon)

    monkeypatch.setattr(svs_gl, "SVSGLRenderer", NearAirportGL)
    r = SVSRenderer({"enabled": True, "tile_path": str(tmp_path),
                     "renderer": "opengl", "nasr_db_path": str(pack),
                     "airport_proximity_nm": 5.0})
    for i in range(4):
        img = QImage(64, 48, QImage.Format.Format_RGB32)
        painter = QPainter(img)
        try:
            # Move between frames so the proximity cache re-queries.
            r.draw(painter, 64, 48, LAT + i * 0.05, LON, 3000.0,
                   0.0, 0.0, 0.0, 12.0)
        finally:
            painter.end()
    assert r._gl_draw_failures == 0
    assert not r.gl_failed


# --- the moving map's navaid layers --------------------------------------

class _Owner:
    perf = None

    def __init__(self, **opts):
        for k, v in opts.items():
            setattr(self, k, v)


def _frame():
    return SimpleNamespace(lat0=LAT, lon0=LON, range_nm=10.0, w=400, h=300)


def _navaid_layers():
    from pyefis.instruments.map.layers import navaids
    return [navaids.NavaidsLayer, navaids.FixesLayer, navaids.AirwaysLayer]


@pytest.mark.parametrize("i", range(3))
def test_a_missing_navaids_pack_is_not_created(tmp_path, caplog, i):
    """A bare ``sqlite3.connect`` created the missing pack as an empty
    database, and the worker then logged a traceback on every frame."""
    cls = _navaid_layers()[i]
    path = tmp_path / "navaids.sqlite"
    lay = cls()
    with caplog.at_level(logging.DEBUG):
        lay.configure(_Owner(navaid_db_path=str(path)))
        for _ in range(3):
            assert lay._snapshot(_frame(), lay._max_range) is None
    assert not path.exists()
    assert lay._worker is None            # nothing to collect, no thread
    assert lay.is_settled(_frame())
    lines = [r for r in caplog.records if r.name == pack_reader.__name__]
    assert len(lines) == 1, [r.getMessage() for r in caplog.records]
    assert "not found" in lines[0].getMessage()


def _navaids_pack(path):
    con = sqlite3.connect(str(path))
    con.executescript("""
        CREATE TABLE navaids (id TEXT, type TEXT, freq TEXT, lat REAL, lon REAL);
        CREATE TABLE fixes (id TEXT, lat REAL, lon REAL);
        CREATE TABLE awy_segments (awy_id TEXT, lat1 REAL, lon1 REAL,
          lat2 REAL, lon2 REAL);
        CREATE TABLE pack_meta (key TEXT PRIMARY KEY, value TEXT);
        INSERT INTO pack_meta VALUES ('kind', 'navaids');
        INSERT INTO navaids VALUES ('ABC', 'VORTAC', '112.30', 32.9, -97.0);
        INSERT INTO fixes VALUES ('FIXXA', 32.9, -97.0);
        INSERT INTO awy_segments VALUES ('V27', 32.8, -97.0, 33.0, -97.0);""")
    con.commit()
    con.close()
    return path


@pytest.mark.parametrize("i", range(3))
def test_a_navaids_pack_opens_read_only(tmp_path, i):
    lay = _navaid_layers()[i]()
    lay.configure(_Owner(navaid_db_path=str(
        _navaids_pack(tmp_path / "navaids.sqlite"))))
    assert lay._con is not None
    assert lay._query(lay._con, LAT, LON, 10.0)
    with pytest.raises(sqlite3.OperationalError, match="readonly"):
        lay._con.execute("DELETE FROM navaids")


@pytest.mark.parametrize("i", range(3))
def test_a_wrong_kind_navaids_pack_disables_the_layer(tmp_path, i):
    lay = _navaid_layers()[i]()
    lay.configure(_Owner(navaid_db_path=str(
        make_pack(tmp_path / "navaids.sqlite", "obstacles"))))
    assert lay._con is None
    assert lay._snapshot(_frame(), lay._max_range) is None
    assert lay._worker is None
