#  SPDX-License-Identifier: GPL-2.0-or-later
"""The `leg_line` instrument (GOMISS4, billmallard/pyEfis#1157): one line,
meant to sit under the PFD's mode strip, that says the leg being flown, what
ends it, and what comes next.

    RIGHT TURN DIRECT BOYVA      then HOLD AT BOYVA, RIGHT TURNS, 4600 FT
    TO RW09                      MISSED: 096° TO 2000 FT > RIGHT TURN DIRECT BOYVA > HOLD, 4600 FT
    STRAIGHT AHEAD 096°          MISSED: 096° TO 2000 FT > RIGHT TURN DIRECT BOYVA > HOLD, 4600 FT

The leg (active colour, bold) is on the left; what comes next (text colour)
after it. On the approach, until the missed is flown, what comes next is the
missed approach in one line, so it is read on final rather than found at the
MAP. The words are ``wording.py``'s, one row per path terminator, and the
table is ``docs/leg_line_widget_spec.md``.

Reads, never writes: the route on the bus through ``flightplan.fixbridge``
(the slot block, read again only when ``FixBridge.route_key`` moves), the
engine's ``FPLSTATE``, ``FPLACTLEG``, ``FPLSUSPMAP``, ``FPLCRS``,
``WPNAME`` and ``FPLPHASE``, ``FPLTURN`` for the turn a DF or a heading leg
is being opened with, and ``FPLMSG`` for the engine's verdict that a heading
will not meet its course (MISSHDG2). Nothing the engine decides is worked out
here (roadmap section 9).

Quality (GOMISS1 hazard GM-1): the line greys when any key or slot its words
came from is old or bad, and reads a red ``XXX`` when one has failed. While
``FPLLDSEQ`` differs from ``FPLSEQ`` the slots on the bus are a route the
engine refused, not the one it flies, so the line is blank. A gateway with
no flight plan keys leaves it blank, never failing the screen build.
"""

import logging

from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen
from PyQt6.QtWidgets import QWidget

from pyavtools import fix
from pyefis.common import non_finite
from pyefis.flightplan import fixbridge
from pyefis.instruments.helpers.bugs import BugBinding
from pyefis.instruments.leg_line import wording
from pyefis.screens import color_tokens

logger = logging.getLogger(__name__)

FAIL_TEXT = "XXX"
# Colour tokens (pyefis.screens.color_tokens): grey for old or bad, red for
# failed, the panel ground behind the text.
_GREY = QColor.fromString(color_tokens.default_value("ink.muted"))
_FAIL = QColor.fromString(color_tokens.default_value("state.warning"))
_GROUND = QColor.fromString(color_tokens.default_value("surface.base"))

# Engine keys whose writes can change the line. The engine rewrites every
# output each cycle, so the bridge's listener sees many more.
_WATCH = frozenset({"FPLSEQ", "FPLLDSEQ", "FPLSTATE", "FPLACTLEG", "FPLSUSPMAP",
                    "FPLCRS", "WPNAME", "FPLPHASE"})
# Keys whose flags can change the line: a flag change is not a write.
_FLAG_KEYS = ("FPLSTATE", "FPLACTLEG", "FPLSUSPMAP", "FPLCRS", "WPNAME", "FPLTURN",
              "FPLMSG")
# Keys the bridge's engine read does not carry: read, and repainted on a
# value change, through their own bindings.
_BOUND_KEYS = ("FPLTURN", "FPLMSG")

# The text is sized from the line's height. Live content wider than the box
# shrinks it, but not below this share of that size: past it, what comes
# next is cut short. So the size moves only when a line is too long, and
# never by more than this.
_MIN_SHRINK = 0.7


