#  SPDX-License-Identifier: GPL-2.0-or-later
"""Engine-out glide reach on the moving map (GLIDE5, CAP-505).

The design is ``docs/glide_guidance.md`` sections 4, 5 and 10; the keys are
fix-gateway's ``database/glide.yaml`` (GLIDE2, ``doc/glide_keys.md``), and
their one writer is fix-gateway's ``glide`` plugin (GLIDE3, GLIDE-WIND).
Requirements are MAP-GLD-001 to MAP-GLD-007 in ``docs/moving_map_spec.md``
section 5.16; the hazard rows are GLD-1 and GLD-2 in
``docs/safety/fha_avionics_stack.md``.

The layer reads keys only (roadmap section 9, governing rule). It never
computes a reach and never repairs one: each ``GLDRNG<i>`` is drawn where
the plugin put it, on true bearing ``(i - 1) * 10`` deg from ownship, and
the 36 points are joined into one closed outline. Projecting a published
distance along a published bearing onto the map is the map's job, not a
second reach calculation.

What the layer shows comes from :func:`read_state`, one rule for paint,
the airports layer's marks and the tests:

- **No ring unless the plugin says it is valid and every key is fresh.**
  ``GLDSTAT`` bits ``0x01`` to ``0x20`` set: no ring, and the reason is the
  bit's name (section 5's table). Any ``GLD*`` key ``old`` (the plugin
  stopped: every key goes old within its 3 s ``tol``), ``GLDSTAT`` bad or
  failed, a radial flagged while ``GLDSTAT`` says the ring is valid, a
  radial that is not a finite number in its 0 to 999.9 nm range, or the
  keys missing from the bus (a gateway older than GLIDE2): no ring, and the
  reason is ``NO DATA``. Never a partial ring, never the last good one held
  over.
- **Never a blank map with no explanation.** While the layer is on, a short
  label is always drawn: the reason when there is no ring, and while there
  is one, a label that calls it an estimate. It is drawn in the overlay,
  over every layer, so no ident or route text covers it.
- ``0x80`` WIND HELD (GLIDE-WIND, fix-gateway#656) does not invalidate the
  ring. It is on the label whenever the ring or the marked airports are
  drawn on the held wind.
- ``0x40`` NO AIRPORTS leaves the ring up and marks no airport; it is on the
  label too, so no marks never reads as "none in reach".
- The reachable airports ``GLDAPT1`` to ``GLDAPT<GLDAPTCNT>`` are published
  on the frame's transform (``glide_airports``) for the airports layer, one z
  above, which marks each airport it draws under that ident. An airport the
  airports layer does not draw gets no mark here; the list (GLIDE6) is where
  every one of them is shown.

The colours, the line, the label wording and the airport mark are
placeholders until Bill's look on the glass (GLIDE5's "Bill's call"). No
alert, annunciation level or threshold belongs here (GLIDE-ALRT, section 7).
"""

import collections
import logging
import math

import pyavtools.fix as pyavtools_fix
from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QBrush, QColor, QFont, QPen, QPolygonF

from pyefis.flightplan.geo import destination_point
from pyefis.instruments import conditions
from pyefis.instruments.map.layers import (STANDARD_PALETTE, MapLayer,
                                           qcolor, register_layer)

log = logging.getLogger(__name__)

#: GLDRNG1..GLDRNG36, a literal range: GLDRNG<i> is on TRUE bearing
#: (i - 1) * 10 deg (frozen decision (b)).
RADIALS = 36
RING_KEYS = tuple("GLDRNG%d" % i for i in range(1, RADIALS + 1))
BEARINGS = tuple(10.0 * i for i in range(RADIALS))

NO_PERF = 0x01
NO_POSITION = 0x02
NO_HEIGHT = 0x04
NO_WIND = 0x08
NO_AIR_DATA = 0x10
NO_TERRAIN = 0x20
NO_AIRPORTS = 0x40
WIND_HELD = 0x80
#: The ring is valid only while these are all clear (glide.yaml GLDSTAT).
RING_BITS = 0x3F

#: Each ring bit and its reason, in section 5's table order.
REASONS = ((NO_PERF, "NO PERF"), (NO_POSITION, "NO POSITION"),
           (NO_HEIGHT, "NO HEIGHT"), (NO_WIND, "NO WIND"),
           (NO_AIR_DATA, "NO AIR DATA"), (NO_TERRAIN, "NO TERRAIN"))
#: The plugin stopped (keys old), a flagged status, or no keys on the bus.
NO_DATA = "NO DATA"

#: GLDRNG<i>'s range in the key contract (fix-gateway database/glide.yaml).
#: A value outside it, or not finite, is not a reach: drawn, a NaN or an
#: infinite radial hangs Qt's rasteriser (NANDISP1's sweep caught it).
MAX_RANGE_NM = 999.9
#: GLDAPTCNT's max in the key contract: no more rows than that are read.
MAX_AIRPORTS = 99

