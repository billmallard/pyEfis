#  Copyright (c) 2018 Phil Birkelbach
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
import logging

from PyQt6.QtCore import pyqtSignal, pyqtBoundSignal
from PyQt6.QtWidgets import QWidget

from pyefis import kiosk
from pyefis.hmi import functions
from pyefis.instruments import edit_focus
from .menu import activateMenu

log = logging.getLogger(__name__)


class ActionClass(QWidget):
    setAirspeedMode = pyqtSignal(object)
    setEgtMode = pyqtSignal(object)
    showScreen = pyqtSignal(object)
    # arg = screen name
    # arg = "<instrument type>, <screen name>": the showing screen if it holds
    # that instrument, else the named screen (FPLTAB1).
    showScreenFor = pyqtSignal(object)
    showNextScreen = pyqtSignal(object)
    showPrevScreen = pyqtSignal(object)
    activateMenuItem = pyqtSignal(object)
    menuEncoder = pyqtSignal(object)
    setMenuFocus = pyqtSignal(object)
    setInstUnits = pyqtSignal(object)
    doExit = pyqtSignal(object)
    # arg = <inst name>,<inst name>,<inst name>,..:<Command>
    # Checklist instrument actions (backlog P1.1). The argument is the target
    # checklist group (its `hmi_group` option); empty addresses every checklist
    # on the screen, mirroring the `set airspeed mode` broadcast.
    checklistNextItem = pyqtSignal(object)
    checklistPrevItem = pyqtSignal(object)
    checklistToggleItem = pyqtSignal(object)
    checklistNextUnacked = pyqtSignal(object)
    checklistNextList = pyqtSignal(object)
    checklistPrevList = pyqtSignal(object)
    checklistReset = pyqtSignal(object)
    # Flight-plan instrument actions (FP5a). The argument is "<payload> [group]":
    # payload is a page name (flightplanPage) or a waypoint ident
    # (flightplanDirectTo, blank = open the Entry page instead); the optional
    # trailing word is the target instrument's `hmi_group`, blank/absent = every
    # flight_plan instrument on the screen (the checklist broadcast precedent).
    flightplanPage = pyqtSignal(object)
    flightplanDirectTo = pyqtSignal(object)
    # Moving-map banner -> flight_plan instrument (FP10, billmallard/pyEfis#186).
    # In-process only, deliberately NOT in signalMap: the payload is a
    # flightplan.waypoints.Waypoint (Info) or a (lat, lon) tuple (Create WPT),
    # which a screen YAML button cannot express. Every flight_plan instrument
    # on the screen receives it and shows the page, switching its tab_section
    # tab if it is on a hidden one.
    flightplanWptInfo = pyqtSignal(object)
    flightplanCreateWaypoint = pyqtSignal(object)
    # Edit focus from outside the glass (TESS2b, AER-6630). The argument is a
    # FIX key; the visible screen gives knob control to the value that edits
    # it, as a touch on that value would (EncoderController.focus_key).
    focusValue = pyqtSignal(object)
    # A step on the showing value's own scale (MAPNM1, AER-6954). The argument
    # is "KEY, steps"; the visible screen's value that edits KEY takes the
    # steps (EncoderController.step_key), as the map's RANGE -/+ step its
    # own ladder.
    stepValue = pyqtSignal(object)

    def __init__(self):
        super(ActionClass, self).__init__()
        self.signalMap = {
            "set airspeed mode": self.setAirspeedMode,
            "set egt mode": self.setEgtMode,
            "show screen": self.showScreen,
            "show screen for": self.showScreenFor,
            "show next screen": self.showNextScreen,
            "show previous screen": self.showPrevScreen,
            "set value": functions.setValue,
            "change value": functions.changeValue,
            "change value wrap": functions.changeValueWrap,
            "sync value": functions.syncValue,
            "toggle bit": functions.toggleBool,
            "activate menu item": self.activateMenuItem,
            "activate menu": activateMenu,
            "menu encoder": self.menuEncoder,
            "set menu focus": self.setMenuFocus,
            "set instrument units": self.setInstUnits,
            "checklist next item": self.checklistNextItem,
            "checklist previous item": self.checklistPrevItem,
            "checklist toggle item": self.checklistToggleItem,
            "checklist next unacked": self.checklistNextUnacked,
            "checklist next list": self.checklistNextList,
            "checklist previous list": self.checklistPrevList,
            "checklist reset": self.checklistReset,
            "flightplan page": self.flightplanPage,
            "flightplan direct to": self.flightplanDirectTo,
            "focus": self.focusValue,
            # A plain function, as "set value" is: a binding's call queues
            # onto the GUI thread, which owns focus (TESS7, AER-7035).
            "release focus": edit_focus.release_owner,
            "step value": self.stepValue,
            "exit": self.doExit,
            "evaluate": eval,
        }

    def trigger(self, action, argument=""):
        a = self.signalMap[action.lower()]
        # DEMO4: a demo kiosk refuses the actions that leave the app or run
        # arbitrary code (makerplane/briefs/demo_mode_redesign.md 6.2).
        if not kiosk.action_allowed(action):
            log.warning("kiosk: action %r refused", action)
            return
        if isinstance(a, pyqtBoundSignal):
            a.emit(argument)
        else:  # It's not a signal so assume it's a function
            a(argument)

    def findAction(self, action):
        a = action.lower()
        if a in self.signalMap:
            return self.signalMap[a]
        else:
            return None
