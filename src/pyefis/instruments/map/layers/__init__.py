#  SPDX-License-Identifier: GPL-2.0-or-later
#  Moving map layer-provider model (docs/moving_map_spec.md section 4).
#  Phase A ships the base contract + registry + the range-rings layer
#  (the provider-model proof). Terrain/airports/navaids follow in
#  phases B-D.

import math
import threading
import time

import numpy as np
from PyQt6 import sip
from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import (QColor, QFont, QImage, QPainter, QPainterPath,
                         QPen, QPolygonF, QTransform)

from pyefis.instruments.ai.camera import M_PER_DEG_LAT

#: id -> layer class. Out-of-tree layers register here too.
LAYER_REGISTRY = {}

#: geometric ratio between adjacent range buckets (MP1, brief section 4):
#: a render key built from round(range_nm, N) posts a new worker job on
#: almost every gesture event during a continuous pinch/wheel zoom, even
#: though the window is barely different -- the worker never gets to
#: publish before the key moves on again. Bucketing on log(range)/log(base)
#: instead means a window key survives a +-6% range change (half the 12%
#: bucket width); the paint-side blit rescales the stale image to fit.
_RANGE_BUCKET_BASE = 1.12


def range_bucket(range_nm):
    """Geometric range-bucket index for a layer's window/snapshot key."""
    return round(math.log(max(1e-6, float(range_nm))) / math.log(_RANGE_BUCKET_BASE))


def range_gate(owner, name, default):
    """DCLTR5 (CAP-217): a layer's range gate in NM from the screen option
    *name*, or *default* (the layer's old constant) when the option is
    absent or unreadable. Never below 0; 0 means the gated part never
    draws."""
    value = getattr(owner, name, None)
    if value is None or value == "":
        return float(default)
    try:
        return max(0.0, float(value))
    except (TypeError, ValueError):
        return float(default)


def format_range_nm(nm):
    """Round a continuous NM value to something readable for DISPLAY only
    (the range chip, ring labels) -- "14 NM" instead of "13.7234" (#202).
    range_nm itself stays continuous throughout a pinch (Bill, AER-1216
    2026-09-15: zoom must feel continuous); only what gets printed rounds."""
    nm = max(0.0, float(nm))
    if nm < 10.0:
        return ("%.1f" % nm).rstrip("0").rstrip(".")
    return str(int(round(nm)))


#: ``map_style`` values (G12, #135). ``standard`` is the terrain map as it
#: has always drawn; ``nav_only`` turns terrain relief off and repaints the
#: nav layers for a plain background (docs/moving_map_spec.md section 5.6);
#: ``vfr`` is the standard map with the VFR chart drawn (CHARTSTYLE1,
#: section 5.15), so it takes the standard palette. MAPSTYLE is the index.
MAP_STYLES = ("standard", "nav_only", "vfr")

#: Per-style palette, read by every layer through :func:`palette`. Colours
#: are (r, g, b, a). STANDARD reproduces the pre-G12 constants exactly --
#: a screen with no ``map_style`` must render byte-identical to before.
#: A layer adds its keys to BOTH tables (airspace did, AIRSP4);
#: tests/instruments/test_map_nav_only.py fails if the tables' keys differ.
STANDARD_PALETTE = {
    "background": (16, 24, 32, 255),
    "water": (60, 110, 160, 255),
    "range_ring": (255, 255, 255, 140),
    "range_ring_label": (255, 255, 255, 140),
    "airport": (197, 36, 125, 255),
    "navaid": (70, 110, 200, 255),
    "fix": (40, 60, 130, 255),
    "fix_width": 1.2,
    "airway": (90, 130, 210, 170),
    "route_past": (128, 128, 128, 255),
    "road_default": "#c0c0c0",
    "road_casing": "#5a5a5a",
    "river_default": "#4a6d8c",
    # Airspace (AIRSP4): the sectional's blue and magenta, lifted so a line
    # reads over the relief, with a dark casing under it that keeps it off
    # the water fill (the line is >= 6:1 against its casing).
    "airspace_b": (100, 155, 255, 255),
    "airspace_c": (235, 80, 190, 255),
    "airspace_d": (100, 155, 255, 255),
    "airspace_sua_blue": (100, 155, 255, 255),
    "airspace_sua_magenta": (225, 90, 200, 255),
    "airspace_casing": (0, 0, 0, 150),
    "airspace_label_box": (0, 0, 0, 150),
    # Glide ring (GLIDE5): a placeholder until Bill's look on the glass.
    "glide_ring": (90, 220, 255, 255),
    "glide_casing": (0, 0, 0, 150),
}

