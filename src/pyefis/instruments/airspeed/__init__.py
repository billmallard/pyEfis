#  Copyright (c) 2013 Neil Domalik, 2018-2019 Garrett Herschleb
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
#
#  You should have received a copy of the GNU General Public License
#  along with this program; if not, write to the Free Software
#  Foundation, Inc., 59 Temple Place - Suite 330, Boston, MA 02111-1307, USA.

import sys
import time

from PyQt6.QtGui import *
from PyQt6.QtCore import *
from PyQt6.QtWidgets import *

import pyavtools.fix as fix
import pyefis.hmi as hmi
from pyefis.common import non_finite
from pyefis.instruments.NumericalDisplay import NumericalDisplay
from pyefis.instruments.helpers import direction
from pyefis.instruments import edit_focus, helpers
from pyefis.instruments.airspeed import iassel
from pyefis.instruments.autopilot import state as apstate
from pyefis.instruments.helpers import bugs


def _aux(item, name):
    """An IAS aux value, or None where the key has no such aux (a database
    that does not list it, or the failed stand-in for a missing IAS)."""
    try:
        return item.get_aux_value(name)
    except KeyError:
        return None


class Airspeed(QWidget):
    FULL_WIDTH = 400

    def __init__(
        self,
        parent=None,
        font_percent=0.07,
        bg_color=Qt.GlobalColor.black,
        font_family="DejaVu Sans Condensed",
    ):
        super(Airspeed, self).__init__(parent)
        # Transparent widget background so bg_opacity < 1 reveals what's behind.
        self.setStyleSheet("background: transparent; border: 0px")
        self.font_family = font_family
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.font_percent = font_percent
        self.bg_color = bg_color
        self.bg_opacity = 100  # percent (100 = solid, the default)
        self._airspeed = 0
        self._nonfinite = False
        self.item = bugs.item_or_failed("IAS")
        self.setAirspeed(self.item.value)
        self.item.valueChanged[float].connect(self.setAirspeed)
        self._quality = bugs.BugBinding("IAS", self)
        self._quality.qualityChanged.connect(self.repaint)

        # V Speeds need to be init before paint
        self.Vs = _aux(self.item, "Vs")
        if self.Vs is None:
            self.Vs = 0
        self.Vs0 = _aux(self.item, "Vs0")
        if self.Vs0 is None:
            self.Vs0 = 0
        self.Vno = _aux(self.item, "Vno")
        if self.Vno is None:
            self.Vno = 0
        self.Vne = _aux(self.item, "Vne")
        if self.Vne is None:
            self.Vne = 200
        self.Vfe = _aux(self.item, "Vfe")
        if self.Vfe is None:
            self.Vfe = 0
        # No IAS key, so no V-speeds: no bands, rather than the unset
        # defaults' caution arc round the whole dial (IFLAG5).
        self.draw_bands = not getattr(self.item, "missing", False)

    def getRatio(self):
        # Return X for 1:x specifying the ratio for this instrument
        return 1

    def paintEvent(self, event):
        w = self.width()
        h = self.height()
        s = w
        if w > h:
            s = h
        dial = QPainter(self)
        dial.setRenderHint(QPainter.RenderHint.Antialiasing)

        # Draw the background (bg_opacity percent < 100 lets what's behind show)
        _bg = QColor(self.bg_color)
        _bg.setAlphaF(max(0.0, min(1.0, float(getattr(self, "bg_opacity", 100)) / 100.0)))
        dial.fillRect(0, 0, w, h, _bg)

        # Setup Pens
        f = QFont(self.font_family)
        fs = int(round(self.font_percent * s))
        f.setPixelSize(fs)
        fontMetrics = QFontMetricsF(f)

        # CERT1g: the dial follows the tapes. A failed or expired (old) IAS
        # gets the red XXX and no needle; a suspect (bad) one keeps its
        # reading, with needle and markings in the tape's suspect amber.
        failed = helpers.tape_invalid(self.item)
        if self.item.bad and not failed:
            markColor = QColor(helpers.SUSPECT_TAPE_COLOR)
        else:
            markColor = QColor(Qt.GlobalColor.white)
        dialPen = QPen(markColor)
        dialPen.setWidthF(s * 0.01)

        vnePen = QPen(QColor(Qt.GlobalColor.red))
        vnePen.setWidthF(s * 0.025)

        vsoPen = QPen(QColor(Qt.GlobalColor.white))
        vsoPen.setWidthF(s * 0.015)

        vnoPen = QPen(QColor(Qt.GlobalColor.green))
        vnoPen.setWidthF(s * 0.015)

        yellowPen = QPen(QColor(Qt.GlobalColor.yellow))
        yellowPen.setWidthF(s * 0.015)

        # Dial Setup

        # VSpeed to angle for drawArc
        Vs0_angle = (-(((self.Vs0 - 30) * 2.5) + 26) + 90) * 16
        Vs_angle = (-(((self.Vs - 30) * 2.5) + 26) + 90) * 16
        Vfe_angle = (-(((self.Vfe - 30) * 2.5) + 25) + 90) * 16
        Vno_angle = (-(((self.Vno - 30) * 2.5) + 25) + 90) * 16
        Vne_angle = (-(((self.Vne - 30) * 2.5) + 25) + 90) * 16

        radius = int(round(min(w, h) * 0.45))
        diameter = radius * 2
        inner_offset = 3
        center_x = w / 2
        center_y = h / 2

        # Vspeeds Arcs
        dial_rect = QRectF(center_x - radius, center_y - radius, diameter, diameter)
        inner_rect = QRectF(
            center_x - radius + inner_offset,
            center_y - radius + inner_offset,
            diameter - inner_offset * 3,
            diameter - inner_offset * 3,
        )
        if self.draw_bands:
            dial.setPen(vnoPen)
            dial.drawArc(dial_rect, qRound(Vs_angle), qRound(-(Vs_angle - Vno_angle)))
            dial.setPen(vsoPen)
            dial.drawArc(inner_rect, qRound(Vs0_angle), qRound(-(Vs0_angle - Vfe_angle)))
            dial.setPen(yellowPen)
            dial.drawArc(dial_rect, qRound(Vno_angle), qRound(-(Vno_angle - Vne_angle)))
        dial.save()
        dial.setPen(dialPen)
        dial.setFont(f)
        dial.translate(center_x, center_y)
        count = 0
        a_s = 0
        while count < 360:
            if count % 25 == 0 and a_s <= 140:
                dial.drawLine(0, -radius, 0, -(radius - 15))
                x = fontMetrics.horizontalAdvance(str(a_s)) / 2
                y = f.pixelSize()
                dial.drawText(qRound(-x), qRound(-(radius - 15 - y)), str(a_s))
                a_s += 10
                if count == 0:
                    a_s = 30
                    count = count + 19
                    dial.rotate(19)
            elif count % 12.5 == 0 and a_s <= 140:
                dial.drawLine(0, -(radius), 0, -(radius - 10))
            if count == (-Vne_angle / 16) + 90:
                dial.setPen(vnePen)
                dial.drawLine(0, -(radius), 0, -(radius - 15))
                dial.setPen(dialPen)
            dial.rotate(0.5)
            count += 0.5

        if failed:
            warn_font = QFont(self.font_family, 30, QFont.Weight.Bold)
            dial.resetTransform()
            dial.setPen(QPen(QColor(Qt.GlobalColor.red)))
            dial.setBrush(QBrush(QColor(Qt.GlobalColor.red)))
            dial.setFont(warn_font)
            dial.drawText(0, 0, w, h, Qt.AlignmentFlag.AlignCenter, "XXX")
            dial.restore()
            return

        dial.setPen(QPen(markColor))
        dial.setBrush(QBrush(markColor))
        # Needle Movement
        needle = QPolygon(
            [QPoint(5, 0), QPoint(0, +5), QPoint(-5, 0), QPoint(0, -(radius - 15))]
        )

        if self.airspeed <= 30:  # Airspeeds Below 30 Knots
            needle_angle = self._airspeed * 0.83
        else:  # Airspeeds above 30 Knots
            needle_angle = (self._airspeed - 30) * 2.5 + 25

        dial.rotate(needle_angle)
        dial.drawPolygon(needle)

        dial.restore()

    def getAirspeed(self):
        return self._airspeed

    def setAirspeed(self, airspeed):
        # NaN or inf: never stored; tape_invalid() draws the fail look
        # (NANDISP1). The next finite value repaints even if unchanged.
        nonfinite = non_finite(airspeed)
        if nonfinite or self._nonfinite or airspeed != self._airspeed:
            self._nonfinite = nonfinite
            if not nonfinite:
                self._airspeed = airspeed
            self.update()

    airspeed = property(getAirspeed, setAirspeed)

    def setAsOld(self, b):
        pass

    def setAsBad(self, b):
        pass

    def setAsFail(self, b):
        pass


