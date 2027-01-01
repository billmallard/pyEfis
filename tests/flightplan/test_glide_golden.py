#  SPDX-License-Identifier: GPL-2.0-or-later
"""The glide reachable-airport list and the nearest page name the same
airports (GLIDE3, fix-gateway#614, AER-8478; pyEfis docs/glide_guidance.md
section 1.2, Architecture item 5).

fix-gateway's ``glide`` plugin reads the airports pack with its own reader,
since fix-gateway cannot import pyEfis. Its ``GLDAPT<j>`` idents must
resolve here as Direct-To targets, and its elevations and runways must be
the ones the nearest page shows. So both repos hold one golden file:
``fixtures/glide_golden/golden.json`` is what ``WaypointIndex.nearest()``
lists for each fixture pack (airports only, heliports excluded, as the glide
plugin's stock config does). fix-gateway asserts its reader against the same
file in ``tests/plugins/glide/test_packs.py``. A change to the airport rules
here fails this test, and the golden file and its twin then change together.
"""

import hashlib
import json
import sqlite3
from pathlib import Path

import pytest

from pyefis.flightplan.waypoints import WaypointIndex

FIXTURES = Path(__file__).parent / "fixtures" / "glide_golden"

# The fixtures and the golden file are one artifact in two repos; the same
# hash is pinned in fix-gateway's twin.
FIXTURE_SHA256 = "55256ef16ce58f523fa50e2ab3c99f2661e3f69583b4e4889b1819c9542775f2"


def test_the_shared_fixtures_are_the_ones_pinned():
    h = hashlib.sha256()
    for name in ("airports_nasr.sql", "airports_legacy.sql", "golden.json"):
        h.update((FIXTURES / name).read_bytes())
    assert h.hexdigest() == FIXTURE_SHA256


@pytest.mark.parametrize("name", ["airports_nasr.sql", "airports_legacy.sql"])
def test_nearest_lists_the_golden_airports(tmp_path, name):
    db = tmp_path / "airports.sqlite"
    con = sqlite3.connect(db)
    con.executescript((FIXTURES / name).read_text())
    con.commit()
    con.close()
    idx = WaypointIndex(airports_db_path=db, user_file=tmp_path / "user.json")
    rows = idx.nearest(0.0, 0.0, radius_nm=20000.0, limit=10000,
                       types=frozenset({"airport"}), exclude_site_types={"H"})
    got = sorted(({"ident": wp.id, "lat": wp.lat, "lon": wp.lon,
                   "elev_ft": wp.elev_ft, "runway_ft": rwy}
                  for wp, _dist, _brg, rwy in rows),
                 key=lambda r: (r["ident"], r["lat"]))
    assert got == json.loads((FIXTURES / "golden.json").read_text())[name]
    # Each listed ident resolves as a Direct-To target would.
    for row in got:
        assert any(e.lat == row["lat"] for e in idx.lookup(row["ident"])), row["ident"]
