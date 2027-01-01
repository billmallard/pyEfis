#  Copyright (c) 2026 Bill Mallard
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

"""The ``xpdr`` instrument (XPDR3, pyEfis #919): the transponder's control
head on the glass, the twin of the Tessera XPDR page.

It reads only the transponder contract, fix-gateway
``database/transponder.yaml`` (``doc/transponder_keys.md``):

- ``XPDRCODE``: the code the transponder is set to, four digits 0-7;
- ``XPDRMODE``: ``0`` OFF, ``1`` STBY, ``2`` ON, ``3`` ALT, ``4`` GND,
  ``5`` TEST;
- ``XPDRREPLY`` and ``XPDRIDENT``: the reply light and the IDENT period;
- ``XPDRALT``: the pressure altitude the box reports. Never ``PALT`` in its
  place (14 CFR 91.217): with no writer the key goes old and nothing shows;
- ``XPDRADSB`` and ``XPDRFLTID``: ADS-B Out transmitting and the flight ID,
  where the box reports them;
- ``XPDRSPECIAL``: which special series the code is in (``compute``'s
  ``xpdr_special``; ``1`` 7500, ``2`` 7600-7677, ``3`` 7700-7776, ``4``
  7777). The head annunciates it and never works it out from the code
  (roadmap section 9, governing rule).

It writes only ``XPDRCMD``, ``"<seq> VERB [arg]"``: ``CODE dddd``, ``VFR``,
``MODE STBY|ON|ALT|OFF`` and ``IDENT``.

**The transponder reports, the pilot asks** (spec section 4.1). Every code,
mode and lamp is the transponder's report. A code being entered is the
head's own edit state, never a key (spec section 5.2):

- Touch the code and a 0-7 keypad replaces the keys. Until the fourth digit
  nothing is sent; on the fourth, ``CODE dddd`` is sent once, so a routine
  change never passes through 7500, 7600 or 7700 (AIM 4-1-20.e.1). CLR and
  BKSP edit the pending digits; on an empty entry either closes the keypad.
- The knob: the outer ring picks a digit, the inner knob changes it 0-7, the
  push sends. With no outer ring the push steps to the next digit and sends
  on the last.
- A sent code stays up, in the edit colour, until the transponder reports it
  or :data:`SETTLE_S` pass; then the report shows, so a refused code shows
  the old one again.
- 10 s with no digit (:data:`ENTRY_TIMEOUT_S`, a head setting with no FAA
  source), a touch elsewhere, or leaving the page drops a pending code.

IDENT sends one ``IDENT`` per press and lights from ``XPDRIDENT``; presses
are not limited (AIM 4-1-20.d). The mode keys send an absolute ``MODE`` and
light from ``XPDRMODE``. No code is refused: 7500, 7600 and 7700 are entered
like any other and annunciated from ``XPDRSPECIAL``.

Data quality, per the IFLAG reference (``docs/instrument_flag_inventory.md``)
and ``com_radio``'s looks: a code that is failed, old or missing is a red
``XXXX``, a bad one amber. The special word shows only from a fresh
``XPDRSPECIAL``; a failed, old, bad or missing one draws the annunciator's
stale tile, so a stale code reads neither as an emergency nor as none. The
mode is a red ``XXX`` when failed, old or missing; its keys and the IDENT key
then light none and draw a dashed outline. Lamps follow ``com_radio``'s
``lamp_state``. The altitude and flight ID are blank unless fresh.
"""

import logging
import time

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen
from PyQt6.QtWidgets import QWidget

from pyavtools import fix
from pyefis.common import non_finite
from pyefis.instruments import edit_focus, helpers
from pyefis.instruments.gauges import radio_tuning
from pyefis.instruments.helpers import bugs
from pyefis.instruments.radio import LAMP_OFF, LAMP_ON, LAMP_STALE

logger = logging.getLogger(__name__)

