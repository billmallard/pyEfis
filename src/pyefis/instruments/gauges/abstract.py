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

import time

from PyQt6.QtGui import *
from PyQt6.QtCore import *
from PyQt6.QtWidgets import *

import logging

import pyavtools.fix as fix
import pyefis.hmi as hmi
from pyefis import common
from pyefis.instruments import edit_focus
from pyefis.instruments.gauges import radio_tuning
from pyefis.instruments import helpers
from pyefis.instruments.helpers import late_keys
from pyefis.instruments.helpers import direction

log = logging.getLogger(__name__)

def drawCircle(p, x, y, r, start, end):
    rect = QRectF(x - r, y - r, r * 2, r * 2)
    p.drawArc(rect, qRound(start * 16), qRound(end * 16))

class AbstractGauge(QWidget):
    # A subclass whose paintEvent calls paint_edit_marks() shows edit focus
    # with the shared ring + icon (pyEfis #308) instead of the orange text.
    draws_edit_marks = False

    def __init__(self, parent=None, font_family="DejaVu Sans Condensed"):
        super(AbstractGauge, self).__init__(parent)
        self.font_family = font_family
        self.font_ghost_mask = None #Value
        self.font_ghost_alpha = 50
        self.font_mask = None #Value
        self.units_font_mask = None #units
        self.units_font_ghost_mask = None #units
        self.name_font_mask = None #name
        self.name_font_ghost_mask = None #name 
        self.name = None
        self.highWarn = None
        self.highAlarm = None
        self.lowWarn = None
        self.lowAlarm = None
        self.highRange = 100.0
        self.lowRange = 0.0
        # The key's redDepth aux (FUELQt): a red band this deep drawn below
        # lowRange, the calibrated zero (14 CFR 25.1553, FUELT2). The
        # configurator applies the rule; the gauge only draws it. 0 = none.
        self.redDepth = 0.0
        # The key's takeoffLow and takeoffHigh aux (TRIMIND1): the trim's
        # takeoff range, from the aircraft profile. None = not set; the trim
        # look of the bar gauges draws the band only when both are set.
        self.takeoffLow = None
        self.takeoffHigh = None
        self._dbkey = None
        self.highlight_key = None
        self._highlightValue = 0.0
        # False while the highlight key is old, bad or failed: the highlight
        # is dropped, not greyed (CERT2c, Bill 2026-11-09).
        self.highlightValid = True
        self._value = 0.0
        self._rawValue = 0.0
        self.peakValue = 0.0
        self._units = ""
        self.fail = False
        # True while the key holds NaN or inf (NANDISP1): drawn as failed,
        # never stored as the value. ORed into the fail tests; the item's
        # own fail flag is left alone. The next finite value clears it.
        self._nonfinite = False
        self.bad = False
        self.old = False
        # True when the configurator found nothing for this gauge to bind to
        # (a removed tank): no FIX key, the failed-sensor look and its last
        # label (FUEL1 brief section 5, decision D3). See setUnbound().
        self.unbound = False
        # True while the gateway does not define this gauge's key: the same
        # look as unbound, but the gauge binds when the key is defined
        # (KEYLATE1). See setDbkey().
        self.key_missing = False
        self._late = None
        self.annunciate = False
        self.highlight = False
        self.peakMode = False
        self.__unitSwitching = False
        self.unitGroup = ""

        self.encoder_set_key = None
        self.encoder_multiplier = 1
        self.encoder_start_value = None
        self.encoder_revert = False
        self.encoder_item = None
        self.encoder_selected = False
        self.encoder_set_real_time = False 
        self.encoder_set_value = None # None until user has selected a value.
        # Touch-select + knob-edit (pyEfis #308): touching the gauge takes edit
        # focus; the outer ring steps encoder_multiplier * encoder_coarse_multiplier.
        self.touch_edit = False
        self.encoder_coarse_multiplier = 10
        self.enc_has_outer = False
        # A request key (TESS6): the knob writes encoder_set_key, a key the
        # radio acts on, while the gauge shows what the radio reports.  It is
        # sent as the shown value times encoder_set_scale (1000 for a MHz
        # display and a kHz key), whole for an int key.
        self.encoder_set_scale = 1
        # Radio tuning (TESS6, radio_tuning.py): 25 or 8.33 makes the knob
        # tune a radio's standby live, outer ring 1 MHz, inner one channel.
        # The gauge then keeps the knob (no edit timeout), and a push writes
        # "<seq> encoder_push_verb" to encoder_push_command, if set.
        self.encoder_radio_spacing = None
        self.encoder_push_command = None
        self.encoder_push_verb = "SWAP"
        self._tuner = None
        self._tune_timer = None
        self._radio_clock = time.monotonic
 
        # Digits that can be set, ie 000.0000; blank = step the whole value.
        # A str default, not False: apply_options coerces a YAML string to
        # the default's type, and a bool default turned "000.000" into False.
        self.encoder_num_mask = ""
        self.encoder_num_mask_blank_character = " "
        self.encoder_num_digit = 0 # current digit the user is setting
        self.encoder_num_selectors = dict() # dict that defines calid selections, used with multipl option
        self.encoder_num_enforce_multiplier = False # When true, the user can only select from digits that are valid based on the multiplier
        self.encoder_num_excluded = [] # Array of values that are not allowed, for example the frequencies above and belo 121.500
        self.encoder_num_string = str
        self.encoder_num_digit_selected = 0
        self.encoder_num_digit_options = []
        self.encoder_num_blink = False
        self.encoder_num_blink_timer = QTimer(self)
        self.encoder_num_blink_timer.timeout.connect(self.encoder_blink_event)
        self.encoder_num_require_confirm = False
        self.encoder_num_confirmed = False
        self.encoder_num_blink_time_on  = 300
        self.encoder_num_blink_time_off = 100
        self.encoder_num_8khz_channels = False
        self.encoder_num_limits = dict()
        # These properties can be modified by the parent
        self.clipping = False
        self.unitsOverride1 = None
        self.unitsOverride2 = None
        self.conversionFunction1 = lambda x: x
        self.conversionFunction2 = lambda x: x
        self.decimal_places = 1
        # All these colors can be modified by the parent
        #self.outline_color = Qt.GlobalColor.darkGray
        # These are the colors that are used when the value's
        # quality is marked as good
        self.bg_good_color = Qt.GlobalColor.black
        self.safe_good_color = Qt.GlobalColor.green
        self.warn_good_color = Qt.GlobalColor.yellow
        self.alarm_good_color = Qt.GlobalColor.red
        self.text_good_color = Qt.GlobalColor.white
        self.pen_good_color = Qt.GlobalColor.white
        self.highlight_good_color = Qt.GlobalColor.magenta

        # These colors are used for bad and fail
        self.bg_bad_color = Qt.GlobalColor.black
        self.safe_bad_color = Qt.GlobalColor.darkGray
        self.warn_bad_color = Qt.GlobalColor.darkYellow
        self.alarm_bad_color = Qt.GlobalColor.darkRed
        self.text_bad_color = Qt.GlobalColor.gray
        self.pen_bad_color = Qt.GlobalColor.gray
        self.highlight_bad_color = Qt.GlobalColor.darkMagenta

        # Annunciate changes the text color
        self.text_annunciate_color = Qt.GlobalColor.red

        # The following properties should not be changed by the user.
        # These are set real time based on changes in different states
        # like data quality, selected units or modes
        self.selectColor = None
        #self.safeColor = self.safeGoodColor
        self.unitsOverride = None
        self.conversionFunction = lambda x: x

    @property
    def scaleLow(self):
        """The bottom of the drawn scale: lowRange, or below it by the red
        band's depth."""
        return self.lowRange - self.redDepth

    def interpolate(self, value, range_):
        h = float(range_)
        l = float(self.scaleLow)
        m = float(self.highRange)
        if m != l:
            return ((value - l) / (m - l)) * h
        else:
            return 0

    def getValue(self):
        return self._value

    @property
    def failed(self):
        """Draw the fail look: the key failed, went old (a value never
        written goes old once its tol runs out), or holds NaN or inf. Old is
        removed like fail (IFLAG2, Bill 2026-12-23; FHA A8)."""
        return self.fail or self.old or self._nonfinite

    def setValue(self, value):
        self._rawValue = value
        if self.fail or self.old:
            self._value = 0.0
        elif common.non_finite(value):
            # A non-finite value takes the fail path (NANDISP1).
            if not self._nonfinite:
                self._nonfinite = True
                self._value = 0.0
                self.setColors()
                self.update()
        else:
            cvalue = self.conversionFunction(value)
            if self._nonfinite or cvalue != self._value:
                self._nonfinite = False
                if self.clipping:
                    self._value = common.bounds(self.lowRange, self.highRange, cvalue)
                else:
                    self._value = cvalue
                self.setColors()
                self.update()
        if self._value > self.peakValue:
            self.peakValue = self._value

    value = property(getValue, setValue)

    def getValueText(self):
        if self.failed:
            if self.font_mask:
                return ''.join('X' if x != '.' else x for x in self.font_mask)
            else:
                return 'xxx'
        else:
            if self.encoder_selected and self.encoder_num_mask:
                if self.encoder_num_blink:
                    #if self.encoder_num_require_confirm and self.encoder_num_confirmed: #len(self.encoder_num_digit_options) == 0:
                    if self.encoder_num_confirmed and self.encoder_num_require_confirm and self.encoder_num_digit == len(self.encoder_num_mask) - 1:
                        # Confirm selection
                        return self.encoder_num_mask_blank_character * len(self.encoder_num_mask)
                    # Blank the digit being selected now
                    if self.encoder_num_digit < len(self.encoder_num_mask) - 1:
                        return  str(self.encoder_num_string[:self.encoder_num_digit]) + self.encoder_num_mask_blank_character + str(self.encoder_num_string[int(self.encoder_num_digit) + 1:])
                    else:
                        return  str(self.encoder_num_string[:self.encoder_num_digit]) + self.encoder_num_mask_blank_character
                else:
                    # Return normal value
                    return self.encoder_num_string
            elif self._radio_target_shown():
                return self._format_value(
                    self._tuner.display_mhz(self._radio_clock(), self.value))
            elif self.encoder_selected and self._tuner is None:
                # Return normal value, in the same field width as at rest so
                # the digits do not jump when an edit starts.
                if self.font_mask != None:
                    return '{0:{1}.{2}f}'.format(float(self.encoder_set_value), len(self.font_mask), self.decimal_places)
                return '{0:.{1}f}'.format(float(self.encoder_set_value), self.decimal_places)
            else:
                # return properly formatted value
                if self.font_mask != None:
                    return '{0:{1}.{2}f}'.format(float(self.value),len(self.font_mask), self.decimal_places)
                else:
                    return '{0:.{1}f}'.format(float(self.value), self.decimal_places)

    valueText = property(getValueText)

    def _format_value(self, value):
        if self.font_mask != None:
            return '{0:{1}.{2}f}'.format(float(value), len(self.font_mask), self.decimal_places)
        return '{0:.{1}f}'.format(float(value), self.decimal_places)

    def setHighlightValue(self,value):
        self._highlightValue = value
        self.update()

    def highlightFlags(self, *args):
        # Read the configured key rather than trusting the signal argument, so
        # a key that was swapped out by setupGauge cannot drive the state.
        item = fix.db.get_item(self.highlight_key)
        self.highlightValid = not (item.old or item.bad or item.fail)
        self.update()

    def getDbkey(self):
        return self._dbkey

    def setUnbound(self):
        """Show this gauge as bound to nothing: value text ``xxx``, the bar
        held at 0 and the bad colour set, with its ``name``. It never calls
        ``fix.db.get_item``, so a stale reference cannot stop the EFIS
        booting, and nothing can clear the fail state later."""
        self.unbound = True
        self.fail = True
        self._value = 0.0
        self.setColors()

    def setDbkey(self, key):
        if self.unbound:
            return
        late_keys.cancel(self._late)
        self._late = None
        try:
            item = fix.db.get_item(key)
        except KeyError:
            # A key the gateway does not define: the unbound look, which is
            # this gauge's fail look, instead of losing the screen (IFLAG5).
            # Unlike a configured unbound, it binds if the gateway defines
            # the key later (KEYLATE1).
            log.warning("FIX key %s not in the database; shown as failed", key)
            self._dbkey = key
            self.key_missing = True
            self.fail = True
            self._value = 0.0
            self.setColors()
            self._late = late_keys.watch(key, self._bindLate)
            return
        self.key_missing = False
        item.auxChanged.connect(self.setAuxData)
        item.reportReceived.connect(self.setupGauge)
        item.annunciateChanged.connect(self.annunciateFlag)
        item.oldChanged.connect(self.oldFlag)
        item.badChanged.connect(self.badFlag)
        item.failChanged.connect(self.failFlag)

        self._dbkey = key
        if not self.encoder_set_key:
            self.encoder_set_key = key
        self.encoder_item = fix.db.get_item(self.encoder_set_key)

        self.setupGauge()

    def _bindLate(self, item):
        # The pending-key timer, on the GUI thread: the key is defined now.
        self._late = None
        if self.unbound or not self.key_missing:
            return
        self.setDbkey(self._dbkey)

    dbkey = property(getDbkey, setDbkey)

    def getUnits(self):
        if self.unitsOverride:
            return self.unitsOverride
        else:
            return self._units

    def closeEvent(self, event):
        # Ensure timers are stopped before destruction to avoid warnings/crashes
        try:
            if hasattr(self, 'encoder_num_blink_timer') and self.encoder_num_blink_timer is not None:
                self.encoder_num_blink_timer.stop()
        except Exception:
            pass
        super().closeEvent(event)

    def setUnits(self, value):
        self._units = value

    units = property(getUnits, setUnits)

    # This should get called when the gauge is created and then again
    # anytime a new report of the db item is recieved from the server
    def setupGauge(self):
        if self.unbound or self.key_missing:
            return
        item = fix.db.get_item(self.dbkey)
        # min and max should always be set for FIX Gateway data.
        if item.min: self.lowRange = self.conversionFunction(item.min)
        if item.max: self.highRange = self.conversionFunction(item.max)
        self._units = item.units
        # set the flags
        self.fail = item.fail
        self.bad = item.bad
        self.old = item.old
        self.annunciate = item.annunciate
        self.setColors()
        # set the axuliiary data and the value
        self.setAuxData(item.aux)
        self.setValue(item.value)

        # TODO We have to redo the valueChanged signals because the
        # datatype may have changed
        try:
            item.valueChanged[float].disconnect(self.setValue)
        except:
            pass # One will probably fail all the time
        try:
            item.valueChanged[int].disconnect(self.setValue)
        except:
            pass # One will probably fail all the time

        if item.dtype == float:
            item.valueChanged[float].connect(self.setValue)
        elif item.dtype == int:
            item.valueChanged[int].connect(self.setValue)

        if self.highlight_key:
            highlightItem = fix.db.get_item(self.highlight_key)
            self.setHighlightValue(highlightItem.value)

            try:
                highlightItem.valueChanged[float].disconnect(self.setHighlightValue)
            except:
                pass # One will probably fail all the time
            try:
                highlightItem.valueChanged[int].disconnect(self.setHighlightValue)
            except:
                pass # One will probably fail all the time

            if highlightItem.dtype == float:
                highlightItem.valueChanged[float].connect(self.setHighlightValue)
            elif highlightItem.dtype == int:
                highlightItem.valueChanged[int].connect(self.setHighlightValue)

            for signal in (highlightItem.oldChanged, highlightItem.badChanged,
                           highlightItem.failChanged):
                try:
                    signal.disconnect(self.highlightFlags)
                except:
                    pass # Not connected on the first setup
                signal.connect(self.highlightFlags)
            self.highlightFlags()

        if self.encoder_num_mask and self.encoder_num_enforce_multiplier:
            # We only need to re-calculate if the range changed
            if 'lowRange' not in self.encoder_num_limits and 'highRange' not in self.encoder_num_limits:
                self.encoder_num_limits['lowRange'] = self.lowRange
                self.encoder_num_limits['highRange'] = self.highRange
                self.calculate_selections()
            elif not (self.lowRange == self.encoder_num_limits['lowRange'] and self.highRange == self.encoder_num_limits['highRange']):
                self.encoder_num_limits['lowRange'] = self.lowRange
                self.encoder_num_limits['highRange'] = self.highRange
                # Recalculate selections
                self.calculate_selections()


    def setAuxData(self, auxdata):
        if "Min" in auxdata and auxdata["Min"] != None:
            self.lowRange = self.conversionFunction(auxdata["Min"])
        if "Max" in auxdata and auxdata["Max"] != None:
            self.highRange = self.conversionFunction(auxdata["Max"])
        if "lowWarn" in auxdata and auxdata["lowWarn"] != None:
            self.lowWarn = self.conversionFunction(auxdata["lowWarn"])
        if "lowAlarm" in auxdata and auxdata["lowAlarm"] != None:
            self.lowAlarm = self.conversionFunction(auxdata["lowAlarm"])
        if "highWarn" in auxdata and auxdata["highWarn"] != None:
            self.highWarn = self.conversionFunction(auxdata["highWarn"])
        if "highAlarm" in auxdata and auxdata["highAlarm"] != None:
            self.highAlarm = self.conversionFunction(auxdata["highAlarm"])
        # Absent (an older gateway), unset or 0: no band. Converted like the
        # other aux, which is right for volume only (no offset), so the aux
        # stays on FUELQt.
        depth = auxdata.get("redDepth")
        if depth is not None and depth > 0:
            self.redDepth = self.conversionFunction(depth)
        else:
            self.redDepth = 0.0
        # Absent (an older gateway) or unset: no band, never a stale one.
        self.takeoffLow = self._aux_number(auxdata, "takeoffLow")
        self.takeoffHigh = self._aux_number(auxdata, "takeoffHigh")
        self.update()

    def _aux_number(self, auxdata, name):
        value = auxdata.get(name)
        if value is None or common.non_finite(value):
            return None
        return self.conversionFunction(value)

    def takeoffBand(self):
        """The takeoff range as (low, high) within the scale, or None when
        either end is unset or they are out of order."""
        lo, hi = self.takeoffLow, self.takeoffHigh
        if lo is None or hi is None:
            return None
        lo = max(lo, self.scaleLow)
        hi = min(hi, self.highRange)
        if lo >= hi:
            return None
        return lo, hi

    def setColors(self):
        if self.bad or self.failed or self.old:
            self.bgColor = QColor(self.bg_bad_color)
            self.safeColor = self.selectColor or QColor(self.safe_bad_color)
            self.warnColor = QColor(self.warn_bad_color)
            self.alarmColor = QColor(self.alarm_bad_color)
            self.textColor = self.selectColor or QColor(self.text_bad_color)
            self.penColor = QColor(self.pen_bad_color)
            self.highlightColor = QColor(self.highlight_bad_color)
        else:
            self.bgColor = self.selectColor or QColor(self.bg_good_color)
            self.safeColor = self.selectColor or QColor(self.safe_good_color)
            self.warnColor = QColor(self.warn_good_color)
            self.alarmColor = QColor(self.alarm_good_color)
            self.textColor = self.selectColor or QColor(self.text_good_color)
            self.penColor = QColor(self.pen_good_color)
            self.highlightColor = QColor(self.highlight_good_color)
            if direction.active() and not self.selectColor:
                # Board only (AER-9284): good-state ink. The bad, failed and
                # annunciate looks above and below are left alone.
                self.textColor = QColor(direction.color("ink.secondary", "#ffffff"))
                self.penColor = QColor(direction.color("ink.primary", "#ffffff"))
        if self.annunciate and not self.failed:
            self.textColor = self.selectColor or QColor(self.text_annunciate_color)

        self.valueColor = self.textColor
        if (direction.active() and not self.selectColor and not self.annunciate
                and not (self.bad or self.failed or self.old)):
            self.valueColor = QColor(direction.color("ink.primary", "#ffffff"))
        if self.lowWarn != None and self.value < self.lowWarn:
            self.valueColor = self.warnColor
        if self.highWarn != None and self.value > self.highWarn:
            self.valueColor = self.warnColor
        if self.lowAlarm != None and self.value < self.lowAlarm:
            self.valueColor = self.alarmColor
        if self.highAlarm != None and self.value > self.highAlarm:
            self.valueColor = self.alarmColor
        # A bad value is suspect, not removed: its number stays, in the
        # tapes' amber, never a limit colour (IFLAG2, FHA A8).
        if self.bad and not self.failed:
            self.valueColor = QColor(helpers.SUSPECT_TAPE_COLOR)

        self.update()

    def annunciateFlag(self, flag):
        self.annunciate = flag
        self.setColors()

    def failFlag(self, flag):
        self.fail = flag
        if flag:
            self.setValue(0.0)
        else:
            self.setValue(fix.db.get_item(self.dbkey).value)
        self.setColors()

    def badFlag(self, flag):
        self.bad = flag
        self.setColors()

    def oldFlag(self, flag):
        # Old removes the value, as fail does (IFLAG2).
        self.old = flag
        if flag:
            self.setValue(0.0)
        else:
            self.setValue(fix.db.get_item(self.dbkey).value)
        self.setColors()

    def resetPeak(self):
        self.peakValue = self.value
        self.update()

    def setUnitSwitching(self):
        """When this function is called the unit switching features are used"""
        self.__currentUnits = 1
        self.unitsOverride = self.unitsOverride1
        self.conversionFunction = self.conversionFunction1
        hmi.actions.setInstUnits.connect(self.setUnits)
        self.update()

    def setUnits(self, args):
        if self.unbound or self.key_missing:
            return
        x = args.split(':')
        command = x[1].lower()
        names = x[0].split(',')
        if self.dbkey in names or '*' in names or self.unitGroup in names:
            item = fix.db.get_item(self.dbkey)
            if command == "toggle":
                if self.__currentUnits == 1:
                    self.unitsOverride = self.unitsOverride2
                    self.conversionFunction = self.conversionFunction2
                    self.__currentUnits = 2
                else:
                    self.unitsOverride = self.unitsOverride1
                    self.conversionFunction = self.conversionFunction1
                    self.__currentUnits = 1
            elif command == str(self.unitsOverride1).lower():
                self.unitsOverride = self.unitsOverride1
                self.conversionFunction = self.conversionFunction1
                self.__currentUnits = 1
            elif command == str(self.unitsOverride2).lower():
                self.unitsOverride = self.unitsOverride2
                self.conversionFunction = self.conversionFunction2
                self.__currentUnits = 2
            self.setAuxData(item.aux) # Trigger conversion for aux data
            self.value = item.value # Trigger the conversion for value


    # This instrument is selectable
    def enc_selectable(self):
        # An unbound gauge, or one whose key is missing, has no key to edit.
        return not (self.unbound or self.key_missing)


    # Highlight this instrument to show it is the current selection
    def enc_highlight(self,onoff):
        if onoff:
            self.selectColor = QColor('orange')
        else:
            # Timed out to final value selected
            self.selectColor = None
            if self.encoder_selected and self._radio():
                # Nothing to commit or revert: every detent was sent, and a
                # held-back last target still goes out on its timer.
                self.encoder_selected = False
            elif self.encoder_selected:
                if self.encoder_revert:
                    # Timed out making selection, set value back to what it
                    # was before.  A request key was never sent anything
                    # unless the knob wrote while turning: nothing to undo.
                    if not self._encoder_requests() or self.encoder_set_real_time:
                        self._encoder_write(self.encoder_start_value)
                else:
                    # Set to value user selected
                    self._encoder_write(self.encoder_set_value)
                # Reset the states
                self.encoder_selected = False
                self.encoder_num_blink_timer.stop()
                self.encoder_num_blink = False
        # update the display
        self.setColors()
        self.update()

    def enc_select(self):
        # Called when the user selects to interact with this item
        if self.draws_edit_marks:
            # The focus ring + icon mark the edit; drop the orange walk colour.
            self.selectColor = None
            self.setColors()
        self.encoder_item = fix.db.get_item(self.encoder_set_key)
        if self._radio():
            # Live tuning: no pending value to commit or revert.
            self.encoder_selected = True
            self.update()
            return True
        # Save current value so it can be reverted
        self.encoder_start_value = self.value #encoder_item.value
        self.encoder_revert = True
        self.encoder_selected = True
        if self.encoder_num_mask:
            # User will select individual digits
            # Setup that state
            self.encoder_num_string = self.encoder_num_mask
            self.encoder_num_blink_timer.start(self.encoder_num_blink_time_on)
            self.encoder_num_digit_selected = 0
            self.encoder_num_digit = 0
            self.encoder_num_confirmed = False
            self.set_encoder_value()
            self.update()
        else:
            # Set the initial value to the current value
            self.encoder_set_value = self.encoder_start_value
        return True


    def enc_changed(self,data):
        if self._radio():
            return self._radio_detent(inner=data)
        if self.encoder_num_mask:
            if len(self.encoder_num_digit_options) == 0:
                # We can only get here if confirm is required and while waiting for
                # user to confirm they turned the encoder
                # Treat this like they want to exit not confirm
                return False
            # Here we need to deal with changing individual digits.
            if data == 0:
                # Nothing to do if data is zero
                return True
            # Change the selected digit
            if data > 0:
                if self.encoder_num_digit_selected == len(self.encoder_num_digit_options) - 1:
                    self.encoder_num_digit_selected = 0
                else:
                    self.encoder_num_digit_selected = self.encoder_num_digit_selected + 1
            else:
                if self.encoder_num_digit_selected == 0:
                    self.encoder_num_digit_selected = len(self.encoder_num_digit_options) - 1
                else:
                    self.encoder_num_digit_selected = self.encoder_num_digit_selected - 1
            # Update the display
            self.set_encoder_value()
            self.update()
            return True
        else:
            return self._encoder_step(self.encoder_multiplier * data)

    def _encoder_step(self, delta):
        # Set the value
        value = self.encoder_set_value + delta
        if self.clipping:
            self.encoder_set_value = common.bounds(self.lowRange, self.highRange, value)
        else:
            self.encoder_set_value = value
        self.update()
        if self.encoder_set_real_time:
            self._encoder_write(self.encoder_set_value)
        return True

    # --- radio tuning (TESS6) -------------------------------------------

    def _radio(self):
        """True when this gauge tunes a radio live (encoder_radio_spacing)."""
        if self.encoder_radio_spacing in (None, ""):
            return False
        if self._tuner is None:
            spacing = float(self.encoder_radio_spacing)
            spacing = radio_tuning.SPACING_833 if spacing < 10 else radio_tuning.SPACING_25
            self._tuner = radio_tuning.Tuner(spacing)
            self._tune_timer = QTimer(self)
            self._tune_timer.setSingleShot(True)
            self._tune_timer.timeout.connect(self._radio_tick)
        return True

    @property
    def enc_holds_focus(self):
        """A radio's standby knob keeps the knob until focus moves away: the
        encoder controller starts no edit timeout for it."""
        return self._radio()

    def _radio_target_shown(self):
        return (self._tuner is not None
                and self._tuner.active(self._radio_clock()))

    def _radio_detent(self, inner=0, outer=0):
        if not (inner or outer):
            return True
        if self._nonfinite:
            # No frequency to step from (NANDISP1): tune nothing.
            return True
        self._tuner.detent(self._radio_clock(), self.value, inner=inner, outer=outer)
        self._radio_tick()
        return True

    def _radio_tick(self):
        """Send the newest target if it is due, repaint, and wake again for
        a held-back send or the display going back to the report."""
        now = self._radio_clock()
        khz = self._tuner.due(now)
        if khz is not None:
            self._encoder_write(khz / 1000.0)
        self.update()
        wait = self._tuner.next_wake(now)
        if wait is not None:
            self._tune_timer.start(int(wait * 1000) + 1)

    def _radio_push(self):
        """The knob's push: a command to the radio (SWAP, by default)."""
        if self.encoder_push_command:
            item = fix.db.get_item(self.encoder_push_command)
            item.value = radio_tuning.command_line(item.value, self.encoder_push_verb)
            item.output_value()
        return True

    def _encoder_requests(self):
        """True when the knob writes a key other than the one shown: a
        request to a device that reports the shown key."""
        return self.encoder_set_key not in (None, getattr(self, "_dbkey", None))

    def _encoder_write(self, value):
        """Send `value`, on the gauge's own scale, to the knob's key."""
        item = self.encoder_item
        if self._nonfinite or common.non_finite(value):
            # A step from an unavailable value writes nothing (NANDISP1).
            return
        value = value * self.encoder_set_scale
        if item.dtype is int:
            value = int(round(value))
        item.value = value
        # output the value to fix gateway
        item.output_value()

    def enc_outer_changed(self, data):
        if self._radio():
            return self._radio_detent(outer=data)
        # Outer ring = coarse step. In digit-mask mode it moves through the
        # digit choices exactly as the inner knob does.
        if self.encoder_num_mask:
            return self.enc_changed(data)
        return self._encoder_step(
            self.encoder_multiplier * self.encoder_coarse_multiplier * data)

    def edit_focus_key(self, key):
        """The ``focus`` action (EncoderController.focus_key): take the knob
        when this gauge edits ``key``, as a touch on it would.  It edits the
        key it shows and the one its knob writes.  Only a touch-edit gauge
        answers, the same gauges a touch gives the knob to."""
        if not (self.touch_edit and self.encoder_set_key and key):
            return False
        if key not in (self.encoder_set_key, getattr(self, "_dbkey", None)):
            return False
        ctl = self._encoder_controller()
        return ctl is not None and bool(ctl.touch_focus(self))

    def mousePressEvent(self, event):
        if self.touch_edit and self.encoder_set_key:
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

    def paint_edit_marks(self, painter):
        """The shared focus ring + icon (or the at-rest hint) for this gauge;
        call at the end of paintEvent."""
        if not (self.touch_edit or self.encoder_selected):
            return
        edit_focus.draw_edit_marks(
            painter, edit_focus.inset_for_marks(self.rect()),
            focused=self.encoder_selected, bounds=QRectF(self.rect()))

    def enc_clicked(self):
        if self._radio():
            return self._radio_push()
        if self.encoder_num_mask:
            # make the selection permenant
            if self.encoder_num_confirmed:
                # Need to finalize the selection
                self.encoder_revert = False 
            else:
                # Move to the next digit
                if self.encoder_num_digit < len(self.encoder_num_mask) - 1:
                    self.encoder_num_digit_selected = 0
                    self.set_encoder_value(clicked=True)
                    if self.encoder_num_confirmed and not self.encoder_num_require_confirm:
                        # Only one digit was possible and we do not need final confirm
                        # Done
                        self.update()
                        self.encoder_revert = False
        
                else:
                    if not self.encoder_num_require_confirm:
                        # User selected last digit
                        # We do not need final confirm
                        # Done
                        self.update()
                        self.encoder_revert = False
                    else:
                        # The user is selecting the last digit, and we need
                        # one more click for final confirmation.
                        self.set_encoder_value(clicked=True)
                        self.update()
                        self.encoder_revert = True
            if not self.encoder_revert:
                # Something above decided we have a final selection
                # Save the current value
                if self.clipping:
                    self.encoder_set_value = common.bounds(self.lowRange, self.highRange, float(self.encoder_num_string))
                else:
                    self.encoder_set_value = float(self.encoder_num_string)
            # Return control to the caller, or not
            return self.encoder_revert
        else:
            # Return control back to caller
            self.encoder_revert = False
            return False

    def freq_to_channel(self,frequency):
        # Converts a 8,33khz frequency to the standard 3 decimal channel number
        # If the frequency match a 25khz spacign frequency, add 0.005 to the frequency to get the channel number
        # All other numbers are rounded to the nearest multiple of 0.005
        # The last two digits are always one of:
        # 0.005, 0.010, 0.015, 0.030, 0.035, 0.040, 0.055, 0.060, 0.065, 0.080, 0.085, 0.090
        # NOTE:
        # Need to do more research but it seems like a few 25khz channels are still valid on 8,33khz radios.
        # In some docs I've read 121.5Mhz is one exception, 123,1Mhz alt for search and rescue, 
        # and in NATO member states 122.100Mhz is to remain 25khz spacing
        # VHF digital link (VDL) frequencies (136,725 MHz, 136,775 MHz, 136,825MHz, 136,875 MHz, 136,925 MHz and 136,975 MHz)
        # ACARS 131,525 MHz, 131,725 MHz and 131,825 MHz)
        # I am not sure if that list is complete and also not sure if the 8.33Khz channels that occupy
        # those 25khz frequencies are not allowed, I'd assume so but I need to read more.

        m = 0.005
        i = frequency // m
        mult1 = (i + 1) * m
        mult2 = i * m
        if abs(mult2 - frequency) <= abs(mult1 - frequency):
            final = mult2
        else:
            final = mult1
        if (int(final * 1000) % 25 ) == 0:
            final = m + final
        return float(final)


    def calculate_selections(self):
        count = 0
        # builds a nested dict that will contain all valid digit selections.
        # We build a string of each valid value to populate the dict
        # The keys of the dict are the allowed digits.
        # The last dict ends in a list of valid characters, the list
        # is the valid digits for the last digit.
        # Perhaps someone has some mathmatical way to calculate this?
        # While this is brute force, it does not add any noticable slowdown
        # to the application.

        # We might also need to add additional strings and possibly exclusions
        # to make this feature complete for radio tuning

        #always start with an empty dict
        build = dict()
        while self.lowRange + ( count * self.encoder_multiplier ) <= self.highRange:
            # build a string for the number
            if self.decimal_places > 0:
                if self.encoder_num_8khz_channels:
                    # 8,33 spacing uses channels, not the actual frequency on the tuning display.
                    # This is to distinguish 8.33 frequencies from 25khz frequencies.
                    string = "{num:0{t}.{d}f}".format(num=self.freq_to_channel(self.lowRange + (count * self.encoder_multiplier)), t=len(self.encoder_num_mask), d=self.decimal_places)
                else:
                    string = "{num:0{t}.{d}f}".format(num=(self.lowRange + (count * self.encoder_multiplier)), t=len(self.encoder_num_mask), d=self.decimal_places)
            else:
                string = "{num:0{t}.0f}".format(num=(self.lowRange + (count * self.encoder_multiplier)), t=len(self.encoder_num_mask))
            current = build
            # loop over each digit of the mask
            for x in range(0, len((self.encoder_num_mask))):
                # The last digit is added to an list in the dict
                if x == len(self.encoder_num_mask) - 1:
                    if string[x] not in current:
                        current.append(string[x])
                    continue
                # If this digit is not saved, save it to the dict.
                if string[x] not in current:
                    if x == len(self.encoder_num_mask) - 2:
                        # The nested dict ends with a list
                        current[string[x]] = []
                    else:
                        # add nested dict
                        current[string[x]] = dict()
                current=current[string[x]]
            # Increment to the next number and repeat
            count = count + 1
        #Update the number selectors
        self.encoder_num_selectors = build

    def allowed_digits(self):
        # Returns the digits the user can select from
        current = self.encoder_num_selectors
        # First digit is the key names
        if self.encoder_num_digit == 0:
            return list(current.keys())
        # Follow the nested dict until we get to the digit we want
        for x in range(0, self.encoder_num_digit ):
            current = current[self.encoder_num_string[x]]
        if isinstance(current,list):
            # The last set of digits are a list already
            return current
        else:
            # All other digits the valid selections are the key names
            return list(current.keys())
        
    def set_encoder_value(self,clicked=False):
        start_digit = self.encoder_num_digit
        # Increment the count if clicked and not on last digit
        if clicked and self.encoder_num_digit < len(self.encoder_num_mask) - 1:
            self.encoder_num_digit = self.encoder_num_digit + 1
        # This set the string that will be displayed on the screen
        # when a user is selecting an individual digit
        digit_found = False
        allow = []
        while not digit_found and self.encoder_num_digit <= len(self.encoder_num_mask) - 1:
            allow = self.allowed_digits()
            if len(allow) == 0:
                # No valid digit, so skip it and move to next digit
                if self.encoder_num_digit < len(self.encoder_num_mask) - 1:
                    self.encoder_num_digit = self.encoder_num_digit + 1
                else:
                    break
                self.encoder_num_digit_selected = 0
                continue
                
            if len(allow) == 1:
                # Only one digit is valid so it is auto-selected and we move to the next digit
                self.encoder_num_string = str(self.encoder_num_string[:self.encoder_num_digit]) + str(allow[0]) + str(self.encoder_num_string[int(self.encoder_num_digit) + 1:])
                if self.encoder_num_digit < len(self.encoder_num_mask) - 1:
                    self.encoder_num_digit = self.encoder_num_digit + 1
                else:
                    break
                self.encoder_num_digit_selected = 0
                continue
            digit_found = True
        self.encoder_num_digit_options = allow
        if len(allow) == 0:
            return
        if self.encoder_num_digit < len(self.encoder_num_mask) - 1:
            # not the last digit
            # create the string with selected digit
            self.encoder_num_string = str(self.encoder_num_string[:self.encoder_num_digit]) + str(allow[self.encoder_num_digit_selected]) + str(self.encoder_num_string[int(self.encoder_num_digit) + 1:])
        else:
            # the last digit
            # create the screen with the selected digit
            self.encoder_num_string = str(self.encoder_num_string[:self.encoder_num_digit]) + str(allow[self.encoder_num_digit_selected])
            if start_digit == self.encoder_num_digit:
                # Came here with the same digit to select
                if clicked:
                    # If we got here from click, rather than encoder change, confirm the click
                    self.encoder_num_confirmed = True
            elif len(allow) == 1:
                # We selected some previous digit and now the last digit can only be one value
                self.encoder_num_confirmed = True
       
    def encoder_blink_event(self):
        # Called from the blink timer
        self.encoder_num_blink = not self.encoder_num_blink 
        if self.encoder_num_blink:
            self.encoder_num_blink_timer.start(self.encoder_num_blink_time_off)
        else:
            self.encoder_num_blink_timer.start(self.encoder_num_blink_time_on)
        # update the display
        self.update()