#: Tuned against a black background (the panel's own darkest state, so
#: sunlight reflection sets the floor either way, and every symbol gets the
#: full luminance range). Symbols >= 3:1 against both the background and
#: the water fill, labels >= 4.5:1; range rings and roads are reference
#: lines kept recessive (>= 3:1 against the background only). Water is a
#: dark fill so symbols stay readable on top of it. Labels, runway fill,
#: the active/future flight-plan legs and ownship already pass and are
#: unchanged; the past leg is lifted to clear 3:1 over the water fill. Computed
#: ratios are a bound, not the device check (PR body, G12).
NAV_ONLY_PALETTE = {
    "background": (0, 0, 0, 255),
    "water": (24, 56, 104, 255),
    "range_ring": (120, 120, 120, 255),
    "range_ring_label": (170, 170, 170, 255),
    "airport": (255, 100, 190, 255),
    "navaid": (130, 175, 255, 255),
    "fix": (120, 160, 230, 255),
    "fix_width": 1.5,
    "airway": (100, 140, 220, 255),
    "route_past": (144, 144, 144, 255),
    "road_default": "#808080",
    # RD2's close-in casing, scaled with the fill: standard's #5a5a5a is
    # 0.47 of its #c0c0c0 fill, so #3c3c3c is 0.47 of #808080. Left at
    # #5a5a5a it outlines the dimmed fill brighter than the road it frames.
    "road_casing": "#3c3c3c",
    "river_default": "#4088a8",
    # Airspace (AIRSP4): >= 3:1 against black and the water fill, like
    # every symbol here (7.8:1 and 4.3:1 at the lowest, the magenta).
    "airspace_b": (110, 165, 255, 255),
    "airspace_c": (255, 95, 205, 255),
    "airspace_d": (110, 165, 255, 255),
    "airspace_sua_blue": (110, 165, 255, 255),
    "airspace_sua_magenta": (235, 110, 220, 255),
    "airspace_casing": (0, 0, 0, 255),
    "airspace_label_box": (0, 0, 0, 170),
    # Glide ring (GLIDE5): a placeholder until Bill's look on the glass.
    "glide_ring": (90, 220, 255, 255),
    "glide_casing": (0, 0, 0, 255),
}

_PALETTES = {"standard": STANDARD_PALETTE, "nav_only": NAV_ONLY_PALETTE,
             "vfr": STANDARD_PALETTE}


def map_style(owner):
    """The owner's ``map_style``, normalised; anything unknown (or no
    owner) is ``standard``, so a typo never blanks the terrain."""
    style = str(getattr(owner, "map_style", "standard") or "standard")
    style = style.strip().lower()
    return style if style in _PALETTES else "standard"


def palette(owner):
    """The palette table for *owner*'s ``map_style``."""
    return _PALETTES[map_style(owner)]


def qcolor(rgba):
    return QColor(*rgba)


def register_layer(cls):
    LAYER_REGISTRY[cls.id] = cls
    return cls


# --- window-image history (MP13, pyEfis #203) -------------------------------
# The image layers (terrain, roads, rivers) render a NORTH-UP window image on
# a worker and paint() rotate-blits it. By MP1 design nothing renders mid-
# gesture, so a pinch-out blits the last image scaled DOWN; it only spans
# 1.25x the viewport half-diagonal, so past ~25% the dark fill shows until
# the settle render lands. Each layer therefore keeps its last few published
# images, and while the current one does not cover the viewport, the widest
# compatible earlier image is painted behind it instead of the dark fill.

#: images kept per layer (brief map_gesture_perf_plan.md MP13: "3 deep").
#: Memory bound: an image is at most 1024 x 1024 x 4 bytes = 4 MiB, so a
#: layer holds at most 12 MiB, the current image included.
RENDER_HISTORY_DEPTH = 3


def _entry_side_m(entry):
    """Ground side length, metres, of a square window image entry
    ``(QImage, key, (centre lat, centre lon, metres per px))``."""
    return entry[0].width() * entry[2][2]


def _entry_contains(entry, lat, lon):
    """True if ``(lat, lon)`` lies inside *entry*'s north-up footprint."""
    clat, clon, _mpp = entry[2]
    half = _entry_side_m(entry) / 2.0
    dn = (lat - clat) * M_PER_DEG_LAT
    de = (lon - clon) * M_PER_DEG_LAT * math.cos(math.radians(clat))
    return abs(dn) <= half and abs(de) <= half


