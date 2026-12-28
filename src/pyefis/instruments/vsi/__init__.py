#  Copyright (c) 2013 Neil Domalik, Phil Birkelbach; 2018 Garrett Herschleb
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

import time

from PyQt6.QtGui import *
from PyQt6.QtCore import *
from PyQt6.QtWidgets import *


import pyavtools.fix as fix
from pyefis.common import non_finite
from pyefis.instruments import edit_focus, helpers
from pyefis.instruments import autopilot
from pyefis.instruments.autopilot import state as apstate
from pyefis.instruments.helpers import bugs
from pyefis.instruments.helpers import direction

#: The VSSEL box's value colour while the knob walk highlights it, as the
#: airspeed tape's IASSEL box.
_HIGHLIGHT_COLOR = "orange"


class VSI_Dial(QWidget):
    FULL_WIDTH = 300
    def __init__(self, parent=None, fontsize=20, font_family="DejaVu Sans Condensed"):
        super(VSI_Dial, self).__init__(parent)
        self.setStyleSheet("border: 0px")
        self.font_family = font_family
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.fontSize = fontsize
        self._roc = 0
        # NaN or inf (NANDISP1): the XXX, the value never stored; the next
        # finite value clears it.
        self._nonfinite = False
        self.maxRange = 2000
        self.maxAngle = 170.0
        self.item = bugs.item_or_failed("VS")
        self.item.valueChanged[float].connect(self.setROC)
        self._quality = bugs.BugBinding("VS", self)
        self._quality.qualityChanged.connect(self.repaint)

    def getRatio(self):
        # Return X for 1:x specifying the ratio for this instrument
        return 1

    def resizeEvent(self, event):
        self.background = QPixmap(self.width(), self.height())
        self.r = int(round(min(self.width(), self.height()) *.45))
        f = QFont(self.font_family)
        fs = int(round(self.fontSize * self.width() / self.FULL_WIDTH))
        f.setPixelSize(fs)
        fm = QFontMetrics(f)
        p = QPainter(self.background)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setFont(f)
        pen = QPen(QColor(Qt.GlobalColor.white))
        pen.setWidth(2)
        p.setPen(pen)
        self.center = QPointF(p.device().width() / 2, p.device().height() / 2)

        p.fillRect(0, 0, self.width(), self.height(), Qt.GlobalColor.black)
        p.drawEllipse(self.center, self.r, self.r)

        # Draw tick marks and text
        # ##### This should be condensed#########
        tickCount = self.maxRange // 100
        tickAngle = self.maxAngle / float(tickCount)
        longLine = QLineF(0, -self.r, 0, -(self.r - self.fontSize))
        shortLine = QLineF(0, -self.r, 0, -(self.r - self.fontSize / 2))
        textRect = QRectF(-40, -self.r + self.fontSize, 80, self.fontSize + 10)
        textRInv = QRectF(40, self.r - self.fontSize, -80, -self.fontSize - 10)

        pixelsWide = fm.horizontalAdvance("0")
        pixelsHigh = fm.height()
        p.translate(self.center)
        p.save()
        p.rotate(-90)
        p.drawLine(longLine)
        transform = QTransform()
        transform.translate(p.device().width() / 2,
                            p.device().height() / 2)
        transform.translate(- self.r + self.fontSize + 5,
                            - pixelsHigh / 2)
        p.setTransform(transform)
        p.drawText(0, 0, pixelsWide, pixelsHigh,
                   Qt.AlignmentFlag.AlignCenter, '0')

        pixelsWide = fm.horizontalAdvance("2.0")
        transform = QTransform()
        transform.translate(p.device().width() / 2,
                            p.device().height() / 2)
        transform.translate(self.r - self.fontSize - pixelsWide,
                            - pixelsHigh / 2)
        p.setTransform(transform)
        p.drawText(0, 0, pixelsWide, pixelsHigh,
                   Qt.AlignmentFlag.AlignCenter, '2.0')

        p.restore()
        p.rotate(-90)
        for each in range(1, tickCount + 1):
            p.rotate(tickAngle)
            if each % 5 == 0:
                p.drawLine(longLine)
                if each != 20:
                    p.drawText(textRect, Qt.AlignmentFlag.AlignCenter,
                               str(each))
            else:
                p.drawLine(shortLine)

        p.rotate(-self.maxAngle)
        for each in range(1, tickCount + 1):
            p.rotate(-tickAngle)
            if each % 5 == 0:
                p.drawLine(longLine)
                if each != 20:
                    p.scale(-1.0, -1.0)
                    p.drawText(textRInv, Qt.AlignmentFlag.AlignCenter,
                               str(each))
                    p.scale(-1.0, -1.0)
            else:
                p.drawLine(shortLine)

    def paintEvent(self, event):
        w = self.width()
        h = self.height()
        dial = QPainter(self)
        dial.setRenderHint(QPainter.RenderHint.Antialiasing)

        # Draw the Black Background
        dial.fillRect(0, 0, w, h, Qt.GlobalColor.black)

        # Insert Background
        dial.drawPixmap(0, 0, self.background)

        # Setup Pens
        f = QFont(self.font_family)
        f.setPixelSize(self.fontSize)

        if self.item.bad:
            warn_font = QFont(self.font_family, 30, QFont.Weight.Bold)
            dialPen = QPen(QColor(Qt.GlobalColor.gray))
            dialBrush = QBrush(QColor(Qt.GlobalColor.gray))
        else:
            dialPen = QPen(QColor(Qt.GlobalColor.white))
            dialBrush = QBrush(QColor(Qt.GlobalColor.white))
        dialPen.setWidth(2)
        dial.setPen(dialPen)
        dial.setFont(f)
        dial.setBrush(dialBrush)

        # Old removes the needle as fail does: the source stopped, so a
        # needle would hold a frozen rate (IFLAG7, VSI-ANN-001).
        if helpers.tape_invalid(self.item) or self._nonfinite:
            warn_font = QFont(self.font_family, 30, QFont.Weight.Bold)
            dial.resetTransform()
            dial.setPen (QPen(QColor(Qt.GlobalColor.red)))
            dial.setBrush (QBrush(QColor(Qt.GlobalColor.red)))
            dial.setFont (warn_font)
            dial.drawText (0,0,w,h, Qt.AlignmentFlag.AlignCenter, "XXX")
            return

        # Needle Movement
        needle = QPolygon([QPoint(5, 0), QPoint(0, +5), QPoint(-5, 0),
                          QPoint(0, -(self.r-35))])

        # dial_angle = self._roc * -0.0338 # 135deg / 4000 fpm
        dial_angle = self._roc * (self.maxAngle / self.maxRange)
        dial.translate(self.center)
        dial.rotate(dial_angle - 90)
        dial.drawPolygon(needle)

        """ This might not be needed:
        if self.item.bad:
            dial.resetTransform()
            dial.setPen (QPen(QColor(255, 150, 0)))
            dial.setBrush (QBrush(QColor(255, 150, 0)))
            dial.setFont (warn_font)
            dial.drawText (0,0,w,h, Qt.AlignmentFlag.AlignCenter, "BAD")
        elif self.item.old:
            dial.resetTransform()
            dial.setPen (QPen(QColor(255, 150, 0)))
            dial.setBrush (QBrush(QColor(255, 150, 0)))
            dial.setFont (warn_font)
            dial.drawText (0,0,w,h, Qt.AlignmentFlag.AlignCenter, "OLD")
        """


    def getROC(self):
        return self._roc

    def setROC(self, roc):
        nonfinite = non_finite(roc)
        if nonfinite or self._nonfinite or roc != self._roc:
            self._nonfinite = nonfinite
            if not nonfinite:
                self._roc = roc
            self.update()

    roc = property(getROC, setROC)


