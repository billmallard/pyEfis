"""
Synthetic Vision System (SVS) terrain renderer for the pyEfis AI widget.

Reads SRTM3 HGT tiles and projects a terrain grid into the AI viewport
using the same pixelsPerDeg coordinate frame as the Flight Path Marker.

GL-required: the only renderer is the GPU pipeline in svs_gl.py
(terrain heightmap mesh + every overlay). If a GL context cannot be
created — or any GL draw fails — the SVS disables itself permanently
for the process and the AI widget annunciates SVS UNAVAIL. There is
no CPU fallback (docs/svs_structural_plan.md P2): a silently degraded
terrain picture that omits obstacles is worse than an honest absence.

Tile format: 1°×1° HGT tiles, big-endian int16, square. Resolution
is inferred from file size per tile: 1201×1201 (SRTM3, 3 arc-sec) and
3601×3601 (1 arc-sec — Copernicus GLO-30 via tools/convert_glo30.py)
coexist in one tile tree. Void values (-32768) are treated as sea
level; GLO-30 has no voids.

SVS is disabled by default. Enable in screen YAML:
    svs:
        enabled: true
        range_nm: 30
        tile_path: /media/terrain/srtm3
"""

import math
import os
import sqlite3
import re
import struct
import threading
import logging
import time
import weakref
from collections import OrderedDict
from datetime import datetime, timezone
from pathlib import Path


# ---------------------------------------------------------------------------
# Lightweight per-frame profiler. Each named segment accumulates wall-clock
# time and a call count; once the report interval elapses we log a single
# summary line and reset. Enabled via ``perf_log: true`` in the SVS
# config block; zero overhead when disabled (the methods check a flag
# before doing any timing math).
# ---------------------------------------------------------------------------
class _SVSPerfLog:
    REPORT_INTERVAL_S = 2.0

    def __init__(self, enabled: bool = False):
        self.enabled = enabled
        self._accum: dict[str, int] = {}    # ns total since last report
        self._count: dict[str, int] = {}
        self._last_report = time.perf_counter() if enabled else 0.0
        self._gauges: dict[str, float] = {}  # last-value counters (not ns)
        # Every add_ns()/set_gauge() call used to come from the render
        # thread only. RD1's highways.worker_ms/segments/vertices are
        # recorded from the highway collect worker thread while the
        # render thread concurrently reports/times -- guard the shared
        # dicts so that isn't a data race.
        self._lock = threading.Lock()

    def time(self, name: str):
        """Context manager that times the with-block and adds it to
        the accumulator under *name*. No-ops cleanly when disabled."""
        if not self.enabled:
            return _NoopTimer()
        return _PerfTimer(self, name)

    def add_ns(self, name: str, ns: int):
        if not self.enabled:
            return
        with self._lock:
            self._accum[name] = self._accum.get(name, 0) + ns
            self._count[name] = self._count.get(name, 0) + 1

    def set_gauge(self, name: str, value: float):
        """Record a non-time count (e.g. ``highways.segments``) — the
        most recent value is reported each interval, not a total."""
        if not self.enabled:
            return
        with self._lock:
            self._gauges[name] = value

    def maybe_report(self, extra_lines=None, force: bool = False):
        if not self.enabled:
            return False
        now = time.perf_counter()
        if not force and now - self._last_report < self.REPORT_INTERVAL_S:
            return False
        elapsed = now - self._last_report
        with self._lock:
            accum = dict(self._accum)
            count = dict(self._count)
            gauges = dict(self._gauges)
            self._accum.clear()
            self._count.clear()
        lines = [f"SVS perf (last {elapsed:.1f}s):"]
        for name in sorted(accum, key=lambda k: -accum[k]):
            n = count[name]
            total_ms = accum[name] / 1e6
            per_call_ms = total_ms / n if n else 0
            pct = 100.0 * (accum[name] / 1e9) / elapsed
            lines.append(
                f"  {name:<30} {n:>5} calls  "
                f"{total_ms:>8.1f}ms total  "
                f"{per_call_ms:>7.2f}ms/call  "
                f"{pct:>5.1f}%")
        for name in sorted(gauges):
            lines.append(f"  {name:<30} {gauges[name]:>8.0f}")
        if extra_lines:
            lines.extend(extra_lines)
        log.info("\n".join(lines))
        self._last_report = now
        return True


class _PerfTimer:
    """Tiny context manager that records the with-block duration."""
    __slots__ = ("_p", "_name", "_t0")

    def __init__(self, p, name):
        self._p = p
        self._name = name

    def __enter__(self):
        self._t0 = time.perf_counter_ns()
        return self

    def __exit__(self, *exc):
        self._p.add_ns(self._name, time.perf_counter_ns() - self._t0)
        return False


class _NoopTimer:
    """Returned when profiling is off — zero allocation, zero work."""
    __slots__ = ()
    def __enter__(self): return self
    def __exit__(self, *exc): return False

import numpy as np
from PyQt6.QtGui import QColor, QPainter

from pyefis.instruments.ai import road_ribbon
from pyefis.instruments.ai import svs_lowres
from pyefis.instruments.ai import sun_position
from pyefis.instruments.ai import terrain_shading
from pyefis.instruments.ai.highway_db import FLAG_BRIDGE, FLAG_TUNNEL

log = logging.getLogger(__name__)

# SRTM3 tile constants
SRTM3_SAMPLES = 1201          # samples per side (includes 1-sample overlap)
SRTM3_VOID    = -32768        # void / no-data marker

# Named terrain palettes selectable via the `palette` SVS config key. Each maps
# the five clearance bands (safe, caution, warning, conflict, water). The RGB
# table lives in terrain_shading.PALETTES so the moving map reads the same
# band colours (SVSSHADE2). "clearance" is the stock scheme (the module COLOR_*
# constants); the others tune saturation / contrast. set_svs_config copies the
# chosen set onto the instance (self.c_*); palette_rgb01 hands them to the GL
# terrain shader as its COLOR_* uniforms (issue #394), falling back to the
# module constants when no palette was selected, so behaviour is identical
# unless a palette is named.
_PALETTES = {name: tuple(QColor(*rgb) for rgb in bands)
             for name, bands in terrain_shading.PALETTES.items()}

# Clearance colour bands (ft above terrain), the stock palette:
# safe (dark green, >= green threshold), caution (amber, yellow threshold to
# green), warning (dark red, 0 to yellow threshold), conflict (magenta,
# aircraft at or below terrain), water (ocean blue, SRTM void / open water).
(COLOR_SAFE, COLOR_CAUTION, COLOR_WARNING, COLOR_CONFLICT,
 COLOR_WATER) = _PALETTES[terrain_shading.DEFAULT_PALETTE]

# Sentinel written into elevation arrays where the source tile was void (ocean).
# Must be far enough negative that real below-sea-level terrain (≥ −430 m) is
# never mistaken for water.
_WATER_SENTINEL = -9999.0



# ---------------------------------------------------------------------------
# HGT tile reader
# ---------------------------------------------------------------------------

def tile_name(lat: int, lon: int) -> str:
    ns = "N" if lat >= 0 else "S"
    ew = "E" if lon >= 0 else "W"
    return f"{ns}{abs(lat):02d}{ew}{abs(lon):03d}"


def _hgt_path(tile_root: Path, lat: int, lon: int) -> Path | None:
    """Find the HGT file for the 1°×1° tile whose SW corner is (lat, lon)."""
    name = tile_name(lat, lon)
    ns_dir = f"{'N' if lat >= 0 else 'S'}{abs(lat):02d}"
    candidates = [
        tile_root / ns_dir / f"{name}.hgt",
        tile_root / f"{name}.hgt",
        tile_root / f"{name}.HGT",
    ]
    for p in candidates:
        if p.exists():
            return p
    return None


def load_tile(tile_root: Path, lat: int, lon: int) -> np.ndarray | None:
    """
    Load an HGT tile and return a square float32 NumPy array.
    Row 0 = northernmost row; column 0 = westernmost column.
    Resolution is inferred from the file size (1201 SRTM3 /
    3601 GLO-30 — any square side is accepted).
    Returns None if the tile file is not found.
    """
    path = _hgt_path(tile_root, lat, lon)
    if path is None:
        return None
    try:
        data = np.fromfile(path, dtype=">i2")
        n = int(round(data.size ** 0.5))
        if n * n != data.size:
            log.warning(f"SVS: tile {path} is not square "
                        f"({data.size} samples); skipped")
            return None
        data = data.reshape(n, n).astype(np.float32)
        data[data == SRTM3_VOID] = _WATER_SENTINEL
        return data
    except Exception as e:
        log.warning(f"SVS: failed to load tile {path}: {e}")
        return None


def _side_from_hgt_size(size: int) -> int | None:
    """Grid side implied by an ``>i2`` HGT file's byte size, or ``None`` if
    it is not a square tile. Mirrors ``build_water_masks.py``'s
    ``_side_from_file`` -- the ``.wmask`` sibling carries no header of its
    own, so its side is always read off the ``.hgt`` file next to it."""
    n = int(round((size / 2) ** 0.5))
    return n if n * n * 2 == size else None


