#  SPDX-License-Identifier: GPL-2.0-or-later
"""Reader for the FAA VFR raster chart pack (SECT7, CAP-206).

makerplane-data's ``make-charts`` (SECT4, ``docs/charts.md`` there) builds
one zip per region::

    pack_meta.json         kind "charts", cycle = edition YYMMDD
    charts_index.json      layout, levels, the charts that drew it
    sec/k2/N39W105/1_3.png Sectional, native (k=2, 1/4 deg)
    sec/k1/...  sec/k0/... Sectional, box-averaged
    tac/k3/...             TAC, native only (k=3, 1/8 deg)

A tile is 640 x 640 px spanning 2^-k degrees of latitude and longitude, its
south-west corner on a multiple of 2^-k, named by the 1-degree terrain cell
it nests in. ``i_j`` counts tile rows north from the cell's south edge and
columns east from its west edge. Pixel ``(r, c)`` covers latitudes
``north - (r + 1) * step .. north - r * step`` (row 0 north), so the
nearest pixel to a point is a floor -- the builder samples each pixel at
its centre the same way.

How the pack reaches the device is SECT6's to settle, so the reader takes
every form a pack can take under ``charts/current/``: a ``.pack`` (zip)
file, a directory of them, the zip's tree extracted in place, or the
per-pack-id layout (``<dir>/<pack id>/current/``) other kinds use. Only
``current`` is read (BRF2). Construction never raises; ``ready`` says
whether any tile can be read.

Tiles are cached as palette indices, not RGBA (brief section 4: 0.4 MB a
tile instead of 1.6 MB). Most tiles are PNG-8 and decode straight to their
indices and palette. A seam tile is RGBA (charts/SECT4: neighbouring
charts' palettes do not fit one PNG-8); it is reduced to indices over its
own unique colours on decode, so the cache holds one shape for both. The
LRU cap is in bytes. PNGs are decoded with Qt, so the device needs no new
library.
"""

from __future__ import annotations

import json
import logging
import math
import os
import sys
import threading
import zipfile
from collections import OrderedDict
from pathlib import Path

import numpy as np
from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QImage, QPainter

log = logging.getLogger(__name__)

TILE = 640
#: Sectional levels the pack ships (k=2 native), and the TAC's one level.
SEC_LEVELS = (0, 1, 2)
TAC_LEVEL = 3
KIND = "charts"

#: Metres per pixel, north-south, of a tile at level 0 (1 degree / 640 px).
_PITCH0_M = 111_320.0 / TILE
#: Window pixels one QPainter call of :meth:`ChartTiles.render` may fill
#: (about 1 ms on the Pi 5): the most the GUI thread waits on the GIL.
_CALL_PX = 1 << 17
#: Side, in window pixels, of a cell of :meth:`ChartTiles.render`'s map of
#: where the window is not fully charted.
CLEAR_BLOCK = 32
#: Byte of the alpha in a Format_ARGB32 pixel in memory.
_ALPHA_BYTE = 3 if sys.byteorder == "little" else 0


def cell_name(lat: int, lon: int) -> str:
    """Terrain cell name for a SW corner: ``(39, -105)`` -> ``N39W105``."""
    return (f"{'N' if lat >= 0 else 'S'}{abs(lat):02d}"
            f"{'E' if lon >= 0 else 'W'}{abs(lon):03d}")


def member_name(tier: str, k: int, ty: int, tx: int) -> str:
    """Pack member of the tile in global row ``ty`` and column ``tx`` at
    level ``k`` (it spans ``[ty, ty+1) * 2^-k`` degrees of latitude)."""
    n = 1 << k
    return (f"{tier}/k{k}/{cell_name(ty // n, tx // n)}/"
            f"{ty % n}_{tx % n}.png")


def level_for(mpp: float) -> int:
    """The level whose pitch is nearest *mpp* (metres per window pixel),
    the way the terrain layer picks a mip: k=3 (the TAC, 21.7 m) to k=0
    (174 m). Nearest in log2, so k=3 is taken below about 31 m a pixel.
    This picks the CHART (the TAC at k=3); :func:`sec_level_for` picks
    which Sectional level :meth:`ChartTiles.resample` reads."""
    ideal = math.log2(_PITCH0_M / max(1e-6, float(mpp)))
    return max(0, min(TAC_LEVEL, int(math.floor(ideal + 0.5))))