# The knob-walk highlight, as the gauges and the ALTSEL box use.
_HIGHLIGHT_COLOR = "orange"


class Airspeed_Tape(QGraphicsView):
    def __init__(
        self, parent=None, font_percent=None, font_family="DejaVu Sans Condensed",
        show_tas=True, show_trend=True,
        trend_lookahead=6.0, trend_window=3.0, trend_min_change=0.5,
        ias_bug=True, ias_bug_color="#00ffff", ias_bug_dbkey="IASSEL",
    ):
        super(Airspeed_Tape, self).__init__(parent)
        # Checkbox option: alpha-fade the scrolling scale into the
        # background over the top/bottom 15% of the tape.
        self.edge_fade = False
        self.myparent = parent
        self.font_family = font_family
        self.font_mask = "000"
        self.update_period = None
        self.font_percent = font_percent
        self.show_tas = show_tas
        self.show_trend = show_trend
        self.trend_lookahead = trend_lookahead
        self.trend_window = trend_window
        self.trend_min_change = trend_min_change
        self.setStyleSheet("background: transparent")
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.item = bugs.item_or_failed("IAS")
        # NaN or inf (NANDISP1): never stored; the readout shows its fail
        # look, and tape_invalid() the tape's. The seed takes the same guard.
        self._nonfinite = non_finite(self.item.value)
        self._airspeed = 0.0 if self._nonfinite else self.item.value

        if self.show_tas:
            self.tas_item = bugs.item_or_failed("TAS")
            self._tas = self.tas_item.value
            self.tas_item.valueChanged[float].connect(self._on_tas_changed)
            self._tas_quality = bugs.BugBinding("TAS", self)
            self._tas_quality.qualityChanged.connect(self._on_tas_flag)

        if self.show_trend:
            self._trend_history = []  # list of (monotonic_time, ias) tuples
            self._trend_px = 0.0
        self._nbh = 0  # IAS box half-height in pixels, set in resizeEvent
        # resizeEvent fires repeatedly; the IAS FIX signals are connected there
        # (they need the scene built first) but must connect exactly once --
        # re-connecting on every resize raised TypeError under
        # Qt.ConnectionType.UniqueConnection and aborted the process (#45).
        self._signals_connected = False

        # V Speeds
        self.Vs = _aux(self.item, "Vs")
        if self.Vs is None:
            self.Vs = 0
        self.Vs0 = _aux(self.item, "Vs0")
        if self.Vs0 is None:
            self.Vs0 = 0
        self.Vno = _aux(self.item, "Vno")
        if self.Vno is None:
            self.Vno = 0
        self.Vne = _aux(self.item, "Vne")
        if self.Vne is None:
            self.Vne = 200
        self.Vfe = _aux(self.item, "Vfe")
        if self.Vfe is None:
            self.Vfe = 0

        self.max = int(round(self.Vne * 1.25))

        # Low/high-speed awareness bands (AC 23.1311-1C sec 17.7.1) -- built in
        # resizeEvent; None until then / when the V-speeds don't support them.
        self.low_speed_band = None
        self.high_speed_band = None

        self.backgroundOpacity = 0.3
        self.foregroundOpacity = 0.6
        self.pph = 10  # Pixels per unit
        self.fontsize = 15
        self.majorDiv = 10
        self.minorDiv = 5

        # Selected airspeed (AFC4, brief section 5.5 item 4): a target box at
        # the top of the tape and the IASSEL bug on the scale. AC 25-11B A.4.2
        # (p.71) asks for a mark showing the flight guidance system's target
        # airspeed. The box is the twin of the ALTSEL box (TK5): shown
        # whenever IASSEL exists, autopilot or not (APTGT1, Bill 2026-12-17),
        # and touch and knob editable like it (Bill, AER-5808): the same edit
        # focus (#308), the rules in iassel.py. The bug is drawn only while IAS
        # is the active or an armed vertical mode on a fresh reading, so the
        # scale never shows a target the autopilot is not flying.
        self.ias_bug = ias_bug
        self.ias_bug_color = ias_bug_color
        self.ias_bug_dbkey = ias_bug_dbkey
        self._iassel = None
        self._iassel_editor = None
        self._ap = None
        self._touch_edit = True
        self.enc_has_outer = False
        self._ias_walk = False       # knob-walk highlight (not in control)
        self._ias_focused = False    # holds edit focus
        if self.ias_bug:
            self._iassel = bugs.BugBinding(self.ias_bug_dbkey, self)
            self._iassel.changed.connect(self._ap_changed)
            self._iassel_editor = iassel.IasSelEditor(
                self._iassel, self._current_ias)
            self._ap = apstate.APState(parent=self)
            self._ap.changed.connect(self._ap_changed)

    def resizeEvent(self, event):
        if self.font_percent:
            self.fontsize = qRound(self.width() * self.font_percent)
        self.pph = self.height() / 100
        w = self.width()
        h = self.height()
        self.markWidth = w / 5
        f = QFont(self.font_family)
        if self.font_mask:
            self.fontsize = helpers.fit_to_mask(
                self.width() * 0.50,
                self.height() * 0.05,
                self.font_mask,
                self.font_family,
            )
            f.setPointSizeF(self.fontsize)
        else:
            f.setPixelSize(self.fontsize)
        tape_height = self.max * self.pph + h
        tape_start = self.max * self.pph + h / 2

        dialPen = QPen(QColor(direction.color("ink.primary", "#ffffff")))
        if direction.active():
            dialPen.setWidthF(direction.line(1.5))

        self.scene = QGraphicsScene(0, 0, w, tape_height)
        x = self.scene.addRect(
            0, 0, w, tape_height, QPen(QColor(32, 32, 32)), QBrush(QColor(32, 32, 32))
        )
        x.setOpacity(self.backgroundOpacity)
        if direction.active():
            x.setOpacity(0.0)  # board only: paint_tape_back draws the surface

        # Add Markings
        # Green Bar: VS1 -> VNO (sec 23.1545(b)(3)). The clean stall speed is the
        # IAS aux "Vs"; when it is unset the bottom falls back to VS0 (#396).
        green_bottom = self.Vs if self.Vs > 0 else self.Vs0
        r = QRectF(
            QPointF(0, -self.Vno * self.pph + tape_start),
            QPointF(self.markWidth, -green_bottom * self.pph + tape_start),
        )
        x = self.scene.addRect(r, QPen(QColor(0, 155, 0)), QBrush(QColor(0, 155, 0)))
        x.setOpacity(self.foregroundOpacity)

        # White Bar
        r = QRectF(
            QPointF(self.markWidth / 2, -self.Vfe * self.pph + tape_start),
            QPointF(self.markWidth, -self.Vs0 * self.pph + tape_start),
        )
        x = self.scene.addRect(r, QPen(Qt.GlobalColor.white), QBrush(Qt.GlobalColor.white))
        x.setOpacity(self.foregroundOpacity)

        # Yellow Bar
        r = QRectF(
            QPointF(0, -self.Vno * self.pph + tape_start),
            QPointF(self.markWidth, -self.Vne * self.pph + tape_start),
        )
        x = self.scene.addRect(r, QPen(Qt.GlobalColor.yellow), QBrush(Qt.GlobalColor.yellow))
        x.setOpacity(self.foregroundOpacity)

        # Low/high-speed awareness bands (AC 23.1311-1C sec 17.7.1, Fig 2). A
        # moving scale gives no inherent sense of margin to the stall / VNE, so
        # a red band runs from VSO down to 0 and another from VNE up to the top
        # of the tape. Added before the tick lines / labels so those stay
        # legible on top (colour is not the sole cue -- the band POSITION carries
        # the awareness). They are cues, not limits -- they change no behaviour.
        redBandPen = QPen(QColor(Qt.GlobalColor.red))
        redBandBrush = QBrush(QColor(Qt.GlobalColor.red))
        self.low_speed_band = None
        self.high_speed_band = None
        # Low-speed red band: VSO -> 0. Requires a real VSO (defaults to 0 when
        # the aux value is unset -> no band rather than a zero-height sliver).
        if self.Vs0 > 0:
            r = QRectF(
                QPointF(0, -self.Vs0 * self.pph + tape_start),
                QPointF(self.markWidth, tape_start),
            )
            self.low_speed_band = self.scene.addRect(r, redBandPen, redBandBrush)
            self.low_speed_band.setOpacity(self.foregroundOpacity)
        # High-speed red band: VNE -> top of the tape (scene y = 0).
        if 0 < self.Vne < self.max:
            r = QRectF(
                QPointF(0, 0),
                QPointF(self.markWidth, -self.Vne * self.pph + tape_start),
            )
            self.high_speed_band = self.scene.addRect(r, redBandPen, redBandBrush)
            self.high_speed_band.setOpacity(self.foregroundOpacity)

        # Draw the little white lines and the text
        for i in range(self.max, -1, -1):
            if i % self.majorDiv == 0:
                l = self.scene.addLine(
                    0,
                    (-i * self.pph) + tape_start,
                    w / 2,
                    (-i * self.pph) + tape_start,
                    dialPen,
                )
                l.setOpacity(direction.get("tape.ink_alpha", self.foregroundOpacity))
                t = self.scene.addText(str(i))
                t.setFont(f)
                self.scene.setFont(f)
                t.setDefaultTextColor(QColor(direction.color("ink.primary", "#ffffff")))
                t.setX(w - t.boundingRect().width())
                t.setY(((-i * self.pph) + tape_start) - t.boundingRect().height() / 2)
                t.setOpacity(direction.get("tape.ink_alpha", self.foregroundOpacity))
            elif i % self.minorDiv == 0:
                l = self.scene.addLine(
                    0,
                    (-i * self.pph) + tape_start,
                    w / 3,
                    (-i * self.pph) + tape_start,
                    dialPen,
                )
                l.setOpacity(direction.get("tape.ink_alpha", self.foregroundOpacity))
        # Red Line
        vnePen = QPen(QColor(Qt.GlobalColor.red))
        vnePen.setWidth(4)
        l = self.scene.addLine(
            0,
            -self.Vne * self.pph + tape_start,
            30,
            -self.Vne * self.pph + tape_start,
            vnePen,
        )
        l.setOpacity(self.foregroundOpacity)

        self.numerical_display = NumericalDisplay(self)
        nbh = w / 2
        self._nbh = nbh
        self.numerical_display.resize(qRound(w / 2), qRound(nbh))
        self.numeric_box_pos = QPoint(qRound(w - w / 2), qRound(h / 2 - nbh / 2))
        self.numerical_display.move(self.numeric_box_pos)
        self.numeric_box_pos.setY(qRound(self.numeric_box_pos.y() + nbh / 2))
        self.numerical_display.show()
        self.numerical_display.value = self._readout_value()
        self.setAsOld(self.item.old)
        self.setAsBad(self.item.bad)
        self.setAsFail(self.item.fail)

        self.setScene(self.scene)
        self.centerOn(self.scene.width() / 2, -self._airspeed * self.pph + tape_start)
        if not self._signals_connected:
            self.item.valueChanged[float].connect(self.setAirspeed)
            self.item.oldChanged[bool].connect(self.setAsOld)
            self.item.badChanged[bool].connect(self.setAsBad)
            self.item.failChanged[bool].connect(self.setAsFail)
            self._signals_connected = True

    def redraw(self):
        if not self.isVisible():
            return
        tape_start = self.max * self.pph + self.height() / 2

        self.resetTransform()
        self.centerOn(self.scene.width() / 2, -self._airspeed * self.pph + tape_start)
        if (helpers.tape_invalid(self.item) or self.item.bad
                or self.ias_box_shown()):
            # centerOn() may blit-scroll the viewport, which would drag the
            # fixed failed-tape X, suspect frame or IASSEL box along with the
            # scale.
            self.viewport().update()
        self.numerical_display.value = self._readout_value()

    def _readout_value(self):
        """What the readout is given: NaN while the key is non-finite, so it
        shows its own fail look."""
        return float("nan") if self._nonfinite else self._airspeed

    #  Index Line that doesn't move to make it easy to read the airspeed.
    def paintEvent(self, event):
        # edge_fade (percent of height, 0 = off): melt the scrolling
        # scale in/out at the top and bottom instead of hard-clipping.
        # Overlays below (TAS box, pointer, trend) stay solid on top.
        _fade = bool(getattr(self, "edge_fade", False))
        # CERT1b: an expired (old) IAS is frozen at its last value, so it
        # gets the failed look too.
        failed = helpers.tape_invalid(self.item)
        w = self.width()
        h = self.height()
        if failed:
            # CERT1a: no scale, bands or trend under a failed IAS -- only the
            # tape's own face, so nothing left on it reads as a speed.
            p = QPainter(self.viewport())
            face = QColor(32, 32, 32)
            face.setAlphaF(self.backgroundOpacity)
            p.fillRect(self.viewport().rect(), face)
        else:
            direction.paint_tape_back(self)
            if _fade > 0:
                helpers.render_view_edge_faded(self, 15.0)
            else:
                super(Airspeed_Tape, self).paintEvent(event)
            p = QPainter(self.viewport())
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not failed:
            direction.paint_tape_frame(p, self.viewport().rect())
        if failed:
            helpers.draw_failed_tape_x(p, QRectF(self.viewport().rect()))
        elif self.item.bad:
            helpers.draw_suspect_tape_frame(p, QRectF(self.viewport().rect()))
        # The IASSEL box stays over a failed IAS, as the ALTSEL box does over a
        # failed altitude (AL-ANN-001): it is the selected target, not a speed
        # read off the pitot. The bug, a mark on the scale, goes with the
        # scale (ias_bug_y).
        self._paint_ias_target(p)

        # TAS box at the bottom of the tape. P5c: the same rounded, translucent
        # readout panel the boxed IAS uses (it used to be a solid-white slab
        # with dark text -- the brightest thing on the PFD, for the least
        # time-critical number on it).
        if self.show_tas:
            lbl_px = max(7, qRound(w * 0.13))
            val_px = max(9, qRound(w * 0.20))
            lbl_font = QFont(self.font_family)
            lbl_font.setPixelSize(lbl_px)
            lbl_font.setBold(True)
            val_font = QFont(self.font_family)
            val_font.setPixelSize(val_px)
            box_h = lbl_px + val_px + qRound(lbl_px * 0.6)
            margin = max(1.0, w * 0.02)
            box_y = h - box_h - margin
            white = QColor(Qt.GlobalColor.white)
            # Same panel, one deviation from the shared fill alpha: unlike the
            # IAS box (which sits beside the scale) this one sits ON it, so at
            # 0.62 the tick labels read straight through the TAS value. 0.85
            # knocks the scale back to a texture without going solid.
            helpers.draw_readout_panel(
                p, QRectF(margin, box_y, w - 2 * margin, box_h),
                box_h * helpers.READOUT_RADIUS_RATIO, white,
                pen_width=max(1.0, val_px * helpers.READOUT_PEN_RATIO),
                fill_alpha=0.85,
            )
            p.setPen(QPen(white))
            p.setFont(lbl_font)
            p.drawText(QRectF(0, box_y + 2, w, lbl_px + 2),
                       int(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter), "TAS")
            p.setFont(val_font)
            tas_str = self.tas_text()
            p.drawText(QRectF(0, box_y + lbl_px + 2, w, val_px + 4),
                       int(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter), tas_str)

        # Trend — translated to tape/box boundary midpoint.
        p.translate(self.numeric_box_pos.x(), self.numeric_box_pos.y())

        # Airspeed trend indicator (not under a failed IAS: it is derived from it)
        if self.show_trend and not failed:
            noise_floor_px = self.trend_min_change * self.pph
            if abs(self._trend_px) >= noise_floor_px:
                trend_color = QColor(0, 220, 255)
                line_w = max(2, qRound(w / 25))
                trend_pen = QPen(trend_color, line_w)
                p.setPen(trend_pen)
                p.setBrush(QBrush(trend_color))
                max_trend_px = qRound(h * 0.45)
                trend_y = max(-max_trend_px, min(max_trend_px, qRound(-self._trend_px)))
                x0 = -2
                p.drawLine(x0, 0, x0, trend_y)
                arrow = max(3, qRound(w / 12))
                if trend_y < 0:  # accelerating
                    tip = [QPoint(x0, trend_y),
                           QPoint(x0 - arrow, trend_y + arrow),
                           QPoint(x0 + arrow, trend_y + arrow)]
                else:            # decelerating
                    tip = [QPoint(x0, trend_y),
                           QPoint(x0 - arrow, trend_y - arrow),
                           QPoint(x0 + arrow, trend_y - arrow)]
                p.drawPolygon(QPolygon(tip))

    # --- selected airspeed (AFC4) -------------------------------------------

    def _ap_changed(self, *_):
        # The box stays through a mode change (APTGT1), so the edit does too;
        # only the bug and the box's active/armed look follow the autopilot.
        self.viewport().update()

    def ias_box_shown(self):
        """The target box is up: ``ias_bug`` on and the IASSEL key exists,
        as the ALTSEL box is, whatever the autopilot reports (APTGT1). IASSEL
        0 means "not set" (AFC1), so the box shows dashes."""
        return (bool(self.ias_bug) and self._iassel is not None
                and self._iassel.item is not None)

    def ias_target_shown(self):
        """The bug is up: the box is, and IAS is active or armed on a fresh
        autopilot reading. With IASSEL 0 ("not set") there is still no
        bug."""
        return (self.ias_box_shown() and self._ap is not None
                and self._ap.vertical_reported("IAS"))

    def ias_target_active(self):
        return self._ap is not None and self._ap.vertical_active_is("IAS")

    def ias_target_set(self):
        return self._iassel_editor is not None and self._iassel_editor.is_set()

    def ias_box_zone(self):
        """The strip at the top of the tape that the box and its focus ring
        occupy, in viewport pixels: the box's own height plus the ring's
        margin, so making the box editable did not shrink it."""
        w = self.width()
        m = edit_focus.inset_for_marks(QRectF(0, 0, 100, 100)).top()
        h = max(16, qRound(w * 0.30)) + 2.0 * m
        return QRectF(0.0, 0.0, float(w), h)

    def ias_box_rect(self):
        """The box itself, inset so the focus ring fits around it."""
        return edit_focus.inset_for_marks(self.ias_box_zone())

    def ias_box_text(self):
        if not self.ias_target_set():
            return "---"
        return str(int(round(self._iassel.value)))

    def _tas_box_top(self):
        if not self.show_tas:
            return float(self.viewport().height())
        w = self.width()
        lbl_px = max(7, qRound(w * 0.13))
        val_px = max(9, qRound(w * 0.20))
        box_h = lbl_px + val_px + qRound(lbl_px * 0.6)
        return self.height() - box_h - max(1.0, w * 0.02)

    def ias_bug_y(self):
        """``(y, off)`` for the IASSEL bug in viewport pixels, pegged between
        the target box and the TAS box (bugs.clamp_to_span), or None. None
        under a failed or expired IAS too: the scale it marks is blanked."""
        if not (self.ias_target_shown() and self.ias_target_set()) \
                or helpers.tape_invalid(self.item):
            return None
        tape_start = self.max * self.pph + self.height() / 2
        y = self.mapFromScene(
            QPointF(0, -self._iassel.value * self.pph + tape_start)).y()
        return bugs.clamp_to_span(y, self.ias_box_zone().bottom() + 1,
                                  self._tas_box_top())

    def _paint_ias_target(self, p):
        if not self.ias_box_shown():
            return
        w = self.width()
        color = self._iassel.color(QColor(self.ias_bug_color))
        placed = self.ias_bug_y()
        if placed is not None:
            y, _off = placed
            p.save()
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QBrush(color))
            # On the label edge, beside the attitude display, notch facing
            # the scale; the left edge carries the V-speed bands.
            p.drawPath(bugs.tape_bug_path(float(w), y, max(5.0, w * 0.10),
                                          max(10.0, w * 0.24),
                                          point_right=False))
            p.restore()
        # The box: border in the active-mode colour while IAS is the active
        # vertical mode, plain white while it is only armed (brief 5.3) or
        # not an autopilot mode at all.
        r = self.ias_box_rect()
        border = (QColor(0, 255, 0) if self.ias_target_active()
                  else QColor(Qt.GlobalColor.white))
        helpers.draw_readout_panel(
            p, r, helpers.READOUT_RADIUS_RATIO * r.height(), border,
            pen_width=max(1.0, r.height() * 0.05), fill_alpha=1.0)
        f = QFont(self.font_family)
        f.setPixelSize(max(6, qRound(r.height() * 0.62)))
        f.setBold(True)
        p.setFont(f)
        fg = (QColor(_HIGHLIGHT_COLOR) if self._ias_walk and not self._ias_focused
              else color)
        p.setPen(QPen(fg))
        p.drawText(r, int(Qt.AlignmentFlag.AlignCenter), self.ias_box_text())
        if self.ias_box_editable() or self._ias_focused:
            edit_focus.draw_edit_marks(p, r, focused=self._ias_focused,
                                       bounds=self.ias_box_zone())

    # --- selected airspeed: touch and knob editing (AFC4, AER-5808) ---------
    #
    # The EncoderController protocol (#308), as the altimeter tape's ALTSEL
    # box has it: a touch on the box takes focus, the inner knob steps 1 kt,
    # the outer ring 10 kt, a push syncs to the current airspeed and ends the
    # edit. Whenever the box is shown, so with or without an autopilot mode.

    def _current_ias(self):
        item = self.item
        return item.value, not (item.fail or item.bad or item.old
                                or non_finite(item.value))

    def ias_box_editable(self):
        return (self._touch_edit and self._iassel_editor is not None
                and self._iassel_editor.writable and self.ias_box_shown())

    @property
    def touch_edit(self):
        # The panel option as set; ias_box_editable() adds the key and the
        # reported mode.
        return self._touch_edit

    @touch_edit.setter
    def touch_edit(self, on):
        self._touch_edit = bool(on)

    def _encoder_controller(self):
        w = self.parent()
        while w is not None:
            ctl = getattr(w, "encoder_controller", None)
            if ctl is not None:
                return ctl
            w = w.parent()
        return None

    def _ias_refresh(self):
        # Paint now, not queued: the late-repaint trap the altimeter tape's
        # boxes hit on the live panel (Altimeter_Tape._baro_refresh).
        vp = self.viewport()
        if vp.isVisible():
            vp.repaint()
        else:
            vp.update()

    def enc_selectable(self):
        return self.ias_box_editable()

    def enc_highlight(self, onoff):
        self._ias_walk = bool(onoff)
        if not onoff:
            self._ias_focused = False
        self._ias_refresh()

    def enc_select(self):
        if not self.ias_box_editable():
            return False
        self._ias_walk = False
        self._ias_focused = True
        self._ias_refresh()
        return True

    def enc_changed(self, steps):
        if not self.ias_box_editable():
            return False
        self._iassel_editor.step(iassel.FINE_STEP_KT * steps)
        return True

    def enc_outer_changed(self, steps):
        if not self.ias_box_editable():
            return False
        self._iassel_editor.step(iassel.COARSE_STEP_KT * steps)
        return True

    def enc_clicked(self):
        # Push: sync to the current airspeed and end the edit, as the ALTSEL
        # box does. With no valid airspeed nothing is written and the box
        # stays focused.
        if not self.ias_box_editable():
            return False
        return not self._iassel_editor.sync()

    def edit_focus_key(self, key):
        """The ``focus`` action (EncoderController.focus_key): take focus on
        the box when ``key`` is the one it edits (the tape's ias_bug_dbkey),
        as a touch on it would. A Tessera IAS SEL press lands here when no
        autopilot panel on the showing screen answers first."""
        if key != self.ias_bug_dbkey or not self.ias_box_editable():
            return False
        ctl = self._encoder_controller()
        return ctl is not None and ctl.touch_focus(self)

    def edit_focus_hit(self, global_pos):
        local = self.viewport().mapFromGlobal(global_pos.toPoint())
        return self.ias_box_zone().contains(QPointF(local))

    def mousePressEvent(self, event):
        if self.ias_box_editable() \
                and self.ias_box_zone().contains(event.position()):
            ctl = self._encoder_controller()
            if ctl is not None and ctl.touch_focus(self):
                event.accept()
                return
        super().mousePressEvent(event)

    def getAirspeed(self):
        return self._airspeed

    def setAirspeed(self, airspeed):
        self._nonfinite = non_finite(airspeed)
        if self._nonfinite:
            self.redraw()
            return
        self._airspeed = airspeed
        if self.show_trend:
            now = time.monotonic()
            self._trend_history.append((now, airspeed))
            cutoff = now - self.trend_window
            while self._trend_history and self._trend_history[0][0] < cutoff:
                self._trend_history.pop(0)
            if len(self._trend_history) >= 2:
                t0, v0 = self._trend_history[0]
                t1, v1 = self._trend_history[-1]
                dt = t1 - t0
                if dt >= 0.1:
                    rate = (v1 - v0) / dt
                    self._trend_px = rate * self.trend_lookahead * self.pph
                else:
                    self._trend_px = 0.0
            else:
                self._trend_px = 0.0
        self.redraw()

    def _on_tas_changed(self, tas):
        self._tas = tas
        self.viewport().update()

    def tas_text(self):
        """The TAS box value: dashes under an invalid TAS, and (CERT1b) under
        a failed or expired IAS too. TAS comes off the same pitot, so a live
        number there is either wrong as well or contradicts the X beside it."""
        if (helpers.tape_invalid(self.item) or helpers.tape_invalid(self.tas_item)
                or self.tas_item.bad):
            return "---"
        return str(int(round(self._tas)))

    def _on_tas_flag(self, *_):
        self.viewport().update()

    airspeed = property(getAirspeed, setAirspeed)

    def setAsOld(self, b):
        self.numerical_display.old = b
        self.numerical_display.fail = bool(b or self.item.fail)
        self.viewport().update()

    def setAsBad(self, b):
        self.numerical_display.bad = b
        self.viewport().update()

    def setAsFail(self, b):
        # CERT1b: an expired (old) key keeps the readout's XXX too.
        self.numerical_display.fail = bool(b or self.item.old)
        self.viewport().update()

    # We don't want this responding to keystrokes
    def keyPressEvent(self, event):
        pass

    # Don't want it acting with the mouse scroll wheel either
    def wheelEvent(self, event):
        pass


