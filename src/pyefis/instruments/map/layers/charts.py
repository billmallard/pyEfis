#  SPDX-License-Identifier: GPL-2.0-or-later
#  Moving map VFR chart layer (SECT7, CAP-206).
#
#  The FAA Sectional and TAC rasters from makerplane-data's charts pack,
#  drawn under every other layer with ownship over them (guardrail 5 was
#  reopened for VFR raster charts, Bill 2026-12-10 on AER-7676). The layer
#  has no projection code of its own: the window is the terrain layer's
#  (window_grid), built north-up on a worker and rotate-blitted by
#  paint_window_images, the same as terrain. The tiles are already on the
#  map's lat/lon grid, so the worker's job is a smooth resample through a
#  palette-index tile cache (map/chart_tiles.py).
#
#  CHARTSMOOTH1 (pyEfis #1102): the window was a nearest gather into at
#  most 1024 px a side, blitted by nearest pixel. On a 1880 x 1000 map that
#  window spans about 3000 screen px, so each of its pixels showed as a
#  3 x 3 block, and the level was picked for that coarse window (k=1 at
#  10 NM, k=0 from 20 NM). Now the window is built at screen resolution
#  (one window pixel per screen pixel, up to _MAX_N) with the level picked
#  for the screen's pitch, resampled bilinearly from the tiles, and
#  blitted smooth where it is scaled. At its own range the blit is 1:1: a
#  copy north up, a nearest-pixel turn track up.

import logging
import math

import numpy as np
from PyQt6.QtGui import QPainter

from pyefis.instruments.ai.camera import M_PER_DEG_LAT
from pyefis.instruments.map.chart_tiles import (CLEAR_BLOCK, ChartTiles,
                                                level_for)
from pyefis.instruments.map.layers import (JobWorkerLayer, RenderHistory,
                                           paint_window_images, range_bucket,
                                           range_gate, register_layer,
                                           viewport_in_window,
                                           window_covers_viewport,
                                           window_grid)

log = logging.getLogger(__name__)