class RenderHistory:
    """The last few published window images of one layer, newest last.

    Entries are the layer's own ``(QImage, key, meta)`` tuples, shared by
    reference (no copy). A key is ``(lat snap, lon snap, range bucket,
    *rest)``; two entries are compatible -- may stand in for each other --
    only when ``key[3:]`` matches (same widget size, terrain mode, caution
    altitude band), since only position and range are allowed to differ.

    Eviction on :meth:`add`, in order: an entry of the same range bucket
    (replaced by the newer pose), incompatible entries, entries whose
    footprint no longer contains the new image's centre (flown away from),
    then the oldest entry that is not the widest. The widest is protected
    because it is the one a pinch-out needs; a run of close-in renders must
    not push it out."""

    def __init__(self, depth=RENDER_HISTORY_DEPTH):
        self.depth = max(1, int(depth))
        self._entries = []
        self._lock = threading.Lock()

    def __len__(self):
        with self._lock:
            return len(self._entries)

    def entries(self):
        with self._lock:
            return list(self._entries)

    def clear(self):
        with self._lock:
            self._entries = []

    def add(self, entry):
        key = entry[1]
        clat, clon = entry[2][0], entry[2][1]
        with self._lock:
            keep = [e for e in self._entries
                    if e[1][2] != key[2] and e[1][3:] == key[3:]]
            while len(keep) + 1 > self.depth:
                stale = [e for e in keep
                         if not _entry_contains(e, clat, clon)]
                if stale:
                    keep.remove(stale[0])       # oldest flown-away first
                    continue
                widest = max(keep, key=_entry_side_m)
                rest = [e for e in keep if e is not widest]
                keep.remove(rest[0] if rest else widest)
            keep.append(entry)
            self._entries = keep

    def widest(self, key):
        """The widest entry compatible with *key*, or None."""
        with self._lock:
            ok = [e for e in self._entries if e[1][3:] == key[3:]]
        return max(ok, key=_entry_side_m) if ok else None


def _window_transform(x, entry):
    """Painter transform carrying *entry*'s image-centred pixel frame onto
    the screen at *x*, and the image's half side in those pixels."""
    clat, clon, mpp = entry[2]
    c = x.to_screen(clat, clon)
    t = QTransform()
    t.translate(c.x(), c.y())
    if x.rot:
        # to_screen applies R(+rot) to world EN vectors; carrying a
        # NORTH-UP image onto that screen needs the painter rotated by
        # -rot (QPainter.rotate is clockwise, y-down) -- #90.
        t.rotate(-math.degrees(x.rot))
    s = mpp * x._px_per_m                    # screen px per image px
    return t, entry[0].width() * s / 2.0


def window_grid(lat0, lon0, range_nm, w, cover_h, range_px, res=1.0,
                max_n=1024, exact=False):
    """The north-up window an image layer renders around ``(lat0, lon0)``:
    ``(n, mpp, lat_cos, lats, lons)``. The window covers the rotated
    viewport (its half-diagonal, oversized 1.25x), ``n`` is its side in
    image pixels, ``mpp`` metres per image pixel, and ``lats`` (row 0
    north) / ``lons`` the centre of each row and column. Shared by the
    terrain and chart layers, so every window image registers the same
    way under :func:`blit_window_image`.

    With *exact*, an image pixel is exactly ``1 / res`` screen pixels
    (CHARTSMOOTH1), the side rounded up to a whole pixel, while that side
    fits *max_n*: a north-up blit at ``res=1`` is then a copy, never a
    resample."""
    px_per_m = max(1.0, range_px) / max(1.0, range_nm * 1852.0)
    half_diag_m = 0.5 * math.hypot(w, cover_h) / px_per_m * 1.25
    side = 2 * half_diag_m * px_per_m * res
    if exact and side <= max_n:
        n = max(64, int(math.ceil(side)))
        mpp = 1.0 / (px_per_m * res)
    else:
        n = int(min(max_n, max(64, side)))
        mpp = 2 * half_diag_m / n          # metres per image pixel
    lat_cos = math.cos(math.radians(lat0))
    idx = np.arange(n, dtype=np.float64) - (n - 1) / 2.0
    lats = lat0 + (-idx * mpp) / M_PER_DEG_LAT      # row 0 = north
    lons = lon0 + (idx * mpp) / (M_PER_DEG_LAT * lat_cos)
    return n, mpp, lat_cos, lats, lons


def window_covers_viewport(x, entry):
    """True if *entry*'s image, blitted at *x*, covers the whole viewport."""
    t, half = _window_transform(x, entry)
    inv, ok = t.inverted()
    if not ok:
        return False
    for px, py in ((0.0, 0.0), (x.w, 0.0), (0.0, x.h), (x.w, x.h)):
        q = inv.map(QPointF(px, py))
        if abs(q.x()) > half or abs(q.y()) > half:
            return False
    return True