class Airspeed_Box(QWidget):
    """Represents a simple numeric display type gauge.  The benefit of using this
    over a normal text display is that this will change colors properly when
    limits are reached or when failures occur"""

    def __init__(self, parent=None, font_family="DejaVu Sans Condensed"):
        super(Airspeed_Box, self).__init__(parent)
        self.font_family = font_family
        self.modes = ["TAS", "GS", "IAS"]
        self._modeIndicator = 0
        self.fix_items = [bugs.item_or_failed(mode) for mode in self.modes]
        self.fix_item = self.fix_items[self._modeIndicator]
        self.setASData(self.fix_item.value)
        self.fix_item.valueChanged[float].connect(self.setASData)
        # CERT1d: a flag can change with the value holding steady, so every
        # key's flags repaint the box. IAS's flags matter in TAS mode too.
        self._quality = [bugs.BugBinding(mode, self) for mode in self.modes]
        for binding in self._quality:
            binding.qualityChanged.connect(self._on_flag)

        self.alignment = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        self.valueAlignment = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        self.small_font_percent = 0.4
        self.color = Qt.GlobalColor.white
        self.modeText = self.modes[self._modeIndicator]
        hmi.actions.setAirspeedMode.connect(self.setMode)

    def resizeEvent(self, event):
        self.bigFont = QFont(self.font_family)
        self.bigFont.setPixelSize(qRound(self.height() * self.small_font_percent))
        self.smallFont = QFont(self.font_family)
        self.smallFont.setPixelSize(qRound(self.height() * self.small_font_percent))
        qm = QFontMetrics(self.smallFont)

        self.modeTextRect = QRectF(0, 0, self.width() - 5, self.height() * 0.4)
        self.valueTextRect = QRectF(
            0, self.height() * 0.5, self.width() - 5, self.height() * 0.4
        )

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        pen = QPen()
        pen.setWidth(1)
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        p.setPen(pen)

        # Draw Mode
        pen.setColor(self.color)
        p.setPen(pen)
        p.setFont(self.bigFont)
        opt = QTextOption(self.alignment)
        p.drawText(self.modeTextRect, self.modeText, opt)

        # Draw Value
        p.setFont(self.smallFont)
        opt = QTextOption(self.valueAlignment)
        p.drawText(self.valueTextRect, self.valueText, opt)

    def setMode(self, Mode):
        if Mode == "":
            self.fix_item.valueChanged[float].disconnect(self.setASData)
            self._modeIndicator += 1
            if self._modeIndicator == 3:
                self._modeIndicator = 0
        else:
            if Mode != self._modeIndicator:
                self.fix_item.valueChanged[float].disconnect(self.setASData)
                if Mode == 0:
                    self._modeIndicator = 0
                elif Mode == 1:
                    self._modeIndicator = 1
                elif Mode == 2:
                    self._modeIndicator = 2

        self.modeText = self.modes[self._modeIndicator]
        self.fix_item = self.fix_items[self._modeIndicator]
        self.fix_item.valueChanged[float].connect(self.setASData)
        self.setASData(self.fix_item.value)
        self.update()

    def _on_flag(self, *_):
        self.setASData(self.fix_item.value)

    def setASData(self, d):
        # Old is removed as fail is: the source stopped, so the number is
        # frozen (IFLAG7, AS-ANN-001).
        if self.fix_item.fail or self.fix_item.old or non_finite(d):
            self.valueText = "XXX"
        elif (self.fix_item.key == "TAS"
                and helpers.tape_invalid(self.fix_items[self.modes.index("IAS")])):
            # CERT1d: no TAS under a failed or expired IAS, as the tape's TAS
            # box (CERT1b). TAS comes off the same pitot.
            self.valueText = "---"
        elif self.fix_item.bad:
            self.valueText = ""
        else:
            self.valueText = str(int(round(d)))
        if self.isVisible():
            self.update()