def load_mask(hgt_path: Path) -> np.ndarray | None:
    """Load the row-packed 1-bit ``.wmask`` sibling of *hgt_path*
    (``tools/build_water_masks.py``'s output), or ``None`` if it is
    missing, malformed, or the sibling ``.hgt`` is unreadable -- an older
    pack edition with no water-mask channel. No header on either file:
    side is implied by the ``.hgt``'s byte size, packing is
    ``np.packbits(mask, axis=1)`` (MSB-first, trailing zero-bit row
    padding to a byte boundary, ``ceil(side/8)`` bytes/row)."""
    wmask_path = hgt_path.with_suffix(".wmask")
    if not wmask_path.exists():
        return None
    try:
        side = _side_from_hgt_size(hgt_path.stat().st_size)
        if side is None:
            return None
        row_bytes = -(-side // 8)          # ceil(side / 8)
        data = np.fromfile(wmask_path, dtype=np.uint8)
        if data.size != row_bytes * side:
            log.warning(f"SVS: mask {wmask_path} size {data.size} != "
                        f"expected {row_bytes * side} (side {side}); skipped")
            return None
        bits = np.unpackbits(data.reshape(side, row_bytes), axis=1)
        return bits[:, :side].astype(bool)
    except Exception as e:
        log.warning(f"SVS: failed to load mask {wmask_path}: {e}")
        return None


def elevation_at(tile: np.ndarray, tile_lat: int, tile_lon: int,
                 lat: float, lon: float) -> float:
    """Bilinear interpolation of elevation at (lat, lon) from a loaded
    tile (resolution taken from the tile's own shape)."""
    n = tile.shape[0]
    row_f = (tile_lat + 1.0 - lat) * (n - 1)
    col_f = (lon - tile_lon)       * (n - 1)
    row = int(row_f); col = int(col_f)
    row = max(0, min(row, n - 2))
    col = max(0, min(col, n - 2))
    dr = row_f - row; dc = col_f - col
    return (tile[row,   col  ] * (1 - dr) * (1 - dc) +
            tile[row,   col+1] * (1 - dr) *      dc  +
            tile[row+1, col  ] *      dr  * (1 - dc) +
            tile[row+1, col+1] *      dr  *      dc)


# ---------------------------------------------------------------------------
# Terrain cache — keeps recently used tiles in memory
# ---------------------------------------------------------------------------

class _ByteLRU:
    """Least-recently-used map bounded by the bytes of its values
    (``ndarray.nbytes``; a cached ``None`` counts 0) and, optionally, an
    entry count. Not thread-safe: TileCache calls it under its lock."""

    def __init__(self, max_bytes, max_items=None):
        self.max_bytes = int(max_bytes)
        self.max_items = max_items
        self.nbytes = 0
        self._d = OrderedDict()

    def __contains__(self, key):
        return key in self._d

    def __len__(self):
        return len(self._d)

    def get(self, key):
        """The value for *key*, marked most recent. Caller checks ``in``."""
        self._d.move_to_end(key)
        return self._d[key]

    def put(self, key, value):
        """Insert *key* unless present; evict oldest past either cap. The
        newest entry always stays, even when it alone exceeds the cap."""
        if key in self._d:
            return
        self._d[key] = value
        self.nbytes += getattr(value, "nbytes", 0)
        while len(self._d) > 1 and (
                self.nbytes > self.max_bytes
                or (self.max_items is not None
                    and len(self._d) > self.max_items)):
            _k, old = self._d.popitem(last=False)
            self.nbytes -= getattr(old, "nbytes", 0)


#: Native-tile budget: nine tiles, and never more than nine GLO-30 tiles'
#: bytes (3601 x 3601 float32, 52 MB each). The SVS heightmap patch reads
#: 2 x 2 tiles and a map window near the aircraft a few more; the count
#: keeps a shared cache of smaller SRTM3 tiles from growing past what one
#: of the old per-widget caches held.
NATIVE_TILE_COUNT = 9
NATIVE_TILE_BYTES = 9 * 3601 * 3601 * 4
#: Pyramid-tile budget. A map window's working set at any level is a few
#: tens of MB (docs/terrain_mip_pyramid.md); the old 512-tile count cap
#: allowed about 1.6 GB at L2.
MIP_TILE_BYTES = 256 * 1024 * 1024
#: Water-mask budget (one bool per pyramid node, a quarter of the
#: elevation tile it shadows). The entry cap bounds the cached Nones a
#: pack edition with no masks leaves behind.
MASK_TILE_BYTES = 64 * 1024 * 1024
MASK_TILE_ITEMS = 4096


class TileCache:
    def __init__(self, tile_root: Path,
                 max_tiles: int | None = NATIVE_TILE_COUNT,
                 max_bytes: int = NATIVE_TILE_BYTES,
                 mip_max_bytes: int = MIP_TILE_BYTES,
                 mask_max_bytes: int = MASK_TILE_BYTES):
        self.tile_root = tile_root
        # Bounded by bytes (BRF10) as well as by count: max_tiles keeps
        # the working set, max_bytes the memory whatever the tile size.
        self._tiles = _ByteLRU(max_bytes, max_tiles)
        # The async water collector samples elevations from a worker
        # thread while the render thread also reads tiles.
        self._lock = threading.Lock()
        # Coarse pyramid tiles are tiny (a whole national window fits), so
        # cache far more of them than native tiles (terrain_mip_pyramid.md).
        self._mip = _ByteLRU(mip_max_bytes)
        # Coarse whole-extent mosaics (one memmap per level) -- wide-range
        # renders slice these instead of opening hundreds of per-degree files
        # (docs/map_wide_range_perf_plan.md). Lazily loaded, kept resident.
        self._mosaic: dict[int, object] = {}
        # Water-mask pyramid (MP10c, briefs/map_gesture_perf_plan.md Track 2):
        # co-registered with _mip/_mosaic at the same keys. A value of None
        # is cached too (older pack edition with no .wmask sibling) so a
        # missing mask is not re-probed on disk every render.
        self._wmask = _ByteLRU(mask_max_bytes, MASK_TILE_ITEMS)
        self._mosaic_mask: dict[int, np.ndarray | None] = {}

    @property
    def _cache(self):
        """Native tiles held, keyed (lat, lon)."""
        return self._tiles._d

    def clear(self):
        """Drop every cached tile, mask and mosaic (a cold-cache benchmark)."""
        with self._lock:
            for lru in (self._tiles, self._mip, self._wmask):
                lru._d.clear()
                lru.nbytes = 0
            self._mosaic.clear()
            self._mosaic_mask.clear()

    def get(self, lat: int, lon: int) -> np.ndarray | None:
        key = (lat, lon)
        with self._lock:
            if key in self._tiles:
                return self._tiles.get(key)
        tile = load_tile(self.tile_root, lat, lon)
        if tile is not None:
            with self._lock:
                self._tiles.put(key, tile)
        return tile

    def get_mip(self, lat: int, lon: int, level: int) -> np.ndarray | None:
        """Coarse pyramid tile for (lat, lon) at ``level`` (0 = native).

        Levels >= 1 read a pre-built downsampled tile from
        ``<tile_root>/.mip/<level>/<NSdir>/<name>.hgt`` -- an ordinary smaller
        square ``>i2`` HGT (``load_tile`` infers the side from file size, and
        ``_sample`` keys off ``t.shape[0]``, so nothing else changes). A missing
        level file (an edition built without a pyramid) falls back to the native
        tile, so old data still renders -- just slow at range. Spec:
        docs/terrain_mip_pyramid.md."""
        if level <= 0:
            return self.get(lat, lon)
        key = (lat, lon, level)
        with self._lock:
            if key in self._mip:
                return self._mip.get(key)
        tile = load_tile(self.tile_root / ".mip" / str(level), lat, lon)
        if tile is None:
            return self.get(lat, lon)          # no pyramid here -> native
        with self._lock:
            self._mip.put(key, tile)
        return tile

    def get_mask(self, lat: int, lon: int, level: int) -> np.ndarray | None:
        """Water-coverage bitmask for the same ``(lat, lon)`` mip tile
        ``get_mip(lat, lon, level)`` reads, co-registered node-for-node
        with its elevation grid. ``None`` below level 1 (MP10a builds
        masks only for the downsampled pyramid, L=1..6 -- native tiles
        have no ``.wmask``) or when this pack edition has no mask sibling
        for that tile; callers fall back to the elevation-derived water
        heuristic in that case, so an older pack keeps rendering exactly
        as it did before this reader existed."""
        if level <= 0:
            return None
        key = (lat, lon, level)
        with self._lock:
            if key in self._wmask:
                return self._wmask.get(key)
        hgt_path = _hgt_path(self.tile_root / ".mip" / str(level), lat, lon)
        mask = load_mask(hgt_path) if hgt_path is not None else None
        with self._lock:
            self._wmask.put(key, mask)
        return mask

    def get_mosaic_mask(self, level: int) -> np.ndarray | None:
        """Water-coverage bitmask for the whole-extent mosaic at *level*,
        or ``None`` if this pack edition has none -- co-registered
        row/col with ``get_mosaic(level)``'s ``(memmap, meta)``, same
        ``rows``/``cols``/``spd``/``lat_n``/``lon_w`` convention."""
        with self._lock:
            if level in self._mosaic_mask:
                return self._mosaic_mask[level]
        mdir = self.tile_root / ".mip" / "mosaic"
        jp = mdir / f"L{level}.json"
        val = None
        if jp.exists():
            try:
                import json
                meta = json.loads(jp.read_text())
                wmask_path = jp.with_suffix(".wmask")
                rows, cols = meta["rows"], meta["cols"]
                row_bytes = -(-cols // 8)
                data = np.fromfile(wmask_path, dtype=np.uint8)
                if data.size == row_bytes * rows:
                    bits = np.unpackbits(data.reshape(rows, row_bytes), axis=1)
                    val = bits[:, :cols].astype(bool)
                elif data.size:
                    log.warning(f"SVS: mosaic mask L{level} size "
                                f"{data.size} != expected "
                                f"{row_bytes * rows}; skipped")
            except FileNotFoundError:
                pass
            except Exception as e:
                log.warning(f"SVS: mosaic mask L{level} unreadable: {e}")
        with self._lock:
            self._mosaic_mask[level] = val
        return val

    def get_mosaic(self, level: int):
        """Coarse whole-extent mosaic for ``level``, or ``None`` if not built.

        Returns ``(memmap, meta)`` for ``.mip/mosaic/L<level>.{hgt,json}`` -- one
        memory-mapped big-endian int16 array covering the tile tree's extent, so
        a wide-range render slices its window in a single vectorized bilinear
        instead of opening hundreds of per-degree files (the measured cold-I/O
        bottleneck; docs/map_wide_range_perf_plan.md). meta keys: rows, cols,
        spd (samples per degree), lat_n (north lat of row 0), lon_w (west lon of
        col 0). Row r -> lat = lat_n - r/spd; col c -> lon = lon_w + c/spd."""
        with self._lock:
            if level in self._mosaic:
                return self._mosaic[level]
        import json
        mdir = self.tile_root / ".mip" / "mosaic"
        jp = mdir / f"L{level}.json"
        dp = mdir / f"L{level}.hgt"
        val = None
        if jp.exists() and dp.exists():
            try:
                meta = json.loads(jp.read_text())
                arr = np.memmap(dp, dtype=">i2", mode="r",
                                shape=(meta["rows"], meta["cols"]))
                val = (arr, meta)
            except Exception as e:
                log.warning(f"SVS: mosaic L{level} unreadable: {e}")
        with self._lock:
            self._mosaic[level] = val
        return val

    def elevation(self, lat: float, lon: float) -> float:
        """Return MSL elevation in metres at (lat, lon), or 0.0 if no tile."""
        tile_lat = int(math.floor(lat))
        tile_lon = int(math.floor(lon))
        tile = self.get(tile_lat, tile_lon)
        if tile is None:
            return 0.0
        return elevation_at(tile, tile_lat, tile_lon, lat, lon)


_shared_tile_caches: "weakref.WeakValueDictionary" = (
    weakref.WeakValueDictionary())
_shared_tile_caches_lock = threading.Lock()


def shared_tile_cache(tile_root) -> TileCache:
    """The process's one ``TileCache`` for the tile tree at *tile_root*
    (BRF10, audit SM8). The SVS and the map's terrain layer read the
    same tree; each holding its own cache kept up to two copies of the
    same 52 MB tiles. The cache lives while any reader holds it."""
    root = Path(tile_root)
    try:
        key = str(root.resolve())
    except OSError:
        key = str(root)
    with _shared_tile_caches_lock:
        cache = _shared_tile_caches.get(key)
        if cache is None:
            cache = TileCache(root)
            _shared_tile_caches[key] = cache
        return cache


# ---------------------------------------------------------------------------
# SVS renderer
# ---------------------------------------------------------------------------

NM_TO_DEG = 1.0 / 60.0   # 1 NM ≈ 1/60 degree latitude

# SVSFLOOR1 (AER-6595): the camera never goes below the drawn surface. An
# aircraft cannot be under the ground, so a camera height under the terrain
# or the runway we draw is an input that disagrees with our data: a sim
# runway at a different height from NASR's threshold, DEM error, or a wrong
# height source. The camera is lifted to the surface plus an eye height.
# Up to the band it is lifted silently; past it, it is still lifted and the
# AI shows SVS HGT. The band is Bill's ruling (30 ft; up to 50 ft only on
# measured sim-versus-NASR runway differences). The tag clears a few feet
# inside the band, so a height that hovers at the edge does not flicker it.
SVS_EYE_HEIGHT_FT = 5.0
SVS_FLOOR_BAND_FT = 30.0
SVS_FLOOR_TAG_CLEAR_FT = 5.0
# Only airports whose reference point is this close are tested for a runway
# under the aircraft: the longest runway is under 3 NM.
_FLOOR_AIRPORT_NM = 3.0

class SVSRenderer:
    """
    Projects a terrain grid into the AI viewport.

    Coordinate convention matches the AI + FPM: the viewport centre is the
    aircraft reference (pitch=0, roll=0). pixelsPerDeg converts angular
    offsets to pixels. The terrain is projected point-by-point: for each
    grid sample we compute its bearing and elevation angle relative to the
    aircraft, then map those to (x, y) in the AI viewport using the same
    roll/pitch transform as the FPM.
    """

    def __init__(self, config: dict):
        self.enabled      = config.get("enabled", False)
        # GL-required: the legacy tier names (cpu_sparse/dense/ultra,
        # polar) are accepted for config compatibility but ignored.
        _renderer_cfg = config.get("renderer", "opengl")
        if _renderer_cfg != "opengl":
            log.warning(
                "SVS: renderer '%s' is deprecated — the SVS is "
                "GL-required and the key is ignored", _renderer_cfg)
        self.renderer     = "opengl"
        # range_nm cap. Default 50 NM matches the GL heightmap patch
        # (2 deg = ~120 NM wide at mid-latitudes; 50 NM cap leaves
        # comfortable margin against patch-edge sampling). The
        # previous 30 NM default was from the CPU era when polar
        # mesh density was the bottleneck.
        self.range_nm     = float(config.get("range_nm", 50))
        # Cap on the GL heightmap patch texture dimension. A 2x2-deg
        # patch of 1-arc-sec tiles is natively 7202 px — beyond the
        # Pi V3D's max texture size and 207 MB of R32F — so the patch
        # builder decimates by 2 to ~3601 px (~60 m effective, still
        # finer than SRTM3's 90 m). CPU elevation sampling always uses
        # full native resolution from disk.
        self.heightmap_max_px = int(config.get("heightmap_max_px", 4096))
        # Distance haze (P7): exponential fog toward a washed-out
        # horizon tone. Adds depth perception and hides far-field LOD.
        # Terrain and water fog fully; awareness symbology (obstacles,
        # runway surface, flags) at reduced strength; markings and
        # text not at all.
        self.haze = bool(config.get("haze", True))
        self.haze_distance_nm = float(config.get("haze_distance_nm", 40.0))
        # Depth-perception aids (after KRIL flight feedback):
        # safe_gradient blends the SAFE band by clearance — terrain
        # approaching the green threshold warms toward olive/tan, so
        # rising ground visibly ramps long before it trips amber.
        # terrain_texture is the amplitude of a world-anchored
        # procedural noise modulation, strong near and faded by ~4 NM
        # — restores the texture gradient / optic flow the eye uses
        # to read slope and closure (0 disables).
        self.safe_gradient = bool(config.get("safe_gradient", True))
        # SVSSHADE2: `relief` (default) paints the map's hypsometric base
        # under the hazard bands; `clearance` is the all-over clearance
        # colouring from before (safe_gradient applies only there).
        self.terrain_shading = terrain_shading.shading_mode(
            config.get("terrain_shading", terrain_shading.DEFAULT_SHADING))
        # SVSNIGHT1: the light the scene is drawn in -- `day` (stock) or
        # `night` -- and whether the panel dimmer (FIX key DIM) scales
        # the scene's luminance. Alert colours change with neither.
        self.scene_palette = terrain_shading.scene_palette(
            config.get("scene_palette",
                       terrain_shading.DEFAULT_SCENE_PALETTE))
        self.follow_dimmer = bool(config.get("follow_dimmer", True))
        self._dim_item = None
        self.terrain_texture = float(config.get("terrain_texture", 0.35))
        # World-anchored surface grid (NASA-SVS style fishnet), 300 m
        # cells draped on the terrain and gaussian-faded by ~2 NM.
        # Unlike the deleted mesh wireframe (camera-relative), this is
        # glued to the GROUND: cells foreshorten on rising slopes and
        # stream past with motion — the strongest foreground slope /
        # closure cue available. Value = darkening amplitude, 0 = off.
        self.terrain_grid = float(config.get("terrain_grid", 0.35))
        # SVSLOWRES1 (svs_lowres.py): the terrain drawn at this fraction
        # of the AI's linear size and scaled up under full-resolution
        # overlays and symbology. 1.0 (the default) is full resolution.
        self.render_scale = svs_lowres.render_scale(
            config.get("render_scale", svs_lowres.DEFAULT_RENDER_SCALE))
        # SVSSUN1 spike (#871): light the terrain from the real sun
        # instead of the fixed high-northwest light. Off by default.
        # sun_time_utc pins the clock (ISO 8601) for captures; empty =
        # the system clock.
        self.sun_lighting = bool(config.get("sun_lighting", False))
        self.sun_time_utc = sun_position.parse_utc(
            config.get("sun_time_utc"))
        tile_path         = config.get("tile_path", "")
        self.cache        = (shared_tile_cache(tile_path) if tile_path
                             else None)

        # Optional airport / runway database: the NASR pack (plus any
        # provider packs), with widths/markings/displaced thresholds for
        # Tier C rendering.
        from pyefis.instruments.ai.airport_db import make_airport_db
        self.airport_db = make_airport_db(config)
        # Within this distance, runways render with painted surface markings
        # (FAA AC 150/5340-1L). Beyond it, the symbol-style grey rectangle.
        self.detail_distance_nm = float(config.get("detail_distance_nm", 3.0))
        # Seconds over which the camera closes on a new position fix
        # (pose.py); 0 moves it to each fix at once, as before #1049.
        self.position_smoothing_s = float(
            config.get("position_smoothing_s", 1.0))
        # When the aircraft is within this distance of ANY airport in the
        # database, terrain colouring collapses to a 2-colour scheme:
        # SAFE (green) for terrain below the aircraft, CONFLICT (magenta)
        # for terrain above. The 500/1000 ft warning/caution bands are
        # suppressed — they would otherwise paint the whole pattern area
        # red on a normal landing approach. Set to 0 to disable.
        self.airport_proximity_nm = float(
            config.get("airport_proximity_nm",
                       terrain_shading.AIRPORT_PROXIMITY_NM))
        # Issue #32 Option B: the proximity collapse only applies to
        # terrain within this height above the nearest airport's field
        # elevation (the runway environment). Terrain rising above the
        # gate keeps its full red/amber clearance bands even inside
        # the proximity radius — a hillside a mile past the runway
        # must never render benign green.
        self.airport_gate_agl_ft = float(
            config.get("airport_gate_agl_ft",
                       terrain_shading.AIRPORT_GATE_AGL_FT))

        # Optional FAA DOF obstacle database. Renders towers, antennas,
        # tall buildings as vertical poles. ``obstacle_min_agl_ft`` filters
        # the ~636k nationwide records down to charted obstacles worth
        # showing (default 200 ft, matching the FAA charting threshold).
        from pyefis.instruments.ai.obstacle_db import ObstacleDB
        self.obstacle_db = ObstacleDB(config.get("dof_db_path", "") or None)
        self.obstacle_min_agl_ft = float(config.get("obstacle_min_agl_ft", 200.0))

        # Optional water-polygon database (oceans + lakes + rivers as
        # OSM / Natural Earth vector polygons). When configured, water
        # bodies are painted on top of the terrain layer with the
        # standard COLOR_WATER blue, fixing the "sea-level cells look
        # like SAFE-green terrain" problem the SRTM-only path leaves
        # at coastlines and over lakes.
        from pyefis.instruments.ai.water_db import WaterDB
        # water_max_vertices caps the per-polygon vertex count at load
        # time. OSM coastline polygons can carry thousands of vertices
        # at 30 m spacing — finer detail than the cockpit display can
        # resolve at typical SVS ranges, and a real CPU bottleneck on
        # the Python projection loop. None = use WaterDB's default.
        # Rows with stored triangles are exempt (#100) — the cap only
        # applies to legacy untessellated packs.
        self.water_db = WaterDB(
            config.get("water_db_path", "") or None,
            max_vertices=config.get("water_max_vertices"))
        # One-shot flag for the triangle/vertex mismatch warning in
        # _collect_water_sync (#100).
        self._water_index_warned = False
        # Major-highway polylines (issue #35) — OSM motorway/trunk
        # from tools/build_highway_db.py. Optional like everything.
        from pyefis.instruments.ai.highway_db import HighwayDB
        self.highway_db = HighwayDB(
            config.get("highway_db_path", "") or None)
        # Road ribbon appearance (RD1, issue #161, brief section 3.1).
        # Every default reproduces today's class/tier/20 NM behaviour —
        # only the drawn shape changes, from a 1 px GL_LINES hairline to
        # an extruded true-scale casing + fill ribbon. Editor-facing option
        # names carry the "svs_road_*" prefix (screenbuilder_factory.py's
        # _svs_props()); build_virtual_vfr strips "svs_" before this config
        # dict is built (same convention as water_db_path/highway_db_path
        # above), so the keys read here are unprefixed.
        self._road_width_m = dict(road_ribbon.DEFAULT_WIDTH_M)
        self._road_width_m.update(config.get("road_widths_m", {}) or {})
        self._road_casing_m = float(
            config.get("road_casing_m", road_ribbon.DEFAULT_CASING_M))
        self._road_min_px = float(
            config.get("road_min_px", road_ribbon.DEFAULT_MIN_PX))
        self._road_subdivide_m = float(
            config.get("road_subdivide_m", road_ribbon.DEFAULT_SUBDIVIDE_M))
        self._road_subdivide_nm = float(
            config.get("road_subdivide_nm",
                      road_ribbon.DEFAULT_SUBDIVIDE_NM))
        self._road_lift_ft = float(
            config.get("road_lift_ft", road_ribbon.DEFAULT_LIFT_FT))
        self._road_max_vertices = int(
            config.get("road_max_vertices",
                      road_ribbon.DEFAULT_MAX_VERTICES))
        self._road_color = road_ribbon.hex_to_rgba01(
            config.get("road_color", "#535353"))
        self._road_casing_color = road_ribbon.hex_to_rgba01(
            config.get("road_casing_color", "#4a4a4a"))
        _ts = terrain_shading
        self.green_ft = float(config.get("clearance_green_ft",
                                         _ts.CLEARANCE_GREEN_FT))
        self.yellow_ft = float(config.get("clearance_yellow_ft",
                                          _ts.CLEARANCE_YELLOW_FT))
        # Terrain colour palette: copy the named band colours onto the instance
        # (default "clearance" == the stock COLOR_* constants -> no change).
        _pal = _PALETTES.get(str(config.get("palette", "clearance")).lower(),
                             _PALETTES["clearance"])
        (self.c_safe, self.c_caution, self.c_warning,
         self.c_conflict, self.c_water) = _pal
        self.auto_range    = config.get("auto_range", True)
        self.min_range_nm  = float(config.get("min_range_nm", 8.0))
        # Hysteresis state for the collect-cache range bucket (AER-678).
        # See _update_collect_range_nm.
        self._collect_range_nm = None

        # OpenGL tier state — see docs/svs_opengl_plan.md. The renderer
        # is lazy-constructed inside draw(), so we can probe Qt's OpenGL
        # context capability at a point where a QPainter is available
        # rather than at SVSRenderer init time.
        self._gl_renderer        = None
        self._gl_init_attempted  = False
        # Set on any GL init/draw failure: SVS is permanently disabled
        # for this process and the AI widget annunciates SVS UNAVAIL.
        self.gl_failed           = False
        # Draw-time GL failures get a few full re-init attempts before
        # the permanent UNAVAIL (a transient hiccup must not blank the
        # SVS for the rest of a flight); init failures stay one-shot.
        self._gl_draw_failures   = 0
        # True only while the SVS actually painted terrain this frame. The AI
        # reads it to drop its brown fallback ground (showing sky in the gap
        # above the synthetic terrain) ONLY when SVS is genuinely drawing — so
        # any failure/empty frame falls back to the brown attitude ground.
        self.drew_terrain        = False
        # SVSFLOOR1: how far the camera height was under the drawn surface on
        # the last frame (ft, <= 0 when it was not), and whether that is past
        # the silent band. The AI reads height_tag to show SVS HGT.
        self.height_below_surface_ft = 0.0
        self.height_tag          = False
        # Field elevation (ft) of the nearest in-proximity airport, set by
        # near_airport() beside its cached boolean; None when not near one.
        self._near_airport_elev_ft = None

        # Per-frame profiler. ``perf_log: true`` in the SVS config
        # turns on a lightweight per-segment timing pass that prints a
        # summary line every couple of seconds. Off by default; zero
        # overhead when disabled.
        self._perf = _SVSPerfLog(
            enabled=bool(config.get("perf_log", False)))
        if self._perf.enabled:
            log.info("SVS perf logging enabled")

        # Shared "one collector refreshes at a time" slot (issue #74).
        # The water, highway, and obstacle workers used to fire together
        # when a position key rolled over, stacking their GIL-held Python
        # bursts into a single render-stalling spike on a low-level
        # approach (~42% of samples combined). A collector claims this
        # non-blocking before spawning; if another holds it the collector
        # serves its stale cache this round and tries again next frame, so
        # at most one worker's burst (~14%) overlaps the render thread.
        self._collect_slot = threading.Lock()
        # The collector caches (BRF10 replaced eight hand-rolled
        # cache/key/time triples with these two):
        #  - _async_state: key-based, rebuilt on a daemon worker while the
        #    render thread draws the previous value (_async_cache) --
        #    airports, obstacles, water, highways;
        #  - _keyed_state: key-based, rebuilt on the render thread
        #    (_keyed_cache) -- runway polygons, markings, designators,
        #    airport flags, airport proximity.
        self._async_state = {}
        self._keyed_state = {}
        # Cross-thread wake signal (AER-1714). Every _async_cache result
        # only ever gets consumed from the render thread's next draw pass.
        # On a stationary aircraft nothing else schedules that next draw,
        # so a worker's finished result sits parked in _async_state
        # forever. Each worker sets this on completion; the host widget's
        # frame clock consumes it (consume_async_dirty) to force the one
        # more paint that actually promotes the result.
        self._async_dirty = threading.Event()

        # Earth-curvature drop (d^2 / 2R) applied to projected
        # geometry in the GL shaders. At the 50 NM horizon range the
        # drop is ~2,100 ft — without it distant ridges render too
        # high and the horizon never dips. Config-gated for A/B.
        self.earth_curvature = bool(config.get("earth_curvature", True))

        # PAPI (CIFP1 / CAP-123): drawn only at runway ends whose NASR
        # record carries a PAPI (P2*/P4*) and a published visual glide
        # path angle -- never the legacy VirtualVfr's assumed 3 degrees
        # on every runway. papi_range_nm is the FAA's daytime visual range.
        self.papi_enabled = bool(config.get("papi", True))
        self.papi_range_nm = float(config.get("papi_range_nm", 5.0))
        self._papi_cand_key = None
        self._papi_cand = []

        # ADS-B traffic (SVSTFC1 / CAP-409): the moving map's TFC reader,
        # drawn in the scene. attach_traffic() connects it to the bus;
        # until then (and with no TFC block) the layer is inert. Imported
        # here, not at module load, so the traffic reader loads only with a
        # renderer that is actually constructed.
        from pyefis.instruments.ai import svs_traffic
        self.traffic_enabled = bool(config.get("traffic", True))
        _tr = config.get("traffic_range_nm", svs_traffic.DEFAULT_RANGE_NM)
        self.traffic_range_nm = float(_tr)
        self.traffic = None

        # Clipmap terrain (P8 Track 1a): nested world-snapped grid
        # levels. cells = grid resolution per level; levels doubles
        # the spacing each ring out. Defaults cover ~120 km at the
        # outermost level with the inner level at heightmap-texel
        # spacing.
        self._clip_cells  = int(config.get("clipmap_cells", 64))
        self._clip_levels = int(config.get("clipmap_levels", 7))

    @property
    def ready(self) -> bool:
        return self.enabled and self.cache is not None and self.cache.tile_root.is_dir()

    def _auto_range_nm(self, ac_lat: float, ac_lon: float,
                       ac_alt_ft: float) -> float:
        """Compute the effective rendered range in NM, scaling down from
        ``range_nm`` based on AGL and MSL when ``auto_range`` is on.
        Shared by the polar/CPU rasterisation path and the GL overlay
        path so both honour the same auto-scale rule.

        Returns the RAW range — this is the actual terrain extent
        drawn (svs_gl.draw's far edge), so it must track AGL
        continuously with no hysteresis of its own; bucketing this
        return value previously silently overrode a user's configured
        range_nm/min_range_nm and made the rendered far edge pop in
        5 NM steps under climb (AER-678 review). A hysteresis-smoothed
        copy for collector cache keys only is stashed on
        self._collect_range_nm as a side effect — see _collect_key."""
        _agl_elev, _ = self._sample_elevations(
            np.array([[ac_lat]]), np.array([[ac_lon]]))
        ac_ground_m = float(_agl_elev[0, 0])
        agl_ft = ac_alt_ft - ac_ground_m * 3.28084
        if self.auto_range:
            # Distance to the visual horizon in NM. For an observer
            # at altitude h above a sphere of radius R, the horizon
            # is at d ~= 1.22 * sqrt(h_ft) NM. Render up to that
            # distance so the polar mesh + water polygons + airport
            # markers extend all the way to where they'd actually be
            # visible from the cockpit. Previously this was 0.1 *
            # sqrt(h) — that was tuned for the CPU rendering era
            # when each polar quad was Python work; with the GPU
            # path the extra reach is essentially free.
            horizon_range = 1.22 * math.sqrt(max(0.0, agl_ft))
            raw_range = min(self.range_nm,
                            max(self.min_range_nm, horizon_range))
        else:
            raw_range = self.range_nm
        self._update_collect_range_nm(raw_range)
        return raw_range

    # Hysteresis (Schmitt-trigger) bucketing for the collect-cache
    # range term (AER-678 root cause). round(range_nm / STEP) * STEP
    # alone still flips on every frame where the raw range hovers
    # near a bucket edge, and because the SAME bucketed range also
    # sets _collect_key's position-quantization step, one noisy
    # reading invalidated every collector's cache together — the
    # "vibrating" SVS under motion. The bucket only moves once the
    # raw range has drifted HYSTERESIS_NM past the edge of its
    # current bucket, not merely across the edge.
    #
    # This state has exactly one writer (_auto_range_nm, called once
    # per frame from draw()) and must stay that way: it exists only
    # to smooth the auto-scaled render range for the six collectors
    # that key off it (runway polygons/markings, water, highways,
    # obstacles, flags). The airports collector keys off self.range_nm
    # instead (a static config value with no jitter to smooth) — do
    # not route it through this bucket, or the two unrelated range
    # domains will thrash the same state against each other every
    # frame (AER-678 review).
    _COLLECT_RANGE_STEP_NM = 5.0
    _COLLECT_RANGE_HYSTERESIS_NM = 1.5

    def _update_collect_range_nm(self, range_nm: float) -> float:
        step = self._COLLECT_RANGE_STEP_NM
        bucket = self._collect_range_nm
        half = step / 2.0 + self._COLLECT_RANGE_HYSTERESIS_NM
        if (bucket is None
                or range_nm < bucket - half
                or range_nm > bucket + half):
            bucket = round(range_nm / step) * step
            self._collect_range_nm = bucket
        return bucket

    def _collect_key(self, ac_lat, ac_lon, range_nm, *extra):
        """Single cache-key builder shared by every SVS collector
        (runway polygons/markings, airports, water, highways,
        obstacles, flags). Coarsens aircraft position by a step
        derived from ``range_nm`` so all eight independent per-
        collector caches invalidate together, only on real movement
        or a real range change — never on cache-key churn.

        ``range_nm`` must already be jitter-free: pass
        ``self._collect_range_nm`` (the hysteresis bucket stashed by
        ``_auto_range_nm``) for the six auto-scaled collectors, or
        ``self.range_nm`` for the airports collector, which is keyed
        on the static configured range instead. Never pass the raw
        per-frame auto-range value directly — the position step below
        is derived from it, so an unsmoothed range reproduces AER-678
        even if the range term in the key looks quantized."""
        step = max(0.01, range_nm / 2000.0)
        return (round(ac_lat / step) * step,
                round(ac_lon / step) * step,
                range_nm) + extra

    def palette_rgb01(self):
        """The selected palette's five band colours (safe, caution,
        warning, conflict, water) as 0..1 RGB tuples -- the terrain
        shader's COLOR_* uniforms (issue #394)."""
        bands = (getattr(self, "c_safe", COLOR_SAFE),
                 getattr(self, "c_caution", COLOR_CAUTION),
                 getattr(self, "c_warning", COLOR_WARNING),
                 getattr(self, "c_conflict", COLOR_CONFLICT),
                 getattr(self, "c_water", COLOR_WATER))
        return tuple((c.redF(), c.greenF(), c.blueF()) for c in bands)

    def light_dir(self, ac_lat, ac_lon):
        """Terrain light vector (ENU; the shader normalizes) for
        u_sun_dir: the fixed light unless sun_lighting is on and the sun
        is up (SVSSUN1)."""
        if not getattr(self, "sun_lighting", False):
            return sun_position.FIXED_LIGHT_VEC
        when = getattr(self, "sun_time_utc", None) or datetime.now(
            timezone.utc)
        return sun_position.light_dir(True, when, ac_lat, ac_lon)

    def _clearance_color(self, clearance_ft: float) -> QColor:
        # Use the selected palette's band colours; fall back to the module
        # constants if set_svs_config has not run (palette unset == stock).
        if clearance_ft < 0:
            return getattr(self, "c_conflict", COLOR_CONFLICT)
        elif clearance_ft < self.yellow_ft:
            return getattr(self, "c_warning", COLOR_WARNING)
        elif clearance_ft < self.green_ft:
            return getattr(self, "c_caution", COLOR_CAUTION)
        return getattr(self, "c_safe", COLOR_SAFE)

    def draw(self, p: QPainter, w: int, h: int,
             ac_lat: float, ac_lon: float, ac_alt_ft: float,
             pitch_deg: float, roll_deg: float, heading_deg: float,
             pixels_per_deg: float, device_pixel_ratio: float = 1.0,
             roll_pivot_px: float = 0.0, lens_shift_px: float = 0.0):
        """
        Draw the SVS terrain overlay onto the AI viewport.

        Called from AI.paintEvent() when SVS is enabled and data is ready.
        The painter p has NO active transform — SVS builds its own.
        """
        # Reset every frame; set True only once terrain is actually painted
        # (below). Every early return / failure path leaves it False, so the
        # AI keeps its brown fallback ground as the fail-safe.
        self.drew_terrain = False
        # Wall-clock gap between consecutive SVS.draw calls. If the
        # SVS internals add up to (say) 65 ms but the gap is 500 ms,
        # the missing ~435 ms is happening OUTSIDE SVS — Qt repaint
        # loop, other instruments on the screen, FPM/pitch ladder
        # paint passes, etc. Crucial signal when chasing perf.
        now_ns = time.perf_counter_ns()
        last = getattr(self, "_perf_last_draw_ns", 0)
        if last and self._perf.enabled:
            self._perf.add_ns("frame.gap_between_svs", now_ns - last)
        self._perf_last_draw_ns = now_ns
        # Start the SVS-internal work timer. The quality controller
        # uses this rather than the gap above — if Qt isn't repainting
        # because nothing else changed on screen, we still want to
        # paint at L0 instead of pinning at L3 for no reason. SVS
        # internal time is what the controller can actually push on.
        svs_t0_ns = now_ns
        if not self.ready or self.gl_failed:
            return

        # ------------------------------------------------------------------
        # GL-required dispatch. Lazy-init the GL renderer on first draw —
        # the earliest point a Qt OpenGL context can be created. Any
        # failure (init or draw) permanently disables the SVS for this
        # process; the AI widget annunciates SVS UNAVAIL. No CPU
        # fallback exists (docs/svs_structural_plan.md P2).
        # ------------------------------------------------------------------
        if self._gl_renderer is None:
            if self._gl_init_attempted:
                self.gl_failed = True
                return
            self._gl_init_attempted = True
            try:
                from pyefis.instruments.ai.svs_gl import SVSGLRenderer
                self._gl_renderer = SVSGLRenderer(self)
            except Exception as e:
                log.warning(
                    "SVS: OpenGL renderer unavailable (%s) — SVS is "
                    "GL-required; disabling (SVS UNAVAIL)", e)
                self.gl_failed = True
                return
        try:
            with self._perf.time("auto_range"):
                range_nm = self._auto_range_nm(ac_lat, ac_lon, ac_alt_ft)
            with self._perf.time("gl_terrain"):
                self._gl_renderer.draw(
                    p, w, h, ac_lat, ac_lon, ac_alt_ft,
                    pitch_deg, roll_deg, heading_deg,
                    pixels_per_deg, range_nm, device_pixel_ratio,
                    roll_pivot_px=roll_pivot_px,
                    lens_shift_px=lens_shift_px)
            # Terrain painted successfully — the AI may now show sky (not brown)
            # above the synthetic terrain.
            self.drew_terrain = True
        except Exception:
            import traceback
            tb = traceback.format_exc()
            self._gl_draw_failures += 1
            # Breadcrumb for post-flight diagnosis — production logging
            # is not reliably captured, and the exception detail is the
            # whole ballgame for a mid-air failure.
            try:
                with open("/tmp/svs_gl_failure.log", "a") as f:
                    f.write("=== draw failure %d at %s ===%s%s%s"
                            % (self._gl_draw_failures, time.ctime(),
                               "\n", tb, "\n"))
            except OSError:
                pass
            self._gl_renderer = None
            if self._gl_draw_failures >= 3:
                log.warning(
                    "SVS: OpenGL draw failed %d times — disabling "
                    "(SVS UNAVAIL). Last error: %s",
                    self._gl_draw_failures, tb)
                self.gl_failed = True
            else:
                log.warning(
                    "SVS: OpenGL draw failed (attempt %d/3), will "
                    "re-initialise: %s", self._gl_draw_failures, tb)
                self._gl_init_attempted = False
            return
        svs_dt_ns = time.perf_counter_ns() - svs_t0_ns
        if self._perf.enabled:
            self._perf.add_ns("frame.svs_total", svs_dt_ns)
        self._perf.maybe_report()

    # Number of segments along each long runway edge. The angular
    # angular projection of the GL era produced a CURVE on screen from a
    # straight 3D line — a runway edge offset perpendicular from the
    # centerline traces a hyperbolic-ish arc, mild in the far field
    # and sharper near the camera. The runway polygon was drawn from
    # just four corners (a chord through that curve), which read
    # visibly different from the markings (each independently
    # projected and naturally following the curve). Subdividing every
    # 1/_RUNWAY_LONG_EDGE_SEGMENTS of the runway length gives the
    # polygon roughly the same shape as the markings cluster.
    _RUNWAY_LONG_EDGE_SEGMENTS = 16

    def _collect_runway_polygons(self, ac_lat, ac_lon, ac_alt_ft, range_nm,
                                 heading_deg=None):
        """Assemble every visible runway's polygon as a flat triangle
        list ready for GL upload. Returns a single Nx3 float64 array
        of (lat, lon, elev_ft) vertices — three per triangle, strip-
        triangulated between the long edges. Returns None when no
        runways are visible.

        float64, here and in every runway collector below: a float32
        holds a latitude to 0.42 m and a longitude in the contiguous US
        to about 0.7 m, so in float32 every corner sat on that grid --
        threshold bars of unequal width, a centreline stripe a third of
        a metre off the centre (pyEfis #1049). The GL side subtracts
        the overlay frame's anchor in double precision and uploads
        float32 metres.

        Each runway picks its long-edge subdivision count the same
        way the CPU path did (1 / 5 NM thresholds). The cache key
        is the coarsened aircraft position + range_nm; the airports
        cache already throttles the per-frame DB hit so this cache
        layer just amortises the corner / triangulate work."""
        if (getattr(self, "airport_db", None) is None
                or not self.airport_db.ready):
            return None

        airports = self._get_airports_cached(ac_lat, ac_lon)
        key = self._collect_key(ac_lat, ac_lon, self._collect_range_nm)
        return self._keyed_cache(
            "runway_polygons", key,
            lambda: self._build_runway_polygons(ac_lat, ac_lon, airports),
            airports)

    def _build_runway_polygons(self, ac_lat, ac_lon, airports):
        lat_cos = math.cos(math.radians(ac_lat))
        range_m = self.range_nm * 1852.0
        all_tris = []
        for label, ref_lat, ref_lon, ref_elev_ft, runways in airports:
            d_lat_ref = ref_lat - ac_lat
            d_lon_ref = (ref_lon - ac_lon) * lat_cos
            if (math.sqrt(d_lat_ref ** 2 + d_lon_ref ** 2)
                    * 111139.0 > range_m):
                continue
            for rwy in runways:
                t1_lat, t1_lon = rwy["thr1_lat"], rwy["thr1_lon"]
                t2_lat, t2_lon = rwy["thr2_lat"], rwy["thr2_lon"]
                t1_elev = rwy["thr1_elev_ft"]
                t2_elev = rwy["thr2_elev_ft"]
                dl = t2_lat - t1_lat
                dm = (t2_lon - t1_lon) * lat_cos
                rwy_len = math.sqrt(dl ** 2 + dm ** 2)
                if rwy_len < 1e-9:
                    continue
                perp_lat = -dm / rwy_len
                perp_lon =  dl / rwy_len / lat_cos
                hw = (rwy["width_ft"] / 2.0) / 364491.0

                d_lat_r = (0.5 * (t1_lat + t2_lat) - ac_lat)
                d_lon_r = (0.5 * (t1_lon + t2_lon) - ac_lon) * lat_cos
                rwy_dist_nm = math.sqrt(
                    d_lat_r * d_lat_r + d_lon_r * d_lon_r) * 60.0
                if rwy_dist_nm <= 1.0:
                    n_subdiv = self._RUNWAY_LONG_EDGE_SEGMENTS
                elif rwy_dist_nm <= 5.0:
                    n_subdiv = 8
                else:
                    n_subdiv = 4

                # Strip-triangulate between the two long edges. Each
                # emitted triangle is bounded by one along-segment
                # in size — fan triangulation from one corner gave
                # us some triangles that span the full runway
                # length, which under our atan2 projection produced
                # the "grey extending outside the runway" and
                # "green through the middle" artifacts the user
                # reported. Strip keeps each triangle small so the
                # behind-camera filter culls only the ones that
                # actually straddle the near plane, not whole
                # sections of the polygon.
                left_pts  = []
                right_pts = []
                for k in range(n_subdiv + 1):
                    f = k / n_subdiv
                    base_lat = t1_lat + f * (t2_lat - t1_lat)
                    base_lon = t1_lon + f * (t2_lon - t1_lon)
                    base_elev = t1_elev + f * (t2_elev - t1_elev)
                    right_pts.append((
                        base_lat + perp_lat * hw,
                        base_lon + perp_lon * hw,
                        base_elev))
                    left_pts.append((
                        base_lat - perp_lat * hw,
                        base_lon - perp_lon * hw,
                        base_elev))
                tris = []
                for k in range(n_subdiv):
                    L0 = left_pts[k]
                    R0 = right_pts[k]
                    L1 = left_pts[k + 1]
                    R1 = right_pts[k + 1]
                    tris.extend((R0, L0, L1, R0, L1, R1))
                all_tris.append(
                    np.asarray(tris, dtype=np.float64))

        if not all_tris:
            return None
        return np.concatenate(all_tris, axis=0)

    # ------------------------------------------------------------------
    # Phase 4a: non-text runway markings (threshold bars, aiming point,
    # TDZ markers, centerline stripes, side stripes, displaced-
    # threshold chevrons). All emit white triangles in world space.
    # Designator text continues to render via QPainter until Phase 4b
    # adds the bitmap-font atlas.
    # ------------------------------------------------------------------

    def _emit_runway_marking_quads(self, rwy, rwy_dist_nm, out):
        """Append world-space triangle vertices for every non-text
        marking on ``rwy`` into ``out`` (a list that grows with
        ``(lat, lon, elev_ft)`` tuples — 6 per quad). Mirrors the
        layout decisions of ``_draw_runway_markings`` exactly so the
        GPU output matches the CPU rendering. Designator text is NOT
        emitted; that stays on the CPU path until Phase 4b."""
        t1_lat, t1_lon = rwy["thr1_lat"], rwy["thr1_lon"]
        t2_lat, t2_lon = rwy["thr2_lat"], rwy["thr2_lon"]
        t1_elev = rwy["thr1_elev_ft"]
        t2_elev = rwy["thr2_elev_ft"]
        length_ft = float(rwy.get("length_ft") or 0.0)
        width_ft  = float(rwy.get("width_ft")  or 100.0)
        d1 = float(rwy.get("thr1_displaced_ft") or 0.0)
        d2 = float(rwy.get("thr2_displaced_ft") or 0.0)
        m1 = (rwy.get("thr1_marking") or "").upper()
        m2 = (rwy.get("thr2_marking") or "").upper()

        lat_cos = math.cos(math.radians(t1_lat))
        d_lat = (t2_lat - t1_lat)
        d_lon = (t2_lon - t1_lon) * lat_cos
        rwy_deg_len = math.sqrt(d_lat * d_lat + d_lon * d_lon)
        if rwy_deg_len < 1e-9:
            return
        if length_ft <= 0:
            length_ft = rwy_deg_len * 364491.0

        perp_lat = -d_lon / rwy_deg_len
        perp_lon =  d_lat / rwy_deg_len / lat_cos
        ft_per_deg_lat = 364491.0

        def rwy_point(along_ft, across_ft, height_ft=0.0):
            f = max(0.0, min(1.0, along_ft / length_ft))
            clat = t1_lat + f * (t2_lat - t1_lat)
            clon = t1_lon + f * (t2_lon - t1_lon)
            celev = t1_elev + f * (t2_elev - t1_elev)
            across_deg = across_ft / ft_per_deg_lat
            return (clat + perp_lat * across_deg,
                    clon + perp_lon * across_deg,
                    celev + height_ft)

        def quad(a0, c0, a1, c1, a2, c2, a3, c3, height_ft=0.0):
            p0 = rwy_point(a0, c0, height_ft)
            p1 = rwy_point(a1, c1, height_ft)
            p2 = rwy_point(a2, c2, height_ft)
            p3 = rwy_point(a3, c3, height_ft)
            out.extend((p0, p1, p2, p0, p2, p3))

        def tri(a0, c0, a1, c1, a2, c2, height_ft=0.0):
            p0 = rwy_point(a0, c0, height_ft)
            p1 = rwy_point(a1, c1, height_ft)
            p2 = rwy_point(a2, c2, height_ft)
            out.extend((p0, p1, p2))

        # _interior_detail used to gate the per-pixel-detail markings
        # (aiming point, TDZ, centerline) past 1.5 NM because the CPU
        # path couldn't afford the QPainter polygon fills at that
        # distance. The GPU path doesn't care — emit them at the full
        # detail_distance_nm range. Leaving the variable here as
        # always-True so the downstream branch reads naturally.
        _interior_detail = True

        for thr_along, sign, marking, displaced in (
                (d1,                  +1, m1, d1),
                (length_ft - d2,      -1, m2, d2)):
            usable_remaining = (length_ft - d1 - d2)
            if usable_remaining < 100.0:
                continue

            # Threshold bars (PIR / NPI)
            if marking in ("PIR", "NPI"):
                n_stripes = max(4, min(16, int(round(width_ft / 12.5))))
                stripe_w_ft = 5.75
                bar_len_ft  = 150.0
                span = 0.45 * width_ft * 2.0
                step = span / max(n_stripes, 1)
                first = -span / 2.0 + step / 2.0
                bar_a0 = thr_along
                bar_a1 = thr_along + sign * bar_len_ft
                for k in range(n_stripes):
                    c = first + k * step
                    quad(bar_a0, c - stripe_w_ft / 2,
                         bar_a0, c + stripe_w_ft / 2,
                         bar_a1, c + stripe_w_ft / 2,
                         bar_a1, c - stripe_w_ft / 2)

            # Aiming point (PIR / NPI). The standard 36 ft offset is
            # for wide runways; on narrow ones (e.g. 100 ft) the outer
            # edge would hang past the pavement — pull the pair inboard
            # so it clears the side stripes, or skip when there is no
            # room between centerline and edge.
            if (_interior_detail and marking in ("PIR", "NPI")
                    and usable_remaining > 2400.0):
                aim_a0 = thr_along + sign * 1000.0
                aim_a1 = aim_a0 + sign * 150.0
                aim_c = min(36.0, width_ft * 0.5 - 5.0 - 15.0)
                if aim_c >= 20.0:
                    for c_center in (-aim_c, +aim_c):
                        quad(aim_a0, c_center - 15.0,
                             aim_a0, c_center + 15.0,
                             aim_a1, c_center + 15.0,
                             aim_a1, c_center - 15.0)

            # TDZ markers (PIR only)
            if (_interior_detail and marking == "PIR"
                    and usable_remaining > 3000.0):
                STRIPE_LEN = 75.0
                STRIPE_W   = 6.0
                STRIPE_GAP = 5.0
                centerline_offset = 36.0
                # Drop any stripe whose outer edge would hang past
                # the pavement (narrow runways: a 100 ft PIR runway
                # only has room for one stripe per side at the 36 ft
                # offset; the FAA spec reduces the pattern on narrow
                # runways the same way). Keep 5 ft clear of the edge
                # so TDZ never touches the side stripes.
                max_c = width_ft * 0.5 - 5.0
                for dist_ft, n_stripes in ((500.0, 3), (1500.0, 2),
                                           (2500.0, 1)):
                    if dist_ft + STRIPE_LEN > usable_remaining:
                        continue
                    a0 = thr_along + sign * dist_ft
                    a1 = a0 + sign * STRIPE_LEN
                    for side in (-1.0, +1.0):
                        for k in range(n_stripes):
                            c_inner = side * (
                                centerline_offset
                                + k * (STRIPE_W + STRIPE_GAP))
                            c_outer = c_inner + side * STRIPE_W
                            if abs(c_outer) > max_c:
                                continue
                            c_lo, c_hi = (min(c_inner, c_outer),
                                          max(c_inner, c_outer))
                            quad(a0, c_lo, a0, c_hi,
                                 a1, c_hi, a1, c_lo)

            # Displaced-threshold chevrons (triangles, not quads).
            if displaced > 50.0:
                if sign > 0:
                    chev_start, chev_end = 0.0, displaced
                else:
                    chev_start, chev_end = length_ft - displaced, length_ft
                CHEV_LEN = 90.0
                CHEV_HW  = 20.0
                pos = (chev_start + 50.0 if sign > 0
                       else chev_end - 50.0)
                while ((sign > 0 and pos + CHEV_LEN < chev_end - 30.0)
                       or (sign < 0 and pos - CHEV_LEN >
                           chev_start + 30.0)):
                    tip_a  = pos + sign * CHEV_LEN
                    base_a = pos
                    tri(base_a, -CHEV_HW, tip_a, 0.0, base_a, +CHEV_HW)
                    pos += sign * 200.0

        # Side stripes (PIR only) — full usable length, subdivided.
        # Strip-triangulated (not fan-triangulated) so every emitted
        # triangle is bounded by one stripe-segment in size. A fan
        # from one corner of a 10000 ft × 3 ft rectangle produces
        # very long triangles, and when the camera is close to the
        # runway some of those triangles straddle the near plane —
        # which under our atan2-based projection paints big wedge
        # artifacts across the lower viewport.
        usable_a0 = d1
        usable_a1 = length_ft - d2
        if "PIR" in (m1, m2) and usable_a1 - usable_a0 > 200.0:
            STRIPE_W = 3.0
            if rwy_dist_nm is None or rwy_dist_nm <= 0.5:
                n_sub = self._RUNWAY_LONG_EDGE_SEGMENTS
            elif rwy_dist_nm <= 1.5:
                n_sub = 8
            else:
                n_sub = 4
            for side in (-1.0, +1.0):
                c_in  = side * (width_ft * 0.5 - STRIPE_W)
                c_out = side * (width_ft * 0.5)
                c_lo, c_hi = min(c_in, c_out), max(c_in, c_out)
                # Build the two long edges as separate vertex lists,
                # then strip-triangulate between them.
                along = [usable_a0 + (k / n_sub) * (usable_a1 - usable_a0)
                         for k in range(n_sub + 1)]
                lo_verts = [rwy_point(a, c_lo) for a in along]
                hi_verts = [rwy_point(a, c_hi) for a in along]
                for k in range(n_sub):
                    p_lo_k  = lo_verts[k]
                    p_hi_k  = hi_verts[k]
                    p_lo_k1 = lo_verts[k + 1]
                    p_hi_k1 = hi_verts[k + 1]
                    out.extend((
                        p_lo_k, p_hi_k,  p_hi_k1,
                        p_lo_k, p_hi_k1, p_lo_k1,
                    ))

        # Centerline stripes (always, LOD-gated). Real centerlines
        # begin beyond the runway numbers: the designator block is
        # anchored 380 ft from the usable threshold and spans to
        # ~450 ft in the two-row (parallel-runway letter) layout, so
        # any end carrying a designator pushes the centerline start
        # to 500 ft. Unmarked-designator ends keep the old offsets.
        if _interior_detail:
            STRIPE_LEN = 120.0
            STRIPE_GAP = 80.0
            CL_WIDTH   = 3.0
            _des1 = (rwy.get("thr1_designator") or "").strip()
            _des2 = (rwy.get("thr2_designator") or "").strip()
            cl_a0 = usable_a0 + (500.0 if _des1 else
                                 (200.0 if m1 in ("PIR", "NPI") else 50.0))
            cl_a1 = usable_a1 - (500.0 if _des2 else
                                 (200.0 if m2 in ("PIR", "NPI") else 50.0))
            a = cl_a0
            while a + STRIPE_LEN < cl_a1:
                quad(a,              -CL_WIDTH / 2.0,
                     a,              +CL_WIDTH / 2.0,
                     a + STRIPE_LEN, +CL_WIDTH / 2.0,
                     a + STRIPE_LEN, -CL_WIDTH / 2.0)
                a += STRIPE_LEN + STRIPE_GAP

    def _collect_runway_markings(self, ac_lat, ac_lon, ac_alt_ft, range_nm,
                                 heading_deg):
        """Assemble every visible runway's non-text marking quads
        into one big triangle list. Uses the same close-runway gate
        and marking-budget logic as the CPU ``_draw_runways`` loop
        (Phase 3 left that in place), and respects the quality-
        controller's detail-distance + max-markings limits. Cached
        (``_keyed_cache``) by coarsened aircraft position. Near-plane
        clipping is the GL pipeline's job (true perspective, P3).

        Returns ``None`` when no marking quads are emitted."""
        if (getattr(self, "airport_db", None) is None
                or not self.airport_db.ready):
            return None
        airports = self._get_airports_cached(ac_lat, ac_lon)
        key = self._collect_key(ac_lat, ac_lon, self._collect_range_nm,
                                round(self.detail_distance_nm, 2))
        return self._keyed_cache(
            "runway_markings", key,
            lambda: self._build_runway_markings(ac_lat, ac_lon, airports),
            airports)

    def _build_runway_markings(self, ac_lat, ac_lon, airports):
        lat_cos = math.cos(math.radians(ac_lat))
        range_m = self.range_nm * 1852.0
        # Render markings for EVERY runway within detail_distance_nm
        # (a few thousand extra triangles cost essentially nothing on
        # V3D). The distance gate stays because past ~3 NM the
        # markings are sub-pixel anyway.
        q_detail_distance_nm = self.detail_distance_nm

        out = []
        for label, ref_lat, ref_lon, ref_elev_ft, runways in airports:
            d_lat_ref = ref_lat - ac_lat
            d_lon_ref = (ref_lon - ac_lon) * lat_cos
            if (math.sqrt(d_lat_ref ** 2 + d_lon_ref ** 2)
                    * 111139.0 > range_m):
                continue
            for rwy in runways:
                t1_lat, t1_lon = rwy["thr1_lat"], rwy["thr1_lon"]
                t2_lat, t2_lon = rwy["thr2_lat"], rwy["thr2_lon"]
                d_lat_r = (0.5 * (t1_lat + t2_lat) - ac_lat)
                d_lon_r = (0.5 * (t1_lon + t2_lon) - ac_lon) * lat_cos
                rwy_dist_nm = math.sqrt(
                    d_lat_r * d_lat_r + d_lon_r * d_lon_r) * 60.0
                if rwy_dist_nm > q_detail_distance_nm:
                    continue
                self._emit_runway_marking_quads(rwy, rwy_dist_nm, out)

        return np.asarray(out, dtype=np.float64) if out else None

    # ------------------------------------------------------------------
    # Phase 4b: runway designator text. Per-glyph (lat, lon, elev_ft,
    # u, v) quads laid out in runway-local feet according to FAA
    # AC 150/5340-1L and bound to the glyph-atlas texture. The GL
    # perspective shader handles the foreshortening — no more
    # quadToQuad / K-strip CPU work.
    # ------------------------------------------------------------------

    # Per-character widths in feet (FAA AC 150/5340-1L). "1" gets a
    # plain vertical stroke; letters L/C/R are wider; everything else
    # at 20 ft.
    _DESIG_CHAR_H_FT   = 60.0
    _DESIG_CHAR_GAP_FT = 5.0
    _DESIG_ROW_GAP_FT  = 20.0
    _DESIG_STROKE_FT   = 5.33
    # Anchor distance from the usable threshold (inward along runway).
    # Same number the CPU path used so the on-runway position is
    # unchanged after migration.
    _DESIG_CENTER_OFFSET_FT = 380.0

    @classmethod
    def _designator_char_width_ft(cls, ch):
        if ch == '1':
            return cls._DESIG_STROKE_FT
        if ch in ('L', 'C', 'R'):
            return 24.0
        return 20.0

    def _collect_runway_designator_quads(self, ac_lat, ac_lon, ac_alt_ft,
                                         range_nm, heading_deg,
                                         atlas_uvs):
        """Emit textured quads for every visible runway designator.

        Returns an Nx5 float64 array of interleaved (lat, lon, elev_ft,
        u, v) vertices, 6 per character glyph (two triangles). Caller
        binds the text shader + glyph-atlas texture and issues one
        glDrawArrays(GL_TRIANGLES) on the whole buffer.

        Mirrors the layout decisions of the retired CPU
        ``_draw_runway_markings`` designator branch: each end of each
        runway gets a designator anchored 380 ft inward from the
        usable threshold; runways with a parallel-runway suffix
        letter (L/C/R) lay the number row "far" from the threshold
        and the letter row "near" (closer to the threshold).

        Honours the same detail_distance_nm gate as
        ``_collect_runway_markings``; past that distance the glyphs
        are sub-pixel and not worth the upload."""
        if (getattr(self, "airport_db", None) is None
                or not self.airport_db.ready):
            return None
        if not atlas_uvs:
            return None
        # Keyed like the markings collector (SM6): the GL side re-uploads
        # its cached VBO only when this array's identity changes, so a
        # fresh array per frame meant a per-frame emit loop and upload.
        airports = self._get_airports_cached(ac_lat, ac_lon)
        key = self._collect_key(ac_lat, ac_lon, self._collect_range_nm,
                                round(self.detail_distance_nm, 2))
        return self._keyed_cache(
            "runway_designators", key,
            lambda: self._build_runway_designator_quads(
                ac_lat, ac_lon, airports, atlas_uvs),
            airports, atlas_uvs)

    def _build_runway_designator_quads(self, ac_lat, ac_lon, airports,
                                       atlas_uvs):
        lat_cos = math.cos(math.radians(ac_lat))
        range_m = self.range_nm * 1852.0
        q_detail_distance_nm = self.detail_distance_nm

        out = []
        for label, ref_lat, ref_lon, ref_elev_ft, runways in airports:
            d_lat_ref = ref_lat - ac_lat
            d_lon_ref = (ref_lon - ac_lon) * lat_cos
            if (math.sqrt(d_lat_ref ** 2 + d_lon_ref ** 2)
                    * 111139.0 > range_m):
                continue
            for rwy in runways:
                t1_lat, t1_lon = rwy["thr1_lat"], rwy["thr1_lon"]
                t2_lat, t2_lon = rwy["thr2_lat"], rwy["thr2_lon"]
                d_lat_r = (0.5 * (t1_lat + t2_lat) - ac_lat)
                d_lon_r = (0.5 * (t1_lon + t2_lon) - ac_lon) * lat_cos
                rwy_dist_nm = (math.sqrt(
                    d_lat_r * d_lat_r + d_lon_r * d_lon_r) * 60.0)
                if rwy_dist_nm > q_detail_distance_nm:
                    continue
                self._emit_runway_designator_quads(rwy, atlas_uvs, out)

        if not out:
            return None
        return np.asarray(out, dtype=np.float64)

    def _emit_runway_designator_quads(self, rwy, atlas_uvs, out):
        """Append per-glyph textured-quad vertices for both ends of
        ``rwy`` into ``out`` (a flat list of (lat, lon, elev_ft, u, v)
        tuples — 6 per glyph). Matches the FAA AC 150/5340-1L
        designator layout the CPU path implemented before Phase 4b."""
        t1_lat, t1_lon = rwy["thr1_lat"], rwy["thr1_lon"]
        t2_lat, t2_lon = rwy["thr2_lat"], rwy["thr2_lon"]
        t1_elev = rwy["thr1_elev_ft"]
        t2_elev = rwy["thr2_elev_ft"]
        length_ft = float(rwy.get("length_ft") or 0.0)
        d1 = float(rwy.get("thr1_displaced_ft") or 0.0)
        d2 = float(rwy.get("thr2_displaced_ft") or 0.0)
        des1 = (rwy.get("thr1_designator") or "").strip().upper()
        des2 = (rwy.get("thr2_designator") or "").strip().upper()

        lat_cos = math.cos(math.radians(t1_lat))
        d_lat = (t2_lat - t1_lat)
        d_lon = (t2_lon - t1_lon) * lat_cos
        rwy_deg_len = math.sqrt(d_lat * d_lat + d_lon * d_lon)
        if rwy_deg_len < 1e-9:
            return
        if length_ft <= 0:
            length_ft = rwy_deg_len * 364491.0

        perp_lat = -d_lon / rwy_deg_len
        perp_lon =  d_lat / rwy_deg_len / lat_cos
        ft_per_deg_lat = 364491.0

        def world_point(along_ft, across_ft):
            f = max(0.0, min(1.0, along_ft / length_ft))
            clat = t1_lat + f * (t2_lat - t1_lat)
            clon = t1_lon + f * (t2_lon - t1_lon)
            celev = t1_elev + f * (t2_elev - t1_elev)
            across_deg = across_ft / ft_per_deg_lat
            return (clat + perp_lat * across_deg,
                    clon + perp_lon * across_deg,
                    celev)

        CHAR_H = self._DESIG_CHAR_H_FT
        CHAR_GAP = self._DESIG_CHAR_GAP_FT
        ROW_GAP = self._DESIG_ROW_GAP_FT
        CENTER_OFF = self._DESIG_CENTER_OFFSET_FT

        def emit_row(chars, row_center_along, sign):
            if not chars:
                return
            widths = [self._designator_char_width_ft(c) for c in chars]
            total_w = sum(widths) + CHAR_GAP * max(0, len(chars) - 1)
            # Row spans 60 ft along the runway: top edge is "far" from
            # the threshold (+sign), bottom edge is "near" (-sign).
            top_a = row_center_along + sign * (CHAR_H / 2.0)
            bot_a = row_center_along - sign * (CHAR_H / 2.0)
            # Pilot's left edge of the row.
            cur_across = -sign * (total_w / 2.0)
            for ch, cw in zip(chars, widths):
                uv = atlas_uvs.get(ch)
                if uv is None:
                    cur_across += sign * (cw + CHAR_GAP)
                    continue
                u0, v0, u1, v1 = uv
                sL = cur_across
                sR = cur_across + sign * cw
                # World-space quad corners. UV box is oriented so that
                # v0 = TOP of the glyph in the atlas (because QImage's
                # y axis grows downward, matching atlas top→bottom).
                # In the world, "top" of the glyph corresponds to the
                # row's "top_a" (far from threshold). Pilot reads
                # bottom-up — so we map v0 -> top_a (far from thr),
                # v1 -> bot_a (near thr), u0 -> sL, u1 -> sR.
                p_tl = world_point(top_a, sL)
                p_tr = world_point(top_a, sR)
                p_br = world_point(bot_a, sR)
                p_bl = world_point(bot_a, sL)
                v_tl = (p_tl[0], p_tl[1], p_tl[2], u0, v0)
                v_tr = (p_tr[0], p_tr[1], p_tr[2], u1, v0)
                v_br = (p_br[0], p_br[1], p_br[2], u1, v1)
                v_bl = (p_bl[0], p_bl[1], p_bl[2], u0, v1)
                out.extend((v_tl, v_tr, v_br, v_tl, v_br, v_bl))
                cur_across += sign * (cw + CHAR_GAP)

        for thr_along, sign, designator in (
                (d1,             +1, des1),
                (length_ft - d2, -1, des2)):
            if not designator:
                continue
            usable_remaining = (length_ft - d1 - d2)
            if usable_remaining < 100.0:
                continue
            # Split into "numbers" row + optional parallel-runway letter.
            if designator[-1] in ('L', 'C', 'R'):
                number_part = designator[:-1]
                letter_part = designator[-1]
            else:
                number_part = designator
                letter_part = ""
            center_along = thr_along + sign * CENTER_OFF
            if letter_part:
                # Two-row layout. Numbers far from threshold (+sign),
                # letter near threshold (-sign).
                row_offset = (CHAR_H + ROW_GAP) / 2.0
                emit_row(number_part,
                         center_along + sign * row_offset, sign)
                emit_row(letter_part,
                         center_along - sign * row_offset, sign)
            else:
                emit_row(number_part, center_along, sign)

    def _get_airports_cached(self, ac_lat, ac_lon):
        """Return the airport-list iteration result, rebuilt on the
        async worker when the position key moves (re-querying the
        sqlite-backed airport_db every frame was ~6-10 ms / frame at
        DFW). Returns a list (already materialised from the underlying
        generator) so it can be re-iterated across cached frames; a new
        list object means new content, which the _keyed_cache collectors
        downstream key on."""
        # Key-based (was 1 s TTL): the TTL made every collector with
        # the same epoch rebuild in the same frame once per second —
        # the metronome tick Bill heard at DFW. Position fully
        # determines the result; rebuild only on ~0.6 NM of movement.
        # Position step scales with range (jet speeds crossed the old
        # fixed 0.6 NM step every ~6 s, rebuilding 100 NM datasets
        # whose content had barely changed).
        key = self._collect_key(ac_lat, ac_lon, self.range_nm)
        return self._async_cache(
            "airports", key,
            lambda: list(self._airports_in_range(ac_lat, ac_lon))) or []

    def _keyed_cache(self, name, key, builder, *sources):
        """Synchronous key-based cache: return the value built for *key*,
        or run *builder* on this thread and keep its result (``None``
        included). *sources* are the inputs the result was built from --
        the async airports list, the glyph atlas; a different object
        (compared by identity, not content) rebuilds even when *key* has
        not moved, so a collector that ran on a cold or stale airports
        list picks up the new list the frame it lands."""
        st = self._keyed_state.get(name)
        if (st is not None and st[0] == key and len(st[1]) == len(sources)
                and all(a is b for a, b in zip(st[1], sources))):
            return st[2]
        val = builder()
        self._keyed_state[name] = (key, sources, val)
        return val

    def _async_cache(self, name, key, builder):
        """Generic key-based cache whose rebuilds run on a daemon
        worker: the render thread gets the previous value (or None on
        cold start) instead of paying the rebuild — at metro density
        the airports query + obstacle quad emission were tens of ms,
        landing as ticks whenever a position key rolled over."""
        st = self._async_state.setdefault(name, {
            "key": None, "val": None, "res": None,
            "worker": None, "lock": threading.Lock()})
        with st["lock"]:
            if st["res"] is not None:
                r_key, r_val = st["res"]
                st["res"] = None
                st["key"], st["val"] = r_key, r_val
            if st["key"] == key:
                return st["val"]
            if (st["worker"] is None or not st["worker"].is_alive()) \
                    and self._collect_slot.acquire(blocking=False):
                def run():
                    try:
                        v = builder()
                        with st["lock"]:
                            st["res"] = (key, v)
                        self._async_dirty.set()
                    except Exception:
                        log.warning("%s worker failed", name,
                                    exc_info=True)
                    finally:
                        self._collect_slot.release()
                st["worker"] = threading.Thread(target=run, daemon=True)
                st["worker"].start()
            return st["val"]

    def attach_traffic(self, db):
        """Read the ``TFC`` block from FIX database *db* (SVSTFC1). A bus
        write marks the frame dirty the way an async collector result does.
        Never raises: no block, or ``traffic: false``, leaves it inert."""
        if not self.traffic_enabled or db is None:
            return
        from pyefis.instruments.ai import svs_traffic
        try:
            t = svs_traffic.SVSTraffic(db, self._async_dirty.set,
                                       self.traffic_range_nm)
        except Exception:
            log.exception("SVS: traffic reader failed; traffic not drawn")
            return
        self.traffic = t if t.available else None

    def traffic_label(self):
        """The traffic-source legend for the AI (TFCNET3): ``(text,
        failed)`` while the scene draws internet traffic, else None."""
        t = self.traffic
        return None if t is None else t.label()

    def attach_dimmer(self, db):
        """Read the panel dimmer, FIX key DIM, from database *db*
        (SVSNIGHT1). A write marks the frame dirty so a static scene
        repaints at the new level. Never raises: no key, or
        ``follow_dimmer: false``, leaves the scene at full brightness."""
        if not self.follow_dimmer or db is None:
            return
        try:
            item = db.get_item("DIM")
        except KeyError:
            log.warning("SVS: no DIM key on the bus; the scene does not "
                        "follow the panel dimmer")
            return
        self._dim_item = item
        from pyefis.instruments import conditions
        try:
            conditions.connect_item(
                item, lambda *_a: self._async_dirty.set())
        except Exception:
            log.warning("SVS: DIM signals not connected; a dimmer change "
                        "shows at the next repaint")

    def dim_level(self):
        """The panel dimmer level (0..100), or None when the scene does
        not follow it: no DIM key, or DIM is old, bad or failed."""
        item = self._dim_item
        if item is None or item.old or item.bad or item.fail:
            return None
        try:
            return float(item.value)
        except (TypeError, ValueError):
            return None

    def scene_light(self):
        """This frame's scene uniforms (terrain_shading.scene_light): the
        configured scene palette at the panel dimmer's level."""
        return terrain_shading.scene_light(
            getattr(self, "scene_palette",
                    terrain_shading.DEFAULT_SCENE_PALETTE),
            self.dim_level() if getattr(self, "_dim_item", None) else None)

    def consume_async_dirty(self):
        """Check-and-clear the AER-1714 wake signal.

        True means an async collector worker (water, highways, or anything
        routed through ``_async_cache`` — airports, obstacles) landed a
        result since the last call. The host widget's frame clock uses this
        to force one more paint even when the pose hasn't moved, which is
        what actually promotes the parked result into the draw."""
        if self._async_dirty.is_set():
            self._async_dirty.clear()
            if self.traffic is not None:
                self.traffic.needs_repaint()   # sync its wake key
            return True
        # Traffic changes with no bus write: an alert's flash phase, a
        # stale target timing out.
        return self.traffic is not None and self.traffic.needs_repaint()

    def paint_frame(self, painter, pose):
        """Background-renderer seam (``background.py``): draw one frame for
        *pose*, a ``FramePose`` captured by the host at paint time."""
        paint_svs_frame(self, painter, pose)

    def surface_elevation_ft(self, lat, lon):
        """Height of the surface we draw under (lat, lon), ft MSL: the
        terrain as drawn, or the runway where the point is on a runway
        polygon and the runway is higher. None when there is no terrain
        data at all.

        The terrain as drawn is the GL renderer's level-0 mesh, with the
        runway planes (SVSRWY1, ``SVSGLRenderer.drawn_surface_ft``): near a
        runway it is the runway's height out to one mesh cell past the
        pavement, not the DEM. Before the renderer has a heightmap, or with
        no GL renderer, it is the DEM at the point.

        The runway is the polygon ``_collect_runway_polygons`` draws: the
        threshold-to-threshold rectangle at the published width, with its
        height interpolated between the two threshold elevations."""
        if self.cache is None:
            return None
        surface = None
        gl_r = getattr(self, "_gl_renderer", None)
        if gl_r is not None:
            try:
                surface = gl_r.drawn_surface_ft(lat, lon)
            except Exception:
                log.exception("SVS: drawn surface lookup failed; using DEM")
                surface = None
        if surface is None:
            # One point, sampled the way _sample_elevations does: bilinear
            # in the tile, and a missing tile or a void (the water sentinel)
            # is sea-level water.
            elev_m = self.cache.elevation(lat, lon)
            if elev_m < _WATER_SENTINEL / 2.0:
                elev_m = 0.0
            surface = float(elev_m) * 3.28084
        rwy = self._runway_surface_ft(lat, lon)
        if rwy is not None and rwy > surface:
            surface = rwy
        return surface

    def _runway_surface_ft(self, lat, lon):
        """Height of the drawn runway under (lat, lon), or None when the
        point is on no runway. Highest wins where runways cross."""
        if (getattr(self, "airport_db", None) is None
                or not self.airport_db.ready):
            return None
        lat_cos = math.cos(math.radians(lat))
        # The airports near enough to matter, refreshed when the cached list
        # changes or the aircraft moves to another 0.01 deg cell. The radius
        # carries a cell diagonal of margin, so the subset stays a superset
        # anywhere in the cell; the per-frame test is then a few runways.
        airports = self._get_airports_cached(lat, lon)
        cell = (round(lat, 2), round(lon, 2))
        if (getattr(self, "_floor_src", None) is not airports
                or self._floor_cell != cell):
            near_deg = _FLOOR_AIRPORT_NM * NM_TO_DEG + 0.015
            self._floor_near = [
                ap for ap in airports
                if math.hypot(ap[1] - lat, (ap[2] - lon) * lat_cos) <= near_deg]
            self._floor_src = airports
            self._floor_cell = cell
        best = None
        for _label, _ref_lat, _ref_lon, _elev, runways in self._floor_near:
            for rwy in runways:
                t1_elev = rwy.get("thr1_elev_ft")
                t2_elev = rwy.get("thr2_elev_ft")
                if t1_elev is None or t2_elev is None:
                    continue
                dl = rwy["thr2_lat"] - rwy["thr1_lat"]
                dm = (rwy["thr2_lon"] - rwy["thr1_lon"]) * lat_cos
                len2 = dl * dl + dm * dm
                if len2 < 1e-18:
                    continue
                pl = lat - rwy["thr1_lat"]
                pm = (lon - rwy["thr1_lon"]) * lat_cos
                f = (pl * dl + pm * dm) / len2
                if f < 0.0 or f > 1.0:
                    continue
                off = abs(pl * dm - pm * dl) / math.sqrt(len2)
                if off > (rwy["width_ft"] / 2.0) / 364491.0:
                    continue
                h = t1_elev + f * (t2_elev - t1_elev)
                if best is None or h > best:
                    best = h
        return best

    def floor_camera_alt(self, alt_ft, lat, lon):
        """The camera height for *alt_ft* at (lat, lon): never below the
        drawn surface plus SVS_EYE_HEIGHT_FT, and never moved when it is
        above that (SVSFLOOR1). Sets ``height_below_surface_ft`` and
        ``height_tag`` for the AI's SVS HGT annunciation. Camera only:
        nothing here writes a FIX key."""
        try:
            surface = self.surface_elevation_ft(lat, lon)
        except Exception:
            log.exception("SVS: surface elevation lookup failed")
            surface = None
        if surface is None:
            self.height_below_surface_ft = 0.0
            self.height_tag = False
            return alt_ft
        below = surface - alt_ft
        self.height_below_surface_ft = below
        if below > SVS_FLOOR_BAND_FT:
            self.height_tag = True
        elif below <= SVS_FLOOR_BAND_FT - SVS_FLOOR_TAG_CLEAR_FT:
            self.height_tag = False
        return max(alt_ft, surface + SVS_EYE_HEIGHT_FT)

    def make_pose_source(self):
        """Background-renderer seam: the position interpolator the host
        feeds and samples per frame. GPS arrives at 1-10 Hz and the frame
        clock at 30, so the terrain would step forward at the data rate
        without it (plan P4)."""
        from pyefis.instruments.ai.pose import PoseSource
        return PoseSource(smooth_s=self.position_smoothing_s)

    def _airports_in_range(self, ac_lat, ac_lon):
        """Yield ``(label, ref_lat, ref_lon, elev_ft, runways)`` records from
        whichever data source is configured. Each runway dict carries the
        threshold positions, width, and (for NASR) the Tier C fields:
        marking type, displaced threshold offset, designators, TDZ elev."""
        if getattr(self, "airport_db", None) is not None and self.airport_db.ready:
            for ap in self.airport_db.airports_in_range(
                    ac_lat, ac_lon, min(self.range_nm, 50.0)):
                # ICAO codes are 4 letters incl. leading K for CONUS. Strip
                # it so the cockpit label reads "SBA" rather than "KSBA".
                label = ap.icao[1:] if (len(ap.icao) == 4 and ap.icao[0] == 'K') else ap.icao
                runways = [{
                    "thr1_lat": r.thr1_lat, "thr1_lon": r.thr1_lon, "thr1_elev_ft": r.thr1_elev_ft,
                    "thr2_lat": r.thr2_lat, "thr2_lon": r.thr2_lon, "thr2_elev_ft": r.thr2_elev_ft,
                    "width_ft": r.width_ft,
                    "length_ft": r.length_ft,
                    "thr1_designator": r.thr1_designator,
                    "thr2_designator": r.thr2_designator,
                    "thr1_marking": r.thr1_marking,
                    "thr2_marking": r.thr2_marking,
                    "thr1_displaced_ft": r.thr1_displaced_ft,
                    "thr2_displaced_ft": r.thr2_displaced_ft,
                    "thr1_vgsi_type": getattr(r, "thr1_vgsi_type", None),
                    "thr2_vgsi_type": getattr(r, "thr2_vgsi_type", None),
                    "thr1_visual_gpa": getattr(r, "thr1_visual_gpa", None),
                    "thr2_visual_gpa": getattr(r, "thr2_visual_gpa", None),
                } for r in ap.runways]
                yield label, ap.ref_lat, ap.ref_lon, ap.elev_ft, runways

    def _collect_water_triangles(self, ac_lat, ac_lon, ac_alt_ft, range_nm):
        """Collect every visible water polygon, look up its surface
        elevation, and expand its pre-tessellated triangles into a
        single Nx3 float32 numpy array of (lat, lon, elev_ft) vertex
        coordinates ready for direct upload to the GPU overlay shader.
        Returns None when nothing is visible.

        Keyed on coarsened position and range, which fully determine the
        result; the vertex data itself is aircraft-position-independent
        (the GPU shader projects it). The sqlite walk and triangle
        expansion cost tens of ms at a large water set, so they run on
        the ``_async_cache`` worker and the render thread keeps drawing
        the previous array until the new one lands. ``None`` (nothing in
        range) is a cached result like any other (AER-1816).
        """
        if (getattr(self, "water_db", None) is None
                or not self.water_db.ready):
            return None
        key = self._collect_key(ac_lat, ac_lon, self._collect_range_nm)
        return self._async_cache(
            "water", key,
            lambda: self._collect_water_sync(
                ac_lat, ac_lon, ac_alt_ft, range_nm))

    def _collect_water_sync(self, ac_lat, ac_lon, ac_alt_ft, range_nm):

        # Sentinel mapped to sea level. Same convention the previous
        # CPU path used.
        WATER_SENTINEL_M = _WATER_SENTINEL / 3.28084

        # Distance-adaptive size filter — sub-pixel polygons get
        # rejected at SQL level before BLOB decode. K=50 keeps the
        # angular size of the smallest rendered polygon roughly
        # constant across the auto-range band; see the tuning table
        # in the Phase 1 commit.
        # Clamp the scaling so climbing never culls river-sized
        # polygons: auto-range grows with altitude, and an unclamped
        # filter deleted rivers around pattern altitude (flight
        # report 2026-06-12 — a river visibly vanished in the climb).
        # The K=50 scaling was a CPU-era collect-cost guard; with the
        # GPU pipeline the only cost is a slightly larger 1 Hz
        # collect, well inside budget.
        # Water collection capped at 100 NM (the only layer that was
        # uncapped — at the FL300 215 NM range its rebuild area grew
        # 18x and kept the workers hot).
        range_nm = min(range_nm, 100.0)
        min_diag_m = 50.0 * min(range_nm, 12.0)
        min_diag_deg = min_diag_m / 111139.0
        with self._perf.time("water.query"):
            polys = [pp for pp in self.water_db.polygons_in_range(
                ac_lat, ac_lon, range_nm,
                min_bbox_diag_deg=min_diag_deg)
                if len(pp.vertices) >= 3]
        if not polys:
            return None

        # Batched SRTM lookup for inland polygons that don't carry a
        # known surface elevation. Sample point per polygon: vertex 0.
        needs_sample_idx = []
        sample_lats = []
        sample_lons = []
        for i, poly in enumerate(polys):
            if poly.is_ocean or poly.elev_ft is not None:
                continue
            needs_sample_idx.append(i)
            vlat, vlon = poly.vertices[0]
            sample_lats.append(vlat)
            sample_lons.append(vlon)
        sampled_ft = {}
        if needs_sample_idx:
            with self._perf.time("water.srtm_sample"):
                arr_lat = np.asarray(sample_lats,
                                     dtype=np.float64)[:, None]
                arr_lon = np.asarray(sample_lons,
                                     dtype=np.float64)[:, None]
                elev_m_arr, _ = self._sample_elevations(arr_lat, arr_lon)
            elev_m_flat = elev_m_arr[:, 0]
            for k, i in enumerate(needs_sample_idx):
                e = float(elev_m_flat[k])
                if e <= WATER_SENTINEL_M / 2.0:
                    sampled_ft[i] = 0.0
                else:
                    sampled_ft[i] = e * 3.28084

        # Expand each polygon's pre-tessellated triangle index list
        # into raw vertex coordinates. The GL path uses glDrawArrays
        # with non-indexed triangles — simpler than maintaining a
        # separate index buffer, and total vertex volume is small
        # (200 polygons * ~30 triangles * 3 verts * 12 bytes = 216 KB
        # at worst). All per-polygon work is vectorised — no Python
        # loop over individual triangles — so the cost is bounded by
        # the per-polygon numpy overhead, ~50 us per polygon.
        all_tris = []
        for i, poly in enumerate(polys):
            if poly.is_ocean:
                surface_ft = 0.0
            elif poly.elev_ft is not None:
                surface_ft = float(poly.elev_ft)
            else:
                surface_ft = sampled_ft.get(i, 0.0)

            verts = poly.vertices
            tri_idx = poly.triangles
            if tri_idx is None and poly.rings:
                # Multi-ring (outer + island holes) row without stored
                # triangles — the builder guarantees rings => triangles,
                # so this is defensive. Fan the outer ring alone: a fan
                # across the concatenated rings would paint the island
                # holes as water (#44).
                verts = poly.outer_vertices
            n_v = len(verts)
            if n_v < 3:
                continue
            if tri_idx is None:
                # Pre-tessellation DB — fall back to a fan from v0.
                # Correct for convex polygons, approximation for
                # concave ones. Re-run tools/build_water_db.py over
                # the source shapefiles to get true tessellation.
                tri_idx = np.empty((n_v - 2) * 3, dtype=np.int32)
                tri_idx[0::3] = 0
                tri_idx[1::3] = np.arange(1, n_v - 1, dtype=np.int32)
                tri_idx[2::3] = np.arange(2, n_v,     dtype=np.int32)
            else:
                tri_idx = np.array(tri_idx, dtype=np.int32)
                # An index past the vertex array means the row's
                # triangles and vertices disagree (#100: a reader-side
                # re-decimation, or a malformed build). Say so once,
                # with enough to find the row, instead of letting the
                # clip below silently render it as shattered water.
                top = int(tri_idx.max()) if tri_idx.size else -1
                if top >= n_v and not self._water_index_warned:
                    self._water_index_warned = True
                    log.warning(
                        "SVS water: polygon id=%s has triangle index %d "
                        "but only %d vertices; clipping (further rows "
                        "not reported)",
                        getattr(poly, "id", None), top, n_v)
            # Clip indices defensively so a malformed row cannot index
            # out of bounds.
            np.clip(tri_idx, 0, n_v - 1, out=tri_idx)
            verts_np = np.asarray(verts, dtype=np.float32)
            picked = verts_np[tri_idx]   # (n_idx, 2) — fancy indexing
            buf = np.empty((picked.shape[0], 3), dtype=np.float32)
            buf[:, 0:2] = picked
            buf[:, 2] = surface_ft
            all_tris.append(buf)

        if not all_tris:
            return None
        verts = np.concatenate(all_tris, axis=0)

        # Terrain line-of-sight masking (issue #102 -- the missing twin of
        # the highway fix, issue #73/#74). The SVS overlay pass disables
        # depth testing before this draw, so a water triangle behind a
        # ridge would otherwise paint straight through the near slope
        # regardless of what terrain is in front of it. Batch the same
        # sight-line test highways use (_los_masked_batch) over every
        # triangle vertex at once, then drop a triangle if ANY of its
        # three vertices lacks a clear line of sight. Unlike a highway
        # polyline (which can end a segment exactly at the ridge line and
        # keep going beyond it), a triangle straddling a ridge has no
        # correct partial fill, so the whole triangle goes rather than
        # just the occluded vertex.
        lat_cos = math.cos(math.radians(ac_lat))
        masked = self._los_masked_batch(
            ac_lat, ac_lon, ac_alt_ft,
            verts[:, 0], verts[:, 1], verts[:, 2], lat_cos)
        tri_ok = ~masked.reshape(-1, 3).any(axis=1)
        if not tri_ok.any():
            return None
        return verts.reshape(-1, 3, 3)[tri_ok].reshape(-1, 3)

    # ------------------------------------------------------------------
    # Highways (issue #35, extruded to true-scale ribbons for RD1 /
    # issue #161): decimated OSM polylines draped on the terrain,
    # extruded into mitred casing + fill triangle lists (road_ribbon.py)
    # instead of a 1 px GL_LINES hairline. Collected asynchronously
    # (same pattern as water): the sqlite walk + elevation sampling +
    # extrusion never blocks a frame.
    # ------------------------------------------------------------------
    def _collect_highways(self, ac_lat, ac_lon, ac_alt_ft, range_nm,
                          pixels_per_deg):
        if (getattr(self, "highway_db", None) is None
                or not self.highway_db.ready):
            return None
        # The LOS masking (#73) uses the CURRENT altitude when
        # the collection runs, and a moving aircraft already refreshes this on
        # position change (~1 s), so the occlusion stays current without an
        # altitude bucket. An altitude bucket here re-ran the costly query on
        # every 200 ft of descent -- a worker-thread burst that stalled the
        # render loop on final approach (the #73 perf regression). Screen-space
        # width floor uses whatever pixels_per_deg the CURRENT collection sees
        # for the same reason -- it changes only on a widget resize.
        key = self._collect_key(ac_lat, ac_lon, self._collect_range_nm)
        return self._async_cache(
            "highways", key,
            lambda: self._collect_highways_timed(
                ac_lat, ac_lon, ac_alt_ft, range_nm, pixels_per_deg))

    def _collect_highways_timed(self, ac_lat, ac_lon, ac_alt_ft, range_nm,
                                pixels_per_deg):
        """``_collect_highways_sync`` with the perf-log worker timing."""
        t0 = time.perf_counter_ns()
        result = self._collect_highways_sync(
            ac_lat, ac_lon, ac_alt_ft, range_nm, pixels_per_deg)
        self._perf.add_ns("highways.worker_ms", time.perf_counter_ns() - t0)
        if self._perf.enabled:
            fill = result[1] if result is not None else None
            n_vertices = 0 if fill is None else int(fill.shape[0])
            self._perf.set_gauge("highways.vertices", n_vertices)
            self._perf.set_gauge("highways.segments", n_vertices / 6.0)
        return result

    # Highway LOD (flight-tuned at DFW): collection hard-capped at
    # 20 NM (beyond that the lines are sub-pixel and haze-buried, and
    # query area scales with r^2); past 8 NM only motorways survive
    # (no trunks, no ramps) at half vertex density. Cuts the metro
    # worst-case line-raster load by roughly an order of magnitude.
    _HWY_MAX_NM = 20.0
    _HWY_NEAR_NM = 8.0

    def _collect_highways_sync(self, ac_lat, ac_lon, ac_alt_ft, range_nm,
                               pixels_per_deg):
        """Returns ``(casing_tris, fill_tris)`` — see
        :func:`road_ribbon.extrude_ribbons` — or ``None`` when nothing
        in range survives class/tier/LOS filtering."""
        rng = min(range_nm, self._HWY_MAX_NM)
        lat_cos = math.cos(math.radians(ac_lat))
        near_deg2 = (self._HWY_NEAR_NM / 60.0) ** 2
        lines = []
        fclasses = []
        is_far = []
        is_bridge = []
        for hl in self.highway_db.polylines_in_range(
                ac_lat, ac_lon, rng):
            # RD3a (AER-640): a tunnel is underground -- draping it on the
            # terrain surface (or through a ridge) is wrong at any LOD, so
            # it never becomes a ribbon at all. flags is 0 on an old pack
            # (HighwayDB fallback), so this is a no-op there.
            if hl.flags & FLAG_TUNNEL:
                continue
            v = hl.vertices
            if len(v) < 2:
                continue
            mid = v[len(v) // 2]
            d2 = ((mid[0] - ac_lat) ** 2
                  + ((mid[1] - ac_lon) * lat_cos) ** 2)
            far = d2 > near_deg2
            if far:
                if hl.fclass != "motorway":
                    continue
                if len(v) > 3:
                    v = np.vstack([v[::2], v[-1:]])
            lines.append(v)
            fclasses.append(hl.fclass)
            is_far.append(far)
            is_bridge.append(bool(hl.flags & FLAG_BRIDGE))
        if not lines:
            return None

        # Subdivide long near-field segments so the ribbon follows rolling
        # terrain (brief section 3.1), then apply the hard vertex-count
        # cap by dropping whole far-tier polylines (links first, then
        # trunks — never near-tier or motorway) before the expensive
        # per-vertex elevation/LOS/extrusion work runs on them. Bridges are
        # excluded from subdivision (AER-640) -- they're a straight span
        # between piers, not terrain-following pavement.
        all_pts, offsets = road_ribbon.subdivide_polylines(
            lines, ac_lat, ac_lon,
            subdivide_m=self._road_subdivide_m,
            subdivide_nm=self._road_subdivide_nm,
            no_subdivide=np.asarray(is_bridge, dtype=bool))
        lengths = np.diff(offsets)
        keep_mask = road_ribbon.trim_to_vertex_budget(
            lengths, fclasses, np.asarray(is_far, dtype=bool),
            self._road_max_vertices)
        if not keep_mask.all():
            all_pts, offsets, fclasses = road_ribbon.apply_keep_mask(
                all_pts, offsets, fclasses, keep_mask)
        if all_pts.shape[0] == 0:
            return None

        # Batched SRTM elevation for every (now denser) vertex.
        elev_m, _ = self._sample_elevations(
            all_pts[:, 0][None, :], all_pts[:, 1][None, :])
        elev_ft = (elev_m[0] * 3.28084).astype(np.float32)
        # Terrain line-of-sight masking (issue #73), vectorised over every
        # vertex at once (issue #74): the per-vertex sight-line loop was the
        # biggest GIL-held burst on the highway worker at low altitude. With no
        # depth test a road behind a ridge would draw over the near slope, so a
        # segment is emitted only where BOTH endpoints have a clear line of
        # sight -- the road disappears behind a ridge and reappears beyond.
        masked_all = self._los_masked_batch(
            ac_lat, ac_lon, ac_alt_ft,
            all_pts[:, 0], all_pts[:, 1], elev_ft, lat_cos)
        vis_all = ~masked_all

        casing, fill = road_ribbon.extrude_ribbons(
            all_pts, offsets, fclasses, elev_ft, vis_all,
            ac_lat, ac_lon, pixels_per_deg,
            width_m=self._road_width_m, casing_m=self._road_casing_m,
            min_px=self._road_min_px, lift_ft=self._road_lift_ft)
        if fill is None:
            return None
        return casing, fill

    # Obstacle color groups (RGBA in [0, 1]) — match the QPen colors
    # the CPU path used in pre-Phase-2 commits.
    _OBSTACLE_COLOR_GROUPS = (
        ("conflict",  (200/255,   0/255, 200/255, 1.0)),  # tip above aircraft
        ("lit_red",   (220/255,  60/255,  60/255, 1.0)),  # red-lit, below aircraft
        ("lit_white", (230/255, 230/255, 230/255, 1.0)),  # white/dual-lit
        ("unlit",     (160/255, 160/255, 160/255, 1.0)),  # unlit fallback
    )

    def _collect_obstacles(self, ac_lat, ac_lon, ac_alt_ft, range_nm,
                           atlas_uvs):
        """Group every visible obstacle by color and return a dict
        ``{color_rgba: np.ndarray(N*6, 5)}`` of textured billboard
        quads (lat, lon, elev_ft, u, v) — one world-scaled FAA symbol
        per obstacle, base at ground level, tip at the obstacle top,
        facing the aircraft. Returns empty dict when the obstacle DB
        isn't configured.

        Cached (``_async_cache``) keyed by coarsened
        (lat, lon, alt, range_nm). The cache key includes
        altitude because the conflict-vs-lit grouping depends on
        whether each tip is above/below the aircraft."""
        if (getattr(self, "obstacle_db", None) is None
                or not self.obstacle_db.ready
                or not atlas_uvs):
            return {}

        key = self._collect_key(ac_lat, ac_lon, self._collect_range_nm,
                                round(ac_alt_ft / 200.0) * 200.0)  # 200 ft alt bucket
        return self._async_cache(
            "obstacles", key,
            lambda: self._build_obstacles(
                ac_lat, ac_lon, ac_alt_ft, range_nm, atlas_uvs)) or {}

    # Line-of-sight terrain masking (KRIL/GJT flight report: a far
    # airport behind intervening ridges drew its flag over the near
    # mountain, falsely reading as "on it"). Sample terrain along the
    # straight line from the aircraft to a marker; if a ridge rises
    # above that sight line by more than _LOS_CLEAR_FT, the marker is
    # terrain-masked and gets dimmed (vs the foreground full-colour).
    _LOS_CLEAR_FT = 75.0

    def _los_masked(self, ac_lat, ac_lon, ac_alt_ft,
                    t_lat, t_lon, t_alt_ft, lat_cos):
        if self.cache is None:
            return False
        d_lat = t_lat - ac_lat
        d_lon = (t_lon - ac_lon) * lat_cos
        dist_nm = math.sqrt(d_lat * d_lat + d_lon * d_lon) * 60.0
        if dist_nm < 1.0:
            return False
        n = int(min(24, max(4, dist_nm)))   # ~1 sample / NM, 4..24
        for k in range(1, n):
            f = k / n
            lat = ac_lat + f * (t_lat - ac_lat)
            lon = ac_lon + f * (t_lon - ac_lon)
            sight_ft = ac_alt_ft + f * (t_alt_ft - ac_alt_ft)
            terr_ft = self.cache.elevation(lat, lon) * 3.28084
            if terr_ft > sight_ft + self._LOS_CLEAR_FT:
                return True
        return False

    def _los_masked_batch(self, ac_lat, ac_lon, ac_alt_ft,
                          t_lats, t_lons, t_alts_ft, lat_cos):
        """Vectorised :meth:`_los_masked` over many targets at once.

        Returns a bool array (True = terrain-masked) for the ``(n,)``
        target arrays. Replaces the per-vertex Python sight-line loop on
        the highway collect worker -- the biggest GIL-held burst at low
        altitude (issue #74): a single batched terrain sample over an
        ``(n, steps)`` grid instead of ``n * steps`` scalar
        ``cache.elevation`` calls. Uses ``_sample_elevations`` (the same
        batched sampler the draped vertex elevations come from), so the
        sight-line terrain is consistent with the road altitude."""
        n = int(np.asarray(t_lats).shape[0])
        masked = np.zeros(n, dtype=bool)
        if self.cache is None or n == 0:
            return masked
        t_lats = np.asarray(t_lats, dtype=np.float64)
        t_lons = np.asarray(t_lons, dtype=np.float64)
        t_alts_ft = np.asarray(t_alts_ft, dtype=np.float64)
        d_lat = t_lats - ac_lat
        d_lon = (t_lons - ac_lon) * lat_cos
        dist_nm = np.sqrt(d_lat * d_lat + d_lon * d_lon) * 60.0
        far = dist_nm >= 1.0          # near targets are never masked
        if not far.any():
            return masked
        NS = 23                       # interior samples (~1/NM, capped like the scalar)
        fr = np.arange(1, NS + 1, dtype=np.float64) / (NS + 1)
        lat_s = ac_lat + fr[None, :] * (t_lats[:, None] - ac_lat)
        lon_s = ac_lon + fr[None, :] * (t_lons[:, None] - ac_lon)
        sight_ft = ac_alt_ft + fr[None, :] * (t_alts_ft[:, None] - ac_alt_ft)
        terr_m, _ = self._sample_elevations(lat_s, lon_s)
        terr_ft = terr_m * 3.28084
        occluded = terr_ft > (sight_ft + self._LOS_CLEAR_FT)
        return far & occluded.any(axis=1)

    def _build_obstacles(self, ac_lat, ac_lon, ac_alt_ft, range_nm,
                         atlas_uvs):

        # Build per-color-group billboard quads: world-scaled symbol,
        # base at the ground, tip at the obstacle top, horizontal
        # extent tangential to the sight line so the quad faces the
        # aircraft. FAA glyph choice by height AGL.
        lat_cos = math.cos(math.radians(ac_lat))
        FT_PER_DEG = 364491.0
        by_color = {name: [] for name, _ in self._OBSTACLE_COLOR_GROUPS}
        by_color_m = {name: [] for name, _ in self._OBSTACLE_COLOR_GROUPS}
        # Cap the obstacle query box well in (was 50 nm): beyond ~15 nm
        # obstacles are sub-pixel and haze-buried, and near a metro a 50 nm box
        # builds thousands of Python ObstacleRecords on the worker thread each
        # refresh -- the GIL-held burst that stalled the render loop on approach.
        for obs in self.obstacle_db.obstacles_in_range(
                ac_lat, ac_lon, min(range_nm, 15.0),
                min_agl_ft=self.obstacle_min_agl_ft):
            if obs.amsl_ft >= ac_alt_ft:
                group = "conflict"
            else:
                cat = obs.lighting_category()
                if cat == "red":
                    group = "lit_red"
                elif cat in ("white", "dual"):
                    group = "lit_white"
                else:
                    group = "unlit"
            height_ft = max(obs.amsl_ft - obs.base_amsl_ft, 50.0)
            glyph = "OBST_HIGH" if height_ft >= 1000.0 else "OBST"
            uv = atlas_uvs.get(glyph)
            if uv is None:
                continue
            u0, v0, u1, v1 = uv
            # Tangential (screen-rightward) unit direction at the
            # obstacle, same billboard frame the airport flags use.
            d_lat = obs.lat - ac_lat
            d_lon = (obs.lon - ac_lon) * lat_cos
            brg = math.atan2(d_lon, d_lat)
            t_lat = -math.sin(brg)
            t_lon = math.cos(brg) / lat_cos
            half_w_deg = (height_ft * 0.45) / FT_PER_DEG
            base = obs.base_amsl_ft
            top = base + height_ft
            bl = (obs.lat - t_lat * half_w_deg,
                  obs.lon - t_lon * half_w_deg, base, u0, v1)
            br = (obs.lat + t_lat * half_w_deg,
                  obs.lon + t_lon * half_w_deg, base, u1, v1)
            tr = (obs.lat + t_lat * half_w_deg,
                  obs.lon + t_lon * half_w_deg, top, u1, v0)
            tl = (obs.lat - t_lat * half_w_deg,
                  obs.lon - t_lon * half_w_deg, top, u0, v0)
            if self._los_masked(ac_lat, ac_lon, ac_alt_ft,
                                obs.lat, obs.lon, top, lat_cos):
                by_color_m[group].extend((tl, tr, br, tl, br, bl))
            else:
                by_color[group].extend((tl, tr, br, tl, br, bl))

        result = {}
        DIM = 0.4
        for name, rgba in self._OBSTACLE_COLOR_GROUPS:
            if by_color[name]:
                result[rgba] = np.asarray(by_color[name],
                                          dtype=np.float32)
            if by_color_m[name]:
                drgba = (rgba[0] * DIM, rgba[1] * DIM,
                         rgba[2] * DIM, rgba[3])
                result[drgba] = np.asarray(by_color_m[name],
                                           dtype=np.float32)
        return result

    # ------------------------------------------------------------------
    # PAPI (CIFP1 / CAP-123, docs/svs_papi_plan.md). Replaces the legacy
    # VirtualVfr PAPI, which painted four lights beside EVERY runway on an
    # assumed 3-degree path. Here a row is drawn only where NASR says a
    # PAPI is installed (vgsi_code P2L/P2R/P4L/P4R), on the published
    # visual glide path angle, on the published side. Unit settings follow
    # FAA AC 150/5340-30: a 4-box row is set at GPA +30', +10', -10', -30'
    # from the runway outward, a 2-box row at +15' / -15'; a unit shows
    # white when the eye is above its setting. The red/white split moves
    # with altitude, so the row is rebuilt per frame -- only the candidate
    # runway-end list is cached, and it is a handful of quads.
    # ------------------------------------------------------------------
    _PAPI_ALONG_FT = 1000.0     # box abeam the aiming point
    _PAPI_EDGE_FT = 50.0        # inboard unit to runway edge (AC: 50 ft)
    _PAPI_SPACING_FT = 30.0     # unit-to-unit spacing (AC: 20-30 ft)
    _PAPI_LIGHT_FT = 6.0        # drawn light size at close range
    _PAPI_LIGHT_PX = 6.0        # ...floored so the lights stay visible
    _PAPI_SPACING_PX = 10.0     # far away, like the legacy fixed-pixel row
    _PAPI_EDGE_PX = 6.0
    _PAPI_AZIMUTH_DEG = 10.0    # PAPI horizontal coverage, each side of CL
    _PAPI_RE = re.compile(r"^P([24])([LR])$")

    @staticmethod
    def _papi_settings(gpa_deg, n_boxes):
        """Unit angle settings, inboard (nearest the runway) first."""
        if n_boxes == 2:
            return [gpa_deg + 0.25, gpa_deg - 0.25]
        return [gpa_deg + 0.5, gpa_deg + 1.0 / 6.0,
                gpa_deg - 1.0 / 6.0, gpa_deg - 0.5]

    @classmethod
    def _papi_red_count(cls, angle_deg, gpa_deg, n_boxes=4):
        """How many units show red at ``angle_deg`` above the box. On the
        published path a 4-box row reads 2 red / 2 white, a 2-box row
        1 / 1; low adds red from the outboard unit inward."""
        return sum(1 for s in cls._papi_settings(gpa_deg, n_boxes)
                   if angle_deg < s)

    def _papi_candidates(self, ac_lat, ac_lon):
        """Runway ends near enough to matter that carry a PAPI with a
        published angle. Rebuilt only when the airports list changes or
        the aircraft crosses a collect-key step."""
        airports = self._get_airports_cached(ac_lat, ac_lon)
        key = self._collect_key(ac_lat, ac_lon, self.range_nm)
        if (self._papi_cand_key is not None
                and self._papi_cand_key[0] == key
                and self._papi_cand_key[1] is airports):
            return self._papi_cand
        FT = 364491.0
        reach_ft = (self.papi_range_nm + 3.0) * 6076.12
        cands = []
        for _label, _rl, _rn, _re, runways in airports:
            for rwy in runways:
                for i, j in ((1, 2), (2, 1)):
                    m = self._PAPI_RE.match(
                        (rwy.get(f"thr{i}_vgsi_type") or "").strip())
                    gpa = rwy.get(f"thr{i}_visual_gpa")
                    if m is None or not gpa or gpa <= 0:
                        continue
                    t_lat, t_lon = rwy[f"thr{i}_lat"], rwy[f"thr{i}_lon"]
                    o_lat, o_lon = rwy[f"thr{j}_lat"], rwy[f"thr{j}_lon"]
                    cos_t = math.cos(math.radians(t_lat))
                    un = (o_lat - t_lat) * FT
                    ue = (o_lon - t_lon) * FT * cos_t
                    length = math.hypot(un, ue)
                    if length < 1.0:
                        continue
                    un, ue = un / length, ue / length
                    along = (float(rwy.get(f"thr{i}_displaced_ft") or 0.0)
                             + min(self._PAPI_ALONG_FT, 0.3 * length))
                    ref_lat = t_lat + un * along / FT
                    ref_lon = t_lon + ue * along / (FT * cos_t)
                    if math.hypot((ref_lat - ac_lat) * FT,
                                  (ref_lon - ac_lon) * FT * cos_t) > reach_ft:
                        continue
                    # Outboard unit vector: left of the landing direction
                    # for an "L" box, right for "R".
                    if m.group(2) == "L":
                        sn, se = ue, -un
                    else:
                        sn, se = -ue, un
                    cands.append({
                        "lat": ref_lat, "lon": ref_lon, "cos": cos_t,
                        "elev": float(rwy.get(f"thr{i}_elev_ft") or 0.0),
                        "un": un, "ue": ue, "sn": sn, "se": se,
                        "hw": float(rwy.get("width_ft") or 100.0) / 2.0,
                        "gpa": float(gpa), "n": int(m.group(1)),
                    })
        self._papi_cand = cands
        self._papi_cand_key = (key, airports)
        return cands

    def _collect_papi(self, ac_lat, ac_lon, ac_alt_ft, heading_deg, ppd):
        """Per-frame PAPI geometry: ``{"red": Nx3, "white": Nx3}`` world
        triangles (either may be None), or None when no row is in view.

        A row is drawn when the aircraft is within ``papi_range_nm`` of
        the box, on the approach side and inside the PAPI's +/-10 degree
        azimuth coverage, the box is ahead of the nose, and terrain does
        not mask it."""
        if (not self.papi_enabled or not ppd
                or getattr(self, "airport_db", None) is None
                or not self.airport_db.ready):
            return None
        FT = 364491.0
        DEG_PER_RAD = 57.29577951308232
        range_ft = self.papi_range_nm * 6076.12
        max_lat = math.tan(math.radians(self._PAPI_AZIMUTH_DEG))
        red, white = [], []
        for c in self._papi_candidates(ac_lat, ac_lon):
            # Aircraft relative to the box, local feet (north, east).
            n = (ac_lat - c["lat"]) * FT
            e = (ac_lon - c["lon"]) * FT * c["cos"]
            dist = math.hypot(n, e)
            if dist > range_ft or dist < 1.0:
                continue
            along = -(n * c["un"] + e * c["ue"])
            if along <= 0.0 or abs(e * c["un"] - n * c["ue"]) > along * max_lat:
                continue
            brg = math.degrees(math.atan2(-e, -n))
            if heading_deg is not None and \
                    abs((brg - heading_deg + 180.0) % 360.0 - 180.0) > 90.0:
                continue
            if self._los_masked(ac_lat, ac_lon, ac_alt_ft, c["lat"], c["lon"],
                                c["elev"] + 10.0,
                                math.cos(math.radians(ac_lat))):
                continue
            angle = math.degrees(math.atan2(ac_alt_ft - c["elev"], dist))
            px_ft = dist / (DEG_PER_RAD * ppd)
            size = max(self._PAPI_LIGHT_FT, self._PAPI_LIGHT_PX * px_ft)
            spacing = max(self._PAPI_SPACING_FT, self._PAPI_SPACING_PX * px_ft)
            inboard = c["hw"] + max(self._PAPI_EDGE_FT,
                                    self._PAPI_EDGE_PX * px_ft)
            half = size / 2.0
            for k, setting in enumerate(self._papi_settings(c["gpa"], c["n"])):
                off = inboard + k * spacing
                verts = []
                for dx, dz in ((-half, 0.0), (half, 0.0), (half, size),
                               (-half, size)):
                    o = off + dx
                    verts.append((c["lat"] + c["sn"] * o / FT,
                                  c["lon"] + c["se"] * o / (FT * c["cos"]),
                                  c["elev"] + dz))
                q0, q1, q2, q3 = verts
                (white if angle >= setting else red).extend(
                    (q0, q1, q2, q0, q2, q3))
        if not red and not white:
            return None
        # float64, as the runway they stand beside (see
        # _collect_runway_polygons): a light box is a few metres across.
        return {"red": np.asarray(red, dtype=np.float64) if red else None,
                "white": np.asarray(white, dtype=np.float64) if white else None}

    # ------------------------------------------------------------------
    # Phase 5: airport flags + identifier text on the GPU. The pole is
    # a world-space line segment; the flag rectangle and identifier
    # glyphs are distance-billboarded — sized in world units so they
    # project to roughly constant pixels (matching the fixed-pixel CPU
    # flags they replace). The identifier renders INSIDE the flag body
    # in black (issue #36) rather than beside it.
    # ------------------------------------------------------------------
    _FLAG_POLE_HT_FT = 2000.0
    _FLAG_CHAR_PX = 9.0     # target on-screen glyph height
    _FLAG_PAD_PX = 2.0      # flag border around the identifier text
    _FLAG_GAP_PX = 1.5      # inter-glyph gap
    _FLAG_MIN_DIST_M = 300.0  # skip the flag when essentially overhead

    def _collect_airport_flags(self, ac_lat, ac_lon, ac_alt_ft,
                               range_nm, ppd, atlas_uvs):
        """Build GL vertex arrays for every in-range airport flag.

        Returns ``{"poles": Nx3, "flags": Nx3, "text": Nx5}`` float32
        arrays (poles as GL_LINES pairs, flag rectangles and glyph
        quads as triangles), or None when nothing is in range.

        The flag rectangle and glyphs are laid out in a billboard
        plane at the pole tip: horizontal axis tangential to the
        sight line (reads as screen-rightward), vertical axis in
        elevation. World sizes are derived from the airport's current
        distance so the projected flag stays ~constant-pixel like the
        old screen-space CPU flags. The cache rebuilds on each
        position-key step, so the size lags distance changes by one
        step — invisible at aircraft speeds. Under roll the flags stay world-horizontal
        (they bank with the terrain), which replaces the old
        screen-aligned behaviour and matches how the rest of the SVS
        scene moves."""
        if (getattr(self, "airport_db", None) is None
                or not self.airport_db.ready
                or not atlas_uvs or not ppd):
            return None

        airports = self._get_airports_cached(ac_lat, ac_lon)
        key = self._collect_key(ac_lat, ac_lon, self._collect_range_nm,
                                round(ppd, 1))
        return self._keyed_cache(
            "airport_flags", key,
            lambda: self._build_airport_flags(
                ac_lat, ac_lon, ac_alt_ft, ppd, atlas_uvs, airports),
            airports, atlas_uvs)

    def _build_airport_flags(self, ac_lat, ac_lon, ac_alt_ft, ppd,
                             atlas_uvs, airports):
        lat_cos = math.cos(math.radians(ac_lat))
        range_m = min(self.range_nm, 50.0) * 1852.0
        DEG_PER_RAD = 57.29577951308232
        FT_PER_DEG = 364491.0

        poles, flag_tris, text_verts = [], [], []
        poles_m, flag_tris_m, text_verts_m = [], [], []
        for label, ref_lat, ref_lon, ref_elev_ft, _runways in airports:
            d_lat = ref_lat - ac_lat
            d_lon = (ref_lon - ac_lon) * lat_cos
            dist_deg = math.sqrt(d_lat * d_lat + d_lon * d_lon)
            dist_m = dist_deg * 111139.0
            if dist_m > range_m or dist_m < self._FLAG_MIN_DIST_M:
                continue

            top_elev = ref_elev_ft + self._FLAG_POLE_HT_FT
            if self._los_masked(ac_lat, ac_lon, ac_alt_ft,
                                ref_lat, ref_lon, ref_elev_ft, lat_cos):
                tp, tf, tt = poles_m, flag_tris_m, text_verts_m
            else:
                tp, tf, tt = poles, flag_tris, text_verts
            tp.append((ref_lat, ref_lon, ref_elev_ft))
            tp.append((ref_lat, ref_lon, top_elev))

            # Billboard frame at the pole tip. px2deg converts a pixel
            # target to the degree-unit world offset that projects to
            # that many pixels at this distance (inverse of the
            # overlay shader's small-angle scale).
            brg = math.atan2(d_lon, d_lat)
            t_lat = -math.sin(brg)                # screen-rightward,
            t_lon = math.cos(brg) / lat_cos       # in lat/lon degrees
            px2deg = dist_deg / (DEG_PER_RAD * ppd)

            def bb_point(px_right, px_down):
                off = px_right * px2deg
                return (ref_lat + t_lat * off,
                        ref_lon + t_lon * off,
                        top_elev - px_down * px2deg * FT_PER_DEG)

            chars = [(ch, atlas_uvs[ch]) for ch in label
                     if ch in atlas_uvs]
            ch_px = self._FLAG_CHAR_PX
            widths = []
            for _ch, (u0, v0, u1, v1) in chars:
                aspect = (u1 - u0) / max(v1 - v0, 1e-6)
                widths.append(ch_px * max(0.2, min(aspect, 1.2)))
            text_w = (sum(widths)
                      + self._FLAG_GAP_PX * max(0, len(chars) - 1))
            fw = text_w + 2.0 * self._FLAG_PAD_PX
            fh = ch_px + 2.0 * self._FLAG_PAD_PX

            c00 = bb_point(0.0, 0.0)
            c10 = bb_point(fw, 0.0)
            c11 = bb_point(fw, fh)
            c01 = bb_point(0.0, fh)
            tf.extend((c00, c10, c11, c00, c11, c01))

            x = self._FLAG_PAD_PX
            for (ch, (u0, v0, u1, v1)), cw in zip(chars, widths):
                p_tl = bb_point(x, self._FLAG_PAD_PX)
                p_tr = bb_point(x + cw, self._FLAG_PAD_PX)
                p_br = bb_point(x + cw, self._FLAG_PAD_PX + ch_px)
                p_bl = bb_point(x, self._FLAG_PAD_PX + ch_px)
                v_tl = (*p_tl, u0, v0)
                v_tr = (*p_tr, u1, v0)
                v_br = (*p_br, u1, v1)
                v_bl = (*p_bl, u0, v1)
                tt.extend((v_tl, v_tr, v_br, v_tl, v_br, v_bl))
                x += cw + self._FLAG_GAP_PX

        if not poles and not poles_m:
            return None

        def _arr(x):
            return (np.asarray(x, dtype=np.float32) if x else None)
        return {
            "poles": _arr(poles), "flags": _arr(flag_tris),
            "text": _arr(text_verts),
            "poles_masked": _arr(poles_m),
            "flags_masked": _arr(flag_tris_m),
            "text_masked": _arr(text_verts_m),
        }

    # Cached airport-proximity test. The GL terrain shader needs one
    # boolean per frame (2-colour collapse near airports); re-querying
    # sqlite every frame cost ~0.3-1 ms for a value that changes on a
    # seconds timescale.
    def near_airport(self, ac_lat, ac_lon):
        """True when any airport in the database lies within
        ``airport_proximity_nm`` of the aircraft. Cached per 0.01 deg
        position cell; ``_near_airport_elev_ft`` holds the nearest such
        field's elevation (None when not near one)."""
        if (self.airport_proximity_nm <= 0.0
                or getattr(self, "airport_db", None) is None
                or not self.airport_db.ready):
            return False
        # Key-based like every other collector cache (a 1 s TTL re-ran
        # the sqlite query + runway-object construction on the render
        # thread every second).
        step = 0.01
        key = (round(ac_lat / step) * step, round(ac_lon / step) * step)
        # The rule is shared with the moving map (SVSSHADE2).
        hit, best_elev = self._keyed_cache(
            "near_airport", key,
            lambda: terrain_shading.nearest_field(
                self.airport_db, ac_lat, ac_lon, self.airport_proximity_nm),
            self.airport_db)
        self._near_airport_elev_ft = best_elev
        return hit

    def _sample_elevations(self, lat_grid: np.ndarray,
                           lon_grid: np.ndarray) -> tuple:
        """
        Sample elevation for the entire grid in one vectorised pass.
        Returns (elev_m, is_water) — same shape as the input grids —
        with is_water marking ocean (SRTM void tiles or missing tiles).

        Points over ocean are initialised to _WATER_SENTINEL; bilinear
        interpolation near coastlines may produce large-negative values that are
        also caught by the water mask.  Elevation is clamped to 0 m after masking
        so clearance arithmetic is not affected by the sentinel.
        """
        elev = np.full(lat_grid.shape, _WATER_SENTINEL, dtype=np.float32)

        tile_lat_grid = np.floor(lat_grid).astype(np.int32)
        tile_lon_grid = np.floor(lon_grid).astype(np.int32)

        # Dedup tile coordinates by packing (lat, lon) into one int64 and
        # calling 1-D np.unique, NOT np.unique(..., axis=0): the axis=0 path
        # takes a generic row-wise-compare sort that measured 30x+ slower
        # here than the packed-scalar path for the same handful of distinct
        # tiles (AER-621 baseline profiling — this dominated the highways
        # worker's wall time on the LOS sample grid, ~350ms down to ~11ms
        # at DFW-metro vertex counts). Offsets keep both fields non-negative
        # (lat in [-90, 90], lon in [-180, 180]) so the packing is exact.
        lat_off = tile_lat_grid.ravel().astype(np.int64) + 90
        lon_off = tile_lon_grid.ravel().astype(np.int64) + 200
        packed = lat_off * 401 + lon_off
        uniq_packed = np.unique(packed)
        keys = np.stack([(uniq_packed // 401) - 90,
                          (uniq_packed % 401) - 200], axis=1)

        for tile_lat, tile_lon in keys:
            tile = self.cache.get(int(tile_lat), int(tile_lon))
            if tile is None:
                continue  # missing tile file — stays as water sentinel

            mask = (tile_lat_grid == tile_lat) & (tile_lon_grid == tile_lon)
            lats = lat_grid[mask]
            lons = lon_grid[mask]

            n = tile.shape[0]
            row_f = (tile_lat + 1.0 - lats) * (n - 1)
            col_f = (lons - tile_lon)        * (n - 1)

            row = np.clip(np.floor(row_f).astype(np.int32), 0, n - 2)
            col = np.clip(np.floor(col_f).astype(np.int32), 0, n - 2)
            dr  = (row_f - row).astype(np.float32)
            dc  = (col_f - col).astype(np.float32)

            elev[mask] = (tile[row,     col    ] * (1 - dr) * (1 - dc) +
                          tile[row,     col + 1] * (1 - dr) *      dc  +
                          tile[row + 1, col    ] *      dr  * (1 - dc) +
                          tile[row + 1, col + 1] *      dr  *      dc)

        # Two water cases:
        #   1. Missing tile (open ocean, no HGT file) — stays at _WATER_SENTINEL
        #   2. Void-filled SRTM product — ocean pixels are exactly 0.0
        # Both are detected here; elev is clamped to 0 so clearance maths is clean.
        is_water = (elev < (_WATER_SENTINEL / 2.0)) | (elev == 0.0)
        elev = np.where(is_water, 0.0, elev)
        return elev, is_water


# ---------------------------------------------------------------------------
# Background-renderer seam (background.py, CERT12 brief R2b) — the SVS draws
# inside the AI's paint pass from a FramePose, at the z-value the AI gives
# its background item, between the sky/land fill and the pitch ladder.
# ---------------------------------------------------------------------------
def create_background_renderer(config: dict) -> "SVSRenderer":
    """The ``svs`` entry in instrument_table.RENDERERS: the renderer, with
    ADS-B traffic (SVSTFC1) and the panel dimmer (SVSNIGHT1) attached to
    the FIX bus. The renderer reads the TFC block and DIM itself; a bus
    without them leaves each inert."""
    import pyavtools.fix as fix
    renderer = SVSRenderer(config)
    renderer.attach_traffic(getattr(fix, "db", None))
    renderer.attach_dimmer(getattr(fix, "db", None))
    return renderer


def paint_svs_frame(renderer, painter, pose):
    """Draw *renderer*'s terrain for *pose* (a ``background.FramePose``).

    SVSRenderer.draw does its own save/resetTransform/restore so the
    outer scene transform is preserved for the next item in z order.
    """
    if renderer is None or not renderer.ready:
        return
    # AER-4243: no terrain for a position that is old, bad or failed.
    # Clear drew_terrain so the AI falls back to its brown ground.
    if not pose.position_valid:
        renderer.drew_terrain = False
        renderer.height_tag = False
        return
    # SVSFLOOR1: the camera never goes below the surface we draw.
    alt_ft = pose.alt_ft
    # A stand-in renderer without the method (or a test double whose
    # attributes are mocks) keeps the pose's own height.
    floor = getattr(renderer, "floor_camera_alt", None)
    if floor is not None:
        floored = floor(alt_ft, pose.lat, pose.lon)
        if isinstance(floored, (int, float)):
            alt_ft = floored
    # The host raises the terrain to its raised reference with a lens
    # shift of horizon_position's pixel offset and gives the camera the
    # true pitch. The ladder puts zero pitch at offset_px - pitch * ppd;
    # the shifted camera puts the horizon at offset_px - tan(pitch)
    # (scaled to pixels), the same residual as at horizon_position 50.
    # Depressing the camera by the offset as an angle sent the offset
    # through the tangent as well, 1.2 deg off at 50/75 and pitch -10
    # (AER-5122). The terrain rolls about the same raised point the AI
    # rolls its ladder about (#304). No-op when horizon_position == 50.
    # The heading is true: SVS projects in true-north coordinates.
    renderer.draw(
        painter, pose.width, pose.height,
        pose.lat, pose.lon, alt_ft,
        pose.pitch_deg, pose.roll_deg, pose.heading_true_deg,
        pose.px_per_deg, pose.device_pixel_ratio,
        roll_pivot_px=pose.roll_pivot_px,
        lens_shift_px=pose.lens_shift_px)


def make_svs_item(renderer: "SVSRenderer", ai_widget):
    """A background scene item that draws *renderer* for *ai_widget*'s
    frame pose. The AI builds its own through the seam; this binds a
    given renderer to a host, for the capture tools and tests."""
    from pyefis.instruments.ai.background import make_background_item
    return make_background_item(
        ai_widget, renderer,
        lambda painter, pose: paint_svs_frame(renderer, painter, pose))
