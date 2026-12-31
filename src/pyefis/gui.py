#  Copyright (c) 2016 Phil Birkelbach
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

from PyQt6.QtGui import QColor
from PyQt6.QtCore import QObject, pyqtSignal, QEvent, QCoreApplication, QTimer
from PyQt6.QtWidgets import QMainWindow, QApplication, QWidget

import copy
import os
import time
import logging
import sys
import yaml
from pyefis import hmi
from pyefis import fix_watchdog
from pyefis import flush_pacer
from pyefis import startup_notice
from pyefis.instruments import edit_focus, touch_adjust
from pyefis.screens import instrument_table
import pyavtools.fix as fix
import pyavtools.scheduler as scheduler

# Rebound by initialize(); bound here too so the display helpers log when
# called on their own.
log = logging.getLogger(__name__)

screens = []
# Every display's window, the first display's first (DSP3b). Empty until
# initialize() builds them; ``mainWindow`` is windows[0].
windows = []

# The nav-data management screen is always loaded, independent of the screen
# set in config (a panel/config push can drop it). It boots only when the
# aircraft is known to be on the ground (BACKLOG BOOT1); see
# _ensure_data_status_screen() and _boot_on_ground().
DATA_STATUS_SCREEN = "DataStatus"
# How long boot waits for a valid airspeed before giving up and booting the
# flight screen (BOOT1). The gateway answers the initial reads within
# milliseconds when the sensor is live, so this is only spent when IAS is
# missing or flagged -- the case that must not read as "on the ground".
BOOT_GROUND_WAIT_S = 3.0
# After IAS first reads valid and slow, let the other initial reads (GS, the
# Vgnd aux) land before deciding, so a moving GPS is not missed by a race.
BOOT_GROUND_SETTLE_S = 0.25
# Built-in About/System screen (BACKLOG L4); see _ensure_about_screen().
ABOUT_SCREEN = "About"


def screen_holds(screen, kind):
    """True if *screen*, or a screen nested in it (a tab_section's pages),
    places an instrument whose config ``type`` is *kind*. Read from the
    configs, so no instrument module is imported to answer."""
    for w in [screen] + screen.findChildren(QWidget):
        configs = getattr(w, "instrument_config", None)
        if isinstance(configs, dict) and any(
                isinstance(c, dict) and c.get("type") == kind
                for c in configs.values()):
            return True
    return False

# This class is just a structure to hold information about a single
# screen that will be loaded.

class Screen(QObject):

    screenShow = pyqtSignal()
    screenHide = pyqtSignal()

    def __init__(self, name, module, config):
        super(Screen, self).__init__()
        self.name = name
        self.module = instrument_table.screen_module(module)
        self.config = config

        # This would hold the instantiated Screen object from the module.
        self.object = None
        self.default = False
        # True for an ``also:`` copy built on a display other than the
        # screen's home (DSP3b); a named jump goes to the home copy.
        self.copy = False

    def show(self):
        self.object.show()
        self.screenShow.emit()

    def hide(self):
        self.object.hide()
        self.screenHide.emit()


