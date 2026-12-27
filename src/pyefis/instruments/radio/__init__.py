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

"""The ``com_radio`` instrument (TESS6c, pyEfis #750): one COM radio, the
glass twin of the Tessera COM page (fix-gateway ``config/tessera/com1.yaml``).

It reads only the COM contract, fix-gateway ``database/com_radio.yaml``, for
radio ``radio_id`` (``d`` below):

- ``COMACTFREQd`` / ``COMACTNAMEd``: the active frequency and its name;
- ``COMSTDFREQd`` / ``COMSTDNAMEd``: the standby frequency and its name;
- ``COMACTTXd``, ``COMACTRXd``, ``COMSTDRXd``: the TX and RX lamps;
- ``COMRXVOLd`` and ``COMSQUELCHd``: the volume and squelch row, when shown.

It writes only two keys, both requests the radio acts on:

- ``COMSTDFREQSETd`` (int kHz): the knob tunes the standby side live, by the
  TESS6 rules in :mod:`pyefis.instruments.gauges.radio_tuning` (outer ring
  1 MHz, inner knob one channel, coalesced sends, the target shown while the
  knob turns);
- ``COMCMDd``: ``"<seq> SWAP"``, from the flip-flop key and from the knob's
  push.

**The panel asks, the radio decides** (the TESS5/TESS6 rule). Every
frequency, name and lamp is the radio's report; a press lights nothing and
never writes a frequency key.

A touch on the standby frequency gives it the knob, as the MGL standby
include does, and it keeps the knob until focus moves away. The ``focus``
action on ``COMSTDFREQd`` (the Tessera STANDBY key, the com-standby-focus
button) does the same.

Channel spacing: ``channel_spacing`` ``"25"`` or ``"8.33"`` sets this
radio's knob; ``"auto"``, the default, follows the panel-wide ``8khz``
preference (25 kHz while it is off, its shipped value). So an explicit
option wins, and a panel that never sets it follows the preference
(:func:`resolve_spacing`).

Data quality, per the IFLAG reference (``docs/instrument_flag_inventory.md``):
a frequency that is failed, old or missing on the gateway is removed, red
``XXX.XXX`` in its place; a bad one stays, in amber. A name that is failed,
old or missing is blank; a bad one is amber. A lamp never shows its last
state when its key is not fresh: it draws as the annunciator's stale tile
(ANN-STALE-001), a muted dashed outline, neither lit nor dark. X-Plane has no
COM transmit or receive state, so on the sim bench the lamps are always in
that look.

The ``nav_radio`` instrument (NAVR3, :class:`NavRadio`, at the end of this
module) is the same radio on the NAVR1 keys: this drawing, these IFLAG
looks, this knob and flip-flop, with a VOR or LOC tag in place of the lamps.
"""

import logging
import time

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QWidget

from pyavtools import fix
from pyefis.common import non_finite
from pyefis.common.heading import heading_text
from pyefis.instruments import edit_focus, helpers
from pyefis.instruments.gauges import radio_tuning
from pyefis.instruments.helpers import bugs

logger = logging.getLogger(__name__)

#: The keys read, by role; each name takes the radio id as its suffix.
ACTIVE_FREQ = "COMACTFREQ"
ACTIVE_NAME = "COMACTNAME"
STANDBY_FREQ = "COMSTDFREQ"
STANDBY_NAME = "COMSTDNAME"
ACTIVE_TX = "COMACTTX"
ACTIVE_RX = "COMACTRX"
STANDBY_RX = "COMSTDRX"
VOLUME = "COMRXVOL"
SQUELCH = "COMSQUELCH"
READ_KEYS = (ACTIVE_FREQ, ACTIVE_NAME, STANDBY_FREQ, STANDBY_NAME, ACTIVE_TX,
             ACTIVE_RX, STANDBY_RX, VOLUME, SQUELCH)
#: The two keys written.
STANDBY_SET = "COMSTDFREQSET"
COMMAND = "COMCMD"
SWAP = "SWAP"

SPACING_AUTO = "auto"
SPACINGS = (SPACING_AUTO, "25", "8.33")

FAIL_TEXT = "XXX.XXX"
FREQ_MASK = "000.000"
NAME_MASK = "XXXXXXXXXXXX"

#: Lamp looks.
LAMP_ON = "on"
LAMP_OFF = "off"
LAMP_STALE = "stale"


def resolve_spacing(option, preference_8khz=False):
    """The knob's channel spacing for a ``channel_spacing`` option and the
    panel-wide ``8khz`` preference: an explicit ``"25"`` or ``"8.33"`` wins;
    ``"auto"`` (or anything unreadable) follows the preference."""
    text = str(option if option is not None else "").strip().lower()
    if text not in (SPACING_AUTO, ""):
        try:
            value = float(text)
        except ValueError:
            logger.warning("com_radio: channel_spacing %r is not auto, 25 or "
                           "8.33; following the 8khz preference", option)
        else:
            return radio_tuning.SPACING_833 if value < 10 else radio_tuning.SPACING_25
    return radio_tuning.SPACING_833 if preference_8khz else radio_tuning.SPACING_25