#: The keys read.
CODE = "XPDRCODE"
MODE = "XPDRMODE"
REPLY = "XPDRREPLY"
IDENT = "XPDRIDENT"
ALTITUDE = "XPDRALT"
ADSB = "XPDRADSB"
FLIGHT_ID = "XPDRFLTID"
SPECIAL = "XPDRSPECIAL"
READ_KEYS = (CODE, MODE, REPLY, IDENT, ALTITUDE, ADSB, FLIGHT_ID, SPECIAL)
#: Keys a box may not report; their absence is quiet.
QUIET_KEYS = (ALTITUDE, ADSB, FLIGHT_ID)
#: The one key written.
COMMAND = "XPDRCMD"

#: XPDRMODE's numbers (doc/transponder_keys.md).
MODES = {0: "OFF", 1: "STBY", 2: "ON", 3: "ALT", 4: "GND", 5: "TEST"}
#: The mode keys, left to right, as the Tessera page's keys 5-8.
MODE_KEYS = ("STBY", "ON", "ALT", "OFF")

#: XPDRSPECIAL's series to the word under the code, and whether it takes the
#: warning colour (True) or the caution colour (7777, reserved).
SPECIAL_WORDS = {1: ("HIJACK", True), 2: ("RADIO", True), 3: ("EMERG", True),
                 4: ("RESERVED", False)}

#: A sent code stays up until reported or this many seconds pass (the
#: adapter's settle time, spec sections 5.2 and 6).
SETTLE_S = 2.0
#: A pending code with no digit for this long is dropped (spec section 5.2;
#: a head setting, no FAA figure).
ENTRY_TIMEOUT_S = 10.0

FAIL_TEXT = "XXXX"
MODE_FAIL_TEXT = "XXX"
CODE_MASK = "0000"
DIGITS = 4

#: Keypad keys, two rows of five.
CLEAR = "CLR"
BACKSPACE = "BKSP"
KEYPAD_ROWS = (("0", "1", "2", "3", "4"), ("5", "6", "7", CLEAR, BACKSPACE))
#: The keys at rest, two rows: IDENT and VFR, then the modes.
KEY_ROWS = (("IDENT", "VFR"), MODE_KEYS)


def code_text(value):
    """A reported code as four digits 0-7, or None when it is not one."""
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    text = "%04d" % number
    if number < 0 or len(text) != DIGITS or any(c > "7" for c in text):
        return None
    return text


