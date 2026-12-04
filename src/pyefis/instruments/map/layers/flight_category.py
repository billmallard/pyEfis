#  SPDX-License-Identifier: GPL-2.0-or-later
"""METAR flight category on the map's airports (WXD6, CAP-402, pyEfis #657).

The gateway computes the category, per AIM 7-1-7 a, from each station's
newest current METAR or SPECI, and lists every such station with the netfix
request ``@xstations`` (WXD5, fix-gateway AER-7106), which this layer asks
for through :mod:`pyefis.weather_client`. The layer never derives a
category and never computes a report's age: a station the gateway does not
list has no current METAR and gets no mark, and a listed station whose
category is ``null`` gets none either. A missing category is shown as no
mark, never as VFR. Requirements are WX-CAT-001 to WX-CAT-010 in
``docs/weather_category_spec.md``; the hazard row is WX-2 in
``docs/safety/fha_avionics_stack.md``.

The reply carries no position (Bill, 2026-12-01, on AER-7106), so the mark
goes on an airport the airports layer drew this frame, matched by ident:
the airports layer records each symbol it draws on the frame's transform
(``layers.mark_airport``) and this layer, one z above it, draws a dot on
the symbol's upper-right edge. An airport the airports layer does not draw
(out of its range gate, decluttered, off screen) gets no mark, and a METAR
station that is not an airport in the pack gets none.

Colours (Bill, 2026-11-28, on the CAP-402 spec's recommendation): VFR
green, MVFR blue, IFR red, LIFR magenta, named in a legend.
"""

import logging
import threading
import time

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QBrush, QColor, QFont, QFontMetricsF, QPen

from pyefis import weather_client
from pyefis.instruments.map.layers import MapLayer, register_layer
from pyefis.instruments.map.layers.nexrad import (ALERT_COLOR, LEGEND_COLOR,
                                                  lost_line, tagged)

log = logging.getLogger(__name__)

#: (category, colour), best to worst: the legend's order.
CATEGORIES = (
    ("VFR", QColor(0, 200, 0)),
    ("MVFR", QColor(40, 120, 255)),
    ("IFR", QColor(255, 0, 0)),
    ("LIFR", QColor(255, 0, 255)),
)
COLOURS = dict(CATEGORIES)

#: the dark ring round each mark, outside its fill: it separates a magenta
#: LIFR dot from the magenta airport symbol it sits on, and any dot from a
#: radar cell of its own colour.
MARK_RING = QColor(0, 0, 0)

#: Without a good reply for this many refresh periods the marks are not
#: drawn and the legend says NOT UPDATED (the radar's WX-RADAR-008).
STALE_PERIODS = 3

#: What the legend says for a request that failed, by client status.
STATUS_TEXT = {
    weather_client.NO_STORE: "NO FIS-B: no receiver on the gateway",
    weather_client.UNKNOWN_COMMAND: "NO CATEGORIES: gateway too old",
    weather_client.NO_GATEWAY: "NO CATEGORIES: no answer from gateway",
    weather_client.PROTOCOL_ERROR: "NO CATEGORIES: answer not readable",
    weather_client.BAD_STATION: "NO CATEGORIES: request refused",
}

#: failures that say the gateway has no categories at all: drop the marks
#: now, rather than hold them for the stale periods.
_DEFINITIVE = (weather_client.NO_STORE, weather_client.UNKNOWN_COMMAND)


def categories(reply):
    """``{station: category}`` from an ``@xstations`` reply, for the
    stations the gateway gave one of the four categories. A ``null`` or
    unknown category, or a malformed entry, is left out: no mark."""
    out = {}
    for s in (reply or {}).get("stations") or ():
        if not isinstance(s, dict):
            continue
        station, cat = s.get("station"), s.get("category")
        if isinstance(station, str) and station and cat in COLOURS:
            out[station.strip().upper()] = cat
    return out


def category_for(ident, cats):
    """The category for the airport the map labels *ident*, or None.

    The map labels an airport by its ICAO ident when the pack has one
    (KSBA) and by its FAA ident otherwise (06C, 2G4); a METAR names the
    station in ICAO form, which for an airport with no ICAO ident in the
    contiguous US is K plus the FAA ident (K06C). So an exact match first,
    then K plus a three-character FAA ident. FAA idents are unique across
    the US, so K plus one can only be that airport; anywhere it is not the
    METAR's form (Alaska's P idents), there is no match and no mark."""
    ident = (ident or "").strip().upper()
    if not ident:
        return None
    cat = cats.get(ident)
    if cat is None and len(ident) == 3:
        cat = cats.get("K" + ident)
    return cat


