"""BRF10 (pyEfis#791, audit SM8): one tile cache per tile tree and one
airports connection per pack, whoever reads them.

The SVS and the moving map each opened the same packs: two ``TileCache``s
over one GLO-30 tree (up to nine 52 MB tiles each) and four connections to
``airports.sqlite``. The pyramid cache was bounded by tile count, about
1.6 GB at L2 by arithmetic. These tests pin the sharing and the byte caps.
"""
import gc
import threading

import numpy as np
import pytest

from pyefis.instruments.ai import svs as svs_mod
from pyefis.instruments.ai.airport_db import NASRAirportDB
from pyefis.instruments.ai.svs import (SRTM3_SAMPLES, SVSRenderer, TileCache,
                                       _ByteLRU, shared_tile_cache, tile_name)
from pyefis.instruments.map.layers.airports import AirportsLayer
from pyefis.instruments.map.layers.terrain import TerrainLayer
from tests.instruments.test_map_airports_one_query import _mkdb

LAT0, LON0 = 39.0, -117.0


# --- byte-bounded LRU ------------------------------------------------------

def _arr(nbytes):
    return np.zeros(nbytes, dtype=np.uint8)


def test_byte_lru_evicts_oldest_past_the_byte_cap():
    lru = _ByteLRU(max_bytes=300)
    for k in "abc":
        lru.put(k, _arr(100))
    assert len(lru) == 3 and lru.nbytes == 300
    lru.get("a")                      # a is now the most recent
    lru.put("d", _arr(100))
    assert "b" not in lru and {"a", "c", "d"} <= set(lru._d)
    assert lru.nbytes == 300


def test_byte_lru_keeps_the_newest_entry_even_when_it_alone_is_too_big():
    lru = _ByteLRU(max_bytes=100)
    lru.put("a", _arr(50))
    lru.put("big", _arr(500))
    assert list(lru._d) == ["big"] and lru.nbytes == 500


def test_byte_lru_counts_none_as_zero_and_honours_the_item_cap():
    lru = _ByteLRU(max_bytes=10, max_items=3)
    for k in "abcd":
        lru.put(k, None)
    assert list(lru._d) == ["b", "c", "d"] and lru.nbytes == 0


def _tile_dir(tmp_path, lats, elevation=100):
    for lat in lats:
        d = tmp_path / "srtm3" / ("N%02d" % lat)
        d.mkdir(parents=True, exist_ok=True)
        np.full((SRTM3_SAMPLES, SRTM3_SAMPLES), elevation,
                dtype=">i2").tofile(d / f"{tile_name(lat, 0)}.hgt")
    return tmp_path / "srtm3"


def test_native_tiles_are_bounded_by_bytes(tmp_path):
    root = _tile_dir(tmp_path, range(5))
    one = SRTM3_SAMPLES * SRTM3_SAMPLES * 4          # float32 in memory
    cache = TileCache(root, max_tiles=None, max_bytes=2 * one)
    for lat in range(5):
        assert cache.get(lat, 0) is not None
    assert len(cache._cache) == 2
    assert cache._tiles.nbytes == 2 * one


def test_default_budgets_bound_the_pyramid_far_below_the_old_count_cap():
    # 512 L2 GLO-30 tiles (1801 x 1801 float32) was the old ceiling.
    old_l2 = 512 * 1801 * 1801 * 4
    assert svs_mod.MIP_TILE_BYTES < old_l2 / 4
    # Native: nine tiles, at most nine GLO-30 tiles' bytes -- never more
    # than one of the old per-widget caches held, at either tile size.
    assert svs_mod.NATIVE_TILE_COUNT == 9
    assert svs_mod.NATIVE_TILE_BYTES == 9 * 3601 * 3601 * 4


def test_native_tiles_are_bounded_by_count_too(tmp_path):
    root = _tile_dir(tmp_path, range(12))
    cache = TileCache(root)                       # SRTM3: 5.8 MB each
    for lat in range(12):
        cache.get(lat, 0)
    assert len(cache._cache) == 9


def test_clear_empties_every_cache(tmp_path):
    root = _tile_dir(tmp_path, [0])
    cache = TileCache(root)
    cache.get(0, 0)
    cache.get_mask(0, 0, 1)
    cache.clear()
    assert len(cache._cache) == 0 and cache._tiles.nbytes == 0
    assert len(cache._wmask) == 0


# --- one TileCache per tree ------------------------------------------------