def viewport_in_window(x, entry):
    """The bounding box, in *entry*'s image pixels ``(left, top, right,
    bottom)``, of the viewport of *x* where the image is blitted
    (CHARTSMOOTH1). A turned view's box is wider than the view itself."""
    t, half = _window_transform(x, entry)
    inv, _ok = t.inverted()
    px = entry[0].width() / (2.0 * half)        # image px per painter unit
    qs = [inv.map(QPointF(sx, sy))
          for sx, sy in ((0.0, 0.0), (x.w, 0.0), (0.0, x.h), (x.w, x.h))]
    cs = [(q.x() + half) * px for q in qs]
    rs = [(q.y() + half) * px for q in qs]
    return min(cs), min(rs), max(cs), max(rs)


def blit_window_image(p, x, entry, smooth=False):
    """Rotate-blit a north-up window image *entry* registered to *x*."""
    t, half = _window_transform(x, entry)
    p.save()
    p.setTransform(t, True)
    # MAPGL1 prototype: the GPU filters every window image when asked.
    if smooth or getattr(x, "gl_smooth", False):
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    p.drawImage(QRectF(-half, -half, 2.0 * half, 2.0 * half), entry[0])
    p.restore()


def paint_window_images(p, x, current, history, key, smooth=False):
    """Paint a layer's current window image, backed by the widest earlier
    image from *history* where the current one leaves the viewport bare.

    With the current image on its exact *key*, or covering the viewport,
    this is a plain blit. Otherwise (a pinch-out blitting a stale image
    scaled down) the widest compatible history entry, if it is wider than
    the current image, is drawn first, clipped OUT of the current image's
    footprint -- a transparent overlay (roads) must not draw its features
    twice where the two images overlap, and the opaque terrain image is
    spared the overdraw."""
    if current is None:
        return
    if current[1] != key and not window_covers_viewport(x, current):
        back = history.widest(key)
        if back is not None and _entry_side_m(back) > _entry_side_m(current):
            t, half = _window_transform(x, current)
            hole = QPainterPath()
            hole.addPolygon(t.map(QPolygonF(QRectF(-half, -half,
                                                   2.0 * half, 2.0 * half))))
            area = QPainterPath()
            area.addRect(QRectF(0.0, 0.0, x.w, x.h))
            p.save()
            p.setClipPath(area.subtracted(hole), Qt.ClipOperation.IntersectClip)
            blit_window_image(p, x, back, smooth)
            p.restore()
    blit_window_image(p, x, current, smooth)


class ScreenImage:
    """A stroke drawn in screen space that stays put while the map moves
    under it (a range ring), kept as a transparent image and blitted while
    its *key* holds (MAPPAINT1).

    A big anti-aliased circle costs about 1.5 ms to rasterize at 650x1000;
    blitting it costs a fraction of that, and the pixels are the same: the
    image holds the stroke's premultiplied coverage, which is what drawing
    it blends, and it is placed on whole device pixels. Text stays out of
    the image -- glyph edges blended into a part-covered image pixel round
    differently from glyph edges blended onto the screen -- and so do
    strokes that overlap each other in different draw calls; one image per
    stroke keeps the draw order."""

    def __init__(self):
        self._key = None
        self._img = None
        self._pos = None
        self.builds = 0

    def paint(self, p, w, h, bounds, key, draw):
        """Blit the image for *key*, building it with ``draw(painter)``
        when the key moved; *bounds* (QRectF) holds everything ``draw``
        touches. ``draw(p)`` runs directly instead when the painter is
        transformed (the image is screen-registered) or is not a QPainter
        (a test's recording painter)."""
        if not isinstance(p, QPainter) or not p.transform().isIdentity():
            draw(p)
            return
        dev = p.device()
        dpr = dev.devicePixelRatioF() if dev is not None else 1.0
        key = (key, w, h, dpr, bounds.x(), bounds.y(), bounds.width(),
               bounds.height())
        if key != self._key:
            x0 = max(0, int(math.floor(bounds.left() * dpr)))
            y0 = max(0, int(math.floor(bounds.top() * dpr)))
            x1 = min(int(math.ceil(w * dpr)),
                     int(math.ceil(bounds.right() * dpr)))
            y1 = min(int(math.ceil(h * dpr)),
                     int(math.ceil(bounds.bottom() * dpr)))
            if x1 <= x0 or y1 <= y0:
                self._img, self._key = None, key
                return
            img = QImage(x1 - x0, y1 - y0,
                         QImage.Format.Format_ARGB32_Premultiplied)
            img.setDevicePixelRatio(dpr)
            img.fill(0)
            self._pos = QPointF(x0 / dpr, y0 / dpr)
            ip = QPainter(img)
            ip.setRenderHints(p.renderHints())
            ip.translate(-self._pos.x(), -self._pos.y())
            draw(ip)
            ip.end()
            self._img, self._key = img, key
            self.builds += 1
        if self._img is not None:
            p.drawImage(self._pos, self._img)