def mark_radius(r):
    """The mark's radius (px) on a symbol of radius *r*."""
    return max(3.0, 0.45 * r)


def ring_width(m):
    """The dark ring's width (px) round a mark of radius *m*."""
    return max(1.5, m * 0.35)


def draw_mark(p, centre, m, colour):
    """A mark: an opaque dot of radius *m* in *colour*, inside a dark ring
    ``ring_width(m)`` wide lying wholly outside it. Both are opaque, so the
    dot reads its own colour over anything (the compositing rule, #144)."""
    w = ring_width(m)
    p.setBrush(QBrush(MARK_RING))
    p.drawEllipse(centre, m + w, m + w)
    p.setBrush(QBrush(colour))
    p.drawEllipse(centre, m, m)


@register_layer
class FlightCategoryLayer(MapLayer):
    id = "flight_category"
    label = "Flight category"
    z = 31                      # just over the airports it marks
    default_on = False
    declutter_level = 4         # DCLTR1: goes with the airports it marks

    def __init__(self):
        super().__init__()
        self._owner = None
        self.refresh_s = 30.0
        self._request_fn = weather_client.request_stations
        self._clock = time.monotonic        # tests drive their own
        self._worker = None
        self._wake = threading.Event()
        # the legend and marks' snapshot, swapped whole (see _publish)
        self._status = {"result": None, "ok_t": None, "cats": {},
                        "source": weather_client.FISB,
                        "reception": (False, False, None)}

    def configure(self, owner):
        self._owner = owner
        try:
            self.refresh_s = max(1.0, float(
                getattr(owner, "flight_category_refresh_s", 30.0)))
        except (TypeError, ValueError):
            self.refresh_s = 30.0

    def on_toggle(self, on):
        super().on_toggle(on)
        if on:
            self._wake.set()

    def stale(self, now=None):
        """True when no good reply came for STALE_PERIODS refresh periods,
        or a failure said the gateway has no categories: no mark is drawn."""
        st = self._status
        if st["ok_t"] is None:
            return True
        if st["result"] in _DEFINITIVE:
            return True
        now = self._clock() if now is None else now
        return now - st["ok_t"] > STALE_PERIODS * self.refresh_s

    # --- the marks ----------------------------------------------------------
    def marks(self, x):
        """``(anchor, radius, category)`` for each airport the airports layer
        drew on *x* this frame that has a category; nothing while stale."""
        if self.stale():
            return []
        cats = self._status["cats"]
        out = []
        for ident, anchor, r in getattr(x, "drawn_airports", ()):
            cat = category_for(ident, cats)
            if cat is not None:
                out.append((anchor, mark_radius(r), cat))
        return out

    def paint(self, p, x):
        if not getattr(x, "defer_render", False):
            self._start()
        marks = self.marks(x)
        if not marks:
            return
        p.setPen(Qt.PenStyle.NoPen)
        for anchor, m, cat in marks:
            draw_mark(p, anchor, m, COLOURS[cat])

    # --- the worker ---------------------------------------------------------
    def _start(self):
        if self._worker is None:
            self._worker = threading.Thread(
                target=self._worker_loop, name="map-" + self.id, daemon=True)
            self._worker.start()
            self._wake.set()

    def _worker_loop(self):
        state = {"last_try": None, "shown": None}
        while True:
            self._wake.wait(0.25)
            self._wake.clear()
            try:
                changed = self._step(state)
            except Exception:
                log.exception("map flight-category worker step failed")
                changed = False
                time.sleep(1.0)
            if changed and not self._frame():
                return

    def _step(self, state):
        """One pass of the worker: ask the gateway when the refresh is due.
        True when what the map shows moved: the categories, the legend, or
        the marks going stale. A list that did not change costs no repaint."""
        if not self.enabled:
            return False
        now = self._clock()
        last_try = state["last_try"]
        if last_try is None or now - last_try >= self.refresh_s:
            state["last_try"] = now
            self._fetch(now)
        shown = (self.stale(now), tuple(sorted(self._status["cats"].items())),
                 tuple(self.legend_lines(now)))
        if shown != state["shown"]:
            state["shown"] = shown
            return True
        return False

    def _fetch(self, now):
        result = self._request_fn()
        if result.ok:
            reply = result.reply
            self._publish(result=weather_client.OK, ok_t=now,
                          cats=categories(reply), source=result.source,
                          reception=weather_client.reception(reply))
        else:
            log.info("map flight category: %s (%s)", result.status,
                     result.detail)
            self._publish(result=result.status)

    def _publish(self, **changes):
        # a new dict, swapped whole: paint reads it without a lock
        st = dict(self._status)
        st.update(changes)
        self._status = st

    def _frame(self):
        """Ask the map for a repaint; False once the widget is gone."""
        owner = self._owner
        if owner is None:
            return True
        try:
            if hasattr(owner, "request_frame"):
                owner.request_frame()
            else:
                owner.update()
        except RuntimeError:
            return False
        return True

    # --- legend -------------------------------------------------------------
    def legend_lines(self, now=None):
        """The legend's status lines as ``(text, colour)``, above the colour
        key; none while the marks are drawn from a good reply."""
        st = self._status
        res = st["result"]
        if res is None:
            return [("CATEGORIES: waiting for gateway", LEGEND_COLOR)]
        if res != weather_client.OK and (res in _DEFINITIVE or st["ok_t"] is None):
            return [(STATUS_TEXT.get(res, "NO CATEGORIES"), ALERT_COLOR)]
        if self.stale(now):
            return [("CATEGORIES NOT UPDATED", ALERT_COLOR),
                    (STATUS_TEXT.get(res, "NO CATEGORIES"), ALERT_COLOR)]
        lost = lost_line(st["source"], st["reception"])
        return [(lost, ALERT_COLOR)] if lost else []

    def key_label(self):
        """The colour key's first word: "METAR", or "METAR (NET)" for the
        internet source. The dots carry no label of their own; the legend
        names the source once (WXNET2)."""
        return tagged("METAR", self._status["source"])

    def _visible(self):
        owner = self._owner
        if owner is not None and hasattr(owner, "layer_visible"):
            return owner.layer_visible(self)
        return self.enabled

    def paint_overlay(self, p, x, targets):
        """The legend, bottom right, above the radar's when it has one
        (``legend_floor``), while the layer is drawn: the status lines,
        then ``METAR`` and a dot per category."""
        if not self._visible():
            return
        fs = max(9, int(x.w * 0.022))
        f = QFont(x.font_family)
        f.setPixelSize(fs)
        fm = QFontMetricsF(f)
        lh = fm.height()
        pad = max(3.0, fs * 0.35)
        dot = fs * 0.4
        lines = self.legend_lines()
        metar = self.key_label()
        key_w = fm.horizontalAdvance(metar) + sum(
            pad + 2 * dot + 2 + fm.horizontalAdvance(name)
            for name, _ in CATEGORIES)
        width = max([fm.horizontalAdvance(t) for t, _ in lines] + [key_w])
        height = lh * (len(lines) + 1)
        floor = getattr(x, "legend_floor", None)
        bottom = (x.h - 6.0) if floor is None else floor - 4.0
        box = QRectF(x.w - width - 2 * pad - 6.0, bottom - height - 2 * pad,
                     width + 2 * pad, height + 2 * pad)
        p.save()
        p.setFont(f)
        p.setPen(QPen(QColor(90, 90, 90), 1))
        p.setBrush(QBrush(QColor(20, 20, 24, 200)))
        p.drawRoundedRect(box, 4.0, 4.0)
        y = box.top() + pad
        for text, col in lines:
            p.setPen(QPen(col))
            p.drawText(QRectF(box.left() + pad, y, width, lh),
                       Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                       text)
            y += lh
        base = y + fm.ascent() + (lh - fm.height()) / 2.0
        xk = box.left() + pad
        p.setPen(QPen(LEGEND_COLOR))
        p.drawText(QPointF(xk, base), metar)
        xk += fm.horizontalAdvance(metar)
        for name, col in CATEGORIES:
            xk += pad
            p.setPen(Qt.PenStyle.NoPen)
            draw_mark(p, QPointF(xk + dot, y + lh / 2.0), dot, col)
            xk += 2 * dot + 2
            p.setPen(QPen(LEGEND_COLOR))
            p.drawText(QPointF(xk, base), name)
            xk += fm.horizontalAdvance(name)
        p.restore()
        x.legend_floor = box.top()