class VsSelBox:
    """The VSSEL target box at the top of a vertical-speed tape (APTGT2,
    pyEfis #915), shared by :class:`VSI_PFD` and :class:`Alt_Trend_Tape`.

    Bill, 2026-12-17: "add a Vertical Speed text box at the top of the VSI
    tape"; 2026-12-18: "Perhaps build it on both?". Always shown, as the ALT
    SEL box is, with dashes while the key is not usable; touch and knob
    editable like the IASSEL box (the same edit focus, #308) with the
    autopilot panel's VS box rules (autopilot.vs_target_editor): inner knob
    100 fpm, outer ring 500 fpm, push syncs to the vertical speed rounded to
    100 fpm.

    The host has ``item`` (VS), ``_vssel`` (a BugBinding), ``_ap`` (an
    APState), ``vs_bug_color`` and ``font_family``, calls
    :meth:`_vs_box_init` from its constructor, paints with
    :meth:`_paint_vs_box`, and supplies the three hooks below."""

    def _vs_box_init(self):
        self._vs_box = True
        self._touch_edit = True
        self.enc_has_outer = False
        self._vs_walk = False       # knob-walk highlight (not in control)
        self._vs_focused = False    # holds edit focus
        self._vssel_editor = autopilot.vs_target_editor(
            self._vssel, self._current_vs)

    # --- host hooks ----------------------------------------------------------

    def _vs_surface(self):
        """The widget the box is painted on and touched through."""
        return self

    def _vs_box_width(self):
        return float(self.width())

    def _vs_box_relayout(self):
        """The box was turned on or off: rebuild whatever makes room for it."""

    # --- options -------------------------------------------------------------

    @property
    def vs_box(self):
        return self._vs_box

    @vs_box.setter
    def vs_box(self, on):
        on = bool(on)
        if on == self._vs_box:
            return
        if not on and self._vs_focused:
            ctl = self._encoder_controller()
            if ctl is not None:
                ctl.release_focus()
            self._vs_focused = False
        self._vs_box = on
        self._vs_box_relayout()
        self._vs_surface().update()

    @property
    def touch_edit(self):
        # The panel option as set; vs_box_editable() adds the box and the key.
        return self._touch_edit

    @touch_edit.setter
    def touch_edit(self, on):
        self._touch_edit = bool(on)

    # --- the VSSEL box (APTGT2) ----------------------------------------------

    def vs_box_zone(self):
        """The strip at the top of the tape that the box and its focus ring
        occupy: the box's own height plus the ring's margin on each side, so
        the edit marks do not shrink it (AER-5808)."""
        w = self._vs_box_width()
        m = edit_focus.inset_for_marks(QRectF(0, 0, 100, 100)).top()
        h = max(16, qRound(w * 0.40)) + 2.0 * m
        return QRectF(0.0, 0.0, w, h)

    def vs_box_rect(self):
        """The box itself, inset so the focus ring fits around it."""
        return edit_focus.inset_for_marks(self.vs_box_zone())

    def vs_box_text(self):
        return autopilot.vs_target_text(self._vssel_editor.value())

    def vs_target_active(self):
        return self._ap.vertical_active_is("VS")

    def _paint_vs_box(self, p):
        r = self.vs_box_rect()
        if r.width() <= 0 or r.height() <= 0:
            return
        # Border in the active-mode colour while VS is the active vertical
        # mode, plain white otherwise, as the IASSEL box.
        border = (QColor(0, 255, 0) if self.vs_target_active()
                  else QColor(Qt.GlobalColor.white))
        helpers.draw_readout_panel(
            p, r, helpers.READOUT_RADIUS_RATIO * r.height(), border,
            pen_width=max(1.0, r.height() * 0.05), fill_alpha=1.0)
        f = QFont(self.font_family)
        f.setBold(True)
        px = max(6, qRound(r.height() * 0.62))
        f.setPixelSize(px)
        # A narrow tape: shrink until the widest target fits the box.
        while px > 6 and QFontMetricsF(f).horizontalAdvance(
                autopilot.BOX_TEXT_MASK[autopilot.BOX_VS]) > r.width() * 0.92:
            px -= 1
            f.setPixelSize(px)
        p.save()
        p.setFont(f)
        fg = (QColor(_HIGHLIGHT_COLOR) if self._vs_walk and not self._vs_focused
              else self._vssel.color(QColor(self.vs_bug_color)))
        p.setPen(QPen(fg))
        p.drawText(r, int(Qt.AlignmentFlag.AlignCenter), self.vs_box_text())
        p.restore()
        if self.vs_box_editable() or self._vs_focused:
            edit_focus.draw_edit_marks(p, r, focused=self._vs_focused,
                                       bounds=self.vs_box_zone())

    # --- the VSSEL box: touch and knob editing (APTGT2) ----------------------
    #
    # The EncoderController protocol (#308), as the airspeed tape's IASSEL box
    # has it: a touch on the box (or the ``focus: VSSEL`` action) takes focus,
    # the inner knob steps 100 fpm, the outer ring 500 fpm, a push syncs to
    # the current vertical speed and ends the edit.

    def _current_vs(self):
        item = self.item
        return item.value, not (item.fail or item.bad or item.old)

    def vs_box_editable(self):
        return (self._vs_box and self._touch_edit
                and self._vssel_editor.writable)

    def _encoder_controller(self):
        w = self.parent()
        while w is not None:
            ctl = getattr(w, "encoder_controller", None)
            if ctl is not None:
                return ctl
            w = w.parent()
        return None

    def _vs_refresh(self):
        # Paint now, not queued, as the tapes' edit boxes do.
        surface = self._vs_surface()
        if surface.isVisible():
            surface.repaint()
        else:
            surface.update()

    def _step(self, steps, outer):
        if not self.vs_box_editable():
            return False
        fine, coarse = autopilot.BOX_STEPS[autopilot.BOX_VS]
        self._vssel_editor.step((coarse if outer else fine) * steps)
        self._vs_refresh()
        return True

    def enc_selectable(self):
        return self.vs_box_editable()

    def enc_highlight(self, onoff):
        self._vs_walk = bool(onoff)
        if not onoff:
            self._vs_focused = False
        self._vs_refresh()

    def enc_select(self):
        if not self.vs_box_editable():
            return False
        self._vs_walk = False
        self._vs_focused = True
        self._vs_refresh()
        return True

    def enc_changed(self, steps):
        return self._step(steps, False)

    def enc_outer_changed(self, steps):
        return self._step(steps, True)

    def enc_clicked(self):
        # Push: sync to the current vertical speed and end the edit. With no
        # valid vertical speed nothing is written and the box stays focused.
        if not self.vs_box_editable():
            return False
        synced = self._vssel_editor.sync()
        self._vs_refresh()
        return not synced

    def edit_focus_hit(self, global_pos):
        local = self._vs_surface().mapFromGlobal(global_pos.toPoint())
        return self.vs_box_zone().contains(QPointF(local))

    def edit_focus_key(self, key):
        """The ``focus`` action (EncoderController.focus_key): take focus on
        the box when ``key`` is VSSEL, as a touch on it would."""
        if key != self._vssel.key or not self.vs_box_editable():
            return False
        ctl = self._encoder_controller()
        return ctl is not None and ctl.touch_focus(self)

    def mousePressEvent(self, event):
        if self.vs_box_editable() \
                and self.vs_box_zone().contains(event.position()):
            ctl = self._encoder_controller()
            if ctl is not None and ctl.touch_focus(self):
                event.accept()
                return
        super().mousePressEvent(event)