def freq_text(value):
    """A frequency in MHz as the radio shows it, three decimals."""
    return "%07.3f" % float(value)


class ComRadio(QWidget):
    #: The instrument type, in log lines.
    TYPE = "com_radio"
    #: The keys bound for display, and those whose absence is quiet.
    READ_KEYS = READ_KEYS
    QUIET_KEYS = (VOLUME, SQUELCH)
    #: The knob's band, lowest and highest MHz (radio_tuning).
    BAND = radio_tuning.COM_BAND
    FAIL_TEXT = FAIL_TEXT
    FREQ_MASK = FREQ_MASK

    def __init__(self, parent=None, font_family="DejaVu Sans Condensed",
                 font_percent=None, preference_8khz=False):
        super().__init__(parent)
        self.font_family = font_family
        self.font_percent = font_percent
        self.preference_8khz = bool(preference_8khz)
        # Panel options (InstrumentSpec Props in screenbuilder_factory).
        self._radio_id = 1
        self._channel_spacing = SPACING_AUTO
        self.show_volume = False
        self.show_squelch = False
        self.touch_edit = True
        self.active_color = "#ffffff"
        self.standby_color = "#00ffff"
        self.lamp_color = "#00ff00"
        self.label_color = "#aaaaaa"
        self.caution_color = "#ffaa00"
        self.warning_color = "#ff0000"
        self.key_color = "#101418"
        self.line_color = "#ffffff"
        self.bg_color = "#000000"

        self.highlighted = False
        self.focused = False
        self._clock = time.monotonic
        self._bindings = {}
        self._set_item = None
        self._cmd_item = None
        self._tuner = None
        self._tune_timer = QTimer(self)
        self._tune_timer.setSingleShot(True)
        self._tune_timer.timeout.connect(self._tick)
        self._fonts = {}
        self._bind()

    # --- options ---------------------------------------------------------

    @property
    def radio_id(self):
        return self._radio_id

    @radio_id.setter
    def radio_id(self, value):
        try:
            value = int(value)
        except (TypeError, ValueError):
            logger.warning("%s: radio_id %r is not a number, using 1",
                           self.TYPE, value)
            value = 1
        if value != self._radio_id:
            self._radio_id = value
            self._bind()

    @property
    def channel_spacing(self):
        return self._channel_spacing

    @channel_spacing.setter
    def channel_spacing(self, value):
        self._channel_spacing = str(value if value is not None else SPACING_AUTO)
        self._tuner = None

    def spacing(self):
        """The knob's spacing now: 25 or 8.33 (:func:`resolve_spacing`)."""
        return resolve_spacing(self._channel_spacing, self.preference_8khz)

    def key(self, base):
        """The FIX key for role ``base`` on this radio."""
        return "%s%d" % (base, self._radio_id)

    def _font_scale(self):
        try:
            return float(self.font_percent) if self.font_percent else 1.0
        except (TypeError, ValueError):
            return 1.0

    # --- FIX plumbing ----------------------------------------------------

    def _bind(self):
        for b in self._bindings.values():
            b.unbind()
            b.deleteLater()
        self._bindings = {}
        for base in self.READ_KEYS:
            # Volume and squelch are optional rows; their absence is quiet.
            quiet = base in self.QUIET_KEYS
            b = bugs.BugBinding(self.key(base), self, warn=not quiet)
            b.changed.connect(self.update)
            self._bindings[base] = b
        self._set_item = self._get_item(STANDBY_SET)
        self._cmd_item = self._get_item(COMMAND)
        self._tuner = None
        self.update()

    def _get_item(self, base):
        key = self.key(base)
        try:
            return fix.db.get_item(key)
        except KeyError:
            logger.warning("%s: FIX key %s not defined by the gateway",
                           self.TYPE, key)
            return None

    def binding(self, base):
        return self._bindings[base]

    # --- what is drawn ---------------------------------------------------

    def freq_text(self, value):
        """A frequency in MHz as this radio shows it."""
        return freq_text(value)

    def freq_look(self, base):
        """``(text, colour)`` for a frequency: the report, the knob's target
        while it turns (standby), red XXX when removed, amber when bad."""
        b = self._bindings[base]
        item = b.item
        if item is None or item.fail or item.old or non_finite(item.value):
            return self.FAIL_TEXT, QColor(self.warning_color)
        normal = self.active_color if base == ACTIVE_FREQ else self.standby_color
        value = item.value
        if base == STANDBY_FREQ and self._tuner is not None:
            value = self._tuner.display_mhz(self._clock(), value)
        color = QColor(self.caution_color if item.bad else normal)
        try:
            return self.freq_text(value), color
        except (TypeError, ValueError):
            return self.FAIL_TEXT, QColor(self.warning_color)

    def name_look(self, base):
        """``(text, colour)`` for a name: blank when removed, amber when bad."""
        item = self._bindings[base].item
        if item is None or item.fail or item.old:
            return "", None
        text = str(item.value or "")
        return text, QColor(self.caution_color if item.bad else self.label_color)

    def lamp_state(self, base):
        """LAMP_ON or LAMP_OFF from the radio's report; LAMP_STALE when the
        key is failed, old, bad or missing (never the last state)."""
        item = self._bindings[base].item
        if item is None or item.fail or item.old or item.bad:
            return LAMP_STALE
        return LAMP_ON if item.value else LAMP_OFF

    def level_look(self, base):
        """``(text, colour)`` for the volume or squelch value."""
        item = self._bindings[base].item
        if item is None or item.fail or item.old or non_finite(item.value):
            return "XX", QColor(self.warning_color)
        try:
            text = "%.0f" % float(item.value)
        except (TypeError, ValueError):
            return "XX", QColor(self.warning_color)
        return text, QColor(self.caution_color if item.bad else self.active_color)

    def standby_editable(self):
        """A touch or the knob can tune: the option is on and the gateway
        has the request key."""
        return bool(self.touch_edit) and self._set_item is not None

    # --- requests --------------------------------------------------------

    def swap(self):
        """The flip-flop: ``"<seq> SWAP"`` to ``COMCMDd``. Returns True when
        the command was written. The frequencies change when the radio
        reports the swap, never here."""
        item = self._cmd_item
        if item is None:
            logger.warning("%s: swap dropped, the gateway has no %s",
                           self.TYPE, self.key(COMMAND))
            return False
        item.bad = False
        item.fail = False
        item.value = radio_tuning.command_line(item.value, SWAP)
        item.output_value()  # writes: COMCMD1, COMCMD2, NAVCMD1, NAVCMD2
        return True

    def _standby_report(self):
        """The standby report to seed the knob from, or None when there is
        no usable report."""
        item = self._bindings[STANDBY_FREQ].item
        if item is None or item.fail or item.old or non_finite(item.value):
            return None
        return item.value

    def detent(self, inner=0, outer=0):
        """Step the standby target. A target is seeded from the radio's
        report; with no usable report and no target yet, nothing is sent."""
        if not (inner or outer) or self._set_item is None:
            return True
        if self._tuner is None:
            self._tuner = radio_tuning.Tuner(self.spacing(), self.BAND)
        now = self._clock()
        report = self._standby_report()
        if report is None and not (self._tuner.active(now)
                                   and self._tuner.target_khz is not None):
            return True
        self._tuner.detent(now, report, inner=inner, outer=outer)
        self._tick()
        return True

    def _tick(self):
        """Send the newest target if due, repaint, and wake again for a
        held-back send or the display going back to the report."""
        if self._tuner is None:
            return
        now = self._clock()
        khz = self._tuner.due(now)
        if khz is not None and self._set_item is not None:
            item = self._set_item
            item.bad = False
            item.fail = False
            item.value = int(khz)
            item.output_value()  # writes: COMSTDFREQSET1, COMSTDFREQSET2, NAV1STDFREQSET, NAV2STDFREQSET
        self.update()
        wait = self._tuner.next_wake(now)
        if wait is not None:
            self._tune_timer.start(int(wait * 1000) + 1)

    # --- geometry --------------------------------------------------------

    def _layout(self):
        w, h = float(self.width()), float(self.height())
        pad = max(2.0, min(w, h) * 0.03)
        level_h = h * 0.16 if self._has_levels() else 0.0
        body = QRectF(pad, pad, w - 2 * pad, h - 2 * pad - level_h)
        key_w = body.width() * 0.22
        left = QRectF(body.left(), body.top(), body.width() - key_w - pad,
                      body.height())
        swap = QRectF(left.right() + pad, body.top() + body.height() * 0.25,
                      key_w, body.height() * 0.5)
        rows = []
        rh = left.height() / 2.0
        for i in range(2):
            top = left.top() + i * rh
            label = QRectF(left.left(), top, left.width(), rh * 0.24)
            freq = QRectF(left.left(), label.bottom(), left.width(), rh * 0.50)
            name = QRectF(left.left(), freq.bottom(), left.width(), rh * 0.22)
            rows.append((label, freq, name))
        level = QRectF(pad, h - pad - level_h, w - 2 * pad, level_h)
        return rows, swap, level

    def _has_levels(self):
        return bool(self.show_volume or self.show_squelch)

    def standby_rect(self):
        """The standby frequency's box: the touch target and the edit ring."""
        return self._layout()[0][1][1]

    def swap_rect(self):
        return self._layout()[1]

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
        rows, swap, level = self._layout()
        for (label_r, freq_r, name_r), (base, label, lamps, name_base) in zip(
                rows, self._row_specs()):
            self._paint_label(p, label_r, label, lamps)
            if base == STANDBY_FREQ:
                self._paint_standby(p, freq_r)
            else:
                self._paint_freq(p, freq_r, base)
            if name_base is None:
                continue
            text, color = self.name_look(name_base)
            if text:
                p.setFont(self._font(name_r, NAME_MASK, 0.9))
                p.setPen(color)
                p.drawText(name_r, Qt.AlignmentFlag.AlignLeft
                           | Qt.AlignmentFlag.AlignVCenter, text)
        self._paint_swap(p, swap)
        if level.height() > 0:
            self._paint_levels(p, level)
        self._paint_extra(p)
        p.end()

    def _paint_extra(self, p):
        """What a subclass draws beside the rows: nothing here."""

    def _row_specs(self):
        """Per row, top to bottom: the frequency, the label, the lamps at the
        label's right as ``(base, text)``, and the name under it (or None)."""
        return ((ACTIVE_FREQ, "COM%d" % self._radio_id,
                 ((ACTIVE_TX, "TX"), (ACTIVE_RX, "RX")), ACTIVE_NAME),
                (STANDBY_FREQ, "STBY", ((STANDBY_RX, "RX"),), STANDBY_NAME))

    def _paint_label(self, p, r, text, lamps):
        # The lamps sit at the right; the label fits the space left of them,
        # so a narrow radio shrinks the label instead of running under a lamp.
        lamp_w = min(r.height() * 2.0, r.width() * 0.22)
        gap = r.height() * 0.3
        x = r.right()
        for base, name in reversed(lamps):
            x -= lamp_w
            self._paint_lamp(p, QRectF(x, r.top() + r.height() * 0.08,
                                       lamp_w, r.height() * 0.84), base, name)
            x -= gap
        label_r = QRectF(r.left(), r.top(), max(1.0, x - r.left()), r.height())
        p.setFont(self._label_font(r, label_r))
        p.setPen(QColor(self.label_color))
        p.drawText(label_r, Qt.AlignmentFlag.AlignLeft
                   | Qt.AlignmentFlag.AlignVCenter, text)

    def _label_font(self, r, label_r):
        """The font of a row label in ``label_r``, the part of the row's
        label rect ``r`` left of its lamps."""
        return self._font(QRectF(label_r.left(), label_r.top(),
                                 min(label_r.width(), r.width() * 0.4),
                                 r.height()), "STBY0", 0.9, bold=True)

    def _paint_lamp(self, p, r, base, name):
        state = self.lamp_state(base)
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
        p.setFont(self._font(r.adjusted(r.width() * 0.2, 0, -r.width() * 0.2, 0),
                             "TX", 1.0, bold=True))
        p.setPen(label)
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, name)

    def _paint_freq(self, p, r, base):
        text, color = self.freq_look(base)
        p.setFont(self._font(r, self.FREQ_MASK, 0.95))
        p.setPen(color)
        p.drawText(r, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   text)

    def _paint_standby(self, p, r):
        text, color = self.freq_look(STANDBY_FREQ)
        item = self._bindings[STANDBY_FREQ].item
        bad = item is not None and item.bad and not (item.fail or item.old)
        border = QColor(self.caution_color if bad else self.line_color)
        box = edit_focus.inset_for_marks(r)
        helpers.draw_readout_panel(
            p, box, helpers.READOUT_RADIUS_RATIO * box.height(), border,
            pen_width=max(1.0, box.height() * 0.04), fill_alpha=1.0)
        if self.walk_highlighted():
            color = QColor("orange")   # knob-walk highlight, as the gauges use
        p.setFont(self._font(box, self.FREQ_MASK, 0.85))
        p.setPen(color)
        p.drawText(box, Qt.AlignmentFlag.AlignCenter, text)
        if self.standby_editable() or self.focused:
            edit_focus.draw_edit_marks(p, box, focused=self.focused, bounds=r)

    def walk_highlighted(self):
        """The knob walk's orange on the standby frequency: highlighted, and
        no value of this radio has the knob."""
        return self.highlighted and not self.focused

    def _paint_swap(self, p, r):
        radius = min(r.width(), r.height()) * 0.12
        lw = max(1.0, r.height() * 0.025)
        enabled = self._cmd_item is not None
        line = QColor(self.line_color if enabled else self.label_color)
        p.setPen(QPen(line, lw))
        p.setBrush(QColor(self.key_color))
        p.drawRoundedRect(r.adjusted(lw / 2, lw / 2, -lw / 2, -lw / 2),
                          radius, radius)
        # Two arrows, up and down: the flip-flop.
        cx = r.center().x()
        span = r.width() * 0.16
        top = r.top() + r.height() * 0.2
        bottom = r.bottom() - r.height() * 0.2
        head = min(r.width(), r.height()) * 0.12
        pen = QPen(line, max(1.5, r.width() * 0.06))
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        for x, y0, y1 in ((cx - span, bottom, top), (cx + span, top, bottom)):
            path = QPainterPath(QPointF(x, y0))
            path.lineTo(QPointF(x, y1))
            d = head if y1 > y0 else -head
            path.moveTo(QPointF(x - head * 0.8, y1 - d))
            path.lineTo(QPointF(x, y1))
            path.lineTo(QPointF(x + head * 0.8, y1 - d))
            p.drawPath(path)

    def _paint_levels(self, p, r):
        shown = [(VOLUME, "VOL")] if self.show_volume else []
        if self.show_squelch:
            shown.append((SQUELCH, "SQ"))
        cell_w = r.width() / max(1, len(shown))
        for i, (base, name) in enumerate(shown):
            cell = QRectF(r.left() + i * cell_w, r.top(), cell_w, r.height())
            label_r = QRectF(cell.left(), cell.top(), cell.width() * 0.45,
                             cell.height())
            value_r = QRectF(label_r.right(), cell.top(), cell.width() * 0.4,
                             cell.height())
            p.setFont(self._font(label_r, "VOL00", 0.6, bold=True))
            p.setPen(QColor(self.label_color))
            p.drawText(label_r, Qt.AlignmentFlag.AlignLeft
                       | Qt.AlignmentFlag.AlignVCenter, name)
            text, color = self.level_look(base)
            p.setFont(self._font(value_r, "00", 0.8))
            p.setPen(color)
            p.drawText(value_r, Qt.AlignmentFlag.AlignLeft
                       | Qt.AlignmentFlag.AlignVCenter, text)

    # --- touch -----------------------------------------------------------

    def mousePressEvent(self, event):
        pos = event.position()
        if self.swap_rect().contains(pos):
            self.swap()
            event.accept()
            return
        if self.standby_editable() and self.standby_rect().contains(pos):
            ctl = self._encoder_controller()
            if ctl is not None:
                ctl.touch_focus(self)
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
    # One edit target, the standby frequency, which keeps the knob until
    # focus moves away (TESS6). The push is the flip-flop.

    @property
    def enc_holds_focus(self):
        return True

    def enc_selectable(self):
        return self.standby_editable()

    def enc_highlight(self, onoff):
        self.highlighted = bool(onoff)
        if not onoff:
            self.focused = False
        self.update()

    def enc_select(self):
        if not self.standby_editable():
            return False
        self.focused = True
        self.update()
        return True

    def enc_changed(self, steps):
        return self.detent(inner=steps)

    def enc_outer_changed(self, steps):
        return self.detent(outer=steps)

    def enc_clicked(self):
        """Push: the flip-flop, as the MGL standby display's push. The knob
        stays on standby."""
        self.swap()
        return True

    def edit_focus_key(self, key):
        """The ``focus`` action: take the knob when ``key`` is this radio's
        standby frequency or its request key, as a touch would."""
        if not self.standby_editable():
            return False
        if key not in (self.key(STANDBY_FREQ), self.key(STANDBY_SET)):
            return False
        ctl = self._encoder_controller()
        return ctl is not None and bool(ctl.touch_focus(self))

    def edit_focus_hit(self, global_pos):
        """The standby box, and this radio's flip-flop: as on a real radio,
        the knob stays on standby through a flip-flop. A press anywhere
        else releases it."""
        local = QPointF(self.mapFromGlobal(global_pos))
        return (self.standby_rect().contains(local)
                or self.swap_rect().contains(local))

    def keyPressEvent(self, event):
        pass

    def wheelEvent(self, event):
        pass