class LegLine(QWidget):
    def __init__(self, parent=None, font_family="DejaVu Sans Condensed",
                 font_percent=None):
        super(LegLine, self).__init__(parent)
        self.font_family = font_family
        self.font_percent = font_percent
        # Panel options (InstrumentSpec Props in screenbuilder_factory).
        self.show_next = True
        self.active_color = color_tokens.default_value("nav.course")
        self.text_color = color_tokens.default_value("ink.primary")

        self._route = None
        self._route_key = None
        self._bridge = None
        try:
            bridge = fixbridge.FixBridge(fix)
        except Exception:
            logger.warning("leg_line: the flight plan keys could not be read; "
                           "the line stays blank", exc_info=True)
            bridge = None
        if bridge is not None and bridge.available:
            self._bridge = bridge
            bridge.add_listener(self._written, keyed=True)
        else:
            logger.warning("leg_line: the gateway has no flight plan keys; the "
                           "line stays blank")
        self._items = {}
        self._bindings = []
        for key in _FLAG_KEYS:
            binding = BugBinding(key, self, warn=False)
            if binding.item is None:
                continue
            self._items[key] = binding.item
            self._bindings.append(binding)
            binding.qualityChanged.connect(self._changed)
            if key in _BOUND_KEYS:
                binding.item.valueChanged[binding.item.dtype].connect(self._changed)

    @property
    def available(self):
        return self._bridge is not None

    def _written(self, key):
        if key in _WATCH:
            self.update()

    def _changed(self, *_):
        self.update()

    # -- model ------------------------------------------------------------
    def _current_route(self):
        key = self._bridge.route_key()
        if key != self._route_key:
            self._route_key = key
            self._route = self._bridge.read_route()
        return self._route

    def model(self, form=wording.LONG):
        """``(line, state)``: the ``wording.Line`` to draw and how to draw
        it, ``"ok"``, ``"stale"`` (grey) or ``"fail"`` (a red XXX).
        Factored out of paintEvent so tests can assert what is drawn
        without scraping pixels."""
        if self._bridge is None:
            return wording.Line(), "ok"
        engine = self._bridge.read_engine() or {}
        values = {k: v.value for k, v in engine.items()}
        flags = {k: (v.old, v.bad, v.fail or non_finite(v.value))
                 for k, v in engine.items()}
        for key in _BOUND_KEYS:
            item = self._items.get(key)
            if item is not None:
                values[key] = item.value
                flags[key] = (item.old, item.bad, item.fail)
        for key in ("FPLSTATE", "FPLACTLEG"):
            if flags.get(key, (False, False, False))[2]:
                return wording.Line(FAIL_TEXT, "", (key,)), "fail"

        route = self._current_route()
        loaded = values.get("FPLLDSEQ")
        if route is not None and loaded is not None and int(loaded) != route.seq:
            return wording.Line(), "ok"
        line = wording.line(route, values, form)
        if not line.now:
            return line, "ok"

        quality = [flags.get(k, (False, False, False)) for k in line.keys]
        for n in line.slots:
            q = self._bridge.slot_quality(n)
            if q is not None:
                quality.append((q.old, q.bad, q.fail))
        if any(fail for _, _, fail in quality):
            return wording.Line(FAIL_TEXT, "", line.keys, line.slots), "fail"
        if any(old or bad for old, bad, _ in quality):
            return line, "stale"
        return line, "ok"

    # -- paint ------------------------------------------------------------
    def _font(self, px, bold):
        font = QFont(self.font_family)
        font.setPixelSize(max(1, int(px)))
        font.setBold(bold)
        return font

    def _width(self, device, px, now, then):
        """The drawn width of *now* and *then* at *px*, and *now*'s own."""
        now_w = QFontMetricsF(self._font(px, True), device).horizontalAdvance(now)
        if not then:
            return now_w, now_w
        fm = QFontMetricsF(self._font(px, False), device)
        return now_w + fm.horizontalAdvance("   ") + fm.horizontalAdvance(then), now_w

    def _shrink(self, device, px, avail, now, then):
        """The largest size at or under *px* that fits, by the ratio and then
        1 px steps (text width is close to linear in size, not exactly)."""
        for _ in range(50):
            total, _ = self._width(device, px, now, then)
            if total <= avail or px <= 4.0:
                return px
            px = max(4.0, min(px - 1.0, px * avail / total))
        return px

    def layout(self, device, w, h):
        """``(px, now, then, state)`` as drawn in a *w* x *h* box, the first
        of these that fits: the long words at the line's size, or made
        smaller down to ``_MIN_SHRINK`` of it; the short words (``R``/``L``)
        the same way; the short words at ``_MIN_SHRINK`` with what comes
        next cut short by an ellipsis. So RIGHT and LEFT are spelled out
        wherever they fit at a readable size. The leg being flown is never
        cut: past every step its text alone is shrunk."""
        margin = h * 0.15
        avail = max(1.0, w - 2 * margin)
        scale = self.font_percent if self.font_percent else 1.0
        px = max(1.0, h * 0.6 * scale)

        forms = []
        for form in (wording.LONG, wording.SHORT):
            line, state = self.model(form)
            forms.append((line.now, line.then if self.show_next else "", state))
        for now, then, state in forms:
            fitted = self._shrink(device, px, avail, now, then)
            if fitted >= px * _MIN_SHRINK:
                return fitted, now, then, state
        now, then, state = forms[1]
        px = px * _MIN_SHRINK
        now_w = self._width(device, px, now, "")[0]
        if now_w > avail:
            return self._shrink(device, px, avail, now, ""), now, "", state
        fm = QFontMetricsF(self._font(px, False), device)
        room = avail - now_w - fm.horizontalAdvance("   ")
        then = fm.elidedText(then, Qt.TextElideMode.ElideRight, room) if room > 0 else ""
        return px, now, then, state

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        p.fillRect(self.rect(), _GROUND)
        w, h = float(self.width()), float(self.height())
        px, now, then, state = self.layout(p.device(), w, h)
        if now:
            if state == "fail":
                now_color = then_color = _FAIL
            elif state == "stale":
                now_color = then_color = _GREY
            else:
                now_color = QColor.fromString(self.active_color)
                then_color = QColor.fromString(self.text_color)
            x = h * 0.15
            bold = self._font(px, True)
            p.setFont(bold)
            p.setPen(QPen(now_color))
            now_w = QFontMetricsF(bold, p.device()).horizontalAdvance(now)
            align = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
            p.drawText(QRectF(x, 0.0, now_w + 1.0, h), align, now)
            if then:
                regular = self._font(px, False)
                fm = QFontMetricsF(regular, p.device())
                x += now_w + fm.horizontalAdvance("   ")
                p.setFont(regular)
                p.setPen(QPen(then_color))
                p.drawText(QRectF(x, 0.0, fm.horizontalAdvance(then) + 1.0, h), align, then)
        p.end()
