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
from pyefis.instruments.helpers import direction


class VerticalBar(AbstractGauge):
    def __init__(self, parent=None,min_size=True, font_family="DejaVu Sans Condensed"):
        super(VerticalBar, self).__init__(parent)
        self.font_family = font_family
        if min_size:
            self.setMinimumSize(50, 100)
        self.show_value = True
        self.show_units = True
        self.show_name = True
        self.bar_width_percent = 0.3
        self.line_width_percent = 0.5
        self.text_gap = 3
        self.small_font_percent = 0.08
        self.big_font_percent = 0.10
        self.normalizePenColor = QColor(Qt.GlobalColor.blue)
        self.normalize_range = 0
        self.normalizeReference = 0
        self._normalizeMode = False
        self.peakValue = 0.0
        self._peakMode = False
        self.peakColor = QColor(Qt.GlobalColor.magenta)
        self._oldpencolor = self.pen_good_color
        self.segments = 0
        self.segment_gap_percent = 0.012
        self.segment_alpha = 180
        # The trim look (TRIMIND1, docs/trim_indicator.md): "trim" draws a
        # dark scale with a neutral mark at 0, the takeoff band from the
        # key's takeoffLow and takeoffHigh aux, high_label and low_label at
        # the ends, and a pointer beside the scale. While the key is failed
        # or old there is no pointer, only a red X: one held at 0 would read
        # neutral. "bar" is the gauge as before.
        self.bar_style = "bar"
        self.high_label = ""
        self.low_label = ""

    def getRatio(self):
        # Return X for 1:x specifying the ratio for this instrument
        return 0.35

    def getNormalizeMode(self):
        return self._normalizeMode

    def setNormalizeMode(self, x):
        if x:
            if self._normalizeMode: return
            self._normalizeMode = True
            self._oldpencolor = self.pen_good_color
            self.pen_good_color = self.normalizePenColor
            self.normalizeReference = self.value
        else:
            self._normalizeMode = False
            self.pen_good_color = self._oldpencolor
        self.setColors()
        self.update()

    normalizeMode = property(getNormalizeMode, setNormalizeMode)

    def getPeakMode(self):
        return self._peakMode

    def setPeakMode(self, x):
        if x:
            self._peakMode = True
        else:
            self._peakMode = False
        self.update()

    peakMode = property(getPeakMode, setPeakMode)


    def setMode(self, args):
        #print(f"Seting mode for {self._dbkey}")
        if args.lower() == "normalize":
                self.normalizeMode = not self._normalizeMode
        elif args.lower() == "peak":
                self.peakMode = not self._peakMode
        elif args.lower() == "reset peak":
                self.resetPeak()
        elif args.lower() == "lean":
                self.resetPeak()
                self.normalizeMode = True
                self.peakMode = True
        elif args.lower() == "normal":
                self.normalizeMode = False
                self.peakMode = False
        else: # pragma: no cover
            pass


    def resizeEvent(self, event):
        self.barWidth = self.width() * self.bar_width_percent
        self.lineWidth = self.width() * self.line_width_percent
        self.bigFont = QFont(self.font_family)
        self.bigFont.setPixelSize(qRound(self.height() * self.big_font_percent))
        self.smallFont = QFont(self.font_family)
        self.smallFont.setPixelSize(qRound(self.height() * self.small_font_percent))
        self.unitsFont = QFont(self.font_family)
        self.unitsFont.setPixelSize(qRound(self.height() * self.small_font_percent))

        #self.barHeight = self.height() / 6
        if self.show_name:
            self.barTop = self.smallFont.pixelSize() + self.text_gap
        else:
            self.barTop = 1
        self.barBottom = self.height()
        if self.show_value:
            self.barBottom -= (self.bigFont.pixelSize() + self.text_gap)
        if self.show_units:
            self.barBottom -= (self.smallFont.pixelSize() + self.text_gap)

        self.labelFont = QFont(self.font_family)
        label_h = qRound(self.height() * self.small_font_percent)
        self.labelFont.setPixelSize(label_h)
        self.highLabelRect = self.lowLabelRect = None
        # The value and units keep the rows under the bar's full extent; a
        # low label takes a row of the bar, between it and the value.
        value_top = self.barBottom
        if self.bar_style == "trim":
            if self.high_label:
                self.highLabelRect = QRectF(0, self.barTop, self.width(), label_h)
                self.barTop += label_h + self.text_gap
            if self.low_label:
                self.barBottom -= label_h + self.text_gap
                self.lowLabelRect = QRectF(0, self.barBottom + self.text_gap,
                                           self.width(), label_h)

        self.barLeft = (self.width() - self.barWidth) / 2
        self.barRight = self.barLeft + self.barWidth
        self.lineLeft = (self.width() - self.lineWidth) / 2
        self.lineRight = self.lineLeft + self.lineWidth
        self.barHeight = self.barBottom - self.barTop

        self.nameTextRect = QRectF(0, 0, self.width(), self.smallFont.pixelSize())
        #if self.name_font_mask:
        #    self.smallFont.setPointSizeF(helpers.fit_to_mask(self.width() - self.width() / 6, self.smallFont.pixelSize(), self.name_font_mask, self.font_family))
        self.valueTextRect = QRectF(0, value_top + self.text_gap, self.width() -4, self.bigFont.pixelSize())
        if self.font_mask:
            self.bigFont.setPointSizeF(helpers.fit_to_mask(self.width() - self.width() / 6, self.bigFont.pixelSize(), self.font_mask, self.font_family))
        self.unitsTextRect = QRectF(0, self.height() - self.smallFont.pixelSize() - self.text_gap, self.width() - 4, self.smallFont.pixelSize() + self.text_gap)
        if self.name_font_mask:
            self.smallFont.setPointSizeF(helpers.fit_to_mask(self.width() - self.width() / 6, self.smallFont.pixelSize(), self.name_font_mask, self.font_family))
        if self.units_font_mask:
            self.unitsFont.setPointSizeF(helpers.fit_to_mask(self.width() - self.width() / 6, self.unitsFont.pixelSize(), self.units_font_mask, self.font_family))

        self.ballRadius = self.barWidth * 0.40
        self.ballCenter = QPointF(self.barLeft + (self.barWidth / 2), self.barBottom - (self.barWidth/2))

    def drawValue(self, p, pen):
        value_align = Qt.AlignmentFlag.AlignCenter
        p.setFont(self.bigFont)
        if self.font_ghost_mask:
            value_align = Qt.AlignmentFlag.AlignRight
            alpha = self.valueColor.alpha()
            self.valueColor.setAlpha(self.font_ghost_alpha)
            pen.setColor(self.valueColor)
            p.setPen(pen)
            p.drawText(self.valueTextRect, self.font_ghost_mask, QTextOption(value_align))
            self.valueColor.setAlpha(alpha)
        pen.setColor(self.valueColor)
        p.setPen(pen)
        p.drawText(self.valueTextRect, self.valueText, QTextOption(value_align))

    def paintEvent(self, event):
        if self.highlight_key:
            if self.highlightValid and self._highlightValue == self._rawValue:
                self.highlight = True
            else:
                self.highlight = False

        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        direction.paint_card(p, self.rect())

        pen = QPen()
        pen.setWidth(1)
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        p.setPen(pen)
        opt = QTextOption(Qt.AlignmentFlag.AlignCenter)
        if self.show_name:
            if self.name_font_ghost_mask:
                opt = QTextOption(Qt.AlignmentFlag.AlignLeft)
                alpha = self.textColor.alpha()
                self.textColor.setAlpha(self.font_ghost_alpha)
                pen.setColor(self.textColor)
                p.setPen(pen)
                p.setFont(self.smallFont)
                p.drawText(self.nameTextRect, self.name_font_ghost_mask, opt)
                self.textColor.setAlpha(alpha)
                self.name = self.name
            pen.setColor(self.textColor)
            p.setPen(pen)
            p.setFont(self.smallFont)
            p.drawText(self.nameTextRect, self.name, opt)
        if self.show_value:
            if self.peakMode and not self.failed:
                dv = self.value - self.peakValue
                if dv <= -10:
                    pen.setColor(self.peakColor)
                    p.setFont(self.bigFont)
                    p.setPen(pen)
                    p.drawText(self.valueTextRect, str(round(dv)), opt)
                else:
                    self.drawValue(p, pen)
            else:
                # Draw Value
                self.drawValue(p, pen)

        opt = QTextOption(Qt.AlignmentFlag.AlignCenter)
        pen.setColor(self.textColor)
        p.setPen(pen)
        if self.show_units:
            # Units
            if self.units_font_mask:
                opt = QTextOption(Qt.AlignmentFlag.AlignRight)
                p.setFont(self.unitsFont)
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
                
            else:
                p.setFont(self.smallFont)
                p.drawText(self.unitsTextRect, self.units, opt)

        if self.bar_style == "trim":
            self.paintTrim(p)
            return

        # Draws the bar
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        pen.setColor(self.safeColor)
        brush = self.safeColor
        p.setPen(pen)
        p.setBrush(brush)
        p.drawRect(QRectF(self.barLeft, self.barTop, self.barWidth, self.barHeight))

        # Draw Warning Bands
        pen.setColor(self.warnColor)
        brush = self.warnColor
        p.setPen(pen)
        p.setBrush(brush)
        if self.lowWarn is not None and self.lowWarn >= self.lowRange:
            x = self.interpolate(self.lowWarn, self.barHeight)
            p.drawRect(QRectF(self.barLeft, self.barBottom - x,
                              self.barWidth,
                              x + 1))
        if self.highWarn is not None and self.highWarn <= self.highRange:
            p.drawRect(QRectF(self.barLeft, self.barTop,
                              self.barWidth,
                              self.barHeight - self.interpolate(self.highWarn, self.barHeight)))

        pen.setColor(self.alarmColor)
        brush = self.alarmColor
        p.setPen(pen)
        p.setBrush(brush)
        if self.lowAlarm is not None and self.lowAlarm >= self.lowRange:
            x = self.interpolate(self.lowAlarm, self.barHeight)
            p.drawRect(QRectF(self.barLeft, self.barBottom - x,
                              self.barWidth,
                              x + 1))
        if self.highAlarm is not None and self.highAlarm <= self.highRange:
            p.drawRect(QRectF(self.barLeft, self.barTop,
                              self.barWidth,
                              self.barHeight - self.interpolate(self.highAlarm, self.barHeight)))
        if self.redDepth > 0:
            # The red band below the calibrated zero, over any low band.
            x = self.interpolate(self.lowRange, self.barHeight)
            p.drawRect(QRectF(self.barLeft, self.barBottom - x,
                              self.barWidth,
                              x + 1))
            # The zero mark, across the whole gauge, so it shows past both
            # ends of the pointer when the tank reads empty (Bill, AER-8278).
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(self.penColor)
            p.drawRect(QRectF(0, self.barBottom - x - 1, self.width(), 2))
            p.setPen(pen)

        # Draw black bars to create segments
        if self.segments > 0:
            segment_gap = self.barHeight * self.segment_gap_percent
            segment_size = (self.barHeight - (segment_gap * (self.segments - 1)))/self.segments
            p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
            pen.setColor(Qt.GlobalColor.black)
            p.setPen(pen)
            p.setBrush(Qt.GlobalColor.black)
            for segment in range(self.segments - 1):
                seg_top = self.barTop + ((segment + 1) * segment_size) + (segment * segment_gap)
                p.drawRect(QRectF(self.barLeft, seg_top, self.barWidth, segment_gap))
        # Highlight Ball
        if self.highlight:
            pen.setColor(Qt.GlobalColor.black)
            pen.setWidth(1)
            p.setPen(pen)
            p.setBrush(self.highlightColor)
            p.drawEllipse(self.ballCenter, self.ballRadius, self.ballRadius)


        # Draw Peak Value Line and text
        if self.peakMode:
            pen.setColor(QColor(Qt.GlobalColor.white))
            brush = QBrush(self.peakColor)
            pen.setWidth(1)
            p.setPen(pen)
            p.setBrush(brush)
            if self.normalizeMode and self.normalize_range > 0:
                nval = self.peakValue - self.normalizeReference
                start = self.barTop + self.barHeight / 2
                y = start - (nval * self.barHeight / self.normalize_range)
            else:
                y = self.barTop + (self.barHeight - self.interpolate(self.peakValue, self.barHeight))
            if y < self.barTop: y = self.barTop
            if y > self.barBottom: y = self.barBottom
            p.drawRect(qRound(self.lineLeft), qRound(y-2), qRound(self.lineWidth), qRound(4))

        # Indicator Line
        brush = QBrush(self.penColor)
        pen.setWidth(1)
        p.setBrush(brush)
        if self.normalizeMode and self.normalize_range > 0:
            pen.setColor(QColor(Qt.GlobalColor.gray))
            p.setPen(pen)
            nval = self._value - self.normalizeReference
            start = self.barTop + self.barHeight / 2
            x = start - (nval * self.barHeight / self.normalize_range)
        else:
            pen.setColor(QColor(Qt.GlobalColor.darkGray))
            p.setPen(pen)
            x = self.barTop + (self.barHeight - self.interpolate(self._value, self.barHeight))
        if x < self.barTop: x = self.barTop
        if x > self.barBottom: x = self.barBottom
        if not self.segments > 0:
            p.drawRect(QRectF(self.lineLeft, x-2,self.lineWidth, 4))
        else:
            # IF segmented, darken the top part of the bars from the line up
            pen.setColor(QColor(0, 0, 0, self.segment_alpha))
            p.setPen(pen)
            p.setBrush(QColor(0, 0, 0, self.segment_alpha))
            p.drawRect(QRectF(self.barLeft, self.barTop, self.barWidth, x - self.barTop))


    def valueY(self, value):
        """The y of ``value`` on the scale, held to the scale's ends."""
        y = self.barBottom - self.interpolate(value, self.barHeight)
        return min(max(y, self.barTop), self.barBottom)

    def scaleRect(self):
        return QRectF(self.barLeft, self.barTop, self.barWidth, self.barHeight)

    def pointerPolygon(self):
        """The pointer: a triangle right of the scale, its tip on the
        scale's edge at the value."""
        y = self.valueY(self._value)
        half = self.barWidth * 0.4
        return QPolygonF([QPointF(self.barRight, y),
                          QPointF(self.barRight + self.barWidth * 0.8, y - half),
                          QPointF(self.barRight + self.barWidth * 0.8, y + half)])

    def paintTrim(self, p):
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(helpers.TRIM_SCALE_COLOR)
        p.drawRect(self.scaleRect())
        band = self.takeoffBand()
        if band is not None:
            y_hi, y_lo = self.valueY(band[1]), self.valueY(band[0])
            p.setBrush(self.safeColor)
            p.drawRect(QRectF(self.barLeft, y_hi, self.barWidth, y_lo - y_hi))
        if self.scaleLow < 0 < self.highRange:
            # Neutral: across the scale and out to its left, clear of the
            # pointer on the right.
            p.setBrush(self.textColor)
            p.drawRect(QRectF(self.lineLeft, self.valueY(0) - 1,
                              self.barRight - self.lineLeft, 2))
        p.setPen(self.textColor)
        p.setFont(self.labelFont)
        opt = QTextOption(Qt.AlignmentFlag.AlignCenter)
        if self.highLabelRect is not None:
            p.drawText(self.highLabelRect, self.high_label, opt)
        if self.lowLabelRect is not None:
            p.drawText(self.lowLabelRect, self.low_label, opt)
        if self.failed:
            helpers.draw_failed_tape_x(p, self.scaleRect())
            return
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setPen(QPen(QColor(Qt.GlobalColor.black), 1))
        p.setBrush(self.penColor)
        p.drawPolygon(self.pointerPolygon())
