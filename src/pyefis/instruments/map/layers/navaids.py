#  SPDX-License-Identifier: GPL-2.0-or-later
#  Moving map navaid / fix / airway layers (spec 5.3, Phase D).
#
#  Reads navaids.sqlite (tools/build_navaid_db.py from NASR NAV/FIX/
#  AWY); airways come from the procedures pack's CIFP airway_legs when
#  one is configured (BRF26), NASR awy_segments otherwise. Sectional-style symbols: VOR family = compass-rose hexagon
#  with a centre dot (VORTAC/VOR-DME share it v1), NDB = stippled
#  disc, fixes = open triangles, airways = light blue lines with the
#  ident at segment midpoints. Same async snapshot contract as the
#  other layers. Defaults per the spec: navaids on, airways off,
#  fixes off (70k fixes need range-gating, <=20 NM only).

import logging
import math

import numpy as np
from PyQt6.QtCore import QLineF, QPointF, QRectF, Qt
from PyQt6.QtGui import QBrush, QColor, QFont, QPen, QPolygonF

from pyefis.common.pack_reader import open_pack
from pyefis.flightplan.airways import AirwayGraph
from pyefis.flightplan.waypoints import Waypoint
from pyefis.instruments.map.layers import (STANDARD_PALETTE,
                                           JobWorkerLayer, hit_distance, mark_drawn, qcolor,
                                           range_bucket, range_gate,
                                           register_layer)

BLUE = qcolor(STANDARD_PALETTE["navaid"])
DARKBLUE = qcolor(STANDARD_PALETTE["fix"])

log = logging.getLogger(__name__)


class _DbLayer(JobWorkerLayer):
    """Shared windowed-sqlite snapshot machinery."""

    _SNAP_FRAC = 0.25
    #: DCLTR5: the screen option that overrides ``_MAX_RANGE`` (NM)
    _MAX_OPTION = None
    #: the navaids.sqlite table this layer queries (PACKRD1)
    _TABLE = None

    def __init__(self):
        super(_DbLayer, self).__init__()
        self._path = ""
        self._max_range = self._MAX_RANGE
        self._snap = None
        self._con = None        # opened read-only by configure (PACKRD1)

    def configure(self, owner):
        self._owner = owner
        # PACKRD1: open (read-only) and check the pack once, here. A missing
        # or bad pack disables the layer with one log line -- a bare
        # connect created a missing file as an empty database and the
        # worker then failed, with a traceback, on every frame.
        self._path = str(getattr(owner, "navaid_db_path", "") or "")
        self._con = open_pack(self._path, (self._TABLE,), ("navaids",),
                              name="map " + self.id) if self._path else None
        self._max_range = range_gate(owner, self._MAX_OPTION, self._MAX_RANGE)

    def _key(self, x):
        snap = max(1.0, x.range_nm * self._SNAP_FRAC)
        return (round(x.lat0 * 60.0 / snap), round(x.lon0 * 60.0 / snap),
                range_bucket(x.range_nm))

    def is_settled(self, x):
        if (not self._path or self._con is None
                or x.range_nm > self._max_range):
            return True
        key = self._key(x)
        with self._lock:
            snap = self._snap
        return snap is not None and snap[0] == key

    def _snapshot(self, x, max_range):
        if not self._path or x.range_nm > max_range:
            return None
        key = self._key(x)
        with self._lock:
            snap = self._snap
        if snap is not None and snap[0] == key:
            return snap[1]
        # No usable pack (refused at configure): nothing to collect.
        if self._con is not None and not getattr(x, "defer_render", False):
            self._post((key, x.lat0, x.lon0, x.range_nm))
        return snap[1] if snap else None

    def _painted_rows(self, x):
        """FP10 hit-test: the rows the last ``paint()`` drew from, under
        the same range gate -- never a new query."""
        if not self._path or x.range_nm > self._max_range:
            return []
        with self._lock:
            snap = self._snap
        return snap[1] if snap else []

    def _columns(self, rows, *cols):
        """Float arrays of the given row columns, built once per snapshot
        (the rows list is replaced, never mutated, on publish)."""
        cached = getattr(self, "_cols", None)
        if cached is None or cached[0] is not rows:
            arrs = tuple(np.array([r[c] for r in rows], dtype=float)
                         for c in cols)
            cached = self._cols = (rows, arrs)
        return cached[1]

    # --- worker (JobWorkerLayer: newest wins, AER-588) ---------------------
    _WORK_NOUN = "collect"

    def _work(self, job):
        # The read-only connection configure opened (check_same_thread off);
        # only this worker queries it.
        return self._query(self._con, *job[1:])

    def _store(self, job, result):
        self._snap = (job[0], result)

    @staticmethod
    def _bbox(lat0, lon0, range_nm):
        d = range_nm * 2.2 / 60.0
        dl = d / max(0.2, math.cos(math.radians(lat0)))
        return lat0 - d, lat0 + d, lon0 - dl, lon0 + dl