class Main(QMainWindow):
    keyPress = pyqtSignal(QEvent)
    keyRelease = pyqtSignal(QEvent)
    windowShow = pyqtSignal(QEvent)
    windowClose = pyqtSignal(QEvent)
    # change_asd_mode = pyqtSignal(QEvent)

    def __init__(self, config, config_path, preferences, parent=None,
                 flight_screen=None, display=None, screen_list=None):
        super(Main, self).__init__(parent)
        self.preferences = preferences
        self.config_path = config_path
        # The screens this window holds. The first display's window uses the
        # module's ``screens`` list, so a config with no ``displays:`` runs
        # exactly as before DSP3b; any other display passes its own.
        self.screens = screens if screen_list is None else screen_list
        # The display this window draws (``main.displays`` entry, resolved by
        # _display_plan), or None for the one implicit display.
        self.display = display
        self.screenWidth = int(config["main"].get("screenWidth", False))
        self.screenHeight = int(config["main"].get("screenHeight", False))
        if display is not None:
            # Size from this window's own output, not primaryScreen(); a
            # display's width/height override it for a windowed run.
            size = display["qscreen"].size()
            self.screenWidth = int(display.get("width") or size.width())
            self.screenHeight = int(display.get("height") or size.height())
        if not (self.screenWidth and self.screenHeight):
            # screenWidth and screenHeight are not defined in the config file
            # go full screen
            pscreen = QApplication.primaryScreen()
            if pscreen is None:
                # The platform plugin (eglfs) found no connected output --
                # e.g. a sleeping/disconnected HDMI panel drops hotplug
                # detect. Fail loudly here rather than dereferencing None;
                # the caller is responsible for making this failure
                # terminal so a process supervisor can see it and restart.
                raise RuntimeError(
                    "No display available: QApplication.primaryScreen() "
                    "returned None (platform plugin found no connected "
                    "output)"
                )
            screensize = pscreen.size()
            self.screenWidth = screensize.width()
            self.screenHeight = screensize.height()

        # Physical size of the panel, as asserted by whoever configured it
        # (the configurator writes this; hand-written configs may omit it).
        # Instruments use it to size text and touch targets in millimetres
        # rather than as a fraction of their own pane -- see
        # pyefis.display_metrics. Kept as None when absent or unparseable so
        # that module can fall through to Qt and then to a nominal DPI; a bad
        # value here must not become silently unreadable text.
        try:
            diag = config["main"].get("screenDiagonalInches", None)
            if display is not None and display.get("inches") is not None:
                diag = display["inches"]
            self.screenDiagonalInches = float(diag) if diag is not None else None
        except (TypeError, ValueError):
            self.screenDiagonalInches = None

        self.screenColor = config["main"]["screenColor"]
        # Panel-wide: dim edit icon on every touch-editable value at rest
        # (pyEfis #308). On by default (Bill, 2026-10-26: it tells the pilot
        # which values the knob can be pointed at).
        edit_focus.set_at_rest_hint(edit_focus.at_rest_hint_from_config(config["main"]))
        # TOUCHADJ1 (pyEfis #1192): a finger drag on the focused value turns
        # it, for when the knob has failed. On unless the panel turns it off.
        touch_adjust.set_enabled(touch_adjust.enabled_from_config(config["main"]))
        self.nodeID = config["main"].get('nodeID', 1)

        self.setObjectName("EFIS")
        if display is not None:
            # One title per window: a compositor rule matches windows by
            # title, and two windows sharing one are stacked on one output.
            self.setWindowTitle("pyEFIS %s" % display["name"])
            if screen_list is not None:
                self.setObjectName("EFIS_%s" % display["name"])
        # One flush per attitude frame, not one per FIX key (FLUSH1).
        self.flush_pacer = flush_pacer.FlushPacer(self)
        self.resize(self.screenWidth, self.screenHeight)
        w = QWidget(self)
        w.setGeometry(0, 0, self.screenWidth, self.screenHeight)

        p = w.palette()
        if self.screenColor:
            p.setColor(w.backgroundRole(), QColor(self.screenColor))
            w.setPalette(p)
            w.setAutoFillBackground(True)
        # Init the variable to prvent exception in getRunningScreen()
        self.running_screen = None
        # Screens whose build raised and were dropped (AER-6106); showScreen
        # turns a jump to one of them into a logged no-op.
        self.dropped_screens = []
        flight = flight_screen if flight_screen is not None else next(
            (s.name for s in self.screens if s.default), None)
        if isinstance(flight, int) and 0 <= flight < len(self.screens):
            flight = self.screens[flight].name
        for scr in list(self.screens):
            if scr.name == flight and self.screens is screens:
                # Nothing to fall back to: let the fault stop the process so
                # the supervisor sees it. A later display's boot screen is
                # guarded like any other: it must not take the first
                # display's flight screen down with it (DSP3b).
                self._build_screen(scr)
                continue
            # Any other screen -- data status, About, a map -- is built inside
            # a guard, so one constructor fault costs that screen only and not
            # the flight screen with it (brief R3; AER-6106). A screen that
            # raised mid-build may have left a widget parented to the window;
            # remove it so it cannot paint over the screen that boots.
            before = set(self.children())
            try:
                self._build_screen(scr)
            except Exception:
                log.exception("screen %s failed to build; dropped, the other "
                              "screens carry on", scr.name)
                for child in set(self.children()) - before:
                    if isinstance(child, QWidget):
                        child.hide()
                    child.deleteLater()
                self.screens.remove(scr)
                self.dropped_screens.append(scr.name)
        if self.screens and not any(s.default for s in self.screens):
            # The boot screen was dropped (data status on a ground boot):
            # boot the flight screen instead.
            if not setDefaultScreen(flight, self.screens):
                self.screens[0].default = True
            log.warning("boot screen dropped; booting %s instead",
                        next(s.name for s in self.screens if s.default))
        for idx, scr in enumerate(self.screens):
            if scr.default:
                scr.show()
                self.running_screen = idx
            else:
                scr.hide()

    def _build_screen(self, scr):
        scr.object = scr.module.Screen(self)
        setattr(scr.object, 'screenName', scr.name)
        log.debug("Loading Screen {0}".format(scr.name))
        # Every screen takes its window's size; a window is sized from its
        # own output (DSP3b), so screens of different size live on
        # different displays.
        scr.object.resize(self.width(), self.height())
        scr.object.move(0, 0)
        # Force screen builder to parse its configs and build its instruments
        # now, inside the caller's guard, instead of waiting until the screen
        # is first shown. Without this the user will often see a delay when
        # navigating to a screen for the first time, and a fault in the boot
        # screen's instruments would surface outside any guard.
        if callable(getattr(scr.object, 'initScreen', None)):
            scr.object.initScreen()

    def showScreen(self, scr):
        found = None
        if type(scr) == int:
            if scr >= 0 and scr < len(self.screens):
                found = scr
        else:
            for i, s in enumerate(self.screens):
                if s.name == scr:
                    found = i
                    break
        if found is None and scr in getattr(self, 'dropped_screens', ()):
            # A button or annunciation pointing at a screen that failed to
            # build must not take the flight screen down with an exception
            # escaping a Qt slot.
            log.warning("screen %s was dropped at boot; not shown", scr)
            return
        if found is not None:
            if found != self.running_screen:  # Make sure it's different.
                self.screens[found].show()
                self.screens[self.running_screen].hide()
                self.running_screen = found
        else:
            raise KeyError("Screen {0} Not Found".format(scr))

    def actShowScreen(self, scr):
        """The ``show screen`` action. A button, binding or panel key naming a
        screen this config lacks is logged and ignored: an exception escaping
        a Qt slot aborts pyEfis (TESS7, whose head keys show FLIGHTPLAN).

        With ``main.displays``, a named screen shows on its home display
        (``display:``), wherever the action came from (DSP3b; DSP3c sets the
        navigation rule across displays)."""
        target = self
        if not isinstance(scr, int):
            target = next((w for w in _windows_from(self)
                           if any(s.name == scr and not s.copy
                                  for s in w.screens)), self)
        try:
            target.showScreen(scr)
        except KeyError:
            log.error("show screen %s: no such screen; ignored", scr)

    def actShowScreenFor(self, arg):
        """The ``show screen for`` action, ``<instrument type>, <screen>``:
        stay on the showing screen if it holds an instrument of that type,
        in any tab; otherwise show the named screen. FPLTAB1: a Tessera flight
        plan key opens the page in a panel's own Flight Plan tab, and falls
        back to the stock FLIGHTPLAN screen on a layout without one."""
        kind, _, fallback = str(arg or "").partition(",")
        kind, fallback = kind.strip(), fallback.strip()
        if self.running_screen is not None and kind:
            current = getattr(self.screens[self.running_screen], "object", None)
            if current is not None and screen_holds(current, kind):
                return
        self.actShowScreen(fallback)

    def showNextScreen(self, s=""):
        if self.running_screen == len(self.screens)-1:
            self.showScreen(0)
        else:
            self.showScreen(self.running_screen + 1)

    def showPrevScreen(self, s=""):
        if self.running_screen == 0:
            self.showScreen(len(self.screens)-1)
        else:
            self.showScreen(self.running_screen-1)

    def getRunningScreen(self, s=""):
        if getattr(self.running_screen, 'name', None):
            return self.screens[self.running_screen].name
        else:
            return 'Unknown'

    def doExit(self, s=""):
        # Ensure external processes are terminated before exiting
        # For example waydroid/weston if they are in use, on every display
        for window in _windows_from(self):
            for s in window.screens:
                s.object.close()
        # Close down fix connections
        # This needs done before the main event loop is stopped below
        fix.stop()
        # Allow external processes to exit
        time.sleep(5)
        # This termiates the main event loop and can prevent
        # close events from finishing if called too soon
        QCoreApplication.quit()

    # We send signals for these events so everybody can play.
    def showEvent(self, event):
        self.windowShow.emit(event)

    def closeEvent(self, event):
        log.debug("Window Close event received")
        self.windowClose.emit(event)

    def keyPressEvent(self, event):
        self.keyPress.emit(event)

    def keyReleaseEvent(self, event):
        self.keyRelease.emit(event)

    # def change_asd_mode_event (self, event):
    #     self.change_asd_mode.emit(event)

    def add_screen(self, scr):
        """Build *scr* into this window after it was made, hidden: an
        ``also:`` copy of a screen whose home is another display (DSP3b).
        Guarded like any non-flight screen; returns True when it built."""
        before = set(self.children())
        try:
            self._build_screen(scr)
        except Exception:
            log.exception("screen %s failed to build on display %s; dropped "
                          "there", scr.name, self.displayName())
            for child in set(self.children()) - before:
                if isinstance(child, QWidget):
                    child.hide()
                child.deleteLater()
            return False
        self.screens.append(scr)
        scr.hide()
        if self.running_screen is None:
            scr.show()
            self.running_screen = len(self.screens) - 1
        return True

    def displayName(self):
        return self.display["name"] if self.display is not None else None

    def get_config_item(self, child, key):
        for s in self.screens:
            if s.object == child:
                return s.config.get(key)
        else:
            return None