def rect_key(rects):
    """QRectFs as a hashable tuple, for a ScreenImage key."""
    return tuple((r.x(), r.y(), r.width(), r.height()) for r in rects)


class MapLayer:
    """One toggleable information layer.

    Contract (spec section 4): ``collect()`` runs on a worker thread,
    serialised with the SVS collectors; it must leave an immutable
    snapshot for ``paint()``, which runs on the GUI thread and may only
    blit/draw prepared data. Phase A layers are cheap enough to skip
    collect entirely.
    """

    id = "base"
    label = "Layer"
    z = 0
    default_on = True
    #: DCLTR1 (CAP-217 section 4): the lowest map declutter level that hides
    #: this layer; 0 = never hidden. A screen's ``declutter_levels`` option
    #: may move it (MovingMap.layer_visible).
    declutter_level = 0
    #: MAP-DCL-001: the route, traffic and the terrain caution are never
    #: hidden by declutter, and ``declutter_levels`` cannot move them.
    declutter_essential = False
    #: DCLTR4 (CAP-217 section 4 item 2): the pilot turns this layer on and
    #: off from the map's layer panel, and a bound ``layer_keys`` prefix
    #: carries the state on the key ``<prefix><ID>`` (MAPROADS). The route
    #: and terrain never get a toggle (MAP-DCL-001); traffic does (MAPCTL3),
    #: and still draws its alerts while off (``paint_off``); the radar keeps
    #: its own control.
    pilot_toggle = False
    #: CHARTSTYLE1: the ``map_style`` this layer is the whole of, or None.
    #: Such a layer is on exactly while the map is in that style, so its
    #: toggle switches the style and it has no layer key of its own (the
    #: style's key carries it); a map that cannot draw it skips the style.
    style = None

    def __init__(self):
        self.enabled = self.default_on

    def configure(self, config):
        pass

    def restyle(self, owner):
        """The owner's ``map_style`` changed at run time (MAPCTL2): refresh
        whatever ``configure`` took from the style. GUI thread. Default:
        nothing, for a layer that reads ``xform.palette`` as it paints."""

    def collect(self, xform):
        pass

    def paint(self, painter, xform):
        raise NotImplementedError

    def on_toggle(self, on):
        self.enabled = on

    def covers(self, xform):
        """True when this layer's paint at *xform* is opaque over the whole
        viewport (CHARTSMOOTH1). The map then skips the background and the
        layers under this one, calling their ``paint_hidden`` instead: they
        would be painted over pixel for pixel. Asked once a layer paint,
        just before it. Default False."""
        return False

    def paint_hidden(self, painter, xform):
        """Called in place of ``paint`` while a layer above ``covers`` the
        viewport: whatever the layer still owes with nothing to show, such
        as keeping its async window current for when it shows again.
        Default: nothing."""

    def paint_off(self, painter, xform):
        """What the layer still draws into the layer image while the pilot
        has it off (MAPCTL3: the traffic layer's alerted targets,
        MAP-DCL-007). Not called while declutter hides an enabled layer.
        Default: nothing."""

    def paint_overlay(self, painter, xform, targets):
        """Screen-space parts drawn over every layer on each frame, whether
        or not this layer is enabled (a legend, a toggle key). *targets* is
        the frame's list of ``(QRectF, callback)`` tap targets. Default:
        nothing."""

    def is_settled(self, xform):
        """MP6 (settle latency, brief section 4): True once this layer's
        cached render matches *xform*'s key, so it would blit exact
        content rather than a stale scaled image. Default True for
        layers with no async render (e.g. range rings) -- they never
        block the settle measurement."""
        return True

    def hit(self, xform, x, y, tol_px):
        """FP10 (billmallard/pyEfis#186): the objects this layer painted
        within *tol_px* screen pixels of ``(x, y)``, as
        ``(distance_px, flightplan.waypoints.Waypoint)`` pairs. Only what
        the last ``paint()`` would actually show is hittable -- the same
        range gates, the same snapshot, nothing off screen -- and like
        ``paint()`` it never queries a database. Default: nothing."""
        return []