@register_layer
class ChartsLayer(JobWorkerLayer):
    id = "charts"
    label = "VFR charts"
    z = 1                       # over the terrain relief, under everything else
    default_on = False          # a screen allows it (layer_charts)
    declutter_level = 1         # DCLTR1: land data goes first, with roads
    #: CHARTSTYLE1: a row in the LAYERS panel, on exactly while the map's
    #: style is VFR; the row switches the style (MovingMap.set_layer).
    pilot_toggle = True
    style = "vfr"

    #: fraction of the window's ground span the aircraft travels before the
    #: window re-anchors (the terrain layer's hysteresis)
    _SNAP_FRAC = 0.15
    #: above this NOMINAL range (``charts_max_nm``) the layer draws nothing:
    #: a chart read at k=0 is a picture, not something to navigate from
    #: (SECT1 brief section 2.2)
    _MAX_NM = 40.0
    #: decoded-tile cache cap (``charts_cache_mb``). A tile is 0.4 MB as
    #: palette indices, so 32 MB holds about 80, five windows' worth.
    _CACHE_MB = 32.0
    #: largest window side, px (CHARTSMOOTH1). A window covers 1.25x the
    #: map's diagonal: 3119 px on a 1880 x 1000 map in ND EXPANDED. An
    #: image is 4 bytes a pixel and the layer keeps up to three, so this
    #: holds the layer under about 125 MB; a larger map is scaled up to it.
    _MAX_N = 3200

    def __init__(self):
        super().__init__()
        self._tiles = None          # ChartTiles
        self._img = None            # (QImage, key, meta)
        self._cover = None          # the entry covers() judged opaque
        self._clear = None          # its map of uncharted blocks (render)
        self._history = RenderHistory()
        self._max_nm = self._MAX_NM

    def configure(self, owner):
        self._owner = owner
        self._max_nm = range_gate(owner, "charts_max_nm", self._MAX_NM)
        path = str(getattr(owner, "charts_path", "") or "")
        mb = range_gate(owner, "charts_cache_mb", self._CACHE_MB)
        self._tiles = None
        if path:
            tiles = ChartTiles(path, cache_bytes=int(mb * (1 << 20)))
            if tiles.ready:
                self._tiles = tiles

    @property
    def tiles(self):
        return self._tiles

    def can_draw(self):
        """A chart pack opened, so the VFR style has something to draw."""
        return self._tiles is not None

    def _shown(self, x):
        return self._tiles is not None and x.range_nm <= self._max_nm

    # --- window key: snapped centre + range bucket ------------------------
    def _key(self, x):
        snap = x.range_nm * 1852.0 * 2.0 * self._SNAP_FRAC
        # The exact range beside its bucket: a window is built for the
        # range it is shown at, so it blits unscaled (CHARTSMOOTH1).
        return (round(x.lat0 * M_PER_DEG_LAT / snap),
                round(x.lon0 * M_PER_DEG_LAT / snap),
                (range_bucket(x.range_nm), round(x.range_nm, 4)),
                round(x.w), round(x.cover_h), round(x.range_px))

    def is_settled(self, x):
        if not self._shown(x):
            return True
        key = self._key(x)
        with self._lock:
            img = self._img
        return img is not None and img[1] == key

    def covers(self, x):
        # Opaque over the viewport: the window for this very key, reaching
        # every corner, with every pixel charted under the view. The window
        # reaches well past the view (1.25x its diagonal), so a hole out
        # there (a pack's edge, a gap between charts) does not count. The
        # entry is kept for paint(), so a window the worker publishes in
        # between cannot leave a hole over the skipped layers.
        self._cover = None
        if not self._shown(x):
            return False
        with self._lock:
            img, clear = self._img, self._clear
        if (img is not None and img[1] == self._key(x)
                and window_covers_viewport(x, img)
                and not _view_blocks(x, img, clear).any()):
            self._cover = img
        return self._cover is not None

    def paint(self, p, x):
        if not self._shown(x):
            return
        key = self._key(x)
        with self._lock:
            covered = self._cover is not None
            img = self._cover if covered else self._img
            self._cover = None
            have = img is not None and img[1] == key
        if not have and not getattr(x, "defer_render", False):
            self._post((key, x.lat0, x.lon0, x.range_nm, x.w, x.cover_h,
                        x.range_px))
        if covered:
            # Every pixel under the view is opaque, so copying them is
            # drawing them: skip the blend, which costs a window with clear
            # pixels off the view about 3 ms a turned blit on the Pi 5.
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        # Smooth only where the window is scaled (a zoom before its rebuild
        # lands). At its own range a window pixel is a screen pixel, and a
        # turned 1:1 blit stays nearest: smoothing it costs 7-10 ms a paint
        # on the Beelink, more than the skip under the chart pays back.
        scaled = img is not None and abs(img[2][2] * x._px_per_m - 1.0) > 1e-3
        paint_window_images(p, x, img, self._history, key, smooth=scaled)

    # --- async build (JobWorkerLayer: newest wins) ------------------------
    def _work(self, job):
        _key, lat0, lon0, range_nm, w, cover_h, range_px = job
        n, mpp, _lat_cos, lats, lons = window_grid(
            lat0, lon0, range_nm, w, cover_h, range_px, max_n=self._MAX_N,
            exact=True)
        img, clear = self._tiles.render(lats, lons, level_for(mpp))
        return img, (lat0, lon0, mpp), clear

    def _store(self, job, result):
        img, meta, clear = result
        self._img = (img, job[0], meta)
        self._clear = clear
        self._history.add(self._img)


def _view_blocks(x, entry, clear):
    """The cells of *clear* (one per CLEAR_BLOCK window pixels) under the
    viewport of *x* where *entry* is blitted."""
    if clear is None:
        return np.ones(1, bool)
    left, top, right, bottom = viewport_in_window(x, entry)
    b = CLEAR_BLOCK
    return clear[max(0, math.floor(top) // b):math.ceil(bottom) // b + 1,
                 max(0, math.floor(left) // b):math.ceil(right) // b + 1]