def setDefaultScreen(s, screen_list=None):
    screen_list = screens if screen_list is None else screen_list
    found = False
    if type(s) == int:
        for i, scr in enumerate(screen_list):
            if i == s:
                found = True
                scr.default = True
                log.debug("setting screen {0} to default".format(s))
            else:
                scr.default = False
    else:
        for scr in screen_list:
            if scr.name == s:
                found = True
                scr.default = True
                log.debug("setting screen {0} to default".format(s))
            else:
                scr.default = False
    return found


def _windows_from(window):
    """The windows a window-level action reaches: every display's when
    *window* is one initialize() built, otherwise *window* alone (a test or
    tool that made its own Main)."""
    return list(windows) if window in windows else [window]


def connector_key(name):
    """A DRM connector name in the form every platform plugin can be matched
    against (DSP3b). The same connector is ``HDMI-A-1`` to DRM and Wayland,
    ``HDMI-1`` under xcb and ``HDMI1`` under eglfs; all three give
    ``HDMI1``. ``DP-2``, ``DP2`` give ``DP2``; ``eDP-1`` gives ``EDP1``."""
    key = str(name or "").strip().upper().replace("HDMI-A", "HDMI")
    return "".join(c for c in key if c.isalnum())


def resolve_output(output, index, qscreens):
    """The QScreen for one ``main.displays`` entry, or None. *output* is the
    DRM connector name; when it is omitted the display takes the output at
    its own place in the list (*index*)."""
    qscreens = list(qscreens)
    if output:
        want = connector_key(output)
        return next((q for q in qscreens if connector_key(q.name()) == want),
                    None)
    return qscreens[index] if 0 <= index < len(qscreens) else None