class CodeEntry:
    """The head's own edit state for a code: never on the bus.

    Touch typing appends digits; the fourth completes the code. The knob
    edits all four digits in place, seeded from the report, with a cursor.
    :meth:`take_sent` hands the completed code to the caller once."""

    def __init__(self):
        self.digits = []
        self.cursor = None     # the knob's digit; None while touch typing
        self.last = None       # time of the last digit
        self.sent = None       # the code last sent, until reported or settled
        self.sent_at = None
        self._ready = None

    def editing(self):
        return bool(self.digits) or self.cursor is not None

    def drop(self):
        self.digits = []
        self.cursor = None
        self.last = None

    def _complete(self, now):
        code = "".join(str(d) for d in self.digits)
        self.drop()
        self.sent = code
        self.sent_at = now
        self._ready = code
        return code

    def take_sent(self):
        """The code completed since the last call, or None."""
        code, self._ready = self._ready, None
        return code

    def type_digit(self, digit, now):
        """A keypad digit. Returns the code when this digit completes it."""
        if self.cursor is not None:
            self.drop()
        self.digits.append(int(digit) % 8)
        self.last = now
        if len(self.digits) == DIGITS:
            return self._complete(now)
        return None

    def clear(self, now):
        """CLR: drop the digits. Returns False when there were none."""
        had = self.editing()
        self.drop()
        if had:
            self.last = now
        return had

    def backspace(self, now):
        """BKSP: drop the last typed digit. Returns False when there were
        none (a knob edit is dropped whole)."""
        if self.cursor is not None:
            self.drop()
            self.last = now
            return True
        if not self.digits:
            return False
        self.digits.pop()
        self.last = now
        return True

    def _seed(self, report, now):
        if self.cursor is None:
            text = code_text(report) if report is not None else None
            self.digits = [int(c) for c in (text or "0000")]
            self.cursor = 0
        self.last = now

    def knob(self, now, report, inner=0, outer=0):
        """The knob: the outer ring moves the cursor (wrapping), the inner
        knob steps the digit under it 0-7 (wrapping). The first turn seeds
        all four digits from ``report`` (or 0000 with none usable)."""
        self._seed(report, now)
        if outer:
            self.cursor = (self.cursor + outer) % DIGITS
        if inner:
            self.digits[self.cursor] = (self.digits[self.cursor] + inner) % 8

    def push(self, now, step=False):
        """The push. With ``step`` (no outer ring) it moves to the next
        digit and sends on the last; otherwise it sends. Returns the code
        when it sends, None otherwise (also when nothing is being edited)."""
        if self.cursor is None:
            return None
        if step and self.cursor < DIGITS - 1:
            self.cursor += 1
            self.last = now
            return None
        return self._complete(now)

    def expire(self, now, idle=False):
        """Drop an entry with no digit for ENTRY_TIMEOUT_S. ``idle`` counts
        an open keypad or a held knob with no digit yet as an entry. True
        when it timed out."""
        if (self.editing() or idle) and self.last is not None \
                and now - self.last >= ENTRY_TIMEOUT_S:
            self.drop()
            return True
        return False

    def shown(self, now, report_text):
        """What the code readout shows from this state: ``(text, cursor)``
        while editing or while a sent code waits for its report, else None
        (show the report). A sent code yields as soon as the report matches,
        or after SETTLE_S."""
        if self.editing():
            if self.cursor is not None:
                return "".join(str(d) for d in self.digits), self.cursor
            text = "".join(str(d) for d in self.digits)
            return text + "-" * (DIGITS - len(text)), None
        if self.sent is not None:
            if report_text == self.sent or now - self.sent_at >= SETTLE_S:
                self.sent = self.sent_at = None
            else:
                return self.sent, None
        return None

    def next_wake(self, now, idle=False):
        """Seconds until the display or the entry next changes on its own,
        or None."""
        waits = []
        if (self.editing() or idle) and self.last is not None:
            waits.append(self.last + ENTRY_TIMEOUT_S - now)
        if self.sent is not None:
            waits.append(self.sent_at + SETTLE_S - now)
        waits = [w for w in waits if w > 0]
        return min(waits) if waits else None