# --- the NAV radio (NAVR3, pyEfis #763) -----------------------------------
#
# The roles are the COM radio's names, so the drawing, the IFLAG looks, the
# knob and the flip-flop above serve both; NavRadio.key maps a role to the
# NAVR1 key, whose radio id sits inside the name (NAV1FREQ) for the reports
# and the request, and after it (NAVCMD1) for the command channel.
IDENT = "NAVID"
NAV_TYPE = "NAVTYPE"
#: The radio's course (NAVCRS1): the setting key the HSI's CRS edit writes
#: for this radio, and the bearing to its station, which a push sets it to.
COURSE = "NAVCRS"
BEARING = "VORBRG"
NAV_KEYS = {
    ACTIVE_FREQ: "NAV{}FREQ",
    STANDBY_FREQ: "NAV{}STDFREQ",
    IDENT: "NAV{}ID",
    NAV_TYPE: "NAV{}TYPE",
    COURSE: "NAV{}CRS",
    BEARING: "VOR{}BRG",
    STANDBY_SET: "NAV{}STDFREQSET",
    COMMAND: "NAVCMD{}",
}
NAV_READ_KEYS = (ACTIVE_FREQ, STANDBY_FREQ, IDENT, NAV_TYPE, COURSE)

#: NAVnTYPE (0 none or unknown, 1 VOR, 2 LOC, 3 LOC back course) to the tag,
#: as the HSI's source label reads NAVTYPE: a back course is a localizer.
TYPE_TAGS = {1: "VOR", 2: "LOC", 3: "LOC"}
LOCALIZER_TYPES = (2, 3)

