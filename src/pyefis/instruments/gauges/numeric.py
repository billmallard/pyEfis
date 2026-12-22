#  Copyright (c) 2013 Phil Birkelbach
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

from PyQt6.QtGui import *
from PyQt6.QtCore import *
from PyQt6.QtWidgets import *


from .abstract import AbstractGauge
from pyefis.instruments import helpers

#: The value formats a NumericDisplay offers (`value_format`).
VALUE_FORMATS = ("number", "h:mm")


def format_hmm(seconds, font_mask=None):
    """Seconds as hours and whole minutes, ``4:02``. The minutes are cut,
    never rounded up, so a time (an endurance) never reads longer than it
    is."""
    minutes = max(0, int(float(seconds))) // 60
    text = "%d:%02d" % divmod(minutes, 60)
    return text.rjust(len(font_mask)) if font_mask else text


class NumericDisplay(AbstractGauge):
    """Represents a simple numeric display type gauge.  The benefit of using this
       over a normal text display is that this will change colors properly when
       limits are reached or when failures occur"""
    draws_edit_marks = True
    #: "number", or "h:mm" for a key in seconds (ENDUR, FUELC4).
    value_format = "number"

    def __init__(self, parent=None, font_family="DejaVu Sans Condensed"):
        super(NumericDisplay, self).__init__(parent)
        self.font_family = font_family
        self.alignment = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        self.unitsAlignment = Qt.AlignmentFlag.AlignRight  | Qt.AlignmentFlag.AlignVCenter
        self.show_units = False
        self.small_font_percent = 0.4

    def getValueText(self):
        if self.value_format == "h:mm" and not self.encoder_selected:
            if self.failed:
                # The failed look keeps the colon, as it keeps a decimal point.
                mask = self.font_mask or "0:00"
                return "".join(c if c in ".:" else "X" for c in mask)
            return format_hmm(self.value, self.font_mask)
        return super().getValueText()

    valueText = property(getValueText)

    def resizeEvent(self, event):
        self.font_size = self.height()
        
        if self.font_mask:
            self.font_size = helpers.fit_to_mask(self.width(),self.height(),self.font_mask,self.font_family,self.units_font_mask,self.small_font_percent,True)
        self.bigFont = QFont(self.font_family)
        self.bigFont.setPointSizeF(self.font_size)
        self.smallFont = QFont(self.font_family)
        self.smallFont.setPointSizeF(qRound(self.font_size * self.small_font_percent))
        qm = QFontMetrics(self.smallFont)
        unitsWidth = qm.horizontalAdvance(self.units)

        if self.show_units:
            # TODO Edit to get the units closer to the value 
            self.valueTextRect = QRectF(0, 0, self.width()-unitsWidth-5, self.height())
            self.unitsTextRect = QRectF(self.valueTextRect.width(), 0,
                                        self.width()-self.valueTextRect.width()-2, self.height() * self.small_font_percent)
        else:
            self.valueTextRect = QRectF(0, 0, self.width(), self.height())

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        pen = QPen()
        pen.setWidth(1)
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        p.setPen(pen)

        # Draw Value
        p.setFont(self.bigFont)
        opt = QTextOption(self.alignment)
        opt.setWrapMode(QTextOption.WrapMode.NoWrap)
        if self.font_ghost_mask:
            alpha = self.valueColor.alpha()
            self.valueColor.setAlpha(self.font_ghost_alpha)
            pen.setColor(self.valueColor)
            p.setPen(pen)
            p.drawText(self.valueTextRect, self.font_ghost_mask, opt)
            self.valueColor.setAlpha(alpha)
        pen.setColor(self.valueColor)
        p.setPen(pen)
        p.drawText(self.valueTextRect, self.valueText, opt)

        # Draw Units
        if self.show_units:
            p.setFont(self.smallFont)
            opt = QTextOption(self.unitsAlignment)
            if self.units_font_ghost_mask:
                alpha = self.textColor.alpha()
                self.textColor.setAlpha(self.font_ghost_alpha)
                pen.setColor(self.textColor)
                p.setPen(pen)
                p.drawText(self.unitsTextRect, self.units_font_ghost_mask , opt)
                self.textColor.setAlpha(alpha)
                pen.setColor(self.textColor)
                p.setPen(pen)
            p.drawText(self.unitsTextRect, self.units, opt)

        self.paint_edit_marks(p)