class WorkerLayer(MapLayer):
    """A layer whose data is built on its own worker thread (MAPWORK1,
    pyEfis #728). The base owns the thread, the Event it sleeps on, the
    stop when the widget is destroyed and the repaint: a worker never
    touches the widget but through ``request_frame``, which only sets a
    flag the GUI thread's frame clock reads. ``QWidget.update()`` is GUI
    thread only. Subclasses supply ``_worker_loop``; it returns once
    ``_stopped`` is set or ``_frame`` says the widget is gone."""

    def __init__(self):
        super().__init__()
        self._owner = None
        self._worker = None
        self._wake = threading.Event()
        self._stopped = False

    def _start_worker(self):
        """Start the worker thread once; the caller wakes it."""
        if self._worker is None and not self._stopped:
            self._worker = threading.Thread(
                target=self._worker_loop, name="map-" + self.id, daemon=True)
            self._worker.start()

    def stop(self):
        """End the worker: it returns at its next wake, which this is.
        MovingMap calls it on every layer when the widget is destroyed."""
        self._stopped = True
        self._wake.set()

    def _worker_loop(self):
        raise NotImplementedError

    def _frame(self):
        """Ask the owner for a repaint on its frame clock; False once the
        widget is gone or the layer stopped. An owner without a frame
        clock (a test stub) gets no call: a worker never calls update()."""
        if self._stopped:
            return False
        owner = self._owner
        if owner is None:
            return True
        if isinstance(owner, sip.simplewrapper) and sip.isdeleted(owner):
            return False
        request = getattr(owner, "request_frame", None)
        if request is not None:
            request()
        return True


class JobWorkerLayer(WorkerLayer):
    """The newest-wins window worker (AER-588) shared by terrain, roads,
    airports and the navaid layers. ``paint`` posts a job tuple whose first
    item is its window key through ``_post``; the worker builds the newest
    job with ``_work``, and ``_store`` publishes the result under the lock
    -- always, even when a newer job replaced ``_job`` meanwhile: paint
    blits a stale result by its own key and re-requests on a mismatch, so a
    finished build is never wasted. That race is counted as
    ``jobs_superseded``. Between jobs the worker blocks on the Event."""

    #: the log's name for a failed ``_work``: "render" or "collect"
    _WORK_NOUN = "render"

    def __init__(self):
        super().__init__()
        self._job = None            # latest requested job
        self._lock = threading.Lock()

    def _post(self, job):
        """Queue *job* unless a job for the same window is already queued
        or in flight. The tuple carries the raw (unsnapped) pose, so a
        same-key repost would make the worker discard every finished
        result while the aircraft moves -- an endless build loop that
        never updated the display (#89)."""
        with self._lock:
            if self._job is not None and self._job[0] == job[0]:
                return
            self._job = job
            perf = getattr(self._owner, "perf", None)
            if perf is not None:
                perf.layer(self.id).jobs_requested += 1
            self._start_worker()
        self._wake.set()

    def _worker_loop(self):
        last = None
        while not self._stopped:
            # Clear before reading the slot: a _post after the read sets
            # the Event again, so the wait below cannot miss it.
            self._wake.clear()
            with self._lock:
                job = self._job
            if job is None or job == last:
                self._wake.wait()
                continue
            self._process_job(job)
            last = job
            if not self._frame():
                return

    def _process_job(self, job):
        perf = getattr(self._owner, "perf", None)
        ls = perf.layer(self.id) if perf is not None else None
        if ls is not None:
            ls.jobs_started += 1
        t0 = time.perf_counter()
        try:
            result = self._work(job)
            ms = (time.perf_counter() - t0) * 1000.0
            with self._lock:
                superseded = self._job != job
                self._store(job, result)
            if ls is not None:
                ls.record_render_ms(ms)
                ls.jobs_published += 1
                if superseded:
                    ls.jobs_superseded += 1
        except Exception:
            import logging
            logging.getLogger(__name__).exception(
                "map %s %s failed", self.id, self._WORK_NOUN)
            with self._lock:
                if self._job == job:
                    self._job = None   # let the next paint re-request

    def _work(self, job):
        """Build *job*'s result (worker thread)."""
        raise NotImplementedError

    def _store(self, job, result):
        """Publish *result* for *job* (worker thread, under the lock)."""
        raise NotImplementedError


class PollWorkerLayer(WorkerLayer):
    """The FIS-B worker shared by the radar and flight-category layers: it
    wakes every ``_POLL_S`` seconds, or at once on a ``_wake.set()`` (a new
    window, the layer turned on), runs ``_step(state)`` and repaints only
    when that says what the map shows moved. The period is the clock the
    gateway refresh and the staleness check run on."""

    _POLL_S = 0.25

    def _poll_state(self):
        """The dict ``_step`` carries between passes."""
        return {}

    def _step(self, state):
        raise NotImplementedError

    def _worker_loop(self):
        state = self._poll_state()
        while not self._stopped:
            self._wake.wait(self._POLL_S)
            self._wake.clear()
            if self._stopped:
                return
            try:
                changed = self._step(state)
            except Exception:
                import logging
                logging.getLogger(__name__).exception(
                    "map %s worker step failed", self.id)
                changed = False
                time.sleep(1.0)
            if changed and not self._frame():
                return