def _platform_name():
    return QApplication.platformName()


def _display_plan(main_config):
    """The ``main.displays`` list resolved to outputs: one dict per display
    to build, with ``name``, ``qscreen`` and the entry's own keys. [] when
    the config has no ``displays:``, which is the single implicit display
    every config had before DSP3b.

    eglfs gives a QWidget app one output (DSP3a), so there only the first
    display is built. A display whose output is not connected is not built
    either. The screens of a display not built go to the first display, so
    none is lost from the glass. Never raises: a malformed list is logged
    and read as no list."""
    entries = main_config.get("displays") or []
    if not isinstance(entries, list) or not all(
            isinstance(e, dict) for e in entries):
        log.error("main.displays must be a list of displays; ignored, one "
                  "display")
        return []
    if not entries:
        return []
    names = [str(e.get("name") or "DISPLAY%d" % (i + 1))
             for i, e in enumerate(entries)]
    if len(set(names)) != len(names):
        log.error("main.displays: display names repeat (%s); ignored, one "
                  "display", ", ".join(names))
        return []
    if len(entries) > 1 and _platform_name() == "eglfs":
        log.error("main.displays: %d displays, but eglfs gives a QWidget app "
                  "one output (DSP3a); building %s only. Run under labwc or "
                  "X11 for a second display", len(entries), names[0])
        entries, names = entries[:1], names[:1]
    qscreens = QApplication.screens()
    plan = []
    for i, (entry, name) in enumerate(zip(entries, names)):
        qscreen = resolve_output(entry.get("output"), i, qscreens)
        if qscreen is None and i == 0:
            qscreen = QApplication.primaryScreen()
            if qscreen is None:
                raise RuntimeError(
                    "No display available: QApplication.primaryScreen() "
                    "returned None (platform plugin found no connected "
                    "output)")
            log.warning("display %s: output %s not found (outputs: %s); "
                        "using %s", name, entry.get("output"),
                        ", ".join(q.name() for q in qscreens), qscreen.name())
        elif qscreen is None:
            log.error("display %s: output %s not found (outputs: %s); not "
                      "built, its screens go to %s", name, entry.get("output"),
                      ", ".join(q.name() for q in qscreens), names[0])
            continue
        if any(d["qscreen"] is qscreen for d in plan):
            log.error("display %s: output %s already holds display %s; not "
                      "built, its screens go to %s", name, qscreen.name(),
                      next(d["name"] for d in plan
                           if d["qscreen"] is qscreen), names[0])
            continue
        plan.append(dict(entry, name=name, qscreen=qscreen))
        log.info("display %s on output %s (%dx%d)", name, qscreen.name(),
                 qscreen.size().width(), qscreen.size().height())
    return plan


def _carries_svs(screen):
    """True if a built screen draws synthetic vision: an attitude widget
    holding a background renderer. Read as an attribute, so no SVS code is
    imported here (CERT12b)."""
    obj = getattr(screen, "object", None)
    if obj is None:
        return False
    return any(getattr(w, "_svs_renderer", None) is not None
               for w in [obj] + obj.findChildren(QWidget))


def _screen_displays(name, scr_config, plan):
    """(home display name, [also display names]) for one screen. A screen
    with no ``display:``, or one naming a display not built, goes to the
    first display."""
    built = [d["name"] for d in plan]
    home = scr_config.get("display")
    if home is None:
        home = built[0]
    elif home not in built:
        log.warning("screen %s: display %s is not built; shown on %s", name,
                    home, built[0])
        home = built[0]
    also = scr_config.get("also") or []
    if isinstance(also, str):
        also = [also]
    out = []
    for d in also:
        if d == home or d in out:
            continue
        if d not in built:
            log.warning("screen %s: also display %s is not built; skipped",
                        name, d)
            continue
        out.append(d)
    return home, out