#: The course knob, as the HSI's CRS (hsi EDIT_FINE_DEG / EDIT_COARSE_DEG):
#: the inner knob 1 degree, the outer ring 10.
CRS_FINE_DEG = 1
CRS_COARSE_DEG = 10
CRS_MASK = "000°"
CRS_DASHES = "---°"
#: The share of the standby row the standby frequency keeps; the course box
#: takes the rest, beside it.
STANDBY_SHARE = 0.6

#: The two edit targets.
FIELD_STANDBY = "standby"
FIELD_CRS = "crs"


def course_text(value):
    """A course as the HSI's CRS readout shows it, through the one heading
    formatter (BRF6): whole degrees, 001-360, north 360; dashes for a value
    that is not a number."""
    try:
        return heading_text(value)
    except (TypeError, ValueError, OverflowError):
        return CRS_DASHES


def nav_freq_text(value):
    """A NAV frequency in MHz as the radio shows it, two decimals."""
    return "%06.2f" % float(value)


class NavRadio(ComRadio):
    """The ``nav_radio`` instrument (NAVR3, pyEfis #763): one NAV radio, the
    glass twin of the Tessera NAV page.

    It reads only the NAVR1 keys (fix-gateway ``doc/nav_radio_keys.md``) for
    radio ``radio_id`` (``n``): ``NAVnFREQ`` and ``NAVnSTDFREQ``, the active
    and standby frequency; ``NAVnID``, the station ident the receiver
    decoded, under the active frequency; and ``NAVnTYPE``, a VOR or LOC tag
    beside the NAV label. It writes ``NAVnSTDFREQSET`` (int kHz, the knob)
    and ``NAVCMDn`` (``"<seq> SWAP"``, the flip-flop key and the knob's
    push). No TX or RX lamps, volume or squelch: a NAV receiver has none of
    them on the bus.

    The course (NAVCRS1, pyEfis #1018): a CRS box beside the standby
    frequency shows ``NAVnCRS``, the setting the HSI's CRS edit writes for
    this radio, whatever the HSI's source is. A touch on it (or the ``focus``
    action on ``NAVnCRS``) gives it the knob, as the HSI's CRS: the inner
    knob 1 degree, the outer ring 10, each step written to ``NAVnCRS``; the
    push sets the course to ``VORnBRG``, the bearing to the station, and on
    a localizer or with no usable bearing ends the edit. It stays settable
    with a localizer tuned. Unlike the standby frequency, it lets go of the
    knob at the edit timeout, as the HSI's CRS does. It shows the number the
    HSI's CRS shows for this radio: whole degrees, and dashes while
    ``NAVnCRS`` is failed, bad or missing (G66, as the HSI's COURSE).

    The knob follows the COM radio's TESS6 rules on the NAV band, 108.00 to
    117.95 MHz on 50 kHz channels: the outer ring steps 1 MHz and wraps at
    the band edges, the inner knob steps one channel and wraps inside the
    MHz. The spacing is fixed; there is no ``channel_spacing`` option.

    Data quality (IFLAG): the frequencies and the ident as the COM radio's
    frequencies and names (red ``XXX.XX`` when failed, old or missing, amber
    when bad; the ident blank when failed, old or missing). ``NAVnID`` is
    empty and bad while no station is received, so no ident shows then. A
    receiver that does not decode the ident (the SDR VOR) never writes it,
    and the ident stays blank. The tag shows only from a fresh ``NAVnTYPE``
    of 1 to 3, amber when bad; a fresh 0 shows no tag, and a failed, old or
    missing one shows the annunciator's stale tile, never the last tag.
    """

    TYPE = "nav_radio"
    READ_KEYS = NAV_READ_KEYS
    QUIET_KEYS = ()
    BAND = radio_tuning.NAV_BAND
    FAIL_TEXT = "XXX.XX"
    FREQ_MASK = "000.00"

    def __init__(self, parent=None, font_family="DejaVu Sans Condensed",
                 font_percent=None):
        super().__init__(parent, font_family=font_family,
                         font_percent=font_percent)
        self.tag_color = "#00ff00"
        self._field = None
        self._field_pending = None

    def key(self, base):
        return NAV_KEYS[base].format(self._radio_id)

    @property
    def _crs_item(self):
        return self._bindings[COURSE].item

    def spacing(self):
        return radio_tuning.SPACING_50

    def freq_text(self, value):
        return nav_freq_text(value)

    def _has_levels(self):
        return False

    def type_look(self):
        """``(text, state)`` for the VOR or LOC tag: ``(tag, LAMP_ON)`` from
        a fresh NAVnTYPE of 1 to 3 (``LAMP_OFF`` when bad, drawn amber);
        ``("", None)`` from a fresh 0, no tag; ``("", LAMP_STALE)`` when
        failed, old or missing."""
        item = self._bindings[NAV_TYPE].item
        if (item is None or item.fail or item.old
                or non_finite(item.value)):
            return "", LAMP_STALE
        try:
            tag = TYPE_TAGS.get(int(round(float(item.value))), "")
        except (TypeError, ValueError):
            return "", LAMP_STALE
        if not tag:
            return "", None
        return tag, (LAMP_OFF if item.bad else LAMP_ON)

    # --- the course (NAVCRS1) ---------------------------------------------

    @property
    def crs_focused(self):
        return self._field == FIELD_CRS

    def walk_highlighted(self):
        # The course holding the knob is not a knob-walk highlight: the
        # standby frequency keeps its own colour (seen on the bench).
        return super().walk_highlighted() and not self.crs_focused

    def crs_editable(self):
        """A touch or the knob can set the course: the option is on and the
        gateway has NAVnCRS. A localizer does not stop it, as on the HSI."""
        return bool(self.touch_edit) and self._crs_item is not None

    def crs_text(self):
        """The course as shown: while it has the knob, the value turned to
        (the HSI's CRS while edited); otherwise dashes when NAVnCRS is
        failed, bad or missing, as the HSI dashes a failed or bad COURSE."""
        item = self._crs_item
        if item is None:
            return CRS_DASHES
        if not self.crs_focused and (item.fail or item.bad):
            return CRS_DASHES
        return course_text(item.value)

    def _localizer(self):
        item = self._bindings[NAV_TYPE].item
        try:
            return int(round(float(item.value))) in LOCALIZER_TYPES
        except (AttributeError, TypeError, ValueError, OverflowError):
            return False

    def station_bearing(self):
        """VORnBRG, the bearing to this radio's station, or None when the
        push has nothing to set: no key, a flagged value, or a localizer
        (its course is fixed by the runway), as the HSI's push."""
        if self._localizer():
            return None
        item = self._get_quiet(BEARING)
        if (item is None or item.old or item.bad or item.fail
                or non_finite(item.value)):
            return None
        try:
            return float(item.value)
        except (TypeError, ValueError):
            return None

    def _get_quiet(self, base):
        try:
            return fix.db.get_item(self.key(base))
        except KeyError:
            return None

    def crs_step(self, delta):
        """Turn the course ``delta`` degrees from the whole degree shown,
        through 360. A step from a value that is not a number writes
        nothing (NANDISP1)."""
        item = self._crs_item
        if item is None:
            return False
        if non_finite(item.value):
            return True
        try:
            cur = int(round(float(item.value or 0.0)))
        except (TypeError, ValueError):
            cur = 0
        self._write_course((cur + int(delta)) % 360)
        return True

    def _write_course(self, value):
        item = self._crs_item
        item.value = float(value)
        item.output_value()  # writes: NAV1CRS, NAV2CRS
        self.update()

    # --- geometry ----------------------------------------------------------

    def _crs_split(self):
        """The standby row cut into the standby box and the course part
        beside it: ``(std_box, crs_label, crs_box, row_label)``, where
        ``row_label`` is the whole row's label rect, as the COM radio has
        it."""
        rows = ComRadio._layout(self)[0]
        label, freq, _name = rows[1]
        gap = max(2.0, min(float(self.width()), float(self.height())) * 0.03)
        std_w = (freq.width() - gap) * STANDBY_SHARE
        crs_x = freq.left() + std_w + gap
        crs_w = freq.right() - crs_x
        return (QRectF(freq.left(), freq.top(), std_w, freq.height()),
                QRectF(crs_x, label.top(), crs_w, label.height()),
                QRectF(crs_x, freq.top(), crs_w, freq.height()),
                label)

    def _layout(self):
        # The STBY label keeps the whole row, as before; only the box is cut.
        rows, swap, level = super()._layout()
        rows[1] = (rows[1][0], self._crs_split()[0], rows[1][2])
        return rows, swap, level

    def crs_rect(self):
        """The course box: the touch target and the edit ring."""
        return self._crs_split()[2]

    # --- painting ----------------------------------------------------------

    def _row_specs(self):
        return ((ACTIVE_FREQ, "NAV%d" % self._radio_id, ((NAV_TYPE, ""),),
                 IDENT),
                (STANDBY_FREQ, "STBY", (), None))

    def _paint_extra(self, p):
        _std, label_r, r, row_label = self._crs_split()
        # In the STBY label's font, so the two labels match.
        p.setFont(self._label_font(row_label, row_label))
        p.setPen(QColor(self.label_color))
        p.drawText(label_r, Qt.AlignmentFlag.AlignLeft
                   | Qt.AlignmentFlag.AlignVCenter, "CRS")
        box = edit_focus.inset_for_marks(r)
        helpers.draw_readout_panel(
            p, box, helpers.READOUT_RADIUS_RATIO * box.height(),
            QColor(self.line_color), pen_width=max(1.0, box.height() * 0.04),
            fill_alpha=1.0)
        text = self.crs_text()
        if text == CRS_DASHES:
            color = QColor(self.label_color)
        else:
            color = QColor(self.tag_color)
        p.setFont(self._font(box, CRS_MASK, 0.85))
        p.setPen(color)
        p.drawText(box, Qt.AlignmentFlag.AlignCenter, text)
        if self.crs_editable() or self.crs_focused:
            edit_focus.draw_edit_marks(p, box, focused=self.crs_focused,
                                       bounds=r)

    def _paint_lamp(self, p, r, base, name):
        """The VOR or LOC tag, in the place the COM radio has its lamps: an
        outlined tile, amber when NAVnTYPE is bad, the stale tile when it is
        not fresh."""
        text, state = self.type_look()
        if state is None:
            return
        radius = r.height() * 0.25
        lw = max(1.0, r.height() * 0.07)
        inner = r.adjusted(lw / 2, lw / 2, -lw / 2, -lw / 2)
        if state == LAMP_STALE:
            pen = QPen(QColor(self.label_color), lw)
            pen.setStyle(Qt.PenStyle.DashLine)
        else:
            color = QColor(self.caution_color if state == LAMP_OFF
                           else self.tag_color)
            pen = QPen(color, lw)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(inner, radius, radius)
        if text:
            p.setFont(self._font(r.adjusted(r.width() * 0.12, 0,
                                            -r.width() * 0.12, 0),
                                 "LOC", 1.0, bold=True))
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, text)

    # --- touch and the knob -------------------------------------------------
    #
    # Two edit targets: the standby frequency, which keeps the knob until
    # focus moves away (TESS6), and the course, which times out as the HSI's
    # CRS. A knob-walk push lands on the standby frequency, as before.

    def _take(self, field):
        """Give ``field`` the knob, as a touch on it does. Moving between the
        two targets of this radio ends the first edit, so the controller
        selects the second afresh."""
        ctl = self._encoder_controller()
        if ctl is None:
            return False
        if ctl.focused_instrument() is self and self._field != field:
            ctl.release_focus()
        self._field_pending = field
        try:
            return bool(ctl.touch_focus(self))
        finally:
            self._field_pending = None

    def mousePressEvent(self, event):
        pos = event.position()
        if self.swap_rect().contains(pos):
            self.swap()
            event.accept()
            return
        for field, rect, editable in (
                (FIELD_STANDBY, self.standby_rect(), self.standby_editable()),
                (FIELD_CRS, self.crs_rect(), self.crs_editable())):
            if editable and rect.contains(pos) and self._take(field):
                event.accept()
                return
        QWidget.mousePressEvent(self, event)

    @property
    def enc_holds_focus(self):
        return not self.crs_focused

    def enc_selectable(self):
        return self.standby_editable()

    def enc_highlight(self, onoff):
        if not onoff:
            self._field = None
        super().enc_highlight(onoff)

    def enc_select(self):
        field = self._field_pending or FIELD_STANDBY
        if field == FIELD_CRS:
            if not self.crs_editable():
                return False
            self._field = FIELD_CRS
            self.focused = False
            self.update()
            return True
        if not super().enc_select():
            return False
        self._field = FIELD_STANDBY
        return True

    def enc_changed(self, steps):
        if self.crs_focused:
            return self.crs_step(steps * CRS_FINE_DEG)
        return super().enc_changed(steps)

    def enc_outer_changed(self, steps):
        if self.crs_focused:
            return self.crs_step(steps * CRS_COARSE_DEG)
        return super().enc_outer_changed(steps)

    def enc_clicked(self):
        """Push. On the course: set it to the bearing to the station, which
        centres the needle with a TO, as the HSI's push; on a localizer or
        with no usable bearing, end the edit. On standby: the flip-flop."""
        if self.crs_focused:
            brg = self.station_bearing()
            if brg is None:
                return False
            self._write_course(int(round(brg)) % 360)
            return True
        return super().enc_clicked()

    def edit_focus_key(self, key):
        """The ``focus`` action: the standby frequency for ``NAVnSTDFREQ``
        or its request key, the course for ``NAVnCRS``."""
        if key == self.key(COURSE):
            return self.crs_editable() and self._take(FIELD_CRS)
        if key in (self.key(STANDBY_FREQ), self.key(STANDBY_SET)):
            return self.standby_editable() and self._take(FIELD_STANDBY)
        return False

    def edit_focus_hit(self, global_pos):
        """A press on the target that has the knob keeps it (the standby box
        keeps it through the flip-flop too); a press anywhere else releases
        it, and then reaches mousePressEvent, which may take the other."""
        if self.crs_focused:
            local = QPointF(self.mapFromGlobal(global_pos))
            return self.crs_rect().contains(local)
        return super().edit_focus_hit(global_pos)