# --- decode -----------------------------------------------------------------

def _argb_to_rgba32(argb: np.ndarray) -> np.ndarray:
    """QRgb values (0xAARRGGBB) as uint32 whose bytes in memory are R, G,
    B, A (QImage.Format_RGBA8888 on any byte order)."""
    argb = argb.astype(np.uint32)
    a = (argb >> 24) & 0xFF
    r = (argb >> 16) & 0xFF
    g = (argb >> 8) & 0xFF
    b = argb & 0xFF
    rgba = np.stack([r, g, b, a], axis=-1).astype(np.uint8)
    out = rgba.view(np.uint32).reshape(argb.shape)
    out[a == 0] = 0                 # every transparent pixel is one value
    return out


def decode_tile(data: bytes):
    """``(idx, lut)`` for one PNG tile, or None if it does not decode to a
    640 x 640 image. ``idx`` is uint8 (a PNG-8) or uint16 (an RGBA tile,
    reduced to its own colours); ``lut`` maps an index to an RGBA8888
    uint32, 0 for a transparent pixel."""
    img = QImage.fromData(data, "PNG")
    if img.isNull() or img.width() != TILE or img.height() != TILE:
        return None
    if img.format() == QImage.Format.Format_Indexed8:
        table = np.array(img.colorTable(), dtype=np.uint64) & 0xFFFFFFFF
        lut = np.zeros(256, np.uint32)
        lut[:table.size] = _argb_to_rgba32(table)[:256]
        bpl = img.bytesPerLine()
        raw = np.frombuffer(img.constBits().asstring(bpl * TILE), np.uint8)
        idx = raw.reshape(TILE, bpl)[:, :TILE].copy()
        return idx, lut
    img = img.convertToFormat(QImage.Format.Format_RGBA8888)
    bpl = img.bytesPerLine()
    raw = np.frombuffer(img.constBits().asstring(bpl * TILE), np.uint8)
    px = raw.reshape(TILE, bpl)[:, :TILE * 4].copy().view(np.uint32)
    px = px.reshape(TILE, TILE)
    px[(px.view(np.uint8).reshape(TILE, TILE, 4)[..., 3]) == 0] = 0
    lut, inv = np.unique(px, return_inverse=True)
    dtype = np.uint8 if lut.size <= 256 else np.uint16
    return inv.reshape(TILE, TILE).astype(dtype), lut.astype(np.uint32)


# --- sources ------------------------------------------------------------------

class _ZipSource:
    """One chart pack zip. Read from the layer's one worker thread; a lock
    guards it anyway, as zipfile is not thread-safe."""

    def __init__(self, path: Path):
        self.path = path
        self._zip = zipfile.ZipFile(path)
        self.members = {n for n in self._zip.namelist() if n.endswith(".png")}
        self.meta = self._json("pack_meta.json")
        self.index = self._json("charts_index.json")
        self._lock = threading.Lock()

    def _json(self, name):
        try:
            return json.loads(self._zip.read(name))
        except (KeyError, ValueError, OSError, zipfile.BadZipFile):
            return None

    def read(self, member: str) -> bytes:
        with self._lock:
            return self._zip.read(member)


class _TreeSource:
    """A chart pack's members extracted under one directory."""

    def __init__(self, root: Path):
        self.path = root
        self.members = set()
        for tier in ("sec", "tac"):
            base = root / tier
            if not base.is_dir():
                continue
            for dirpath, _dirs, files in os.walk(base):
                rel = Path(dirpath).relative_to(root).as_posix()
                self.members.update(f"{rel}/{f}" for f in files
                                    if f.endswith(".png"))
        self.meta = self._json("pack_meta.json")
        self.index = self._json("charts_index.json")

    def _json(self, name):
        try:
            return json.loads((self.path / name).read_text("utf-8"))
        except (OSError, ValueError):
            return None

    def read(self, member: str) -> bytes:
        return (self.path / member).read_bytes()


