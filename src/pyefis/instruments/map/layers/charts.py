#  SPDX-License-Identifier: GPL-2.0-or-later
#  Moving map VFR chart layer (SECT7, CAP-206).
#
#  The FAA Sectional and TAC rasters from makerplane-data's charts pack,
#  drawn under every other layer with ownship over them (guardrail 5 was
#  reopened for VFR raster charts, Bill 2026-12-10 on AER-7676). The layer
#  has no projection code of its own: the window is the terrain layer's
#  (window_grid), built north-up on a worker and rotate-blitted by
#  paint_window_images, the same as terrain. The tiles are already on the
#  map's lat/lon grid, so the worker's job is a nearest gather through a
#  palette-index tile cache (map/chart_tiles.py).

import logging

from PyQt6.QtGui import QImage

from pyefis.instruments.ai.camera import M_PER_DEG_LAT
from pyefis.instruments.map.chart_tiles import ChartTiles, level_for
from pyefis.instruments.map.layers import (JobWorkerLayer, RenderHistory,
                                           paint_window_images, range_bucket,
                                           range_gate, register_layer,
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

    def __init__(self):
        super().__init__()
        self._tiles = None          # ChartTiles
        self._img = None            # (QImage, key, meta)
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
        return (round(x.lat0 * M_PER_DEG_LAT / snap),
                round(x.lon0 * M_PER_DEG_LAT / snap),
                range_bucket(x.range_nm), round(x.w), round(x.cover_h),
                round(x.range_px))

    def is_settled(self, x):
        if not self._shown(x):
            return True
        key = self._key(x)
        with self._lock:
            img = self._img
        return img is not None and img[1] == key

    def paint(self, p, x):
        if not self._shown(x):
            return
        key = self._key(x)
        with self._lock:
            img = self._img
            have = img is not None and img[1] == key
        if not have and not getattr(x, "defer_render", False):
            self._post((key, x.lat0, x.lon0, x.range_nm, x.w, x.cover_h,
                        x.range_px))
        paint_window_images(p, x, img, self._history, key)

    # --- async build (JobWorkerLayer: newest wins) ------------------------
    def _work(self, job):
        _key, lat0, lon0, range_nm, w, cover_h, range_px = job
        n, mpp, _lat_cos, lats, lons = window_grid(lat0, lon0, range_nm, w,
                                                   cover_h, range_px)
        px = self._tiles.compose(lats, lons, level_for(mpp))
        img = QImage(px.data, n, n, 4 * n,
                     QImage.Format.Format_RGBA8888).copy()
        return img, (lat0, lon0, mpp)

    def _store(self, job, result):
        img, meta = result
        self._img = (img, job[0], meta)
        self._history.add(self._img)