@register_layer
class NavaidsLayer(_DbLayer):
    id = "navaids"
    _TABLE = "navaids"
    label = "Navaids"
    z = 40
    default_on = True
    declutter_level = 4         # DCLTR1; DCLTR3 moved it from 3
    pilot_toggle = True         # DCLTR4
    _MAX_RANGE = 160.0
    _MAX_OPTION = "navaids_max_nm"
    #: frequencies label the idents at/below this range (NM); default for
    #: the screen option ``navaids_freq_max_nm`` (DCLTR5)
    _FREQ_RANGE = 40.0
    _freq_max_nm = _FREQ_RANGE

    def configure(self, owner):
        super(NavaidsLayer, self).configure(owner)
        self._freq_max_nm = range_gate(owner, "navaids_freq_max_nm",
                                       self._FREQ_RANGE)

    def _query(self, con, lat0, lon0, range_nm):
        a, b, c, d = self._bbox(lat0, lon0, range_nm)
        return con.execute(
            "SELECT id, type, freq, lat, lon FROM navaids "
            "WHERE lat BETWEEN ? AND ? AND lon BETWEEN ? AND ?",
            (a, b, c, d)).fetchall()

    def hit(self, x, px, py, tol_px):
        out = []
        for nid, ntype, freq, lat, lon in self._painted_rows(x):
            d = hit_distance(x, lat, lon, px, py, tol_px)
            if d is not None and nid:
                # Same type rule as flightplan.waypoints.WaypointIndex.
                wtype = "ndb" if "NDB" in (ntype or "").upper() else "vor"
                out.append((d, Waypoint(id=nid, type=wtype, lat=lat, lon=lon,
                                        freq=freq or None)))
        return out

    def paint(self, p, x):
        rows = self._snapshot(x, self._max_range)
        if not rows:
            return
        r = max(5.0, min(12.0, x.w * 0.014))
        f = QFont(x.font_family)
        f.setPixelSize(max(8, int(x.w * 0.022)))
        p.setFont(f)
        show_freq = x.range_nm <= self._freq_max_nm
        blue = qcolor(getattr(x, "palette", STANDARD_PALETTE)["navaid"])
        for nid, ntype, freq, lat, lon in rows:
            c = x.to_screen(lat, lon)
            if not (-r < c.x() < x.w + r and -r < c.y() < x.h + r):
                continue
            pen = QPen(blue)
            pen.setWidthF(max(1.2, r * 0.18))
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            t = (ntype or "").upper()
            if "NDB" in t:
                p.setPen(QPen(blue, 1))
                for ring, npts in ((r * 0.55, 8), (r, 12)):
                    for i in range(npts):
                        ang = 2 * math.pi * i / npts
                        p.drawEllipse(
                            QPointF(c.x() + ring * math.cos(ang),
                                    c.y() + ring * math.sin(ang)),
                            r * 0.07, r * 0.07)
                p.setBrush(QBrush(blue))
                p.drawEllipse(c, r * 0.14, r * 0.14)
            else:
                # VOR family: hexagon + centre dot.
                hexa = QPolygonF([
                    QPointF(c.x() + r * math.cos(math.radians(a2)),
                            c.y() + r * math.sin(math.radians(a2)))
                    for a2 in range(0, 360, 60)])
                p.drawPolygon(hexa)
                p.setBrush(QBrush(blue))
                p.drawEllipse(c, r * 0.14, r * 0.14)
            label = nid + ((" " + freq) if (show_freq and freq) else "")
            p.setPen(QPen(QColor(220, 230, 255)))
            p.drawText(QRectF(c.x() - 70, c.y() + r + 1, 140,
                              f.pixelSize() + 4),
                       Qt.AlignmentFlag.AlignHCenter, label)
            mark_drawn(x, nid, c, c.y() + r + 1 + f.pixelSize() + 4, True)


