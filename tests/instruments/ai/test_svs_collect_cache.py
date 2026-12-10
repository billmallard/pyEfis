"""
BRF10 (pyEfis#791): the SVS collectors hand the GL side the same array
until their input changes.

The GL text path (``svs_gl._draw_text_quads_cached``) re-converts and
re-uploads a slot's VBO only when the array it is handed is a different
object. A collector that builds a fresh array every frame therefore costs
an emit loop and an upload per frame (audit SM6: the runway designators).
These tests pin identity across frames, and the rebuild on each input that
must move it.
"""
import pytest

from pyefis.instruments.ai.airport_db import AirportRecord, RunwayRecord
from pyefis.instruments.ai.svs import SVSRenderer

FT_PER_DEG = 364491.0
LAT0, LON0 = 34.25, -118.75
RWY_LEN_FT = 6000.0
ATLAS = {c: (0.0, 0.0, 0.1, 0.1) for c in "0123456789LCR"}


def _airports(icao="KTST"):
    rwy = RunwayRecord(
        airport_id="TST", name="18/36",
        thr1_lat=LAT0, thr1_lon=LON0, thr1_elev_ft=100.0,
        thr2_lat=LAT0 + RWY_LEN_FT / FT_PER_DEG, thr2_lon=LON0,
        thr2_elev_ft=100.0, length_ft=RWY_LEN_FT, bearing_deg=0.0,
        width_ft=100.0, thr1_designator="18L", thr2_designator="36R")
    return [AirportRecord(icao=icao, name="Test", ref_lat=LAT0,
                          ref_lon=LON0, elev_ft=100.0, runways=[rwy])]


class _StubAirportDB:
    ready = True

    def __init__(self):
        self.records = _airports()

    def airports_in_range(self, lat, lon, range_nm):
        return list(self.records)


@pytest.fixture
def svs():
    r = SVSRenderer({"enabled": True})
    r.airport_db = _StubAirportDB()
    r._collect_range_nm = 8.0
    # The async airports collector is not under test: hand every frame
    # the same materialised list, the way a settled cache does.
    r._test_airports = list(r._airports_in_range(LAT0, LON0))
    r._get_airports_cached = lambda lat, lon: r._test_airports
    return r


def _designators(r, lat=LAT0, lon=LON0, atlas=ATLAS):
    return r._collect_runway_designator_quads(
        lat, lon, 500.0, 8.0, 0.0, atlas)


def test_designator_quads_are_the_same_array_across_frames(svs):
    first = _designators(svs)
    assert first is not None and first.shape[1] == 5
    for _ in range(5):
        assert _designators(svs) is first


def test_designator_quads_rebuild_when_the_airports_list_lands(svs):
    first = _designators(svs)
    # The async airports cache promotes a new list object; the content is
    # identical here, so only identity can trigger the rebuild.
    svs._test_airports = list(svs._airports_in_range(LAT0, LON0))
    second = _designators(svs)
    assert second is not first
    assert (second == first).all()
    assert _designators(svs) is second


def test_designator_quads_rebuild_on_movement(svs):
    first = _designators(svs)
    moved = _designators(svs, lat=LAT0 + 0.05)
    assert moved is not first


def test_designator_quads_rebuild_on_a_new_atlas(svs):
    first = _designators(svs)
    atlas2 = dict(ATLAS)
    assert _designators(svs, atlas=atlas2) is not first


def test_designator_quads_rebuild_when_detail_distance_changes(svs):
    first = _designators(svs)
    svs.detail_distance_nm = 0.0
    assert _designators(svs) is None
    svs.detail_distance_nm = 3.0
    assert _designators(svs) is not None


def test_markings_and_polygons_pick_up_a_landed_airports_list(svs):
    """A collector that ran on the cold (empty) airports list must rebuild
    when the list lands, even though the position key has not moved."""
    real = svs._test_airports
    svs._test_airports = []
    assert svs._collect_runway_markings(LAT0, LON0, 500.0, 8.0, 0.0) is None
    assert svs._collect_runway_polygons(LAT0, LON0, 500.0, 8.0) is None
    svs._test_airports = real
    marks = svs._collect_runway_markings(LAT0, LON0, 500.0, 8.0, 0.0)
    polys = svs._collect_runway_polygons(LAT0, LON0, 500.0, 8.0)
    assert marks is not None and polys is not None
    assert svs._collect_runway_markings(LAT0, LON0, 500.0, 8.0, 0.0) is marks
    assert svs._collect_runway_polygons(LAT0, LON0, 500.0, 8.0) is polys