def find_sources(path) -> list[Path]:
    """Every chart pack under *path*, sorted: the file itself, or in a
    directory its ``.pack``/``.zip`` files, the directory itself when it
    holds an extracted tree (``sec/`` or ``tac/``), its ``current/``, and
    each ``<pack id>/current/`` beside it. A staged next edition or an old
    one never supplies a tile (BRF2)."""
    p = Path(os.path.expanduser(str(path)))
    if p.is_file():
        return [p]
    if not p.is_dir():
        return []
    found = []
    dirs = [p, p / "current"] + [q for q in sorted(p.glob("*/current"))
                                 if q != p / "current"]
    for q in dirs:
        if not q.is_dir():
            continue
        found += sorted(f for f in q.iterdir()
                        if f.is_file() and f.suffix in (".pack", ".zip"))
        if (q / "sec").is_dir() or (q / "tac").is_dir():
            found.append(q)
    seen, out = set(), []
    for f in found:
        r = f.resolve()
        if r not in seen:
            seen.add(r)
            out.append(f)
    return out


def _open_source(p: Path):
    """A source for one pack, or None (logged) when it is not a charts
    pack that can be read."""
    try:
        src = _TreeSource(p) if p.is_dir() else _ZipSource(p)
    except (OSError, zipfile.BadZipFile) as e:
        log.warning("ChartTiles: refusing %s: %s", p, e)
        return None
    kind = (src.meta or {}).get("kind")
    if kind is not None and kind != KIND:
        log.warning("ChartTiles: refusing %s: pack kind %r, expected %r",
                    p, kind, KIND)
        return None
    if not src.members:
        log.warning("ChartTiles: refusing %s: no chart tiles", p)
        return None
    return src


# --- the reader ----------------------------------------------------------------