class VSI_PFD(VsSelBox, QWidget):
    def __init__(self, parent=None, font_percent=0.15, font_family="DejaVu Sans Condensed"):
        super(VSI_PFD, self).__init__(parent)
        self.setStyleSheet("background-color: rgba(0, 0, 0, 0%); border: 0px")
        self.font_family = font_family
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.fontSize = int(self.width() * font_percent)
        self.font_mask = "1000"
        self.marks = [(500,"500"),(1000,"1000"),(1500,"1500"),(2000,"2000")]
        self.scaleRoot = 0.8
        self._value = 0
        self.item = bugs.item_or_failed("VS")
        self.item.valueChanged[float].connect(self.setValue)
        self._quality = bugs.BugBinding("VS", self)
        self._quality.qualityChanged.connect(self.repaint)
        # VSSEL bug (AFC4, brief section 5.5 item 5): on the scale while VS is
        # the active autopilot vertical mode on a fresh reading, gone when the
        # autopilot state goes old.
        self.vs_bug = True
        self.vs_bug_color = "#00ffff"
        self._vssel = bugs.BugBinding("VSSEL", self)
        self._vssel.changed.connect(self.update)
        self._ap = apstate.APState(parent=self)
        self._ap.changed.connect(self.update)
        # The VSSEL target box at the top of the tape (APTGT2, VsSelBox).
        self._vs_box_init()
        self.dy = 0.0

    def _vs_box_relayout(self):
        # The scale makes room for the box, so it is rebuilt.
        if self.width() > 0 and self.height() > 0:
            self._build_background()

    # --- geometry ------------------------------------------------------------

    def scale_top(self):
        """Where the scale starts: below the VSSEL box when it is shown."""
        return self.vs_box_zone().bottom() if self._vs_box else 0.0

    def scale_y(self, fpm):
        """The scale position of ``fpm``, clamped between the box and the
        bottom of the widget."""
        h = self.height()
        if fpm >= 0:
            y = h/2 - (fpm**self.scaleRoot / self.max**self.scaleRoot) * self.dy
            return max(self.scale_top(), y)
        y = h/2 + (abs(fpm)**self.scaleRoot / self.max**self.scaleRoot) * self.dy
        return min(float(h), y)

    def vs_bug_y(self):
        """Where the VSSEL bug goes, or None when it is not drawn."""
        if not self.vs_bug or not self._ap.vertical_active_is("VS"):
            return None
        if not self._vssel.drawable() or not getattr(self, "max", 0):
            return None
        return self.scale_y(self._vssel.value)

    def resizeEvent(self, event):
        self._build_background()

    def _build_background(self):
        # Just for convenience
        w = self.width()
        h = self.height()
        # We use a pixmap for the static background
        self.background = QPixmap(self.width(), self.height())
        self.background.fill(Qt.GlobalColor.transparent)
        f = QFont(self.font_family)
        if self.font_mask:
            self.fontSize = helpers.fit_to_mask(self.width()*.60,self.height()*0.05,self.font_mask,self.font_family)
            f.setPointSizeF(self.fontSize)
        else:
            f.setPixelSize(self.fontSize)
        fm = QFontMetrics(f)
        p = QPainter(self.background)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setFont(f)
        pen = QPen(QColor(direction.color("ink.primary", "#ffffff")))
        pen.setWidth(int(self.width() * 0.03))
        p.setPen(pen)
        p.setBrush(QColor(direction.color("ink.primary", "#ffffff")))
        pixelsWidth = fm.horizontalAdvance("0000")
        pixelsHigh = fm.height()

        # find max
        self.max = 0
        for mark in self.marks:
            if mark[0] > self.max: self.max = mark[0]
        # This is the vertical range in pixels. Zero stays at mid-height, in
        # line with the altimeter tape; with the VSSEL box shown the range
        # shrinks so the top label clears the box.
        self.dy = max(1.0, h/2 - pixelsHigh/2 - self.scale_top())

        def drawMark(y, s):
            p.drawLine(0, qRound(y), qRound(w-pixelsWidth*1.5), qRound(y))
            p.drawText(0, qRound(y - pixelsHigh/2), qRound(w-2), qRound(y + pixelsHigh/2), Qt.AlignmentFlag.AlignRight, s)

        drawMark(h/2, "0")
        for mark in self.marks:
            y = h/2 - (mark[0]**self.scaleRoot / self.max**self.scaleRoot) * self.dy
            drawMark(y, mark[1])
            y = h/2 + (mark[0]**self.scaleRoot / self.max**self.scaleRoot) * self.dy
            drawMark(y, mark[1])


    def paintEvent(self, event):
        w = self.width()
        h = self.height()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        # Draw the Black Background
        if direction.active():  # board only (AER-9284)
            fill = QColor(direction.get("tape.fill"))
            fill.setAlphaF(direction.get("tape.fill_alpha"))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(fill)
            rad = direction.get("tape.radius", 0.0)
            p.drawRoundedRect(QRectF(0, 0, w, h), rad, rad)
            direction.paint_tape_frame(p, QRectF(0, 0, w, h))
        else:
            p.fillRect(0, 0, w, h, QColor(0,0,0,40))

        # VS-invalid annunciation (AC 25-11B Table 4-6: loss / misleading
        # vertical speed = Major). On fail remove the moving dot and show a red
        # X so a frozen dot cannot be read as a valid vertical speed; on old/bad
        # grey the dot instead of magenta. Same fail/old/bad convention the VSI
        # dial and tape already follow. CERT1a: the X spans the whole tape and
        # the scale is blanked, like the airspeed and altitude tapes. CERT1b:
        # an expired (old) VS is frozen at its last value, so it gets the X
        # too (it used to grey the dot and leave it at the frozen rate); a
        # suspect (bad) VS keeps its dot, amber, inside an amber frame.
        # The X and the frame cover the scale; the VSSEL box above it shows
        # the target, not the vertical speed, so it stays, as the ALT SEL box
        # does over a failed altitude.
        scale = QRectF(0, self.scale_top(), w, h - self.scale_top())
        if helpers.tape_invalid(self.item):
            helpers.draw_failed_tape_x(p, scale)
            if self._vs_box:
                self._paint_vs_box(p)
            return

        # Insert Background
        p.drawPixmap(0, 0, self.background)
        if self.item.bad:
            helpers.draw_suspect_tape_frame(p, scale)

        dot_color = (QColor(helpers.SUSPECT_TAPE_COLOR) if self.item.bad
                     else QColor(Qt.GlobalColor.magenta))

        # The VSSEL bug on the left edge, notch facing the scale; the rate
        # dot is drawn after it, so the dot stays on top.
        bug_y = self.vs_bug_y()
        if bug_y is not None:
            p.save()
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QBrush(self._vssel.color(QColor(self.vs_bug_color))))
            p.drawPath(bugs.tape_bug_path(0.0, bug_y, max(5.0, w * 0.30),
                                          max(8.0, w * 0.45)))
            p.restore()

        #p.drawEllipse(QPointF(w+4, h/2), 4.0, 4.0)
        dot_size = int(self.width() * 0.4)
        try:
            y = self.scale_y(self._value)
            p.setPen(QPen(dot_color))
            p.setBrush(QBrush(dot_color))
            p.drawEllipse(QRectF(2,y-int(dot_size/2),dot_size,dot_size))
        except ZeroDivisionError:
            p.setPen(QPen(QColor(Qt.GlobalColor.gray)))
            p.setBrush(QBrush(QColor(Qt.GlobalColor.gray)))
            p.drawEllipse(QRectF(2,h/2,dot_size,dot_size))
        # Last, so a dot pegged at the top of the scale stays under the box.
        if self._vs_box:
            self._paint_vs_box(p)

    def getValue(self):
        return self._value

    def setValue(self, value):
        # NaN or inf: never stored; tape_invalid() draws the X (NANDISP1).
        if not non_finite(value):
            self._value = value
        self.update()

    value = property(getValue, setValue)

    # We don't want this responding to keystrokes
    def keyPressEvent(self, event):
        pass

    # Don't want it acting with the mouse scroll wheel either
    def wheelEvent(self, event):
        pass