@register_layer
class FixesLayer(_DbLayer):
    id = "fixes"
    _TABLE = "fixes"
    label = "Waypoints"
    z = 38
    default_on = False
    declutter_level = 3         # DCLTR3: after the airways, its own step
    pilot_toggle = True         # DCLTR4
    _MAX_RANGE = 20.0           # range-gated: fixes are dense
    _MAX_OPTION = "fixes_max_nm"

    def _query(self, con, lat0, lon0, range_nm):
        a, b, c, d = self._bbox(lat0, lon0, range_nm)
        return con.execute(
            "SELECT id, lat, lon FROM fixes "
            "WHERE lat BETWEEN ? AND ? AND lon BETWEEN ? AND ? "
            "LIMIT 400", (a, b, c, d)).fetchall()

    def hit(self, x, px, py, tol_px):
        out = []
        for fid, lat, lon in self._painted_rows(x):
            d = hit_distance(x, lat, lon, px, py, tol_px)
            if d is not None and fid:
                out.append((d, Waypoint(id=fid, type="fix", lat=lat, lon=lon)))
        return out

    def paint(self, p, x):
        rows = self._snapshot(x, self._max_range)
        if not rows:
            return
        s = max(3.0, x.w * 0.008)
        f = QFont(x.font_family)
        f.setPixelSize(max(7, int(x.w * 0.018)))
        p.setFont(f)
        p.setBrush(Qt.BrushStyle.NoBrush)
        pal = getattr(x, "palette", STANDARD_PALETTE)
        fix_pen = QPen(qcolor(pal["fix"]), pal["fix_width"])
        label_pen = QPen(QColor(200, 210, 235, 220))
        lat, lon = self._columns(rows, 1, 2)
        sx, sy = x.to_screen_xy(lat, lon)
        on = np.flatnonzero((sx > 0) & (sx < x.w) & (sy > 0) & (sy < x.h))
        # Everything a fix's loop pass does not need fresh is made once
        # (MAPPAINT2); the per-fix arithmetic is the expressions it was, so
        # every coordinate rounds as before.
        dx, dy = s * 0.87, s * 0.5
        px = f.pixelSize()
        lh = px + 4
        centre = Qt.AlignmentFlag.AlignHCenter
        set_pen, draw_polygon, draw_text = p.setPen, p.drawPolygon, p.drawText
        for i, cx, cy in zip(on.tolist(), sx[on].tolist(), sy[on].tolist()):
            fid = rows[i][0]
            set_pen(fix_pen)
            draw_polygon(QPolygonF([QPointF(cx, cy - s), QPointF(cx + dx, cy + dy),
                                    QPointF(cx - dx, cy + dy)]))
            set_pen(label_pen)
            draw_text(QRectF(cx - 50, cy + s + 1, 100, lh), centre, fid)
            mark_drawn(x, fid, QPointF(cx, cy), cy + s + 1 + px + 4, True)