class ChartTiles:
    """The installed chart packs and an LRU cache of decoded tiles.

    ``tile(tier, k, ty, tx)`` returns ``(idx, lut)`` or None. Tiles absent
    from every pack cost a set lookup; a tile that fails to decode is
    remembered, so it is not read again. Overlapping region packs carry
    the same tile for a shared cell; the first pack in path order wins."""

    def __init__(self, path, cache_bytes=32 << 20):
        self.cache_bytes = max(1, int(cache_bytes))
        self._sources = []
        self._lock = threading.Lock()
        self._cache = OrderedDict()   # (tier, k, ty, tx) -> (idx, lut) | None
        self._bytes = 0
        self.decoded = 0              # tiles decoded so far (tests, perf)
        self.evicted = 0
        if not path:
            log.debug("ChartTiles: no charts path configured -- disabled")
            return
        try:
            paths = find_sources(path)
        except OSError as e:
            log.warning("ChartTiles: cannot read %s: %s -- disabled", path, e)
            return
        for p in paths:
            src = _open_source(p)
            if src is not None:
                self._sources.append(src)
        if not self._sources:
            log.info("ChartTiles: no chart pack at %s -- disabled", path)
            return
        cycles = sorted({str((s.meta or {}).get("cycle", "")) for s in self._sources})
        if len(cycles) > 1:
            log.warning("ChartTiles: packs of different editions installed: %s",
                        ", ".join(c or "?" for c in cycles))

    @property
    def ready(self) -> bool:
        return bool(self._sources)

    @property
    def meta(self) -> dict:
        """The first pack's ``pack_meta`` (edition, effective, expires)."""
        for s in self._sources:
            if s.meta:
                return dict(s.meta)
        return {}

    @property
    def cached_bytes(self) -> int:
        with self._lock:
            return self._bytes

    def has(self, tier: str, k: int, ty: int, tx: int) -> bool:
        m = member_name(tier, k, ty, tx)
        return any(m in s.members for s in self._sources)

    def tile(self, tier: str, k: int, ty: int, tx: int):
        key = (tier, k, ty, tx)
        with self._lock:
            if key in self._cache:
                self._cache.move_to_end(key)
                return self._cache[key]
        m = member_name(tier, k, ty, tx)
        src = next((s for s in self._sources if m in s.members), None)
        if src is None:
            return None
        try:
            entry = decode_tile(src.read(m))
        except Exception as e:      # a damaged member must not stop the map
            log.warning("ChartTiles: %s in %s: %s", m, src.path, e)
            entry = None
        if entry is None:
            log.warning("ChartTiles: %s in %s does not decode", m, src.path)
        size = 0 if entry is None else entry[0].nbytes + entry[1].nbytes
        with self._lock:
            if key not in self._cache:
                self._cache[key] = entry
                self._bytes += size
                self.decoded += 1
            while self._bytes > self.cache_bytes and len(self._cache) > 1:
                _k, old = self._cache.popitem(last=False)
                if old is not None:
                    self._bytes -= old[0].nbytes + old[1].nbytes
                self.evicted += 1
            return self._cache.get(key, entry)

    def compose(self, lats: np.ndarray, lons: np.ndarray, k: int) -> np.ndarray:
        """The window image for row centres *lats* (north first) and
        column centres *lons*, at level *k* (:func:`level_for`): uint32
        RGBA8888 pixels, 0 where no chart reaches. At k=3 the Sectional's
        k=2 is drawn first and the TAC over it, so the Sectional shows
        wherever no TAC covers (or a TAC masks an inset)."""
        out = np.zeros((lats.size, lons.size), np.uint32)
        if not self._sources:
            return out
        passes = ([("sec", 2), ("tac", TAC_LEVEL)] if k >= TAC_LEVEL
                  else [("sec", max(0, min(2, int(k))))])
        for tier, lev in passes:
            self._gather(out, lats, lons, tier, lev)
        return out

    def render(self, lats: np.ndarray, lons: np.ndarray, k: int):
        """The window image for row centres *lats* (north first) and column
        centres *lons*, both evenly spaced, at level *k*, resampled
        smoothly (CHARTSMOOTH1): ``(QImage, clear)``. The image is
        Format_ARGB32_Premultiplied, clear where no chart reaches, or
        Format_RGB32 (which Qt blits without blending) when every pixel is
        charted. *clear* is a bool array, one cell per ``CLEAR_BLOCK``
        square of window pixels, True where any pixel in it is not fully
        charted. The TAC lies over the Sectional as in :meth:`compose`.

        Each tile is drawn into the window by Qt's bilinear filter at the
        affine map that carries its pixels onto their latitudes and
        longitudes, so a window pixel blends the tile pixels around its
        centre where :meth:`compose` takes one of them. Bilinear sampling
        keeps every line of the chart while a window pixel spans at most
        about 1.5 tile pixels. With the level nearest the window's pitch it
        spans 0.7 to 1.4 north-south, but up to 2 east-west at 45 N (a
        tile is square in degrees), and more past k=0 at long range; on
        such an axis the tile is first halved, by area averaging
        (``_shrink``), until a window pixel spans no more than 1.5. Every
        step works in bands of at most ``_CALL_PX`` window pixels (the
        clear, each tile, the coverage map), because PyQt holds the GIL
        through each QPainter call and the GUI thread must not wait on a
        whole window."""
        n_r, n_c = lats.size, lons.size
        img = QImage(max(1, n_c), max(1, n_r),
                     QImage.Format.Format_ARGB32_Premultiplied)
        b = CLEAR_BLOCK
        # Window rows a call, whole blocks of them.
        strip = max(1, _CALL_PX // max(1, n_c) // b) * b
        p = QPainter(img)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        for y in range(0, img.height(), strip):
            p.fillRect(0, y, img.width(), strip, Qt.GlobalColor.transparent)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        if not self._sources or n_r < 2 or n_c < 2:
            p.end()
            return img, np.ones((-(-n_r // b), -(-n_c // b)), bool)
        dlat = float(lats[0] - lats[-1]) / (n_r - 1)    # degrees per row
        dlon = float(lons[-1] - lons[0]) / (n_c - 1)    # degrees per column
        north = float(lats[0]) + 0.5 * dlat             # window edges
        west = float(lons[0]) - 0.5 * dlon
        south, east = north - n_r * dlat, west + n_c * dlon
        passes = ([("sec", 2), ("tac", TAC_LEVEL)] if k >= TAC_LEVEL
                  else [("sec", max(0, min(2, int(k))))])
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        for tier, lev in passes:
            n = 1 << lev
            # A tile pixel is (1/n)/TILE degrees; in window pixels:
            sx, sy = 1.0 / (n * TILE * dlon), 1.0 / (n * TILE * dlat)
            fx, fy = _shrink(1.0 / sx), _shrink(1.0 / sy)
            band = max(8, min(TILE, int(_CALL_PX / max(1.0, TILE * sx * sy))))
            for ty in range(math.floor(south * n), math.floor(north * n) + 1):
                y0 = (north - (ty + 1) / n) / dlat      # tile's north edge
                # Tile rows inside the window (row 0 north):
                r_lo = max(0, math.floor(-y0 / sy))
                r_hi = min(TILE, math.ceil((n_r - y0) / sy))
                for tx in range(math.floor(west * n), math.floor(east * n) + 1):
                    if r_lo >= r_hi or not self.has(tier, lev, ty, tx):
                        continue
                    t = self.tile(tier, lev, ty, tx)
                    if t is None:
                        continue
                    idx, lut = t
                    px = lut.take(idx)
                    src = QImage(px.data, TILE, TILE, 4 * TILE,
                                 QImage.Format.Format_RGBA8888)
                    if fx > 1 or fy > 1:
                        src = src.convertToFormat(
                            QImage.Format.Format_ARGB32_Premultiplied).scaled(
                                TILE // fx, TILE // fy,
                                Qt.AspectRatioMode.IgnoreAspectRatio,
                                Qt.TransformationMode.SmoothTransformation)
                    x0 = (tx / n - west) / dlon         # tile's west edge
                    for r in range(r_lo, r_hi, band):
                        rows = min(band, r_hi - r)
                        p.drawImage(QRectF(x0, y0 + r * sy, TILE * sx,
                                           rows * sy),
                                    src, QRectF(0, r / fy, TILE / fx,
                                                rows / fy))
        p.end()
        bits = img.constBits()
        bits.setsize(img.sizeInBytes())
        alpha = np.frombuffer(bits, np.uint8).reshape(
            n_r, img.bytesPerLine())[:, _ALPHA_BYTE:4 * n_c:4]
        clear = np.zeros((-(-n_r // b), -(-n_c // b)), bool)
        pad = clear.shape[1] * b - n_c
        for y in range(0, n_r, strip):
            hole = alpha[y:y + strip] != 255
            hole = np.pad(hole, ((0, -hole.shape[0] % b), (0, pad)))
            clear[y // b:y // b + hole.shape[0] // b] = hole.reshape(
                -1, b, clear.shape[1], b).any(axis=(1, 3))
        if not clear.any():
            img.reinterpretAsFormat(QImage.Format.Format_RGB32)
        return img, clear

    def _gather(self, out, lats, lons, tier, k):
        n = 1 << k
        step = 1.0 / (n * TILE)                    # degrees per tile pixel
        ty = np.floor(lats * n).astype(np.int64)   # per-row tile row
        tx = np.floor(lons * n).astype(np.int64)   # per-column tile column
        rows = np.clip(np.floor(((ty + 1) / n - lats) / step).astype(np.int64),
                       0, TILE - 1)
        cols = np.clip(np.floor((lons - tx / n) / step).astype(np.int64),
                       0, TILE - 1)
        for r_t, r0, r1 in _runs(ty):
            for c_t, c0, c1 in _runs(tx):
                if not self.has(tier, k, r_t, c_t):
                    continue
                t = self.tile(tier, k, r_t, c_t)
                if t is None:
                    continue
                idx, lut = t
                vals = lut.take(idx.take(rows[r0:r1], axis=0)
                                .take(cols[c0:c1], axis=1))
                # A transparent pixel never erases one already drawn: the
                # TAC's masked insets show the Sectional under them.
                np.copyto(out[r0:r1, c0:c1], vals, where=vals != 0)


def _shrink(span):
    """The power of two (at most 64) a tile is shrunk by on an axis where
    a window pixel spans *span* tile pixels, so that it then spans no more
    than 1.5: 1 up to 1.5, 2 up to 3, and so on."""
    f = 1
    while span / f > 1.5 and f < 64:
        f *= 2
    return f


def _runs(a):
    """``(value, start, end)`` for each run of equal values in *a*. The
    window's rows (and columns) fall in a few tiles each, in order."""
    cut = (np.flatnonzero(np.diff(a)) + 1).tolist()
    starts = [0] + cut
    ends = cut + [len(a)]
    return [(int(a[s]), s, e) for s, e in zip(starts, ends)]