def _ensure_data_status_screen(config, configured_default):
    """Keep the nav-data management screen loaded; return the flight screen.

    pyEfis can restart in flight, so the data-status screen is never booted
    blindly (BACKLOG L3). Whether it boots at all is decided separately by
    ``_boot_on_ground`` (BACKLOG BOOT1): on the ground it is shown first, as in
    a normal start sequence; moving, or with airspeed unknown, the flight
    screen this function returns boots directly. Either way the startup notice
    is a banner drawn over whichever screen boots (``pyefis.startup_notice``).

    The screen is guaranteed present -- the bundled definition is injected if a
    config push dropped it -- because the PFD data annunciation opens it, and
    its Continue button is pointed at the configured default flight screen.
    Returns the flight screen. A configured default of DataStatus itself, or of
    a screen that is not loaded, is replaced by its Continue target, or failing
    that the first other screen, so the flight screen is never the
    click-through. Any failure falls back to ``configured_default`` so boot
    never breaks."""
    try:
        name = DATA_STATUS_SCREEN
        scr_config = config.setdefault("screens", {}).get(name)
        if scr_config is None:
            # A config push dropped it -- load the bundled definition so the
            # screen is always present regardless of the on-disk config.
            path = os.path.join(os.path.dirname(__file__), "config", "screens",
                                "datastatus.yaml")
            with open(path) as f:
                scr_config = (yaml.safe_load(f) or {}).get(name)
            if not scr_config:
                return configured_default
            config["screens"][name] = scr_config
            screens.append(Screen(name, scr_config["module"], scr_config))
            log.info("data-status: screen absent from config; "
                     "injected the bundled definition")
        names = [s.name for s in screens]
        boot = configured_default
        if isinstance(boot, int) and 0 <= boot < len(names):
            boot = names[boot]
        if boot == name or boot not in names:
            # Configured to boot the click-through (or a screen that is not
            # loaded, which would leave nothing on the glass): boot where its
            # Continue goes instead.
            target = None
            for inst in scr_config.get("instruments", []):
                if inst.get("type") == "data_status":
                    target = inst.get("options", {}).get("continue_screen")
            others = [n for n in names if n != name]
            log.warning("data-status: defaultScreen %r is the click-through "
                        "or not loaded", boot)
            boot = target if target in others else (others[0] if others
                                                    else name)
        else:
            # Continue proceeds to the configured default flight screen.
            for inst in scr_config.get("instruments", []):
                if inst.get("type") == "data_status":
                    inst.setdefault("options", {})["continue_screen"] = boot
        log.info("data-status: flight screen is %s", boot)
        return boot
    except Exception as e:
        log.error("data-status: could not set up the built-in screen "
                  "(%s); using the configured default", e)
        return configured_default


def _valid(item):
    return not (item.bad or item.fail or item.old)


def _ground_state(db):
    """Classify the aircraft for the boot screen choice (BACKLOG BOOT1).

    Returns ``"ground"`` only when IAS is valid (not bad, failed or old) and
    below ``IAS.Vgnd``, the aircraft's on-ground IAS limit. Returns
    ``"moving"`` when IAS is at or above it, when valid GPS groundspeed is at
    or above it (a blocked pitot in flight reads slow), or when the IAS key or
    its Vgnd aux is not defined at all -- a failed sensor must never read as
    "on the ground". Returns None while it cannot tell yet: IAS flagged, or
    the Vgnd value not read; the caller's wait turns that into the flight
    screen.

    The groundspeed figure is Vgnd itself: it is the aircraft's own "may be on
    the ground" speed, above any taxi speed. GS is used only to force the
    flight screen, never to declare the aircraft on the ground -- AC 20-165B
    3.10.2 Note 1 warns that a groundspeed threshold alone gives false
    air-ground status, so it may only bias toward the safe side."""
    try:
        ias = db.get_item("IAS", wait=False)
    except Exception:
        return "moving"
    if "Vgnd" not in ias.get_aux_list():
        return "moving"
    vgnd = ias.get_aux_value("Vgnd")
    if vgnd is None:
        return None
    vgnd = float(vgnd)
    try:
        gs = db.get_item("GS", wait=False)
    except Exception:
        gs = None
    if gs is not None and _valid(gs) and float(gs.value) >= vgnd:
        return "moving"
    if not _valid(ias):
        return None
    return "moving" if float(ias.value) >= vgnd else "ground"


def _boot_on_ground(wait_s=BOOT_GROUND_WAIT_S, settle_s=BOOT_GROUND_SETTLE_S,
                    clock=time.monotonic, sleep=time.sleep):
    """True when the data-status screen should boot (BACKLOG BOOT1).

    Polls ``_ground_state`` until it is known. "moving" returns False at once;
    "ground" must hold for ``settle_s`` so the GS and Vgnd initial reads have
    landed; still unknown after ``wait_s`` returns False. Every failure path,
    including an exception, falls toward the flight screen."""
    try:
        deadline = clock() + wait_s
        settled_at = None
        while True:
            state = _ground_state(fix.db)
            if state == "moving":
                log.info("boot: aircraft moving; booting the flight screen")
                return False
            if state == "ground":
                if settled_at is None:
                    settled_at = clock() + settle_s
                elif clock() >= settled_at:
                    log.info("boot: on the ground; booting data status")
                    return True
            else:
                settled_at = None
                if clock() >= deadline:
                    log.warning("boot: no valid airspeed within %.1f s; "
                                "booting the flight screen", wait_s)
                    return False
            sleep(0.05)
    except Exception as e:
        log.error("boot: ground check failed (%s); booting the flight "
                  "screen", e)
        return False


# A module logger for the CAS coverage watch: the shared ``log`` is bound
# only in initialize(), and the watch is built and tested apart from it.
cas_log = logging.getLogger(__name__)