class AS_Trend_Tape(QGraphicsView):
    """Vertical bar showing the rate of change of IAS, in kt/s.

    Subscribes to the IAS FIX item itself (G74 / pyEfis #403: it used to
    connect nothing, so a placed tape sat frozen at zero). The rate is the
    IAS change across the last ``trend_window`` seconds; the bar grows up
    from the centre line when accelerating and down when decelerating,
    reaching the top/bottom edge at ``max_rate`` kt/s. IAS only emits on a
    change, so a periodic sample keeps the window moving while IAS holds
    and lets an old acceleration age out. The bar is withheld while IAS is
    bad, failed or old rather than drawn from data we do not trust.
    """

    def __init__(self, parent=None, font_family="DejaVu Sans Condensed"):
        super(AS_Trend_Tape, self).__init__(parent)
        self.setStyleSheet("border: 0px")
        self.font_family = font_family
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.trend_window = 3.0     # seconds of IAS history the rate spans
        self.max_rate = 5.0         # kt/s at full scale (bar meets the edge)
        self.sample_period = 0.1    # seconds between samples while IAS holds
        self._clock = time.monotonic
        self._history = []          # (time, ias) pairs inside the window
        self._rate = 0.0
        self.scene = None

        self.item = bugs.item_or_failed("IAS")
        # NaN or inf (NANDISP1): no bar, as under a failed IAS, and the
        # history is dropped so no rate is held across it.
        self._nonfinite = non_finite(self.item.value)
        self._airspeed = 0.0 if self._nonfinite else self.item.value
        self._bad = self.item.bad
        self._old = self.item.old
        self._fail = self.item.fail
        self.item.valueChanged[float].connect(self.setAS_Trend)
        self.item.badChanged[bool].connect(self.setBad)
        self.item.oldChanged[bool].connect(self.setOld)
        self.item.failChanged[bool].connect(self.setFail)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._sample)
        self._timer.start(int(self.sample_period * 1000))

    def resizeEvent(self, event):
        w = self.width()
        h = self.height()
        self.zeroPen = QPen(QColor(Qt.GlobalColor.white))
        self.zeroPen.setWidth(4)
        self.scene = QGraphicsScene(0, 0, w, h)
        self.setScene(self.scene)
        self.redraw()

    def redraw(self):
        if self.scene is None:
            return
        w = self.width()
        h = self.height()
        self.scene.clear()
        self.scene.addRect(0, 0, w, h,
                           QPen(QColor(Qt.GlobalColor.black)), QBrush(QColor(Qt.GlobalColor.black)))
        self.scene.addLine(0, h / 2, w, h / 2, self.zeroPen)
        self.centerOn(self.scene.width() / 2, h / 2)

        # Options arrive by setattr and may be quoted YAML scalars.
        max_rate = float(self.max_rate)
        if (self._bad or self._fail or self._old or self._nonfinite
                or max_rate <= 0):
            return
        frac = max(-1.0, min(1.0, self._rate / max_rate))
        bar = frac * h / 2
        if bar == 0:
            return
        # QGraphicsScene.addRect wants a positive height: anchor the rect at
        # its top edge, above the centre line when accelerating.
        top = h / 2 - max(bar, 0)
        self.scene.addRect(w / 2, top, w / 2 - 1, abs(bar),
                           QPen(QColor(Qt.GlobalColor.white)), QBrush(QColor(Qt.GlobalColor.white)))

    def _record(self, airspeed):
        now = self._clock()
        self._history.append((now, airspeed))
        cutoff = now - float(self.trend_window)
        while len(self._history) > 1 and self._history[0][0] < cutoff:
            self._history.pop(0)
        t0, v0 = self._history[0]
        t1, v1 = self._history[-1]
        dt = t1 - t0
        self._rate = (v1 - v0) / dt if dt >= 0.1 else 0.0
        self.redraw()

    def _sample(self):
        # IAS holding steady emits no valueChanged; sample it anyway.
        if not self._nonfinite:
            self._record(self._airspeed)

    def getAS_Trend(self):
        return self._rate

    def setAS_Trend(self, airspeed):
        self._nonfinite = non_finite(airspeed)
        if self._nonfinite:
            self._history = []
            self._rate = 0.0
            self.redraw()
            return
        self._airspeed = airspeed
        self._record(airspeed)

    airspeed = property(getAS_Trend, setAS_Trend)

    def setBad(self, bad):
        self._bad = bad
        self.redraw()

    def setOld(self, old):
        self._old = old
        self.redraw()

    def setFail(self, fail):
        self._fail = fail
        self.redraw()