def stop_workers(layers):
    """Stop every worker layer in *layers* (the widget's destroyed signal).
    A module function, not a MovingMap method: the slot must not need the
    widget it outlives."""
    for layer in layers:
        stop = getattr(layer, "stop", None)
        if stop is not None:
            stop()


def hit_distance(xform, lat, lon, x, y, tol_px):
    """Screen distance from ``(x, y)`` to the projected ``(lat, lon)``, or
    None if it is farther than *tol_px* (inclusive: exactly *tol_px* hits)."""
    c = xform.to_screen(lat, lon)
    d = math.hypot(c.x() - x, c.y() - y)
    return d if d <= tol_px else None


#: G59 (pyEfis #375): a route point is the place a database layer drew when
#: the idents match and the two project within this many metres (or 2 px,
#: whichever is larger) -- generous for CIFP-vs-NASR coordinate rounding,
#: far below the spacing of two same-ident places.
_SAME_PLACE_M = 60.0


def mark_drawn(xform, ident, pos, below, labelled):
    """Record on this frame's transform that a database layer drew *ident*'s
    symbol at screen point *pos*. *below* is the first free screen y under
    what it drew (the ident label when *labelled*, else the symbol), so the
    flight-plan layer can stack its own text under it instead of redrawing
    the place (G59)."""
    if not ident:
        return
    drawn = getattr(xform, "drawn_points", None)
    if drawn is None:
        drawn = xform.drawn_points = {}
    drawn.setdefault(ident.upper(), []).append((pos, below, labelled))


def mark_airport(xform, ident, anchor, r):
    """Record on this frame's transform that the airports layer drew
    *ident*'s symbol (or its true-size runways) with its upper-right edge at
    screen point *anchor*, at symbol radius *r* px. The flight-category
    layer puts its mark there (WXD6): only on an airport actually drawn."""
    if not ident:
        return
    drawn = getattr(xform, "drawn_airports", None)
    if drawn is None:
        drawn = xform.drawn_airports = []
    drawn.append((ident.upper(), anchor, r))


def find_drawn(xform, ident, pos):
    """``(pos, below, labelled)`` for a place a database layer drew this
    frame under *ident* at screen point *pos*, or None (G59)."""
    hits = getattr(xform, "drawn_points", {}).get((ident or "").upper())
    if not hits:
        return None
    tol = max(2.0, xform.nm_to_px(_SAME_PLACE_M / 1852.0))
    for entry in hits:
        q = entry[0]
        if math.hypot(q.x() - pos.x(), q.y() - pos.y()) <= tol:
            return entry
    return None


def parse_ring_fractions(text, default=(0.5, 1.0)):
    """``range_ring_fractions`` (comma list, the ``range_ladder`` idiom) ->
    sorted unique fractions of range_nm in (0, 2]. A ring past 2x range is
    off every screen, so it is dropped rather than drawn. Unparseable or
    empty input falls back to *default* (half + full, the ND convention)
    instead of losing the rings."""
    out = set()
    for part in str(text if text is not None else "").split(","):
        part = part.strip()
        if not part:
            continue
        try:
            v = float(part)
        except ValueError:
            return tuple(default)
        if 0.0 < v <= 2.0:
            out.add(v)
    return tuple(sorted(out)) or tuple(default)