def cas_surfaces(screen_list):
    """{screen name: number of CAS windows and markers it carries}. A CAS
    widget class sets ``cas_surface``; matching on that attribute keeps the
    CAS package (not primary-flight core) out of this module's imports."""
    out = {}
    for scr in screen_list:
        obj = getattr(scr, "object", None)
        if obj is None:
            continue
        out[scr.name] = sum(1 for w in obj.findChildren(QWidget)
                            if getattr(type(w), "cas_surface", False))
    return out


class _CASCoverageWatch(QObject):
    """CAS NOT SHOWN (CAS3; brief section 6.4, C2). With no CAS window or
    marker on any screen, no alert can reach the pilot; once the gateway's
    CAS list is live that is itself an alert. This watch only checks that
    ``CASSEQ`` is defined and good, then builds the cue through the
    instrument table, so a panel or gateway without CAS never imports it.
    A screen lacking a window or marker while others carry one is logged
    only (R13 asks for one on every screen; the configurator warns)."""

    POLL_MS = 1000

    def __init__(self, window, counts):
        # No Qt parent: the window holds it as an attribute, and the link
        # monitor cue stays the window's topmost child.
        super().__init__()
        self.window = window
        self.cue = None
        builtin = (DATA_STATUS_SCREEN, ABOUT_SCREEN)
        if sum(counts.values()):
            for name, n in sorted(counts.items()):
                if n == 0 and name not in builtin:
                    cas_log.warning("CAS: screen %s has no cas_window or "
                                "cas_marker; alerts do not show there", name)
            self._timer = None
            return
        self._timer = QTimer(self)
        self._timer.setInterval(self.POLL_MS)
        self._timer.timeout.connect(self.check)
        self._timer.start()

    def check(self):
        try:
            item = fix.db.get_item("CASSEQ", wait=False)
        except Exception:
            return
        if item.old or item.bad or item.fail:
            return
        self._timer.stop()
        try:
            self.cue = instrument_table.instrument("CASNotShownCue")(self.window)
            self.cue.raise_()
        except Exception:
            cas_log.error("CAS NOT SHOWN: no screen carries a cas_window or "
                      "cas_marker, and the cue could not be built",
                      exc_info=True)


class _TonePlayerWatch(QObject):
    """CAS4: the alert tones, on whatever audio device this host has.

    The player (``instruments/cas/aural.py``) is not primary-flight core, so
    it is built only once there is something it could sound for: at once
    when the panel carries a CAS window or marker, otherwise when ``CASSEQ``
    or ``APDISC`` is first read good. Until then this watch checks the keys
    without importing it, so a panel and gateway with neither never load it
    (the core-only boot). The player has no Qt parent: the window holds it as
    an attribute, and the link monitor cue stays the window's topmost child.

    ``AuralEnabled: false`` in the main config turns the tones off;
    ``AuralDevice`` names the ALSA device (default ``default``),
    ``AuralVolume`` the level (0.0 to 1.0, default 0.8). Never raises into
    boot: a fault costs the tones only, and is logged."""

    POLL_MS = 1000
    KEYS = ("CASSEQ", "APDISC")

    def __init__(self, main_config, counts):
        super().__init__()
        self.player = None
        self._timer = None
        self.enabled = bool(main_config.get("AuralEnabled", True))
        if not self.enabled:
            cas_log.info("aural: off (AuralEnabled is false)")
            return
        self.on_panel = bool(sum(counts.values()))
        self.device = str(main_config.get("AuralDevice", "default"))
        self.volume = float(main_config.get("AuralVolume", 0.8))
        if self.on_panel:
            self.build()
            return
        self._timer = QTimer(self)
        self._timer.setInterval(self.POLL_MS)
        self._timer.timeout.connect(self.check)
        self._timer.start()

    def check(self):
        for key in self.KEYS:
            try:
                item = fix.db.get_item(key, wait=False)
            except Exception:
                continue
            if not (item.old or item.bad or item.fail):
                self._timer.stop()
                self.build()
                return

    def build(self):
        try:
            self.player = instrument_table.instrument("TonePlayer")(
                None, cas_on_panel=self.on_panel, device=self.device,
                volume=self.volume)
        except Exception:
            cas_log.error("aural: the tone player failed to start; alerts "
                          "are visual only", exc_info=True)
            return
        app = QApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(self.player.stop)

    def stop(self):
        if self._timer is not None:
            self._timer.stop()
        if self.player is not None:
            self.player.stop()


class _GroundBootWatch(QObject):
    """Leave the boot data-status screen when the aircraft moves (BOOT1).

    Taxi-out and takeoff never need Continue: as soon as ``_ground_state``
    reads "moving" while the boot data-status screen shows, the flight screen
    replaces it. The watch ends the first time that screen is left, so opening
    data status later from the annunciation is never cut short."""

    _SIGNALS = ("valueChanged", "auxChanged", "oldChanged", "badChanged",
                "failChanged")

    def __init__(self, window, flight_screen):
        super().__init__(window)
        self.window = window
        self.flight_screen = flight_screen
        self.active = True
        self._items = []
        for key in ("IAS", "GS"):
            try:
                item = fix.db.get_item(key, wait=False)
            except Exception:
                continue
            for name in self._SIGNALS:
                self._signal(item, name).connect(self.check)
            self._items.append(item)

    @staticmethod
    def _signal(item, name):
        sig = getattr(item, name)
        return sig[float] if name == "valueChanged" else sig

    def stop(self):
        self.active = False
        for item in self._items:
            for name in self._SIGNALS:
                try:
                    self._signal(item, name).disconnect(self.check)
                except (TypeError, RuntimeError):
                    pass
        self._items = []

    def check(self, *args):
        if not self.active:
            return
        running = self.window.running_screen
        if running is None or screens[running].name != DATA_STATUS_SCREEN:
            self.stop()
            return
        try:
            moving = _ground_state(fix.db) == "moving"
        except Exception:
            return
        if moving:
            log.info("boot: aircraft moving; leaving data status for %s",
                     self.flight_screen)
            self.stop()
            self.window.showScreen(self.flight_screen)