class Alt_Trend_Tape(VsSelBox, QGraphicsView):
    RIGHT_MARGIN = 5

    def __init__(self, parent=None, font_family="DejaVu Sans Condensed"):
        super(Alt_Trend_Tape, self).__init__(parent)
        self.setStyleSheet(
            "background-color: rgba(0, 0, 0, 0%); border: 0px")
        self.font_family = font_family
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        self.item = bugs.item_or_failed("VS")
        # NaN or inf (NANDISP1): the fail look, the value never stored; the
        # next finite value clears it. The seed takes the same guard.
        self._nonfinite = non_finite(self.item.value)
        self._vs = 0.0 if self._nonfinite else self.item.value
        # Display options (screen YAML / configurator). AC 23.1311-1C 8.11 /
        # AC 25-11B A.6: the VS scale should suit the airplane's climb and
        # descent performance -- so the range and graduations are config,
        # not constants. Labels stay in hundreds of ft/min (the tape's
        # existing convention: 2400 fpm prints as 24).
        self.maxvs = 2500           # full scale, +/- ft/min
        self.minorDiv = 100         # tick every N ft/min
        self.numberedDiv = 200      # numbered graduation every N ft/min
        self.bg_color = "#000000"
        self.bg_opacity = 100       # percent; 0 = transparent
        self.fontsize = 10
        self.indicator_line = None

        self._bad = self.item.bad
        self._old = self.item.old
        self._fail = self.item.fail
        self.myparent = parent
        self.update_period = None
        self._signals_connected = False
        # The VSSEL target box above the header (APTGT2, VsSelBox; Bill,
        # 2026-12-18: the trend tape is the VSI on the deployed panels). The
        # tape carries no VSSEL bug.
        self.vs_bug_color = "#00ffff"
        self._vssel = bugs.BugBinding("VSSEL", self)
        self._vssel.changed.connect(self.viewport().update)
        self._ap = apstate.APState(parent=self)
        self._ap.changed.connect(self.viewport().update)
        self._vs_box_init()

    def _vs_surface(self):
        return self.viewport()

    def _vs_box_width(self):
        return float(self.width() - self.RIGHT_MARGIN)

    def _vs_box_relayout(self):
        # The header and the scale move down to make room for the box.
        if getattr(self, "scene", None) is not None and self.height() > 0:
            self.resizeEvent(None)

    def resizeEvent(self, event):
        if self.update_period is None:
            self.update_period = self.myparent.get_config_item('update_period')
            if self.update_period is None:
                self.update_period = .1
            self.last_update_time = 0
        w = self.width() - self.RIGHT_MARGIN
        w_2 = w / 2
        h = self.height()

        f = QFont(self.font_family)
        f.setPixelSize(self.fontsize)
        bf = QFont(self.font_family)
        bf.setPixelSize(self.fontsize + 2)
        bf.setBold(True)

        self.scene = QGraphicsScene(0, 0, w, h)
        # A rebuild (a resize, or the VSSEL box turned on or off) drops the
        # old scene and the VS bar with it.
        self.indicator_line = None
        self.scene.setFont(f)
        # Face honours bg_color/bg_opacity (percent) like the other boxed
        # instruments: 0 = transparent, show what's behind the tape.
        bg = QColor(str(self.bg_color))
        if not bg.isValid():
            bg = QColor(Qt.GlobalColor.black)
        bg.setAlphaF(max(0.0, min(1.0, float(self.bg_opacity) / 100.0)))
        self.scene.addRect(0, 0, self.width(), h,
                           QPen(Qt.PenStyle.NoPen), QBrush(bg))
        top = self.vs_box_zone().bottom() if self._vs_box else 0.0
        t = self.scene.addText("VSI")
        t.setFont(f)
        t.setDefaultTextColor(QColor(Qt.GlobalColor.white))
        t.setX(0)
        t.setY(top)
        y = top + t.boundingRect().height() * .6

        self.vstext = self.scene.addText(str(self._vs))
        self.vstext.setFont(bf)
        self.vstext.setDefaultTextColor(QColor(Qt.GlobalColor.white))
        self.vstext.setX(0)
        self.vstext.setY(y)
        self.setVsText()
        self.top_margin = y + self.vstext.boundingRect().height() * 1.2
        remaining_height = self.height() - self.top_margin
        self.zero_y = remaining_height / 2 + self.top_margin

        # Sanitised graduation intervals: minor ticks every minorDiv ft/min,
        # numbered graduations every numberedDiv (aligned to the tick grid).
        maxvs = max(500, int(self.maxvs))
        self.maxvs = maxvs
        minor = max(25, int(self.minorDiv))
        numbered = max(minor, int(self.numberedDiv))
        self.pph = float(remaining_height) / (maxvs * 2)

        tapePen = QPen(QColor(Qt.GlobalColor.white))
        # The graduations, hidden as one under a failed VS (CERT1a).
        self._scale_items = []
        for i in range(maxvs, -maxvs - 1, -minor):
            y = self.y_offset(i)
            if i % numbered == 0:
                self._scale_items.append(
                    self.scene.addLine(w_2 + 5, y, w, y, tapePen))
                t = self.scene.addText(str(int(i / 100)))
                t.setFont(f)
                t.setDefaultTextColor(QColor(Qt.GlobalColor.white))
                t.setX(0)
                t.setY(y - t.boundingRect().height() / 2)
                self._scale_items.append(t)
            else:
                self._scale_items.append(
                    self.scene.addLine(w_2 + 10, y, w, y, tapePen))
        self._apply_fail_look()
        self.setScene(self.scene)
        if not self._signals_connected:
            # resizeEvent fires repeatedly; connect the FIX signals once.
            self.item.valueChanged[float].connect(self.setVs)
            self.item.oldChanged[bool].connect(self.setOld)
            self.item.badChanged[bool].connect(self.setBad)
            self.item.failChanged[bool].connect(self.setFail)
            self._signals_connected = True
        self.redraw()

    def y_offset(self, vs):
        return self.zero_y - vs * self.pph

    def redraw(self):
        if not self.isVisible():
            return
        now = time.time()
        if now - self.last_update_time < self.update_period:
            return
        self.last_update_time = now
        y = self.y_offset(self._vs)
        w = self.width() - self.RIGHT_MARGIN
        x = w * 6 / 7
        width = w - x
        if self._vs > 0:
            top = y
            bottom = self.zero_y
        else:
            top = self.zero_y
            bottom = y
        height = bottom - top
        if self._invalid():
            if self.indicator_line is not None:
                self.scene.removeItem(self.indicator_line)
                self.indicator_line = None
        elif self.indicator_line is None:
            self.indicator_line = self.scene.addRect(x, top, width, height,
                                                     QPen(QColor(Qt.GlobalColor.white)),
                                                     QBrush(QColor(Qt.GlobalColor.white)))
        else:
            self.indicator_line.setRect(x, top, width, height)
        self.setVsText()

    def setVs(self, vs):
        nonfinite = non_finite(vs)
        if nonfinite != self._nonfinite:
            self._nonfinite = nonfinite
            if not nonfinite:
                self._vs = vs
            self._apply_fail_look()
            self._redraw_now()
            self.viewport().update()
        elif not nonfinite and vs != self._vs:
            self._vs = vs
            self.redraw()

    vs = property(setVs)

    def setVsText(self):
        if self._invalid():
            self.vstext.setPlainText("XXX")
            self.vstext.setDefaultTextColor (QColor(Qt.GlobalColor.red))
        elif self._bad:
            # CERT1c: a suspect VS still reads, in the suspect frame's amber.
            self.vstext.setPlainText(str(int(self._vs)))
            self.vstext.setDefaultTextColor(QColor(helpers.SUSPECT_TAPE_COLOR))
        else:
            self.vstext.setPlainText(str(int(self._vs)))
            self.vstext.setDefaultTextColor (QColor(Qt.GlobalColor.white))

    def getBad(self):
        return self._bad
    def setBad(self, b):
        if self._bad != b:
            self._bad = b
            self._redraw_now()
            self.viewport().update()
    bad = property(getBad, setBad)

    def getOld(self):
        return self._old
    def setOld(self, b):
        if self._old != b:
            self._old = b
            self._apply_fail_look()
            self._redraw_now()
            self.viewport().update()
    old = property(getOld, setOld)

    def getFail(self):
        return self._fail
    def setFail(self, b):
        if self._fail != b:
            self._fail = b
            self._apply_fail_look()
            self._redraw_now()
            self.viewport().update()
    fail = property(getFail, setFail)

    def _redraw_now(self):
        """A quality-flag change bypasses redraw()'s update_period rate limit.
        Rate-limited, a flag change landing inside the window was dropped, and
        with a steady VS no later update came: the readout stayed XXX after the
        gateway recovered, or kept the last value on onset (CERT1a bench)."""
        self.last_update_time = 0
        self.redraw()

    def _invalid(self):
        """Failed, or expired (old): the VS must not be read (CERT1b). NaN
        or inf too (NANDISP1)."""
        return bool(self._fail or self._old or self._nonfinite)

    def _apply_fail_look(self):
        """CERT1a: blank the graduations and the VS bar under a failed VS.
        The header (the "VSI" label and the red XXX readout) and the face stay.
        CERT1b: the same under an expired (old) VS."""
        hide = self._invalid()
        for it in getattr(self, "_scale_items", ()):
            it.setVisible(not hide)
        if self.indicator_line is not None:
            self.indicator_line.setVisible(not hide)

    def paintEvent(self, event):
        super(Alt_Trend_Tape, self).paintEvent(event)
        invalid = self._invalid()
        p = QPainter(self.viewport())
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if (invalid or self._bad) and hasattr(self, "top_margin"):
            # CERT1a: the red X spans the scale below the header. CERT1b: a
            # suspect (bad) VS frames that same area in amber instead.
            h = self.viewport().height()
            top = min(float(self.top_margin), float(h))
            rect = QRectF(0, top,
                          self.viewport().width() - self.RIGHT_MARGIN, h - top)
            if invalid:
                helpers.draw_failed_tape_x(p, rect)
            else:
                helpers.draw_suspect_tape_frame(p, rect)
        # The box shows the target, not the vertical speed: it stays over a
        # failed VS, as the ALT SEL box does over a failed altitude.
        if self._vs_box:
            self._paint_vs_box(p)
        p.end()
