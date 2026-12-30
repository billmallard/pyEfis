#  SPDX-License-Identifier: GPL-2.0-or-later
#  Moving map airspace layer (AIRSP4, CAP-204, billmallard/pyEfis#757;
#  docs/moving_map_spec.md section 5.14).
#
#  Class B, C and D and special-use airspace from the airspace pack
#  (instruments/map/airspace_db.py), in the sectional chart's styles
#  (FAA Aeronautical Chart User's Guide): Class B solid blue, Class C solid
#  magenta, Class D dashed blue; prohibited, restricted and warning areas a
#  blue hatched border, MOAs, alert areas and the rest a magenta one.
#
#  Same contract as the roads layer: a WORKER renders a NORTH-UP transparent
#  image of the outlines for the snapped window, and paint() rotate-blits it.
#  The worker's vertex work is numpy (projection, pixel-grid decimation) and
#  each pen's outlines go to Qt as QPainterPaths built from the arrays, so
#  nothing walks vertices in Python. The floor/ceiling labels are drawn in
#  screen space by paint() so they stay upright on a track-up map; their
#  anchors are found on the worker.

import math

import numpy as np
from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import (QBrush, QColor, QFont, QFontMetricsF, QImage,
                         QPainter, QPen)

from pyefis.instruments.ai.camera import M_PER_DEG_LAT
from pyefis.instruments.map import airspace_db as adb
from pyefis.instruments.map.layers import (JobWorkerLayer, RenderHistory,
                                           STANDARD_PALETTE,
                                           paint_window_images, palette, qcolor,
                                           range_bucket, range_gate,
                                           register_layer)
from pyefis.instruments.map.layers.roads import (_path_from_arrays,
                                                 decimate_polylines,
                                                 polyline_paths)

#: category -> palette key for its colour
PALETTE_KEY = {
    adb.CLASS_B: "airspace_b",
    adb.CLASS_C: "airspace_c",
    adb.CLASS_D: "airspace_d",
    adb.SUA_BLUE: "airspace_sua_blue",
    adb.SUA_MAGENTA: "airspace_sua_magenta",
}

#: paint order, bottom first: the wide special-use areas under the
#: terminal airspace, Class B on top as the chart prints it
_DRAW_ORDER = (adb.SUA_MAGENTA, adb.SUA_BLUE, adb.CLASS_D, adb.CLASS_C,
               adb.CLASS_B)
#: label priority when two would overlap: the first placed wins
_LABEL_ORDER = (adb.CLASS_B, adb.CLASS_C, adb.CLASS_D, adb.SUA_BLUE,
                adb.SUA_MAGENTA)
_SUA = (adb.SUA_BLUE, adb.SUA_MAGENTA)

#: outline widths, image px (the image is at screen scale)
_WIDTH = {adb.CLASS_B: 2.4, adb.CLASS_C: 2.2, adb.CLASS_D: 1.6,
          adb.SUA_BLUE: 1.4, adb.SUA_MAGENTA: 1.4}
#: Class D dash pattern, in pen widths
_D_DASH = (5.0, 3.0)
#: special-use hatched band inside the outline, image px
_SUA_BAND_PX = 7.0
#: at most this many labels on screen
_MAX_LABELS = 40