@register_layer
class RangeRingsLayer(MapLayer):
    """Concentric rings around ownship at configured fractions of range
    (default half and full range), with distance labels. Options (G13,
    billmallard/pyEfis#136) are read off the map widget in configure();
    a layer that was never configured paints exactly the original
    half/full rings.

    The current range itself is NOT carried by the ring labels: the status
    chip top-left (MovingMap.paintEvent) always prints it, so turning the
    labels off never hides the range."""

    id = "range_rings"
    label = "Range rings"
    z = 20
    default_on = True

    #: label rect offset from its anchor point on the ring, and its width.
    _LABEL_DX = 4.0
    _LABEL_W = 80.0

    def __init__(self):
        super().__init__()
        self.fractions = (0.5, 1.0)
        self.labels = True
        self.label_angle = 0.0       # screen clock angle, 0 = top, 90 = right
        self.color = "#ffffff"
        self.opacity = 55            # percent; 55% of 255 rounds to alpha 140
        self.width_px = 0.0          # 0 = auto, scales with the map width
        self.label_size = 0          # 0 = auto, scales with the map width
        # The rings sit still on screen while the map moves under them, so
        # each is drawn once into an image (MAPPAINT1).
        self._images = []

    def configure(self, owner):
        self.fractions = parse_ring_fractions(
            getattr(owner, "range_ring_fractions", "0.5,1"))
        self.labels = bool(getattr(owner, "range_ring_labels", True))
        self.label_angle = self._num(owner, "range_ring_label_angle", 0.0) % 360.0
        self.color = str(getattr(owner, "range_ring_color", "") or "#ffffff")
        self.opacity = max(0.0, min(100.0, self._num(owner, "range_ring_opacity", 55)))
        self.width_px = max(0.0, self._num(owner, "range_ring_width", 0.0))
        self.label_size = max(0, int(self._num(owner, "range_ring_label_size", 0)))

    @staticmethod
    def _num(owner, name, default):
        try:
            return float(getattr(owner, name, default))
        except (TypeError, ValueError):
            return float(default)

    def ring_radii_px(self, x):
        """Ring radii in screen px for transform *x*, innermost first."""
        return [x.nm_to_px(x.range_nm * f) for f in self.fractions]

    def pen_color(self):
        c = QColor(self.color)
        if not c.isValid():
            c = QColor(255, 255, 255)
        c.setAlpha(int(round(self.opacity * 2.55)))
        return c

    def colors(self, x):
        """(ring, label) colours. The configured ``range_ring_color`` /
        ``range_ring_opacity`` style the standard map; any other style's
        palette owns its ring colours (nav_only keeps its tuned greys)."""
        pal = getattr(x, "palette", STANDARD_PALETTE)
        if pal is STANDARD_PALETTE:
            c = self.pen_color()
            return c, QColor(c)
        return qcolor(pal["range_ring"]), qcolor(pal["range_ring_label"])

    def pen_width(self, x):
        return self.width_px if self.width_px > 0 else max(1.0, x.w * 0.002)

    def label_pixel_size(self, x):
        return self.label_size if self.label_size > 0 else max(8, int(x.w * 0.025))

    def label_anchor(self, x, r_px):
        """Point on the ring at ``label_angle`` (screen clock, clockwise from
        straight up). The label rect's top-left sits ``_LABEL_DX`` right of
        it -- at angle 0 that is the original top-of-ring position."""
        a = math.radians(self.label_angle)
        return QPointF(x.cx + r_px * math.sin(a), x.cy - r_px * math.cos(a))

    def label_rect(self, x, r_px):
        ax = self.label_anchor(x, r_px)
        return QRectF(ax.x() + self._LABEL_DX, ax.y(), self._LABEL_W,
                      self.label_pixel_size(x) + 6)

    @staticmethod
    def label_kept_out(x, rect):
        """True when *rect* overlaps a rect an overlay draws over (G11c:
        the ND's TRK box sits on the full-range ring's top label)."""
        return any(rect.intersects(k)
                   for k in getattr(x, "label_keep_out", ()))

    def paint(self, p, x):
        ring_c, label_c = self.colors(x)
        pen = QPen(ring_c)
        pen.setWidthF(self.pen_width(x))
        label_pen = QPen(pen)
        label_pen.setColor(label_c)
        p.setBrush(Qt.BrushStyle.NoBrush)
        f = QFont(x.font_family)
        f.setPixelSize(self.label_pixel_size(x))
        p.setFont(f)
        radii = self.ring_radii_px(x)
        while len(self._images) < len(radii):
            self._images.append(ScreenImage())
        pad = pen.widthF() + 2.0
        for img, frac, r_px in zip(self._images, self.fractions, radii):
            img.paint(p, x.w, x.h,
                      QRectF(x.cx - r_px - pad, x.cy - r_px - pad,
                             2.0 * (r_px + pad), 2.0 * (r_px + pad)),
                      (x.cx, x.cy, r_px, ring_c.rgba(), pen.widthF()),
                      lambda q, r=r_px: self._ring(q, x, r, pen))
            if self.labels:
                rect = self.label_rect(x, r_px)
                if self.label_kept_out(x, rect):
                    continue
                p.setPen(label_pen)
                p.drawText(rect, Qt.AlignmentFlag.AlignLeft,
                           format_range_nm(x.range_nm * frac))

    @staticmethod
    def _ring(p, x, r_px, pen):
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QPointF(x.cx, x.cy), r_px, r_px)

    @property
    def image_builds(self):
        """Ring rasterizations so far (MAPPAINT1 perf budget)."""
        return sum(img.builds for img in self._images)