def _ensure_about_screen(config):
    """Guarantee the About/System screen (BACKLOG L4) is loaded.

    The notice must be reachable at any time without a reboot, so it cannot
    depend on a panel/config push keeping the screen in the screen set. If the
    config does not define it, inject the bundled definition. Returns True when
    the screen is present; any failure logs and returns False so boot never
    breaks."""
    try:
        if ABOUT_SCREEN in config.setdefault("screens", {}):
            return True
        path = os.path.join(os.path.dirname(__file__), "config", "screens",
                            "about.yaml")
        with open(path) as f:
            scr_config = (yaml.safe_load(f) or {}).get(ABOUT_SCREEN)
        if not scr_config:
            return False
        config["screens"][ABOUT_SCREEN] = scr_config
        screens.append(Screen(ABOUT_SCREEN, scr_config["module"], scr_config))
        log.info("about screen: absent from config; injected the bundled "
                 "definition")
        return True
    except Exception as e:
        log.error("about screen: could not load the built-in screen (%s)", e)
        return False


def _all_screens():
    """Every built screen on every display, the first display's first."""
    if not windows:
        return list(screens)
    return [scr for window in windows for scr in window.screens]


def _display_window(config, config_path, preferences, disp, screen_list):
    """The window for a display after the first: its own screens, booting
    the display's ``defaultScreen`` (its first screen when that is absent or
    not one of them). The ground boot and the built-in screens stay on the
    first display."""
    names = [s.name for s in screen_list]
    boot = disp.get("defaultScreen")
    if boot not in names:
        if boot is not None:
            log.warning("display %s: defaultScreen %s is not one of its "
                        "screens; booting %s", disp["name"], boot,
                        names[0] if names else "nothing")
        boot = names[0] if names else None
    if boot is not None:
        setDefaultScreen(boot, screen_list)
    else:
        log.warning("display %s: no screen has it as its display", disp["name"])
    return Main(config, config_path, preferences, flight_screen=boot,
                display=disp, screen_list=screen_list)


def _build_also_copies(also):
    """Build each ``also:`` screen again on its other display: a Qt widget has
    one parent, so a screen shown on two displays is built once per display.
    A screen that draws synthetic vision is refused, because each copy holds
    its own GL terrain (Bill's call to lift; brief section 5.1)."""
    by_name = {w.displayName(): w for w in windows}
    for name, module, scr_config, display in also:
        home = next((s for w in windows for s in w.screens
                     if s.name == name and not s.copy), None)
        if home is None:
            continue
        if _carries_svs(home):
            log.error("screen %s: also on %s refused; a screen with synthetic "
                      "vision is built on one display only", name, display)
            continue
        try:
            scr = Screen(name, module, copy.deepcopy(scr_config))
        except Exception:
            log.exception("screen %s: also on %s not loaded", name, display)
            continue
        scr.copy = True
        by_name[display].add_screen(scr)


def _show_on_output(window, full):
    """Place a display's window on its own output, then show it. Qt does not
    support moving a window to another screen after show, and a Wayland
    client cannot place itself, so the screen and geometry are set first
    (DSP3h: this worked under X11 and labwc)."""
    qscreen = window.display["qscreen"]
    window.setScreen(qscreen)
    geometry = qscreen.geometry()
    if full:
        window.setGeometry(geometry)
        window.showFullScreen()
    else:
        window.setGeometry(geometry.x(), geometry.y(), window.screenWidth,
                           window.screenHeight)
        window.show()