class Transponder(QWidget):
    #: The instrument type, in log lines.
    TYPE = "xpdr"
    #: TOUCHADJ1: no finger drag on the code. Its touch path is its own
    #: keypad, and a touch on the focused code closes the entry.
    touch_adjust = False

    def __init__(self, parent=None, font_family="DejaVu Sans Condensed",
                 font_percent=None):
        super().__init__(parent)
        self.font_family = font_family
        self.font_percent = font_percent
        # Panel options (InstrumentSpec Props in screenbuilder_factory).
        self.touch_edit = True
        self.show_altitude = True
        self.show_adsb = True
        self.show_flight_id = True
        self.active_color = "#ffffff"
        self.edit_color = "#00ffff"
        self.lamp_color = "#00ff00"
        self.label_color = "#aaaaaa"
        self.caution_color = "#ffaa00"
        self.warning_color = "#ff0000"
        self.key_color = "#101418"
        self.line_color = "#ffffff"
        self.bg_color = "#000000"

        self.highlighted = False
        self.focused = False
        self.keypad_open = False
        self.entry = CodeEntry()
        self._clock = time.monotonic
        self._bindings = {}
        self._cmd_item = None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._tick)
        self._fonts = {}
        self._bind()

    def _font_scale(self):
        try:
            return float(self.font_percent) if self.font_percent else 1.0
        except (TypeError, ValueError):
            return 1.0

    # --- FIX plumbing ----------------------------------------------------

    def _bind(self):
        for base in READ_KEYS:
            b = bugs.BugBinding(base, self, warn=base not in QUIET_KEYS)
            b.changed.connect(self.update)
            self._bindings[base] = b
        try:
            self._cmd_item = fix.db.get_item(COMMAND)
        except KeyError:
            logger.warning("%s: FIX key %s not defined by the gateway",
                           self.TYPE, COMMAND)
            self._cmd_item = None

    def binding(self, base):
        return self._bindings[base]

    def _fresh(self, base):
        """The item when fresh (not failed, old, bad or missing), else None."""
        item = self._bindings[base].item
        if item is None or item.fail or item.old or item.bad:
            return None
        return item

    # --- what is drawn ---------------------------------------------------

    def _report_text(self):
        """The reported code's four digits, or None when failed, old,
        missing or not a code."""
        item = self._bindings[CODE].item
        if item is None or item.fail or item.old:
            return None
        return code_text(item.value)

    def special(self):
        """XPDRSPECIAL's series 0-4 when fresh, else None (stale)."""
        item = self._fresh(SPECIAL)
        if item is None:
            return None
        try:
            value = int(item.value)
        except (TypeError, ValueError):
            return None
        return value if value in SPECIAL_WORDS or value == 0 else None

    def code_look(self):
        """``(text, colour, cursor)`` for the code readout: the pending or
        sent code in the edit colour, else the report (red XXXX when
        removed, amber when bad, the warning or caution colour for a fresh
        special series)."""
        report = self._report_text()
        shown = self.entry.shown(self._clock(), report)
        if shown is not None:
            text, cursor = shown
            return text, QColor(self.edit_color), cursor
        if report is None:
            return FAIL_TEXT, QColor(self.warning_color), None
        if self._bindings[CODE].item.bad:
            return report, QColor(self.caution_color), None
        series = self.special()
        if series in SPECIAL_WORDS:
            warn = SPECIAL_WORDS[series][1]
            return report, QColor(self.warning_color if warn
                                  else self.caution_color), None
        return report, QColor(self.active_color), None

    def special_look(self):
        """``(word, state)`` under the code: ``(word, LAMP_ON)`` for a fresh
        special series (drawn in the code's colour); ``("", None)`` for a
        fresh 0, nothing; ``("", LAMP_STALE)`` when XPDRSPECIAL is failed,
        old, bad or missing, never the last word and never "none"."""
        series = self.special()
        if series is None:
            return "", LAMP_STALE
        if series == 0:
            return "", None
        return SPECIAL_WORDS[series][0], LAMP_ON

    def mode(self):
        """The reported mode's name when fresh, else None."""
        item = self._fresh(MODE)
        if item is None:
            return None
        try:
            return MODES.get(int(item.value))
        except (TypeError, ValueError):
            return None

    def mode_look(self):
        """``(text, colour)``: the mode's name; red XXX when failed, old or
        missing; amber when bad."""
        item = self._bindings[MODE].item
        if item is None or item.fail or item.old:
            return MODE_FAIL_TEXT, QColor(self.warning_color)
        try:
            text = MODES[int(item.value)]
        except (TypeError, ValueError, KeyError):
            return MODE_FAIL_TEXT, QColor(self.warning_color)
        return text, QColor(self.caution_color if item.bad
                            else self.active_color)

    def lamp_state(self, base):
        """LAMP_ON or LAMP_OFF from the report; LAMP_STALE when the key is
        failed, old, bad or missing (com_radio's rule)."""
        item = self._fresh(base)
        if item is None:
            return LAMP_STALE
        return LAMP_ON if item.value else LAMP_OFF

    def key_state(self, name):
        """How a key at rest lights: LAMP_ON when the report says so (IDENT
        from XPDRIDENT, a mode key from XPDRMODE), LAMP_OFF when it says
        not, LAMP_STALE when that report is not fresh. VFR lights never."""
        if name == "IDENT":
            return self.lamp_state(IDENT)
        if name in MODE_KEYS:
            if self._fresh(MODE) is None:
                return LAMP_STALE
            return LAMP_ON if self.mode() == name else LAMP_OFF
        return LAMP_OFF

    def altitude_text(self):
        """``(text, colour)``: the reported pressure altitude, labelled PA;
        blank unless fresh or bad (bad is amber). Never PALT."""
        item = self._bindings[ALTITUDE].item
        if (not self.show_altitude or item is None or item.fail or item.old
                or non_finite(item.value)):
            return "", None
        try:
            text = "PA %d" % int(round(float(item.value)))
        except (TypeError, ValueError):
            return "", None
        return text, QColor(self.caution_color if item.bad
                            else self.label_color)

    def flight_id_text(self):
        """``(text, colour)``: the reported flight ID; blank unless fresh or
        bad, or when empty."""
        item = self._bindings[FLIGHT_ID].item
        if not self.show_flight_id or item is None or item.fail or item.old:
            return "", None
        text = str(item.value or "").strip()
        if not text:
            return "", None
        return text, QColor(self.caution_color if item.bad
                            else self.label_color)

    def code_editable(self):
        """A touch or the knob can enter a code: the option is on and the
        gateway has XPDRCMD."""
        return bool(self.touch_edit) and self._cmd_item is not None

    # --- requests --------------------------------------------------------

    def command(self, verb):
        """``"<seq> VERB"`` to XPDRCMD. Returns True when written. Nothing
        on the glass changes here; the transponder's report does that."""
        item = self._cmd_item
        if item is None:
            logger.warning("%s: %s dropped, the gateway has no %s",
                           self.TYPE, verb, COMMAND)
            return False
        item.bad = False
        item.fail = False
        item.value = radio_tuning.command_line(item.value, verb)
        item.output_value()
        return True

    def ident(self):
        """One IDENT per press, never limited."""
        return self.command("IDENT")

    def vfr(self):
        return self.command("VFR")

    def set_mode(self, name):
        return self.command("MODE %s" % name)

    def _send_ready(self):
        code = self.entry.take_sent()
        if code is not None:
            self.command("CODE %s" % code)
        return code

    # --- the entry -------------------------------------------------------

    def open_keypad(self):
        """Touch on the code: open the keypad with an empty entry, and take
        the knob too when the screen has a controller."""
        if not self.code_editable():
            return False
        # Take the knob first: ending a knob-walk highlight on this
        # instrument closes the entry (enc_highlight(False)).
        ctl = self._encoder_controller()
        if ctl is not None and not self.focused:
            ctl.touch_focus(self)
        self.entry.drop()
        self.keypad_open = True
        self.entry.last = self._clock()
        self._tick()
        return True

    def close_entry(self):
        """Drop a pending code and close the keypad; a sent code still
        waits for its report."""
        self.entry.drop()
        self.keypad_open = False
        self.update()

    def _finish(self):
        """After a send or a dismissal: close the entry and let go of the
        knob."""
        self.close_entry()
        if self.focused:
            ctl = self._encoder_controller()
            if ctl is not None:
                ctl.release_focus()
        self._tick()

    def press_keypad(self, label):
        """A keypad key. A fourth digit sends the code and closes."""
        now = self._clock()
        if label == CLEAR:
            if not self.entry.clear(now):
                self._finish()
                return
        elif label == BACKSPACE:
            if not self.entry.backspace(now):
                self._finish()
                return
        else:
            self.entry.type_digit(int(label), now)
            if self._send_ready() is not None:
                self._finish()
                return
        self._tick()

    def press_key(self, label):
        """A key at rest."""
        if label == "IDENT":
            self.ident()
        elif label == "VFR":
            self.vfr()
        elif label in MODE_KEYS:
            self.set_mode(label)

    def _tick(self):
        """Drop an idle entry (an open keypad or a held knob with no digit
        counts), repaint, and wake for the next change."""
        now = self._clock()
        idle = self.keypad_open or self.focused
        if self.entry.expire(now, idle=idle):
            self._finish()
            return
        self.update()
        wait = self.entry.next_wake(now, idle=idle)
        if wait is not None:
            self._timer.start(int(wait * 1000) + 1)

    def hideEvent(self, event):
        # Leaving the page drops a pending code.
        self.close_entry()
        super().hideEvent(event)

    # --- geometry --------------------------------------------------------

    def _layout(self):
        """``(header, code, word, side, keys)``: the label and lamps row,
        the code box, the special word under it, the column at its right
        (mode, altitude, flight ID), and the two key rows."""
        w, h = float(self.width()), float(self.height())
        pad = max(2.0, min(w, h) * 0.03)
        inner = QRectF(pad, pad, w - 2 * pad, h - 2 * pad)
        header = QRectF(inner.left(), inner.top(), inner.width(),
                        inner.height() * 0.14)
        mid_top = header.bottom() + pad
        mid_h = inner.height() * 0.44
        code_w = inner.width() * 0.56
        code = QRectF(inner.left(), mid_top, code_w, mid_h * 0.72)
        word = QRectF(inner.left(), code.bottom(), code_w, mid_h * 0.28)
        side = QRectF(code.right() + pad, mid_top,
                      inner.right() - code.right() - pad, mid_h)
        keys_top = mid_top + mid_h + pad
        keys = QRectF(inner.left(), keys_top, inner.width(),
                      inner.bottom() - keys_top)
        return header, code, word, side, keys

    def code_rect(self):
        """The code's box: the touch target and the edit ring."""
        return self._layout()[1]

    def key_rects(self):
        """Every key showing now, as ``(label, rect)``: the keypad while it
        is open, else IDENT, VFR and the mode keys."""
        keys = self._layout()[4]
        rows = KEYPAD_ROWS if self.keypad_open else KEY_ROWS
        gap = max(2.0, keys.height() * 0.06)
        row_h = (keys.height() - gap) / 2.0
        out = []
        for i, row in enumerate(rows):
            top = keys.top() + i * (row_h + gap)
            cell_w = (keys.width() - gap * (len(row) - 1)) / len(row)
            for j, label in enumerate(row):
                out.append((label, QRectF(keys.left() + j * (cell_w + gap),
                                          top, cell_w, row_h)))
        return out

    def resizeEvent(self, event):
        self._fonts = {}
        super().resizeEvent(event)

    def _font(self, rect, mask, scale=1.0, bold=False):
        k = (round(rect.width()), round(rect.height()), mask, scale)
        pt = self._fonts.get(k)
        if pt is None:
            pt = helpers.fit_to_mask(max(1.0, rect.width() * scale),
                                     max(1.0, rect.height() * 0.8 * scale),
                                     mask, self.font_family)
            self._fonts[k] = pt
        f = QFont(self.font_family)
        f.setPointSizeF(max(1.0, pt * self._font_scale()))
        f.setBold(bold)
        return f

    # --- painting --------------------------------------------------------

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor(self.bg_color))
        header, code, word, side, _ = self._layout()
        self._paint_header(p, header)
        self._paint_code(p, code)
        self._paint_word(p, word)
        self._paint_side(p, side)
        for label, r in self.key_rects():
            self._paint_key(p, r, label)
        p.end()

    def _paint_header(self, p, r):
        lamps = [(REPLY, "REPLY")]
        if self.show_adsb:
            lamps.append((ADSB, "ADS-B"))
        lamp_w = min(r.height() * 3.2, r.width() * 0.26)
        gap = r.height() * 0.3
        x = r.right()
        for base, name in reversed(lamps):
            x -= lamp_w
            self._paint_lamp(p, QRectF(x, r.top() + r.height() * 0.08,
                                       lamp_w, r.height() * 0.84),
                             self.lamp_state(base), name)
            x -= gap
        label_r = QRectF(r.left(), r.top(), max(1.0, x - r.left()), r.height())
        p.setFont(self._font(QRectF(label_r.left(), label_r.top(),
                                    min(label_r.width(), r.width() * 0.3),
                                    r.height()), "XPDR", 0.9, bold=True))
        p.setPen(QColor(self.label_color))
        p.drawText(label_r, Qt.AlignmentFlag.AlignLeft
                   | Qt.AlignmentFlag.AlignVCenter, "XPDR")

    def _paint_lamp(self, p, r, state, name):
        """com_radio's lamp: filled when on, outlined when off, a dashed
        muted outline when the report is not fresh."""
        radius = r.height() * 0.25
        lw = max(1.0, r.height() * 0.07)
        inner = r.adjusted(lw / 2, lw / 2, -lw / 2, -lw / 2)
        if state == LAMP_ON:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(self.lamp_color))
            p.drawRoundedRect(r, radius, radius)
            label = QColor(self.bg_color)
        elif state == LAMP_OFF:
            p.setPen(QPen(QColor(self.lamp_color), lw))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(inner, radius, radius)
            label = QColor(self.lamp_color)
        else:
            pen = QPen(QColor(self.label_color), lw)
            pen.setStyle(Qt.PenStyle.DashLine)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(inner, radius, radius)
            label = QColor(self.label_color)
        p.setFont(self._font(r.adjusted(r.width() * 0.12, 0,
                                        -r.width() * 0.12, 0),
                             "REPLY", 1.0, bold=True))
        p.setPen(label)
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, name)

    def _paint_code(self, p, r):
        text, color, cursor = self.code_look()
        item = self._bindings[CODE].item
        bad = item is not None and item.bad and not (item.fail or item.old)
        border = QColor(self.caution_color if bad else self.line_color)
        box = edit_focus.inset_for_marks(r)
        helpers.draw_readout_panel(
            p, box, helpers.READOUT_RADIUS_RATIO * box.height(), border,
            pen_width=max(1.0, box.height() * 0.04), fill_alpha=1.0)
        if self.highlighted and not self.focused:
            color = QColor("orange")   # knob-walk highlight, as the gauges use
        font = self._font(box, CODE_MASK, 0.8)
        p.setFont(font)
        p.setPen(color)
        p.drawText(box, Qt.AlignmentFlag.AlignCenter, text)
        if cursor is not None:
            # Underline the digit the inner knob turns.
            fm = QFontMetricsF(font)
            full = fm.horizontalAdvance(text)
            left = box.center().x() - full / 2.0 \
                + fm.horizontalAdvance(text[:cursor])
            width = fm.horizontalAdvance(text[cursor])
            y = box.center().y() + fm.ascent() * 0.55
            pen = QPen(color, max(1.5, box.height() * 0.05))
            p.setPen(pen)
            p.drawLine(QPointF(left, y), QPointF(left + width, y))
        if self.code_editable() or self.focused:
            edit_focus.draw_edit_marks(p, box, focused=self.focused, bounds=r)

    def _paint_word(self, p, r):
        word, state = self.special_look()
        if state is None:
            return
        if state == LAMP_STALE:
            tile = QRectF(r.center().x() - r.width() * 0.3,
                          r.top() + r.height() * 0.12, r.width() * 0.6,
                          r.height() * 0.76)
            lw = max(1.0, tile.height() * 0.07)
            pen = QPen(QColor(self.label_color), lw)
            pen.setStyle(Qt.PenStyle.DashLine)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            radius = tile.height() * 0.25
            p.drawRoundedRect(tile, radius, radius)
            return
        color = QColor(self.warning_color if SPECIAL_WORDS[self.special()][1]
                       else self.caution_color)
        p.setFont(self._font(r, "RESERVED", 0.9, bold=True))
        p.setPen(color)
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, word)

    def _paint_side(self, p, r):
        third = r.height() / 3.0
        mode_r = QRectF(r.left(), r.top(), r.width(), third * 1.3)
        alt_r = QRectF(r.left(), mode_r.bottom(), r.width(), third * 0.85)
        id_r = QRectF(r.left(), alt_r.bottom(), r.width(), third * 0.85)
        text, color = self.mode_look()
        p.setFont(self._font(mode_r, "STBY", 0.9, bold=True))
        p.setPen(color)
        p.drawText(mode_r, Qt.AlignmentFlag.AlignCenter, text)
        for (text, color), rr in ((self.altitude_text(), alt_r),
                                  (self.flight_id_text(), id_r)):
            if not text:
                continue
            p.setFont(self._font(rr, "PA 00000", 0.9))
            p.setPen(color)
            p.drawText(rr, Qt.AlignmentFlag.AlignCenter, text)

    def _paint_key(self, p, r, label):
        enabled = self._cmd_item is not None
        state = LAMP_OFF if self.keypad_open else self.key_state(label)
        radius = min(r.width(), r.height()) * 0.15
        lw = max(1.0, r.height() * 0.04)
        inner = r.adjusted(lw / 2, lw / 2, -lw / 2, -lw / 2)
        if state == LAMP_ON and enabled:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(self.lamp_color))
            p.drawRoundedRect(r, radius, radius)
            text = QColor(self.bg_color)
        else:
            line = QColor(self.line_color if enabled else self.label_color)
            pen = QPen(line, lw)
            if state == LAMP_STALE:
                pen = QPen(QColor(self.label_color), lw)
                pen.setStyle(Qt.PenStyle.DashLine)
            p.setPen(pen)
            p.setBrush(QColor(self.key_color))
            p.drawRoundedRect(inner, radius, radius)
            text = line
        p.setFont(self._font(r.adjusted(r.width() * 0.1, 0,
                                        -r.width() * 0.1, 0),
                             "IDENT" if not self.keypad_open else "BKSP",
                             0.8, bold=True))
        p.setPen(text)
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, label)

    # --- touch -----------------------------------------------------------

    def mousePressEvent(self, event):
        pos = event.position()
        for label, r in self.key_rects():
            if r.contains(pos):
                if self.keypad_open:
                    self.press_keypad(label)
                else:
                    self.press_key(label)
                event.accept()
                return
        if self.code_rect().contains(pos):
            if self.keypad_open:
                self._finish()
            else:
                self.open_keypad()
            event.accept()
            return
        super().mousePressEvent(event)

    def _encoder_controller(self):
        w = self.parent()
        while w is not None:
            ctl = getattr(w, "encoder_controller", None)
            if ctl is not None:
                return ctl
            w = w.parent()
        return None

    # --- the EncoderController protocol (#308) --------------------------
    #
    # One edit target, the code, which keeps the knob until the code is
    # sent, ENTRY_TIMEOUT_S pass with no digit (also after a push with no
    # turn), or focus moves away.

    @property
    def enc_holds_focus(self):
        return True

    def enc_selectable(self):
        return self.code_editable()

    def enc_highlight(self, onoff):
        self.highlighted = bool(onoff)
        if not onoff:
            self.focused = False
            self.close_entry()
        self.update()

    def enc_select(self):
        if not self.code_editable():
            return False
        # The knob is held with no entry yet: it lets go after
        # ENTRY_TIMEOUT_S with no turn, as an entry does (pyEfis #948).
        self.focused = True
        self.entry.last = self._clock()
        self._tick()
        return True

    def _knob(self, inner=0, outer=0):
        if inner or outer:
            self.entry.knob(self._clock(), self._report_text(),
                            inner=inner, outer=outer)
            self._tick()
        return True

    def enc_changed(self, steps):
        return self._knob(inner=steps)

    def enc_outer_changed(self, steps):
        return self._knob(outer=steps)

    def enc_clicked(self):
        """Push: send the knob's code (with no outer ring, step to the next
        digit first). Sending lets go of the knob."""
        step = not getattr(self, "enc_has_outer", False)
        self.entry.push(self._clock(), step=step)
        if self._send_ready() is not None:
            self.keypad_open = False
            self.focused = False
            self._tick()
            return False
        self._tick()
        return True

    def edit_focus_key(self, key):
        """The ``focus`` action on XPDRCODE or XPDRCMD takes the knob, as a
        touch on the code would."""
        if not self.code_editable() or key not in (CODE, COMMAND):
            return False
        ctl = self._encoder_controller()
        return ctl is not None and bool(ctl.touch_focus(self))

    def edit_focus_hit(self, global_pos):
        """The code box, and the keypad while it is open: typing a digit
        does not release the knob. A press anywhere else does."""
        local = QPointF(self.mapFromGlobal(global_pos))
        if self.code_rect().contains(local):
            return True
        return self.keypad_open and any(
            r.contains(local) for _, r in self.key_rects())

    def keyPressEvent(self, event):
        pass

    def wheelEvent(self, event):
        pass