#: Placeholder wording (Bill's call): the label names the ring an estimate.
LABEL = "GLIDE"
ESTIMATE = "EST"
HELD_TEXT = "WIND HELD"
NO_AIRPORTS_TEXT = "NO AIRPORTS"

#: What the layer shows. ``ring`` is ``((true bearing, nm), ...)`` or None;
#: ``reason`` the text when there is no ring, else None; ``held`` the 0x80
#: bit on a ring that stands; ``no_airports`` the 0x40 bit on one;
#: ``airports`` the reachable idents, upper case, nearest first.
GlideState = collections.namedtuple(
    "GlideState", "ring reason held no_airports airports")

#: Nothing to draw: the layer has no keys.
NO_KEYS = GlideState(None, NO_DATA, False, False, ())


def _fresh(item):
    return item is not None and not (item.old or item.bad or item.fail)


def reason_text(status):
    """The reason for the ring bits set in *status*: the first one in
    section 5's order, with ``+n`` for the rest, or None when none is set."""
    names = [name for bit, name in REASONS if status & bit]
    if not names:
        return None
    return names[0] + ("" if len(names) == 1 else " +%d" % (len(names) - 1))


def read_state(status_item, ring_items, count_item, airport_items):
    """:class:`GlideState` from the ``GLD*`` items (pyavtools items, any of
    them None when the key is missing): ``GLDSTAT``, the 36 ``GLDRNG<i>``
    in order, ``GLDAPTCNT`` and ``GLDAPT1..j``."""
    if status_item is None or any(it is None for it in ring_items):
        return NO_KEYS
    if (status_item.old or status_item.bad or status_item.fail
            or any(it is not None and it.old for it in
                   tuple(ring_items) + (count_item,) + tuple(airport_items))):
        return NO_KEYS
    try:
        status = int(status_item.value)
    except (TypeError, ValueError, OverflowError):
        return NO_KEYS
    if not 0 <= status <= 0xFF:
        return NO_KEYS                   # outside GLDSTAT's 0 to 255
    reason = reason_text(status & RING_BITS)
    if reason is not None:
        return GlideState(None, reason, False, False, ())
    if any(it.bad or it.fail for it in ring_items):
        return NO_KEYS                   # a valid status over a flagged radial
    try:
        ring = tuple((brg, float(it.value))
                     for brg, it in zip(BEARINGS, ring_items))
    except (TypeError, ValueError):
        return NO_KEYS
    if not all(math.isfinite(nm) and 0.0 <= nm <= MAX_RANGE_NM
               for _brg, nm in ring):
        return NO_KEYS                   # not a reach: never drawn
    held = bool(status & WIND_HELD)
    no_airports = bool(status & NO_AIRPORTS)
    airports = ()
    if not no_airports and _fresh(count_item):
        try:
            count = max(0, int(count_item.value))
        except (TypeError, ValueError, OverflowError):
            count = 0
        airports = tuple(
            str(it.value).strip().upper()
            for it in airport_items[:count]
            if _fresh(it) and str(it.value or "").strip())
    return GlideState(ring, None, held, no_airports, airports)


def label_text(state):
    """The layer's label for *state*: ``GLIDE <reason>`` with no ring,
    ``GLIDE EST`` (+ ``WIND HELD``, + ``NO AIRPORTS``) with one."""
    if state.ring is None:
        return "%s %s" % (LABEL, state.reason)
    parts = [LABEL, ESTIMATE]
    if state.held:
        parts.append(HELD_TEXT)
    if state.no_airports:
        parts.append(NO_AIRPORTS_TEXT)
    return "  ".join([" ".join(parts[:2])] + parts[2:])


def ring_points(lat, lon, ring):
    """``(lat, lon)`` of each published radial end from ownship at
    ``(lat, lon)``: the great-circle point at the published distance along
    the published true bearing, the plugin's own geometry."""
    return [destination_point(lat, lon, brg, nm) for brg, nm in ring]


