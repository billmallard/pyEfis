#  Copyright (c) 2026 MakerPlane
#
#  This program is free software; you can redistribute it and/or modify
#  it under the terms of the GNU General Public License as published by
#  the Free Software Foundation; either version 2 of the License, or
#  (at your option) any later version.
#
#  This program is distributed in the hope that it will be useful,
#  but WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#  GNU General Public License for more details.

# FIS-B weather text page (WXD2, CAP-402): one station's METAR/SPECI, TAF,
# PIREP, winds aloft, NOTAM and AIRMET/SIGMET/CWA, by kind, as the gateway
# holds them.  Requirement IDs are WX-PAGE-*, docs/weather_page_spec.md.
#
# Every request goes through pyefis.weather_client on a worker thread: a
# request blocks up to its timeout, and the station lookup waits for the
# airport index to load, so neither runs on the GUI thread (WX-PAGE-012).
# The worker leaves one snapshot under a lock; a GUI timer picks it up.
#
# The page writes no FIX key and locks out nothing: weather that is absent
# or old is annunciated on this page and nowhere else.

import logging
import threading
import time

from PyQt6.QtCore import QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QFont, QFontMetricsF, QPainter
from PyQt6.QtWidgets import QWidget

from pyefis import weather_client
from pyefis.instruments.weather import model

log = logging.getLogger(__name__)

NEAREST, DESTINATION, TYPED = "nearest", "destination", "typed"
SOURCES = (NEAREST, DESTINATION, TYPED)
SOURCE_LABELS = {NEAREST: "NRST", DESTINATION: "DEST", TYPED: "ENTER"}

LIVE_COLOR = QColor("#ffffff")
OLD_COLOR = QColor("#808080")
FRAME_COLOR = QColor("#606060")
SELECTED_COLOR = QColor("#00c0ff")
ALERT_COLOR = QColor("#ffbf00")

KEYPAD_ROWS = ("ABCDEFGHI", "JKLMNOPQR", "STUVWXYZ", "0123456789")
ENTRY_MAX = 5

# Without a reply for this many refresh periods, everything on the page is
# drawn old: the worker has stopped answering (WX-PAGE-014).
STALE_PERIODS = 3