def initialize(config, config_path, preferences):
    global mainWindow
    global log
    log = logging.getLogger(__name__)
    log.info("Initializing Graphics")
    # Third-party instrument descriptions, before any screen is built so a
    # screen can place their user.* types (INS9).
    try:
        instrument_table.load_descriptions(config_path)
    except Exception as e:
        log.error("instrument descriptions: not loaded (%s)", e)
    # The displays (DSP3b). With no ``main.displays`` the plan is empty and
    # every screen goes to the one window, as before.
    plan = _display_plan(config["main"])
    windows.clear()
    homes = {d["name"]: [] for d in plan}
    also = []
    # Load the Screens
    for each in config['screens']:
        module = config['screens'][each]["module"]
        try:
            name = each
            scr = Screen(name, module, config['screens'][each])
            log.debug("Creating Screen {0}".format(name))
        except Exception as e:
            log.critical("Unable to load module - " + module + ": " + str(e))
            raise
        if not plan:
            screens.append(scr)
            continue
        home, extra = _screen_displays(name, config['screens'][each], plan)
        (screens if home == plan[0]["name"] else homes[home]).append(scr)
        also.extend((name, module, config['screens'][each], d) for d in extra)

    try:
        d = config["main"]["defaultScreen"]
    except KeyError:
        d = 0
    if plan and plan[0].get("defaultScreen") is not None:
        d = plan[0]["defaultScreen"]

    # Data status boots only on the ground (valid IAS below IAS.Vgnd, GPS not
    # moving); otherwise the flight screen boots directly, because pyEfis can
    # restart in flight (BACKLOG L3, BOOT1). The nav-data screen stays loaded
    # (the annunciation opens it) with its Continue sent to the flight screen.
    flight = _ensure_data_status_screen(config, d)
    on_ground = (flight != DATA_STATUS_SCREEN
                 and DATA_STATUS_SCREEN in [s.name for s in screens]
                 and _boot_on_ground())
    boot = DATA_STATUS_SCREEN if on_ground else flight
    # bench-deploy.sh reads this line to report the booted screen.
    log.info("data-status: booting %s (%s)", boot,
             "on the ground; Continue goes to %s" % flight if on_ground
             else "data status reachable from the annunciation")
    setDefaultScreen(boot)
    _ensure_about_screen(config)

    mainWindow = Main(config, config_path, preferences, flight_screen=flight,
                      display=plan[0] if plan else None)
    windows.append(mainWindow)
    for disp in plan[1:]:
        windows.append(_display_window(config, config_path, preferences, disp,
                                       homes[disp["name"]]))
    _build_also_copies(also)
    mainWindow.groundBootWatch = (_GroundBootWatch(mainWindow, flight)
                                  if on_ground else None)
    hmi.actions.showNextScreen.connect(mainWindow.showNextScreen)
    hmi.actions.showPrevScreen.connect(mainWindow.showPrevScreen)
    hmi.actions.showScreen.connect(mainWindow.actShowScreen)
    hmi.actions.showScreenFor.connect(mainWindow.actShowScreenFor)
    hmi.actions.doExit.connect(mainWindow.doExit)

    if 'menu' in config:
        menu = hmi.menu.Menu(mainWindow, config["menu"])
        menu.start()

    if 'FMS' in config:
        sys.path.insert(0, config["FMS"]["module_dir"])
        ui = instrument_table.external_module("qtui")
        uiwidget = ui.FMSUI(config["FMS"]["flight_plan_dir"], mainWindow)
        ui_width = 1000
        if 'ui_width' in config['FMS']:
            ui_width = config['FMS']['ui_width']
        uiwidget.resize(ui_width, 65)
        uiwidget.move(30, 32)
        menu.register_target("FMS", uiwidget)

    screen = bool(config["main"]["screenFullSize"])
    if plan:
        for window in windows:
            _show_on_output(window, screen)
    elif screen:
        log.debug("Setting Screen to Full Size")
        mainWindow.showFullScreen()
    else:
        mainWindow.width = int(config["main"]["screenWidth"])
        mainWindow.height = int(config["main"]["screenHeight"])
        mainWindow.show()

    # Startup notice over whichever screen booted: self-dismissing, transparent
    # to touch, never a modal (BACKLOG L3). Built after every other child so it
    # stacks on top.
    mainWindow.startupNotice = startup_notice.show_banner(mainWindow)
    # AER-5983: a link watchdog that is not running is shown, not just logged.
    mainWindow.linkMonitorCue = fix_watchdog.show_off_cue(
        mainWindow, fix_watchdog.off_reason)
    # CAS3: no CAS window or marker anywhere is CAS NOT SHOWN once CAS is live.
    # Never raises into boot: a fault here is logged, and costs the cue only.
    try:
        mainWindow.casCoverage = _CASCoverageWatch(mainWindow,
                                                   cas_surfaces(_all_screens()))
    except Exception:
        log.error("CAS coverage check failed to start", exc_info=True)
        mainWindow.casCoverage = None
    try:
        mainWindow.tonePlayer = _TonePlayerWatch(config["main"],
                                                 cas_surfaces(_all_screens()))
    except Exception:
        log.error("aural: tone watch failed to start", exc_info=True)
        mainWindow.tonePlayer = None


    def button_timeout():
        # set MENUTIMEOUT True
        button_key.value = True

    def button_timeout_reset():
        if not button_key.value:
            # When set to False reset timer
            button_timer.start()

    if config['main'].get('button_timeout', False):
        scheduler.initialize()
        button_timer = scheduler.scheduler.getTimer(config['main']['button_timeout'])
        if not button_timer:
            scheduler.scheduler.timers.append(scheduler.IntervalTimer(config['main']['button_timeout']))
            scheduler.scheduler.timers[-1].start()
            button_timer = scheduler.scheduler.getTimer(config['main']['button_timeout'])
        button_key = fix.db.get_item('HIDEBUTTON')
        button_timer.add_callback(button_timeout)
        button_key.valueWrite[bool].connect(button_timeout_reset)