@register_layer
class AirwaysLayer(_DbLayer):
    id = "airways"
    _TABLE = "awy_segments"
    label = "Airways"
    z = 25
    default_on = False
    declutter_level = 2         # DCLTR3: the first nav layer to go
    pilot_toggle = True         # DCLTR4
    _MAX_RANGE = 160.0
    _MAX_OPTION = "airways_max_nm"
    #: airway idents label the segments at/below this range (NM); default
    #: for the screen option ``airways_label_max_nm`` (DCLTR5)
    _LABEL_RANGE = 80.0
    _label_max_nm = _LABEL_RANGE

    def configure(self, owner):
        super(AirwaysLayer, self).configure(owner)
        self._label_max_nm = range_gate(owner, "airways_label_max_nm",
                                        self._LABEL_RANGE)
        # BRF26 (AER-8967): with a usable procedures pack the layer draws
        # the CIFP airway legs routing flies (AirwayGraph, the same
        # airway_legs rows), not NASR awy_segments. No pack configured, or
        # one AirwayGraph refuses: NASR, exactly as before.
        self._graph = None
        self._cifp = None
        path = str(getattr(owner, "procedures_db_path", "") or "")
        if path:
            graph = AirwayGraph(path)
            if graph.ready:
                self._graph = graph
                # _DbLayer gates on _path and _con; the worker hands _con
                # back to _query, which reads the graph instead.
                if self._con is not None:
                    self._con.close()
                self._path, self._con = path, graph
            else:
                log.warning("map airways: procedures pack %s unusable -- "
                            "drawing NASR airways", path)

    def _query(self, con, lat0, lon0, range_nm):
        a, b, c, d = self._bbox(lat0, lon0, range_nm)
        if self._graph is not None:
            return self._cifp_query(a, b, c, d)
        return con.execute(
            "SELECT awy_id, lat1, lon1, lat2, lon2 FROM awy_segments "
            "WHERE (lat1 BETWEEN ? AND ? AND lon1 BETWEEN ? AND ?) "
            "   OR (lat2 BETWEEN ? AND ? AND lon2 BETWEEN ? AND ?)",
            (a, b, c, d, a, b, c, d)).fetchall()

    def _cifp_query(self, a, b, c, d):
        """The CIFP segments whose bounding box meets the query box, in
        ``AirwayGraph.segments()`` order. They are read once, on the first
        query (the worker thread), and held as arrays: the pack has no
        spatial index on ``airway_legs``. Unlike the NASR query, a segment
        with both ends outside the box but crossing it is kept."""
        if self._cifp is None:
            rows = self._graph.segments()
            la1, lo1, la2, lo2 = np.array([r[1:] for r in rows],
                                          dtype=float).reshape(-1, 4).T
            self._cifp = (rows, np.minimum(la1, la2), np.maximum(la1, la2),
                          np.minimum(lo1, lo2), np.maximum(lo1, lo2))
        rows, lat_lo, lat_hi, lon_lo, lon_hi = self._cifp
        hit = (lat_hi >= a) & (lat_lo <= b) & (lon_hi >= c) & (lon_lo <= d)
        return [rows[i] for i in np.flatnonzero(hit).tolist()]

    def paint(self, p, x):
        rows = self._snapshot(x, self._max_range)
        if not rows:
            return
        pen = QPen(qcolor(getattr(x, "palette", STANDARD_PALETTE)["airway"]))
        pen.setWidthF(max(1.0, x.w * 0.003))
        f = QFont(x.font_family)
        f.setPixelSize(max(7, int(x.w * 0.018)))
        p.setFont(f)
        la1, lo1, la2, lo2 = self._columns(rows, 1, 2, 3, 4)
        x1, y1 = x.to_screen_xy(la1, lo1)
        x2, y2 = x.to_screen_xy(la2, lo2)
        # A segment with both ends past the same edge, by more than the
        # pen reaches, draws nothing; neither does its label, whose
        # midpoint is past that edge too. The rest draw in row order, as
        # before, so a later line still crosses an earlier label.
        m = pen.widthF() + 2.0
        off = (((x1 < -m) & (x2 < -m)) | ((x1 > x.w + m) & (x2 > x.w + m))
               | ((y1 < -m) & (y2 < -m)) | ((y1 > x.h + m) & (y2 > x.h + m)))
        first = self._first_rows(rows) if x.range_nm <= self._label_max_nm \
            else ()
        p.setPen(pen)
        for i in np.flatnonzero(~off).tolist():
            a, b, c, d = x1[i], y1[i], x2[i], y2[i]
            p.drawLine(QLineF(a, b, c, d))
            if i in first:
                mx, my = (a + c) / 2, (b + d) / 2
                if 0 < mx < x.w and 0 < my < x.h:
                    p.setPen(QPen(QColor(150, 180, 240)))
                    p.drawText(QRectF(mx - 30, my - f.pixelSize() - 2,
                                      60, f.pixelSize() + 4),
                               Qt.AlignmentFlag.AlignHCenter, rows[i][0])
                    p.setPen(pen)

    def _first_rows(self, rows):
        """Indices of each airway's first row: the segment its label goes
        on, whether or not that segment is on screen."""
        cached = getattr(self, "_first", None)
        if cached is None or cached[0] is not rows:
            seen = {}
            for i, r in enumerate(rows):
                seen.setdefault(r[0], i)
            cached = self._first = (rows, frozenset(seen.values()))
        return cached[1]