class WeatherPage(QWidget):
    def __init__(self, parent=None, font_family="DejaVu Sans Condensed",
                 font_percent=None):
        super().__init__(parent)
        self.font_family = font_family
        self.font_percent = font_percent
        # Options (screenbuilder REGISTRY "weather_page").
        self.nasr_db_path = ""
        self.station_source = NEAREST
        self.station = ""
        self.refresh_s = 30.0

        self._source = None            # chosen at the first refresh
        self._typed = ""
        self._entry = None             # the keypad's text while it is open
        self._section = "metar"
        self._scroll = 0
        self._taps = []
        self._index = None
        self._bridge = None

        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._thread = None
        # The worker's last answer: (seq, station, label, PageState, monotonic)
        self._snap = None
        self._seq = 0
        self._shown_seq = -1
        self._view = None

        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._poll)

    # -- options --------------------------------------------------------
    @property
    def source(self):
        if self._source is None:
            self._source = self.station_source if self.station_source in SOURCES else NEAREST
            if self._source == TYPED:
                self._typed = (self.station or "").strip().upper()
        return self._source

    def select_source(self, source):
        if source not in SOURCES:
            return
        if source == TYPED:
            # ENTER opens the keypad; the typed station applies on ENT.
            self._entry = ""
        else:
            self._entry = None
            self._source = source
            self._view = None
            self._scroll = 0
            self.refresh()
        self.update()

    def select_section(self, key):
        if key in model.SECTION_KEYS:
            self._section = key
            self._scroll = 0
            self.update()

    def scroll(self, step):
        self._scroll = max(0, self._scroll + step)
        self.update()

    # -- keypad ---------------------------------------------------------
    def entry_key(self, ch):
        if self._entry is not None and len(self._entry) < ENTRY_MAX:
            self._entry += ch
            self.update()

    def entry_backspace(self):
        if self._entry:
            self._entry = self._entry[:-1]
            self.update()

    def entry_clear(self):
        if self._entry is not None:
            self._entry = ""
            self.update()

    def entry_enter(self):
        text = (self._entry or "").strip().upper()
        self._entry = None
        if text:
            self._typed = text
            self._source = TYPED
            self._view = None
            self._scroll = 0
            self.refresh()
        self.update()

    # -- the worker -----------------------------------------------------
    def showEvent(self, event):
        super().showEvent(event)
        self.start()

    def hideEvent(self, event):
        super().hideEvent(event)
        self._timer.stop()

    def start(self):
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, name="weather-page",
                                            daemon=True)
            self._thread.start()
        self._timer.start()
        self._wake.set()

    def stop(self):
        self._stop.set()
        self._wake.set()
        self._timer.stop()

    def refresh(self):
        """Ask again now, rather than at the next period."""
        self._wake.set()

    def _run(self):
        while not self._stop.is_set():
            self._wake.clear()
            try:
                self.fetch_once()
            except Exception:
                # The worker must outlive anything a refresh can raise; the
                # page goes stale (WX-PAGE-014), it does not die.
                log.exception("weather page refresh failed")
            self._wake.wait(max(float(self.refresh_s or 30.0), 1.0))

    def fetch_once(self):
        """One refresh: resolve the station, ask for each of its forms and
        leave the snapshot.  Blocks; the worker calls it, and tests do."""
        source = self.source
        station, label = self.resolve_station(source)
        if station:
            results = [weather_client.request(f) for f in model.station_forms(station)]
            state = model.merge(station, results)
        else:
            state = model.PageState(status="", detail=label)
        with self._lock:
            self._seq += 1
            self._snap = (self._seq, source, station, label, state, time.monotonic())

    def resolve_station(self, source):
        """``(station, label)``: the station to ask for, or ``("", why)``."""
        if source == TYPED:
            return (self._typed, "") if self._typed else ("", "ENTER a station")
        if source == DESTINATION:
            return self._destination()
        return self._nearest()

    def _nearest(self):
        pos = _valid_position()
        if pos is None:
            return "", "NO POSITION"
        idx = self._waypoint_index()
        if idx is None:
            return "", "NO AIRPORT DATABASE"
        try:
            found = idx.nearest(pos[0], pos[1], types=frozenset({"airport"}), limit=1)
        except Exception:
            log.exception("weather page: nearest airport lookup failed")
            found = []
        if not found:
            return "", "NO AIRPORT NEARBY"
        return found[0][0].id, ""

    def _destination(self):
        try:
            if self._bridge is None:
                from pyefis.flightplan import fixbridge
                import pyavtools.fix as fix
                self._bridge = fixbridge.FixBridge(fix)
            plan = self._bridge.read_plan() if self._bridge.available else None
        except Exception:
            log.exception("weather page: flight plan read failed")
            plan = None
        if plan is None:
            return "", "NO FLIGHT PLAN"
        dest = model.destination(plan)
        if not dest:
            return "", "NO DESTINATION AIRPORT IN THE PLAN"
        return dest, ""

    def _waypoint_index(self):
        if self._index is None and self.nasr_db_path:
            from pyefis.flightplan.waypoints import WaypointIndex
            self._index = WaypointIndex(airports_db_path=self.nasr_db_path)
        if self._index is None or not self._index.wait_ready(30.0):
            return None
        return self._index

    def _poll(self):
        with self._lock:
            snap = self._snap
        if snap is not None and snap[0] != self._shown_seq:
            self._shown_seq = snap[0]
            self._view = snap
        # Repaint every tick too, so the stale rule (WX-PAGE-014) shows
        # without a new snapshot.
        self.update()

    def snapshot(self):
        """Take the worker's latest snapshot for painting (tests call it
        after fetch_once instead of waiting for the timer)."""
        self._poll()
        return self._view

    # -- painting -------------------------------------------------------
    def _font(self, px, bold=False):
        try:
            user = float(self.font_percent) if self.font_percent else 1.0
        except (TypeError, ValueError):
            user = 1.0
        f = QFont(self.font_family)
        f.setPixelSize(max(6, int(px * (user if user > 0 else 1.0))))
        f.setBold(bold)
        return f

    def _tap(self, rect, callback):
        self._taps.append((QRectF(rect), callback))

    def mousePressEvent(self, event):
        p = event.position()
        for rect, callback in reversed(self._taps):
            if rect.contains(p):
                callback()
                event.accept()
                return
        event.ignore()

    def wheelEvent(self, event):
        self.scroll(-1 if event.angleDelta().y() > 0 else 1)
        event.accept()

    def paintEvent(self, event):
        self._paint(self)

    def _paint(self, device):
        self._taps = []
        p = QPainter(device)
        try:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            w, h = float(self.width()), float(self.height())
            p.fillRect(QRectF(0, 0, w, h), QColor("black"))
            bar = max(22.0, h * 0.10)
            self._paint_header(p, w, bar)
            body = QRectF(4, bar * 2 + 4, w - 8, h - bar * 3 - 8)
            if self._entry is not None:
                self._paint_keypad(p, QRectF(0, bar, w, h - bar))
            else:
                self._paint_tabs(p, QRectF(0, bar, w, bar))
                self._paint_body(p, body)
                self._paint_footer(p, QRectF(0, h - bar, w, bar))
        finally:
            p.end()

    def _stale(self, view):
        if view is None:
            return False
        period = max(float(self.refresh_s or 30.0), 1.0)
        return time.monotonic() - view[5] > STALE_PERIODS * period

    def _paint_button(self, p, rect, text, selected, callback, px):
        p.setPen(SELECTED_COLOR if selected else FRAME_COLOR)
        p.drawRect(rect.adjusted(1, 1, -1, -1))
        p.setPen(SELECTED_COLOR if selected else LIVE_COLOR)
        font = self._font(px, bold=True)
        # A label wider than its key is drawn smaller, never clipped.
        while (QFontMetricsF(font).horizontalAdvance(text) > rect.width() - 4
               and font.pixelSize() > 6):
            font.setPixelSize(font.pixelSize() - 1)
        p.setFont(font)
        p.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)
        self._tap(rect, callback)

    def _paint_header(self, p, w, bar):
        px = bar * 0.45
        bw = min(w * 0.13, bar * 2.6)
        x = 0.0
        for src in SOURCES:
            selected = (self._entry is not None) if src == TYPED else (
                self._entry is None and self.source == src)
            self._paint_button(p, QRectF(x, 0, bw, bar), SOURCE_LABELS[src], selected,
                               lambda s=src: self.select_source(s), px)
            x += bw
        view = self._view
        if view is not None and view[1] == self.source:
            _seq, _src, station, label, state, _t = view
            title = station or label
            # A source other than FIS-B is named beside the station (WXNET2):
            # labelled, never locked out.
            if state.ok and state.source != weather_client.FISB:
                title = "%s  %s" % (title, weather_client.source_name(state.source))
            as_of = ("as of " + model._ddhhmm(state.gateway_now)) if state.gateway_now else ""
        else:
            title, as_of = "...", ""
        # The title and as-of share the space right of the buttons. On a
        # narrow page both are drawn smaller until they fit side by side,
        # never one over the other.
        left, gap = x + bar * 0.4, bar * 0.4
        scale = 1.0
        while scale > 0.3:
            t_font = self._font(px * 1.25 * scale, bold=True)
            a_font = self._font(px * scale)
            need = QFontMetricsF(t_font).horizontalAdvance(title)
            if as_of:
                need += gap + QFontMetricsF(a_font).horizontalAdvance(as_of)
            if need <= w - 6 - left:
                break
            scale -= 0.05
        p.setPen(LIVE_COLOR)
        p.setFont(t_font)
        p.drawText(QRectF(left, 0, w - left, bar),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, title)
        if as_of:
            p.setPen(OLD_COLOR if self._stale(view) else LIVE_COLOR)
            p.setFont(a_font)
            p.drawText(QRectF(0, 0, w - 6, bar),
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, as_of)

    def _state(self):
        view = self._view
        if view is None or view[1] != self.source:
            return None
        return view[4]

    def _paint_tabs(self, p, rect):
        state = self._state()
        keys = [k for k in model.SECTION_KEYS
                if k != "other" or (state is not None and state.sections["other"])]
        tw = rect.width() / len(keys)
        px = rect.height() * 0.38
        labels = {k: lab for k, lab, _t in model.SECTIONS}
        for n, k in enumerate(keys):
            r = QRectF(rect.x() + n * tw, rect.y(), tw, rect.height())
            count = len(state.sections[k]) if state is not None and state.ok else 0
            text = labels[k] + (" %d" % count if count else "")
            self._paint_button(p, r, text, k == self._section,
                               lambda s=k: self.select_section(s), px)

    def _paint_body(self, p, rect):
        view = self._view
        state = self._state()
        px = max(9.0, rect.height() * 0.055)
        if state is None:
            self._paint_lines(p, rect, [("Asking the gateway...", LIVE_COLOR, False)], px)
            return
        if not state.station:
            self._paint_lines(p, rect, [(state.detail, ALERT_COLOR, True)], px * 1.3)
            return
        if not state.ok:
            head, why = model.status_text(state.status)
            self._paint_lines(p, rect, [(head, ALERT_COLOR, True), (why, LIVE_COLOR, False)],
                              px * 1.3)
            return
        stale = self._stale(view)
        title = dict((k, t) for k, _l, t in model.SECTIONS)[self._section]
        products = state.sections[self._section]
        lines = []
        for prod in products[self._scroll:]:
            old = stale or model.drawn_old(prod.get("state"))
            colour = OLD_COLOR if old else LIVE_COLOR
            head = "%s  %s  %s" % (prod.get("kind") or "?", model.time_text(prod),
                                   prod.get("state") or "no state")
            lines.append((head, colour, True))
            for text_line in (prod.get("text") or "").split("\n"):
                lines.append((text_line, colour, False))
            lines.append(("", colour, False))
        if state.has_area:
            # The gateway lists every stationless product it holds, for any
            # station, unfiltered by location: say so above them (WX-PAGE-011).
            note = model.AREA_NOTE.get(self._section)
            if note and self._scroll == 0:
                lines.insert(0, (note, ALERT_COLOR, False))
            if not products:
                lines.append(("No %s received" % title if note else
                              "No %s received for %s" % (title, state.station),
                              LIVE_COLOR, False))
        else:
            # An older gateway sends no stationless products, so those
            # sections are not available, never "none received".
            note = model.STATIONLESS.get(self._section)
            if not products and self._section != "advisory":
                lines.append(("No %s received for %s" % (title, state.station),
                              LIVE_COLOR, False))
            if note and self._scroll >= max(len(products) - 1, 0):
                lines.append((note, ALERT_COLOR, False))
        if state.lost:
            # Annunciate, never restrict: the stored products stay listed,
            # each with its own age (WX-PAGE-010).
            lines.insert(0, (lost_text(state), ALERT_COLOR, True))
        if stale:
            lines.insert(0, ("NOT UPDATED: last answer %s" % model._ddhhmm(state.gateway_now),
                             ALERT_COLOR, True))
        self._paint_lines(p, rect, lines, px)

    def _paint_lines(self, p, rect, lines, px):
        """Draw (text, colour, bold) lines from the top of rect, wrapping at
        its width, until it is full.  Text is drawn as sent; wrapping only
        breaks a line, it never changes a character (WX-PAGE-006)."""
        y = rect.y()
        for text, colour, bold in lines:
            font = self._font(px, bold)
            fm = QFontMetricsF(font)
            p.setFont(font)
            p.setPen(colour)
            for piece in _wrap(text, fm, rect.width()):
                if y + fm.height() > rect.bottom():
                    return
                p.drawText(QRectF(rect.x(), y, rect.width(), fm.height()),
                           Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, piece)
                y += fm.height()

    def _paint_footer(self, p, rect):
        state = self._state()
        px = rect.height() * 0.4
        if state is None or not state.station:
            text, colour = "", LIVE_COLOR
        elif self._stale(self._view):
            text, colour = "NOT UPDATED", ALERT_COLOR
        elif not state.ok:
            text, colour = model.status_text(state.status)[0], ALERT_COLOR
        elif state.lost:
            text, colour = lost_text(state), ALERT_COLOR
        elif not state.reception_reported:
            # An older gateway: reception is not reported (WX-PAGE-010).
            text, colour = ("%s reception: not available"
                            % weather_client.source_name(state.source)), LIVE_COLOR
        else:
            text, colour = weather_client.source_name(state.source), LIVE_COLOR
        p.setPen(colour)
        p.setFont(self._font(px, bold=True))
        p.drawText(rect.adjusted(6, 0, 0, 0),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text)
        bw = min(rect.width() * 0.14, rect.height() * 2.6)
        up = QRectF(rect.right() - 2 * bw, rect.y(), bw, rect.height())
        dn = QRectF(rect.right() - bw, rect.y(), bw, rect.height())
        self._paint_button(p, up, "UP", False, lambda: self.scroll(-1), px)
        self._paint_button(p, dn, "DN", False, lambda: self.scroll(1), px)

    def _paint_keypad(self, p, rect):
        rows = len(KEYPAD_ROWS) + 2
        rh = rect.height() / rows
        px = rh * 0.42
        p.setPen(LIVE_COLOR)
        p.setFont(self._font(px * 1.2, bold=True))
        p.drawText(QRectF(rect.x() + 6, rect.y(), rect.width(), rh),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                   "Station: " + (self._entry or "") + "_")
        cols = max(len(r) for r in KEYPAD_ROWS)
        kw = rect.width() / cols
        for n, row in enumerate(KEYPAD_ROWS):
            y = rect.y() + (n + 1) * rh
            for m, ch in enumerate(row):
                self._paint_button(p, QRectF(rect.x() + m * kw, y, kw, rh), ch, False,
                                   lambda c=ch: self.entry_key(c), px)
        y = rect.y() + (rows - 1) * rh
        cw = rect.width() / 4
        for m, (text, cb) in enumerate((("BKSP", self.entry_backspace),
                                        ("CLR", self.entry_clear),
                                        ("CANCEL", self._entry_cancel),
                                        ("ENT", self.entry_enter))):
            self._paint_button(p, QRectF(rect.x() + m * cw, y, cw, rh), text, False, cb, px)

    def _entry_cancel(self):
        self._entry = None
        self.update()