@register_layer
class AirspaceLayer(JobWorkerLayer):
    id = "airspace"
    label = "Airspace"
    z = 15                      # over roads and rivers, under the rings
    default_on = True
    declutter_level = 4         # with the navaids and airports (MAP-ASP-005)
    pilot_toggle = True         # MAPAIRSPACE, second in the panel

    #: DCLTR5-style range gates (NM): the layer, Class D, and the labels
    _MAX_RANGE = 160.0
    _D_MAX_RANGE = 80.0
    _LABEL_RANGE = 40.0

    #: window re-anchor fraction of the window span (the roads value)
    _SNAP_FRAC = 0.15

    def __init__(self):
        super().__init__()
        self._db = None
        self._max_nm = self._MAX_RANGE
        self._d_max_nm = self._D_MAX_RANGE
        self._label_max_nm = self._LABEL_RANGE
        self._colors = self._palette_colors(STANDARD_PALETTE)
        self._img = None            # (QImage, key, meta)
        self._labels = None         # (key, [label, ...])
        self._history = RenderHistory()
        self._label_images = {}     # GUI only: label key -> QImage

    @staticmethod
    def _palette_colors(pal):
        return tuple((cat, tuple(pal[PALETTE_KEY[cat]]))
                     for cat in adb.CATEGORIES) + (
                         ("casing", tuple(pal["airspace_casing"])),)

    def configure(self, owner):
        self._owner = owner
        self._max_nm = range_gate(owner, "airspace_max_nm", self._MAX_RANGE)
        self._d_max_nm = range_gate(owner, "airspace_d_max_nm",
                                    self._D_MAX_RANGE)
        self._label_max_nm = range_gate(owner, "airspace_label_max_nm",
                                        self._LABEL_RANGE)
        self.restyle(owner)
        path = str(getattr(owner, "airspace_db_path", "") or "")
        self._db = adb.AirspaceDB(path) if path else None

    def restyle(self, owner):
        """The outline colours under the owner's ``map_style``: painted into
        the window image, so the window key carries them."""
        self._colors = self._palette_colors(palette(owner))

    def _ready(self):
        return self._db is not None and self._db.ready

    # --- range bands --------------------------------------------------------
    def categories_for_range(self, range_nm):
        """The categories drawn at *range_nm*: none past ``airspace_max_nm``,
        no Class D past ``airspace_d_max_nm``."""
        if range_nm > self._max_nm:
            return ()
        return tuple(c for c in adb.CATEGORIES
                     if c != adb.CLASS_D or range_nm <= self._d_max_nm)

    def labels_for_range(self, range_nm):
        return range_nm <= self._label_max_nm

    # --- window key ---------------------------------------------------------
    def _key(self, x):
        span_m = x.range_nm * 1852.0 * 2.0
        snap = span_m * self._SNAP_FRAC
        return (round(x.lat0 * M_PER_DEG_LAT / snap),
                round(x.lon0 * M_PER_DEG_LAT / snap),
                range_bucket(x.range_nm), round(x.w), round(x.cover_h),
                round(x.range_px), self._colors,
                self.categories_for_range(x.range_nm),
                self.labels_for_range(x.range_nm))

    def is_settled(self, x):
        if not self._ready() or not self.categories_for_range(x.range_nm):
            return True
        key = self._key(x)
        with self._lock:
            img = self._img
        return img is not None and img[1] == key

    def paint(self, p, x):
        if not self._ready() or not self.categories_for_range(x.range_nm):
            return
        key = self._key(x)
        with self._lock:
            img, labels = self._img, self._labels
            have = img is not None and img[1] == key
        # MAPGL1 prototype: the window to the GPU, the labels to the CPU.
        gl_pass = getattr(x, "gl_pass", None)
        if gl_pass != "screen":
            if not have and not getattr(x, "defer_render", False):
                self._post((key, x.lat0, x.lon0, x.range_nm, x.w, x.cover_h,
                            x.range_px))
            paint_window_images(p, x, img, self._history, key, smooth=True)
        if gl_pass != "window" and (labels is not None and labels[1]
                and self.labels_for_range(x.range_nm)):
            self._paint_labels(p, x, labels[1])

    # --- worker -------------------------------------------------------------
    def _work(self, job):
        return self._render(job)

    def _store(self, job, result):
        img, meta, labels = result
        self._img = (img, job[0], meta)
        self._labels = (job[0], labels)
        self._history.add(self._img)

    def _render(self, job):
        key, lat0, lon0, range_nm, w, cover_h, range_px = job
        # The roads layer's window geometry, so the outlines register with
        # the relief and the roads underneath.
        px_per_m = max(1.0, range_px) / max(1.0, range_nm * 1852.0)
        half_diag_m = 0.5 * math.hypot(w, cover_h) / px_per_m * 1.25
        n = int(min(1024, max(64, 2 * half_diag_m * px_per_m)))
        mpp = 2 * half_diag_m / n
        half = (n - 1) / 2.0
        px_per_deg_lat = M_PER_DEG_LAT / mpp
        px_per_deg_lon = M_PER_DEG_LAT * math.cos(math.radians(lat0)) / mpp

        cats = self.categories_for_range(range_nm)
        sectors = self._db.in_range(lat0, lon0, half_diag_m / 1852.0,
                                    categories=cats) if cats else []
        colors = dict(self._colors)

        def project(sector_list):
            """Concatenated image-px rings of *sector_list*, decimated, as
            ``(xs, ys, starts)``."""
            rings = [r for s in sector_list for r in s.rings]
            if not rings:
                return None
            lat = np.concatenate([r[0] for r in rings])
            lon = np.concatenate([r[1] for r in rings])
            ends = np.cumsum([r[0].shape[0] for r in rings], dtype=np.int64)
            xs = (lon - lon0) * px_per_deg_lon + half
            ys = (lat0 - lat) * px_per_deg_lat + half
            xs, ys, starts = decimate_polylines(xs, ys, ends, n)
            return (xs, ys, starts) if xs.size else None

        img = QImage(n, n, QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(0)
        p = QPainter(img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        try:
            for cat in _DRAW_ORDER:
                group = [s for s in sectors if s.category == cat]
                if not group:
                    continue
                color = qcolor(colors[cat])
                casing, pen = outline_pens(cat, color,
                                           qcolor(colors["casing"]))
                if cat in _SUA:
                    self._draw_sua(p, group, project, color, casing, pen)
                    continue
                arrays = project(group)
                if arrays is None:
                    continue
                stroke_outlines(p, polyline_paths(*arrays), casing, pen)
        finally:
            p.end()

        labels = []
        if self.labels_for_range(range_nm):
            dlat = half_diag_m / M_PER_DEG_LAT
            dlon = dlat / max(0.05, math.cos(math.radians(lat0)))
            labels = self._labels_for(sectors, (lat0 - dlat, lat0 + dlat,
                                                lon0 - dlon, lon0 + dlon))
        return img, (lat0, lon0, mpp), labels

    @staticmethod
    def _draw_sua(p, group, project, color, casing, line):
        """Special-use areas: a hatched band inside each outline (the
        sectional's border), then the outlines.

        The band is every outline stroked twice as wide, kept only inside
        the areas: it is drawn into its own image and cut down to a mask of
        the areas filled one by one (their union; one path's winding or
        even-odd fill would open a hole where two areas overlap). Clipping
        each area's own stroke instead cost a clipped antialiased wide
        stroke per area, most of the render at 160 NM. No antialiasing on
        the band or the mask: the hatch is a pixel pattern anyway."""
        arrays = project(group)
        if arrays is None:
            return
        paths = polyline_paths(*arrays)
        dev = p.device()
        n = dev.width()
        band_img = QImage(n, n, QImage.Format.Format_ARGB32_Premultiplied)
        band_img.fill(0)
        mask = QImage(n, n, QImage.Format.Format_ARGB32_Premultiplied)
        mask.fill(0)
        mp = QPainter(mask)
        for sector in group:
            one = project([sector])
            if one is not None:
                mp.fillPath(_path_from_arrays(*one), QColor(0, 0, 0, 255))
        mp.end()
        bp = QPainter(band_img)
        band = QPen(QBrush(color, Qt.BrushStyle.BDiagPattern),
                    2.0 * _SUA_BAND_PX)
        for path in paths:
            bp.strokePath(path, band)
        bp.setCompositionMode(
            QPainter.CompositionMode.CompositionMode_DestinationIn)
        bp.drawImage(0, 0, mask)
        bp.end()
        p.drawImage(0, 0, band_img)
        stroke_outlines(p, paths, casing, line)

    # --- labels -------------------------------------------------------------
    def _labels_for(self, sectors, box):
        """``[(points, category, lines), ...]``: one label per airspace and
        distinct floor/ceiling, from its largest sector. *points* are the
        places it may go inside that sector, best first, cut to the window
        *box* and clear of the lower-floor sectors of the same airspace;
        paint takes the first that is on screen and free (worker thread)."""
        best = {}
        for s in sectors:
            if s.category == adb.CLASS_D:
                k = (s.category, s.designation, s.ceiling_text)
            else:
                k = (s.category, s.designation, s.floor_text, s.ceiling_text)
            b = s.bbox
            size = (b[1] - b[0]) * (b[3] - b[2])
            if k not in best or size > best[k][0]:
                best[k] = (size, s)
        out = []
        for _size, s in best.values():
            cover = adb.covering_sectors(s, sectors) \
                if s.category in (adb.CLASS_B, adb.CLASS_C) else ()
            points = adb.label_points(s, cover, box)
            if points:
                out.append((tuple(points), s.category, label_lines(s)))
        rank = {c: i for i, c in enumerate(_LABEL_ORDER)}
        out.sort(key=lambda lab: rank[lab[1]])
        return out

    def _paint_labels(self, p, x, labels):
        """The labels in screen space, upright, first placed wins where two
        would overlap. Each is drawn once into a small image and blitted
        after that: text costs far more than a blit, and the set on screen
        is stable while the window holds (paint budget, MAP-ASP-007)."""
        pal = getattr(x, "palette", STANDARD_PALETTE)
        px = max(8, int(x.w * 0.02))
        dev = p.device() if isinstance(p, QPainter) else None
        dpr = dev.devicePixelRatioF() if dev is not None else 1.0
        if len(self._label_images) > 400:
            self._label_images.clear()
        taken = []
        for points, cat, lines in labels:
            if len(taken) >= _MAX_LABELS:
                break
            k = (lines, cat, px, dpr, x.font_family,
                 tuple(pal[PALETTE_KEY[cat]]), tuple(pal["airspace_label_box"]))
            img = self._label_images.get(k)
            if img is None:
                img = self._label_images[k] = label_image(
                    lines, cat, px, dpr, x.font_family,
                    qcolor(pal[PALETTE_KEY[cat]]),
                    qcolor(pal["airspace_label_box"]))
            tw = img.width() / dpr
            th = img.height() / dpr
            for lat, lon in points:
                c = x.to_screen(lat, lon)
                rect = QRectF(c.x() - tw / 2.0, c.y() - th / 2.0, tw, th)
                if (rect.left() < 0 or rect.right() > x.w or rect.top() < 0
                        or rect.bottom() > x.h):
                    continue        # wholly on screen, or try the next
                if any(rect.intersects(t) for t in taken):
                    continue
                taken.append(rect)
                p.drawImage(rect.topLeft(), img)
                break


def label_image(lines, cat, px, dpr, family, color, box):
    """One label as an image: a dark box with the text in the category's
    colour; Class B and C get the bar between ceiling and floor, Class D
    the chart's dashed box round its ceiling."""
    f = QFont(family)
    f.setPixelSize(px)
    f.setBold(True)
    fm = QFontMetricsF(f)
    line_h = fm.height()
    tw = math.ceil(max(fm.horizontalAdvance(t) for t in lines) + 6.0)
    th = math.ceil(line_h * len(lines) + 2.0)
    img = QImage(max(1, int(math.ceil(tw * dpr))),
                 max(1, int(math.ceil(th * dpr))),
                 QImage.Format.Format_ARGB32_Premultiplied)
    img.setDevicePixelRatio(dpr)
    img.fill(0)
    q = QPainter(img)
    q.setRenderHint(QPainter.RenderHint.Antialiasing)
    q.setFont(f)
    rect = QRectF(0.0, 0.0, tw, th)
    q.fillRect(rect, box)
    if cat == adb.CLASS_D:
        pen = QPen(color, 1.2)
        pen.setDashPattern([3.0, 2.0])
        q.setPen(pen)
        q.drawRect(rect.adjusted(0.6, 0.6, -0.6, -0.6))
    q.setPen(QPen(color))
    for i, text in enumerate(lines):
        q.drawText(QRectF(0.0, 1.0 + i * line_h, tw, line_h),
                   Qt.AlignmentFlag.AlignHCenter, text)
    if cat in (adb.CLASS_B, adb.CLASS_C) and len(lines) == 2:
        y = 1.0 + line_h
        q.drawLine(QPointF(3.0, y), QPointF(tw - 3.0, y))
    q.end()
    return img


#: the casing is this many px wider than the line (1 px each side)
_CASING_PX = 2.0


def outline_pens(cat, color, casing_color):
    """``(casing, line)`` pens for a category's outline. Flat caps, and a
    Class D casing dashed to the same lengths in px as its line (a dash
    pattern is in pen widths), so the casing never fills the line's gaps."""
    width = _WIDTH[cat]
    line = QPen(color)
    line.setWidthF(width)
    line.setCapStyle(Qt.PenCapStyle.FlatCap)
    casing = QPen(casing_color)
    casing.setWidthF(width + _CASING_PX)
    casing.setCapStyle(Qt.PenCapStyle.FlatCap)
    if cat == adb.CLASS_D:
        line.setDashPattern(list(_D_DASH))
        k = width / (width + _CASING_PX)
        casing.setDashPattern([d * k for d in _D_DASH])
    return casing, line


def stroke_outlines(p, paths, casing, line):
    """Every casing, then every line. The casing goes down without
    antialiasing: it is a dark edge the antialiased line covers the middle
    of, and an antialiased stroke over thousands of vertices cost about as
    much again as the line (130 of 230 ms at 160 NM, sandbox)."""
    aa = p.testRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
    for path in paths:
        p.strokePath(path, casing)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, aa)
    for path in paths:
        p.strokePath(path, line)


def label_lines(sector):
    """A sector's label text, as the sectional prints it: Class B and C the
    ceiling over the floor, Class D the ceiling alone (boxed), special use
    the name over ceiling/floor."""
    ceil, floor = sector.ceiling_text, sector.floor_text
    if sector.category == adb.CLASS_D:
        return (ceil or "?",)
    if sector.category in (adb.CLASS_B, adb.CLASS_C):
        return (ceil or "?", floor or "?")
    return (sector.name or sector.designation or "?",
            "%s/%s" % (ceil or "?", floor or "?"))