def test_shared_tile_cache_is_one_object_per_tree(tmp_path):
    root = _tile_dir(tmp_path, [0])
    a = shared_tile_cache(root)
    assert shared_tile_cache(str(root)) is a
    assert shared_tile_cache(root / ".") is a
    other = _tile_dir(tmp_path / "x", [0])
    assert shared_tile_cache(other) is not a


def test_shared_tile_cache_dies_with_its_last_reader(tmp_path):
    root = _tile_dir(tmp_path, [0])
    a = shared_tile_cache(root)
    a.get(0, 0)
    del a
    gc.collect()
    assert str(root.resolve()) not in svs_mod._shared_tile_caches
    assert shared_tile_cache(root)._tiles.nbytes == 0


class _MapOwner:
    perf = None
    terrain_mode = "relief"

    def __init__(self, **opts):
        for k, v in opts.items():
            setattr(self, k, v)

    def update(self):
        pass


def test_svs_and_map_terrain_hold_one_cache(tmp_path):
    root = _tile_dir(tmp_path, [0])
    svs = SVSRenderer({"enabled": True, "tile_path": str(root)})
    lay = TerrainLayer()
    lay.configure(_MapOwner(tile_path=str(root)))
    assert lay._cache is svs.cache
    tile = svs.cache.get(0, 0)
    assert lay._cache.get(0, 0) is tile          # one copy in memory


# --- one airports connection per pack --------------------------------------

@pytest.fixture
def pack(tmp_path):
    p = tmp_path / "airports.sqlite"
    _mkdb(p, n=40)
    return p


def test_airport_readers_of_one_pack_share_a_connection(pack, tmp_path):
    a = NASRAirportDB(str(pack), paved_only=True)
    b = NASRAirportDB(str(pack), paved_only=False)
    assert a._con is b._con and a._lock is b._lock
    other = tmp_path / "other.sqlite"
    _mkdb(other, n=5)
    assert NASRAirportDB(str(other))._con is not a._con


def test_the_paved_filter_stays_per_reader(pack):
    paved = NASRAirportDB(str(pack), paved_only=True)
    every = NASRAirportDB(str(pack), paved_only=False)
    soft = {"TURF", "GRVL", "WATER", "DIRT"}
    every_rwys = [r for a in every.airports_in_range(LAT0, LON0, 200)
                  for r in a.runways]
    paved_rwys = [r for a in paved.airports_in_range(LAT0, LON0, 200)
                  for r in a.runways]
    assert any(r.surface in soft for r in every_rwys)
    assert paved_rwys and not any(r.surface in soft for r in paved_rwys)


def test_svs_map_and_caution_terrain_open_one_connection(pack, tmp_path):
    root = _tile_dir(tmp_path, [0])
    svs = SVSRenderer({"enabled": True, "nasr_db_path": str(pack)})
    apt = AirportsLayer()
    apt.configure(_MapOwner(nasr_db_path=str(pack)))
    ter = TerrainLayer()
    ter.configure(_MapOwner(nasr_db_path=str(pack), tile_path=str(root),
                            terrain_mode="caution"))
    cons = {id(svs.airport_db._con), id(apt._db_all._con),
            id(ter._apt_db._con)}
    assert len(cons) == 1


def test_a_shared_connection_answers_concurrent_readers(pack):
    """The SVS worker, the map's airports worker and its terrain worker
    query one connection at once; each must get its own full answer."""
    readers = [NASRAirportDB(str(pack), paved_only=bool(i % 2))
               for i in range(6)]
    want = {i: sorted((a.icao, len(a.runways))
                      for a in r.airports_in_range(LAT0, LON0, 200))
            for i, r in enumerate(readers)}
    errors, got = [], {}

    def run(i, r):
        try:
            for _ in range(20):
                res = sorted((a.icao, len(a.runways))
                             for a in r.airports_in_range(LAT0, LON0, 200))
                if res != want[i]:
                    errors.append((i, len(res), len(want[i])))
            got[i] = True
        except Exception as e:                    # pragma: no cover
            errors.append(repr(e))

    threads = [threading.Thread(target=run, args=(i, r))
               for i, r in enumerate(readers)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)
    assert not errors and len(got) == len(readers)


def test_a_missing_pack_is_not_ready_and_registers_nothing(tmp_path):
    from pyefis.common import pack_reader
    before = len(pack_reader._shared_packs)
    db = NASRAirportDB(str(tmp_path / "absent.sqlite"))
    assert not db.ready
    assert list(db.airports_in_range(LAT0, LON0, 50) or []) == []
    assert len(pack_reader._shared_packs) == before
