#  Copyright (c) 2023 Eric Blevins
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

# This implements a dynamice interactive button.
# It can change states based on data in FIX, it can display data and act as a button for user iput.
# 
import time
import threading

from PyQt6.QtGui import *
from PyQt6.QtCore import *
from PyQt6.QtWidgets import *

import logging
import pyavtools.fix as fix
logger=logging.getLogger(__name__)

import yaml
import os
import pathlib
import re
from pyefis import hmi
import time
from pyefis.instruments import helpers
from pyefis.instruments import conditions
from pyefis.instruments.helpers import bugs

# A toggle whose key is old or failed draws in these, its state removed
# (IFLAG10).
FLAGGED_BG = "#505050"
FLAGGED_FG = "#a0a0a0"


class Button(QWidget):
    def __init__(self, parent=None, config_file=None, config=None, font_family="DejaVu Sans Condensed",
                 font_percent=None):
        super(Button, self).__init__(parent)

        self.parent = parent
        self.font_family = font_family
        # Font size: a multiplier on the label size setStyle() derives (see
        # there). apply_options also setattr's it after construction.
        self.font_percent = font_percent
        self.font_mask = None
        self.font_size = None
        # A button is defined either by an external YAML file (config_file --
        # hand-authored panels) or by an inline options dict (config -- authored
        # in the configurator). Inline wins when supplied.
        if config is None:
          with open(config_file) as f:
            config = yaml.load(f, Loader=yaml.SafeLoader)
        self._conditions = config.get('conditions', [])
        self.config = config
        self._button = QPushButton(self) #self.config['text'], self)
        self._style = dict()
        self._style['bg'] = QColor(self.config.get('bg_color',"lightgray"))
        self._style['fg'] = QColor(self.config.get('fg_color',"black"))
        self._style['transparent'] = self.config.get('transparent',False)
        self._buttonhide = self.config.get("hover_show", False)
        self._title = ""
        self._toggle = False
        # Repalce {id} in the dbkey so we can have different 
        # button names per node without having 
        # to duplicate all buttons.
        dbkey = self.config['dbkey'].replace('{id}', str(self.parent.parent.nodeID))
        # A key the gateway does not define: the button still builds, so the
        # screen around it survives, but stays disabled, since a press could
        # reach nothing (IFLAG5).
        try:
            self._dbkey = fix.db.get_item(dbkey)
            self._missing = False
        except KeyError:
            self._dbkey = bugs.item_or_failed(dbkey, dtype="bool")
            self._missing = True
        time.sleep(0.01)
        #self._button.setChecked(self._dbkey.value)

        #self._dbkey.valueChanged[bool].connect(self.dbkeyChanged)

        self._repeat = False
        # Normalise once so a config that omits `type` (the configurator writes
        # only non-default options) defaults to 'simple' -- matching the schema
        # default -- instead of KeyError'ing on the elif below.
        btype = self.config.get('type', 'simple')
        if btype == 'toggle':
            self._toggle = True
            self._button.setCheckable(True)
            # toggled reacts to setChecked where clicked does not
            # Helps to prevent erronious recursion
            # However not using toggled for toggle buttons breaks
            # things such as encoder navigation
            self._button.toggled.connect(self.buttonToggled)
            if hmi.data.binds(self._dbkey.key):
                hmi.data.release(self._dbkey.key,
                                 "a toggle button uses it ({})".format(self.config.get('text', '')))

        elif btype == 'simple':
            self._button.setCheckable(False)
            self._button.clicked.connect(self.buttonToggled)
        elif btype == 'repeat':
            self._repeat = True
            self._button.pressed.connect(self.buttonToggled)
            self._button.setAutoRepeat(True)
            self._button.setAutoRepeatInterval(self.config.get('repeat_interval', 300))
            self._button.setAutoRepeatDelay(self.config.get('repeat_delay', 300))
        else:
            raise SyntaxError(f"Unknown button type '{btype}'")
        self._button.setEnabled(not (self._missing or self._flagged()))
        #self._dbkey = fix.db.get_item(self.config['dbkey'])
        #self._dbkey.valueChanged[bool].connect(self.dbkeyChanged)

        self._db = dict() #All the fix db items
        self._db_data = dict() #All the fix db data for use in pycond
        self.condition_keys = self.config.get('condition_keys', [])
        # The style last handed to Qt; setStyle re-applies only on a change
        # (BTNPERF1).
        self._applied_sheet = None
        self._applied_font = None
        self._in_conditions = False
        self._reads = self._names_read()
        self.initDB()
        self.setStyle('set text', self.config['text'])
        # On startup set button back to proper state
        self._button.setChecked(bool(self._dbkey.value) and not self._flagged())
        self._dbkey.valueChanged[bool].connect(self.dbkeyChanged)
        # Through the shared subscription (ARCHG4): only old and fail act.
        conditions.connect_item(self._dbkey, self._dbkeySignal)
        self.processConditions()

    def enterEvent(self, QEvent):
        if self._buttonhide:
            # Show menu if hover over it
            fix.db.set_value('HIDEBUTTON', False)

    def _flagged(self):
        # A toggle shows its key's state; once the key's writer stopped (old)
        # or failed, that may not be the gateway's state now (IFLAG10). A
        # missing key's stand-in is failed, so it is flagged too. A simple or
        # repeat button shows no state, and its press is often local (a
        # screen change), so a lost gateway leaves it working.
        return self._toggle and bool(self._dbkey.old or self._dbkey.fail)

    def _dbkeySignal(self, key, signal):
        if signal in ("old", "fail"):
            self.dbkeyFlagChanged()

    def dbkeyFlagChanged(self, state=None):
        # Flagged, the button cannot act and shows no state; cleared, it
        # takes up its key's value again.
        flagged = self._flagged()
        self._button.setEnabled(not (self._missing or flagged))
        if self._toggle:
            with QSignalBlocker(self._button):
                self._button.setChecked(bool(self._dbkey.value) and not flagged)
        self._db_data[self._dbkey.key] = self._dbkey.value
        self.processConditions()

    def isEnabled(self):
        return self._button.isEnabled()

    def initDB(self):
        # init self._db and connect to signals; the state dict is the shared
        # conditions grammar's (instruments/conditions.py)
        for key in self.condition_keys:
            self._db[key] = bugs.item_or_failed(key)
            # Setup connections first
            conditions.connect_item(self._db[key], lambda key, signal: self.dataChanged(key=key, signal=signal))
            self._db_data.update(conditions.item_fields(self._db[key]))
        self._db_data[self._dbkey.key] = self._dbkey.value
        time.sleep(0.01)

    def _names_read(self):
        # Every state-dict name the conditions can read: the `when` strings
        # and the {KEY} fields of a `set text`.
        names = set()
        for cond in self._conditions:
            if isinstance(cond, dict) and isinstance(cond.get('when'), str):
                names |= conditions.names_read(cond['when'])
            for act in (cond.get('actions') or []) if isinstance(cond, dict) else []:
                if isinstance(act, dict) and 'set text' in act:
                    names |= set(re.findall(r"{([^{}]+)}", str(act['set text'])))
        return names

    def dataChanged(self,key=None,signal=None):
        logger.debug(f"dataChanged key={key} signal={signal}")
        if key in self._db:
            changed = conditions.refresh_field(self._db_data, self._db[key], signal)
            # A change no condition reads (a CHT value, when the conditions
            # read only CHT.annunciate) leaves every result as it was, so the
            # conditions are not re-run. A live engine source moves those
            # values several times a second (BTNPERF1).
            if (not (changed & self._reads)
                    and self._db_data.get('SCREEN') == self.parent.screenName
                    and self._db_data.get('DBKEY') == self._dbkey.value):
                return
        self.processConditions()

    def resizeEvent(self,event):
        self._button.resize(self.width(), self.height())
        self.font_size = None
        self.setStyle()

    def setTitle(self, title):
        if self._title != title:
            self._title = title
            for t,d in self._db_data.items():
                self._title = re.sub(f"{{{t}}}", str(d), self._title)
            self._button.setText(self._title)

    def getTitle(self):
        return self._title

    title = property(getTitle,setTitle)

    def buttonToggled(self):
        # Button can be toggled by _dbkey or by clicking the button
        # Make sure they stay in sync
        logger.debug(f"{self._button.text()}:buttonToggled:self._button.isChecked({self._button.isChecked()})")
        if not self.isVisible() or self._missing or self._flagged(): return

        # Toggle button toggled
        if self._toggle and self._button.isChecked() != self._dbkey.value:
            with QSignalBlocker(self._dbkey):
                fix.db.set_value(self._dbkey.key, self._button.isChecked())
                self._dbkey.output_value()
            # Now we evaluate conditions and update the button style/text/state
            self.processConditions(True)

        elif not self._toggle:
            # Simple button
            self.processConditions(True)


    def dbkeyChanged(self,data):
        if self._dbkey.bad or self._flagged():
            return
        # The same button configuration might be used on multiple screens
        # Only buttons on the active screen should be changing.
        logger.debug(f"{self._button.text()}:dbkeyChanged:data={data}:self._button.isChecked({self._button.isChecked()})")
        self._db_data[self._dbkey.key] = self._dbkey.value
        #self._dbkey.output_value()

        if not self.isVisible(): return
        # A data binding on this key acts on every screen (DSP2); acting here
        # too would step twice while the button shows.  The button still
        # draws pressed while the key is held, as before; setDown emits no
        # signal, so nothing runs.  A touch still acts through buttonToggled.
        # A toggle keeps following its key.
        if not self._toggle and hmi.data.binds(self._dbkey.key):
            if self._repeat:
                self._button.setDown(bool(self._dbkey.value))
            return
        #self._db_data[self._dbkey.key] = self._dbkey.value
        if self._toggle and self._button.isChecked() == self._dbkey.value:
            #This is a recursive call do nothing
            logger.debug(f"{self._button.text()}:recursive:data={data}:self._button.isChecked({self._button.isChecked()})")
            return
        elif self._repeat:
            # Drive the button as a finger would: the press acts once through
            # buttonToggled and starts the button's own auto-repeat, and the
            # release stops it.  Acting here as well stepped three times per
            # pulse (AER-6675).
            # Physical button would need to only set True while button is pressed, then set to False when released
            if self._dbkey.value:
                event = QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(0,0), Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier);
            else:
                event = QMouseEvent(QEvent.Type.MouseButtonRelease, QPointF(0,0), Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier);
            QApplication.sendEvent(self._button, event);
        else:
            logger.debug(f"{self._button.text()}:toggled:data={data}:self._button.isChecked({self._button.isChecked()})")
            if not self._toggle:
                # Only take action if changing from False to True
                if not self._dbkey.value: 
                    logger.debug(f"Data is: {data}")
                    return

                logger.debug(f"data:{data} self._dbkey.value:{self._dbkey.value}")
                # Block signal to prevent recursive call
                with QSignalBlocker(self._dbkey):
                    self._dbkey.value = False
            self._button.setChecked(self._dbkey.value)
            self.processConditions(True)

    def showEvent(self,event):
        self.processConditions()
        # Do we need to only do this for toggle buttons?
        if self._toggle: 
            self._button.setChecked(bool(self._dbkey.value) and not self._flagged())

    def processConditions(self,clicked=False):
        # The actions of one pass can restyle the button several times (grey,
        # then red on an annunciation); only the style it ends on is applied.
        self._in_conditions = True
        try:
            self._processConditions(clicked)
        finally:
            self._in_conditions = False
        self._applyStyle()

    def _processConditions(self,clicked):
        self._db_data['SCREEN'] = self.parent.screenName
        self._db_data['CLICKED'] = clicked
        self._db_data['DBKEY'] = self._dbkey.value 
        self._db_data["PREVIOUS_CONDITION"] = False
        logger.debug(f"{self._dbkey.key}:{self._dbkey.value}")
        for cond in self._conditions:
            if 'when' in cond:
                if type(cond['when']) == str:
                    if conditions.evaluate(cond['when'], self._db_data):
                        self._db_data["PREVIOUS_CONDITION"] = True
                        logger.debug(f"{self.parent.parent.getRunningScreen()}:{self._dbkey.key}:{cond['when']} = True")
                        self.processActions(cond['actions'])
                        logger.debug(f"{self.parent.parent.getRunningScreen()}:{self._dbkey.key}:{cond['when']} conditions processed")
                        if not cond.get('continue', False): 
                            logger.debug(f"{self.parent.parent.getRunningScreen()}:{self._dbkey.key}:{cond['when']} Does not continue")
                            return
                        else:
                            logger.debug(f"{self.parent.parent.getRunningScreen()}:{self._dbkey.key}:{cond['when']} continues")
                    else:
                        self._db_data["PREVIOUS_CONDITION"] = False
                        logger.debug(f"{self.parent.parent.getRunningScreen()}:{self._dbkey.key}:{cond['when']} = False")
                elif type(cond['when']) == bool:
                    if cond['when']:
                        if self._button.isChecked() or self._toggle == False:
                            self.processActions(cond['actions'])
                            if not cond.get('continue', False): return
                    else:
                        if not self._button.isChecked():
                            self.processActions(cond['actions'])
                            if not cond.get('continue', False): return
                else:
                    raise SyntaxError(f"condition must be a string or boolean, not: {cond['when']}")
            else:
                raise SyntaxError(f"Unknown confition: {cond}")           
    def processActions(self,actions):
        for act in actions:
            for action,args in act.items():
                # Prevent recursive calls to self
                with QSignalBlocker(self._dbkey):
                    try:
                        logger.debug(f"{self.parent.parent.getRunningScreen()}:{self._dbkey.key}:HMI:{action}:{args} Tried")
                        hmi.actions.trigger(action, args)
                        logger.debug(f"{self.parent.parent.getRunningScreen()}:{self._dbkey.key}:HMI:{action}:{args} Success")
                    except:
                        self.setStyle(action,args)
                        logger.debug(f"{self.parent.parent.getRunningScreen()}:{self._dbkey.key}:STYLE:{action}:{args}")

    def setStyle(self,action='',args=None):

        if action.lower() == 'set bg color':
            self._style['bg'] = QColor(args)
        elif action.lower() == 'set fg color':
            self._style['fg'] = QColor(args)
        elif action.lower() == 'set text':
            self.setTitle(args)
        elif action.lower() == 'button':
            if args.lower() == 'disable':
              self._button.setEnabled(False)
            elif args.lower() == 'enable':
              self._button.setEnabled(not (self._missing or self._flagged()))
            elif args.lower() == 'checked' and not self._button.isChecked():
                self._button.blockSignals(True)
                self._button.setChecked(True)
                self._dbkey.value = True
                self._dbkey.output_value()
                self._button.blockSignals(False)

            elif args.lower() == 'unchecked' and self._button.isChecked():
                self._button.blockSignals(True)
                self._button.setChecked(False)
                self._dbkey.value = False
                self._dbkey.output_value()
                self._button.blockSignals(False)

        if not self._in_conditions:
            self._applyStyle()

    def _applyStyle(self):
        self._style['border_size'] = qRound(self._button.height() * 6/100)
        self.font = QFont(self.font_family)
        # Font size multiplies whichever size applies. With a font_mask the
        # auto-fit is the largest size that fits the button, so the multiplier
        # can shrink the label but never grow it past the fit (pyEfis #229).
        scale = helpers.font_scale(self.font_percent)
        if self.font_mask:
            if not self.font_size:
                self.font_size = helpers.fit_to_mask(self.width()-(self._style['border_size']*2.5),self.height()-(self._style['border_size']*2.5),self.font_mask,self.font_family)
            self.font.setPointSizeF(self.font_size * min(1.0, scale))
        else:
            self.font.setPixelSize(max(1, qRound(self.height() * 38/100 * scale)))
        flagged = self._flagged()
        bg_color = (self._style.get('bg_override', None)
                    or (QColor(FLAGGED_BG) if flagged else self._style['bg']))
        fg_color = QColor(FLAGGED_FG) if flagged else self._style['fg']
        if self._style['transparent']:
            sheet = f"QPushButton {{border: 1px solid {bg_color.name()}; background: transparent;border-radius: 6px}}"# border-style: outset; border-width: {self._style['border_size']}px;color:{self._style['fg'].name()}}} QPushButton:pressed {{background-color: qlineargradient(x1: 0, y1: 0, x2: 0, y2: 1, stop: 0 {self._style['bg'].name()}, stop: 1 {self._style['bg'].lighter(110).name()});border-style:inset}} QPushButton:checked {{background-color: qlineargradient(x1: 0, y1: 0, x2: 0, y2: 1, stop: 0 {self._style['bg'].name()}, stop: 1 {self._style['bg'].lighter(110).name()});border-style:inset}}")
        else:
            sheet = f"QPushButton {{border: 2px solid {bg_color.darker(150).name()};border-radius: 10%; background-color: qlineargradient(x1: 0, y1: 0, x2: 0, y2: 1, stop: 0 {bg_color.lighter(130).name()}, stop: 1 {bg_color.name()});border-style: outset; border-width: {self._style['border_size']}px;color:{fg_color.name()}}} QPushButton:pressed {{background-color: qlineargradient(x1: 0, y1: 0, x2: 0, y2: 1, stop: 0 {bg_color.name()}, stop: 1 {bg_color.lighter(190).name()});border-style:inset}} QPushButton:checked {{background-color: qlineargradient(x1: 0, y1: 0, x2: 0, y2: 1, stop: 0 {bg_color.name()}, stop: 1 {bg_color.lighter(190).name()});border-style:inset}}"
        # Re-applying a stylesheet re-polishes the widget, which is costly; a
        # watched key changing many times a second froze the display when
        # every change re-applied an unchanged one (BTNPERF1).
        if sheet != self._applied_sheet:
            self._applied_sheet = sheet
            self._button.setStyleSheet(sheet)
        font_key = self.font.key()
        if font_key != self._applied_font:
            self._applied_font = font_key
            self._button.setFont(self.font)

    # This instrument is selectable
    def enc_selectable(self):
        return True

    # Highlight this instrument to show it is the current selection
    def enc_highlight(self,onoff):
        if onoff:
            self._style['bg_override'] = QColor('orange')
            fix.db.set_value('HIDEBUTTON', False) 
        else:
            self._style['bg_override'] = None 
        self.setStyle()
        # Change the bg color to the value passed in color
        # Will save old color so it can be returned to normal

    # Trigger a press of this button
    def enc_select(self):
        if self._flagged():
            return False
        if self._toggle:
            self._button.setChecked(not self._button.isChecked())
        else:
            self.processConditions(clicked=True)
        # Will trigger as if the button was selected
        # Will return control back to the caller
        return False 