def lost_text(state):
    """The lost-source annunciation, with the gateway's last uplink or fetch
    time (WX-PAGE-010): "NO FIS-B: last uplink ..." for FIS-B, "NO NET WX:
    last fetch ..." for the internet source (WXNET2)."""
    banner, event = weather_client.lost_words(state.source)
    last = state.last_received
    if not last:
        return "%s: no %s since the gateway started" % (banner, event)
    return "%s: last %s %s" % (banner, event, model._ddhhmm(last))


def _valid_position():
    """``(lat, lon)``, or None when LAT/LONG is missing, failed, old or bad:
    bad is not current either (INS5, IFLAG10)."""
    try:
        import pyavtools.fix as fix
        items = fix.db.get_item("LAT"), fix.db.get_item("LONG")
    except (KeyError, AttributeError):
        return None
    if any(it.fail or it.old or it.bad for it in items):
        return None
    return items[0].value, items[1].value


def _wrap(text, fm, width):
    """Break text into pieces no wider than width, at spaces where it can.
    The pieces joined with the spaces they broke at give the text back."""
    if not text:
        return [""]
    out, line = [], ""
    for word in text.split(" "):
        cand = word if not line else line + " " + word
        if fm.horizontalAdvance(cand) <= width or not line:
            line = cand
        else:
            out.append(line)
            line = word
        # A word wider than the page is cut where it must be.
        while fm.horizontalAdvance(line) > width and len(line) > 1:
            cut = len(line)
            while cut > 1 and fm.horizontalAdvance(line[:cut]) > width:
                cut -= 1
            out.append(line[:cut])
            line = line[cut:]
    out.append(line)
    return out