@register_layer
class GlideLayer(MapLayer):
    id = "glide"
    label = "Glide"
    #: over the range rings and airspace, under the airports it marks, the
    #: navaids, the route (45) and traffic (50)
    z = 28
    #: MAPGLIDE's initial (fix-gateway map.yaml): off until the pilot asks
    default_on = False
    #: goes with the airports it marks (DCLTR1's last step)
    declutter_level = 4
    pilot_toggle = True             # MAPGLIDE, beside the other toggles

    def __init__(self):
        super().__init__()
        self._owner = None
        self._status = None
        self._ring = ()
        self._count = None
        self._airports = ()

    def configure(self, owner, db=None):
        self._owner = owner
        db = db if db is not None else getattr(pyavtools_fix, "db", None)
        if db is None:
            return

        def get(key):
            try:
                return db.get_item(key)
            except KeyError:
                return None

        self._status = get("GLDSTAT")
        self._ring = tuple(get(k) for k in RING_KEYS)
        if self._status is None or None in self._ring:
            log.info("map glide: no GLD block on the bus; the layer shows "
                     "%s", NO_DATA)
            self._status, self._ring = None, ()
            return
        self._count = get("GLDAPTCNT")
        # GLDAPT1..GLDAPTj, j the gateway's variable; at most GLDAPTCNT's max.
        # Bounded: a database that defines any key asked for (the instrument
        # renderer behind the NaN sweep) would otherwise never end the loop.
        airports = []
        for j in range(1, MAX_AIRPORTS + 1):
            it = get("GLDAPT%d" % j)
            if it is None:
                break
            airports.append(it)
        self._airports = tuple(airports)
        for it in (self._status, self._count) + self._ring + self._airports:
            if it is not None:
                conditions.connect_item(it, self._changed)

    def _changed(self, _key, _signal):
        # Any thread: the map's frame clock repaints on its next tick.
        request = getattr(self._owner, "request_frame", None)
        if request is not None:
            request()

    def state(self):
        if self._status is None:
            return NO_KEYS
        return read_state(self._status, self._ring, self._count,
                          self._airports)

    def _ownship(self, x):
        owner = self._owner
        lat = getattr(owner, "_lat", None)
        lon = getattr(owner, "_lon", None)
        if lat is None or lon is None:
            return x.lat0, x.lon0
        return lat, lon

    def _shown_state(self, x):
        """:meth:`state`, or no ring (``NO DATA``) when ownship is not a
        finite position: a ring drawn from a NaN centre hangs the
        rasteriser, and a ring at no position is not a reach."""
        st = self.state()
        if st.ring is not None and not all(
                math.isfinite(v) for v in self._ownship(x)):
            return NO_KEYS
        return st

    def paint(self, p, x):
        st = self._shown_state(x)
        x.glide_airports = frozenset(st.airports)
        pal = getattr(x, "palette", STANDARD_PALETTE)
        if st.ring is not None:
            pts = QPolygonF([x.to_screen(lat, lon) for lat, lon in
                             ring_points(*self._ownship(x), st.ring)])
            p.setBrush(Qt.BrushStyle.NoBrush)
            casing = QPen(qcolor(pal["glide_casing"]), 4.0)
            casing.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            p.setPen(casing)
            p.drawPolygon(pts)
            ink = QPen(qcolor(pal["glide_ring"]), 2.0)
            ink.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            p.setPen(ink)
            p.drawPolygon(pts)

    def _drawn(self):
        """The layer is on and not decluttered: the map's own rule
        (``layer_visible``), or ``enabled`` for an owner without one."""
        visible = getattr(self._owner, "layer_visible", None)
        return visible(self) if visible is not None else bool(self.enabled)

    def paint_overlay(self, p, x, targets):
        """The label, in screen space over every layer, so no airport ident
        or route text covers it. Drawn whenever the layer is: never a ring,
        or the lack of one, with no word on the map."""
        if not self._drawn():
            return
        self._paint_label(p, x, label_text(self._shown_state(x)),
                          getattr(x, "palette", STANDARD_PALETTE))

    @staticmethod
    def label_rect(x, fm, text):
        """Bottom left, one box above traffic's ``TFC FAIL`` slot, so the
        two never cover each other."""
        pad = 4.0
        bw = fm.horizontalAdvance(text) + 2 * pad
        bh = fm.height() + 2 * pad
        return QRectF(6.0, x.h - 2.0 * (bh + 6.0), bw, bh)

    def _paint_label(self, p, x, text, pal):
        f = QFont(x.font_family)
        f.setPixelSize(max(9, int(x.w * 0.026)))
        f.setBold(True)
        p.setFont(f)
        box = self.label_rect(x, p.fontMetrics(), text)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(QColor(30, 30, 30, 190)))
        p.drawRoundedRect(box, 3.0, 3.0)
        p.setPen(QPen(qcolor(pal["glide_ring"])))
        p.drawText(box, Qt.AlignmentFlag.AlignCenter, text)


def paint_airport_mark(p, x, centre, radius):
    """The reachable-airport mark the airports layer draws around a symbol
    of *radius* px at *centre* (placeholder: a ring in the glide colour)."""
    pal = getattr(x, "palette", STANDARD_PALETTE)
    r = radius * 1.45
    p.save()
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(qcolor(pal["glide_casing"]), 4.0))
    p.drawEllipse(QPointF(centre), r, r)
    p.setPen(QPen(qcolor(pal["glide_ring"]), 2.0))
    p.drawEllipse(QPointF(centre), r, r)
    p.restore()
