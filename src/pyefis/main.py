#!/usr/bin/env python3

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
import sys, os

import logging
import logging.config
import argparse
from PyQt6.QtCore import Qt
from PyQt6.QtGui import *
from PyQt6.QtWidgets import *

import yaml
from os import environ
import shutil
import hashlib 

from pyefis import cfg
from pyefis import __version__
from pyefis.hmi.data import PANEL_LAYER, STOCK_LAYER
from pyefis.hmi.stock_bindings_history import STOCK_KEY_HISTORY

if "pyAvTools" not in ''.join(sys.path):
    neighbor_tools = os.path.join('..', 'pyAvTools')
    if os.path.isdir(neighbor_tools):
        sys.path.append(neighbor_tools)
    elif 'TOOLS_PATH' in os.environ:
        sys.path.append(os.environ['TOOLS_PATH'])

if "pyAvMap" not in ''.join(sys.path):
    neighbor_map = os.path.join('..', 'pyAvMap')
    if os.path.isdir(neighbor_map):
        sys.path.append(neighbor_map)
    elif 'MAP_PATH' in os.environ:
        sys.path.append(os.environ['MAP_PATH'])

import pyavtools.fix as fix

import pyefis.build_identity as build_identity
import pyefis.bundled_fonts as bundled_fonts
import pyefis.hooks as hooks
from pyefis import logfilter
import pyefis.fix_coalesce as fix_coalesce
import pyefis.fix_watchdog as fix_watchdog
import pyefis.fix_reconnect as fix_reconnect
import pyefis.frame_monitor as frame_monitor
import pyefis.hmi as hmi
import pyefis.gui as gui
import pyefis.kiosk as kiosk
import pyefis.system_menu as system_menu
import pyefis.screens.instrument_table as instrument_table


config_filename = "default.yaml"
user_home = environ.get('SNAP_REAL_HOME', os.path.expanduser("~"))
os.environ["HOME"] = user_home
prefix_path = sys.prefix
path_options = ['{USER}/makerplane/pyefis/config',
                '{PREFIX}/local/etc/pyefis',
                '{PREFIX}/etc/pyefis',
                '/etc/pyefis',
                '.']

config_path = None

# This function recursively walks the given directory in the installed
# package and creates a mirror of it in basedir.
def create_config_dir(basedir):
    # Look in the package for the configuration
    import importlib.resources as ir
    package = 'pyefis'
    def sha256sum(file):
        sha256 = hashlib.sha256()
        with open(file, 'rb') as f:
            while True:
                data = f.read(65536)
                if not data:
                    break
                sha256.update(data)
        return sha256.hexdigest()

    def copy_file(source,dest,extension=""):
        print(f"Replacing file: {dest}{extension}")
        shutil.copy(source,dest + extension)
        # Set timestamp
        os.utime(dest + extension,(350039106.789,350039106.789))

    def copy_dir(module,path=None):
        if not path: path = module
        os.makedirs(basedir + "/" + path, exist_ok=True)
        for each in ir.files(package + '.'+ module).iterdir():
            filename = path + "/" + each.name
            filepath = basedir + "/" + filename
            modulename = module + "." + each.name
            if each.is_dir():
                copy_dir(modulename,filename)
            else:
                # If file does not exist, copy it
                if not os.path.exists(filepath): 
                    copy_file(each.as_posix(), filepath)
                    continue
                # The stock bindings layer is replaced at every upgrade, even
                # when edited: changes belong in the builder's default.yaml
                # (BINDMERGE1).  An edited copy is kept as .bak.
                if filename == STOCK_BINDINGS:
                    if not sha256sum(filepath) == sha256sum(each.as_posix()):
                        if os.path.getmtime(filepath) != 350039106.789:
                            shutil.copy(filepath, filepath + ".bak")
                            _seed_note(f"{filepath} was edited; replaced with the "
                                       f"stock version, the edited copy kept as "
                                       f"{filepath}.bak.  Put changes in "
                                       f"databindings/default.yaml")
                        copy_file(each.as_posix(), filepath)
                    continue
                # If file has specific timestamp, it has not been edited by the user
                if os.path.getmtime(filepath) == 350039106.789:
                    # If the file is not identical to the one in this version, replace it
                    if not sha256sum(filepath) == sha256sum(each.as_posix()):
                        copy_file(each.as_posix(), filepath) 
                else:
                    # Copy file but with .dist added to the filename, unless
                    # the .dist already holds it: rewriting the same files on
                    # every start only adds SD-card writes (PIBOOT2).
                    dist = filepath + ".dist"
                    if not (os.path.exists(dist)
                            and sha256sum(dist) == sha256sum(each.as_posix())):
                        copy_file(each.as_posix(), filepath, ".dist")

    copy_dir('config')
    migrate_bindings_to_stock_layer(basedir + "/config")


# The stock bindings layer (BINDMERGE1), replaced at every upgrade, and the
# marker beside it that records the one-time migration of the builder's file.
STOCK_BINDINGS = "config/databindings/stock.yaml"
STOCK_LAYER_MARKER = ".stock-layer-migrated"

# What the config seed did to an edited file, held until logging is set up
# (create_config_dir runs before it, and under xinit stdout reaches no log).
seed_notes = []


def _seed_note(msg):
    print(msg)
    seed_notes.append(msg)


def _binding_items(text):
    """The `items` sequence node of a bindings file, or None."""
    root = yaml.compose(text)
    if not isinstance(root, yaml.MappingNode):
        return None
    for k, v in root.value:
        if k.value == "items" and isinstance(v, yaml.SequenceNode) and not v.flow_style:
            return v
    return None


def migrate_bindings_to_stock_layer(config_dir):
    """Once, drop from the builder's databindings/default.yaml each key whose
    entries are a copy of stock's entries on that key (BINDMERGE1).

    Before the stock layer, default.yaml held the stock bindings themselves,
    so an install whose file was edited still carries copies of them, from
    whichever release it was edited at.  The builder's layer replaces the
    stock layer key by key, so a copy would keep an old stock command on its
    key for good.  The comparison is per key, as layering is: a key's entries
    go only when, in order, they equal stock's entries on that key in the
    current stock.yaml or in any earlier release (STOCK_KEY_HISTORY), on a
    key the current stock.yaml still binds.  A key with any entry the builder
    changed keeps all of its entries, so an edited half of a launcher pair
    keeps the other half.  The file's other text is
    kept, and the old file is kept as default.yaml.bak.  A marker file records
    that the migration ran, so the builder's file is never written again; a
    failed attempt writes nothing, leaves no marker and is retried (and logged)
    at the next start.  Returns the keys removed."""
    stock_path = os.path.join(config_dir, STOCK_BINDINGS.split("/", 1)[1])
    active_path = os.path.join(os.path.dirname(stock_path), "default.yaml")
    marker = os.path.join(os.path.dirname(stock_path), STOCK_LAYER_MARKER)
    if os.path.exists(marker) or not os.path.exists(stock_path):
        return []

    def done():
        with open(marker, "w") as f:
            f.write(f"Bindings migrated to the stock layer by pyEfis "
                    f"{__version__} on {time.strftime('%Y-%m-%d')} (BINDMERGE1).\n"
                    f"Delete this file to run the migration again.\n")

    if not os.path.exists(active_path):
        done()
        return []
    with open(stock_path) as f:
        stock = (yaml.safe_load(f) or {}).get("items") or []
    with open(active_path) as f:
        text = f.read()
    try:
        items = _binding_items(text)
        active = (yaml.safe_load(text) or {}).get("items") or []
    except (yaml.YAMLError, AttributeError) as e:
        _seed_note(f"Bindings not migrated, {active_path} does not parse: {e}")
        return []
    if not active:
        done()
        return []
    if items is None or len(items.value) != len(active):
        _seed_note(f"Bindings not migrated, no block 'items:' list in {active_path}")
        return []

    def per_key(entries):
        out = {}
        for x in entries:
            if isinstance(x, dict):
                out.setdefault(str(x.get("key")), []).append(x)
        return out

    # Only a key the current stock still binds: a copy on a key stock has
    # since dropped (the map page's keys, BINDPANEL1) is the builder's only
    # binding there, and removing it would remove the command.
    known = {k: list(STOCK_KEY_HISTORY.get(k, [])) + [v]
             for k, v in per_key(stock).items()}
    removed = [key for key, entries in per_key(active).items()
               if entries in known.get(key, [])]
    if not removed:
        done()
        return []

    lines = text.splitlines(True)
    drop = set()
    keep = []
    for node, entry in zip(items.value, active):
        if not (isinstance(entry, dict) and str(entry.get("key")) in removed):
            keep.append(entry)
            continue
        # The node ends where the next token starts: on the next entry's
        # line, or after the last value when the file has no final newline.
        end = node.end_mark.line
        if end < len(lines) and lines[end][:node.end_mark.column].strip():
            end += 1
        drop.update(range(node.start_mark.line, end))
    # Comment and blank lines are kept (a group's heading, the next group's
    # heading after an entry): only the entries' own lines go.
    drop = {n for n in drop if lines[n].strip()[:1] not in ("", "#")}
    migrated = "".join(line for n, line in enumerate(lines) if n not in drop)
    try:
        ok = ((yaml.safe_load(migrated) or {}).get("items") or []) == keep
    except yaml.YAMLError:
        ok = False
    if not ok:
        _seed_note(f"Bindings not migrated, could not remove the stock copies "
                   f"from {active_path}")
        return []
    shutil.copy(active_path, active_path + ".bak")
    with open(active_path, "w") as f:
        f.write(migrated)
    done()
    _seed_note(f"Removed {len(removed)} stock binding copies from {active_path} "
               f"(the stock layer, databindings/stock.yaml, now provides them; "
               f"the old file is kept as {active_path}.bak): {', '.join(removed)}")
    return removed


def add_stock_bindings_layer(config, config_path, preferences):
    """Load the stock bindings first when the config file does not.

    A top-level default.yaml edited before the stock layer existed has no
    DATABINDING_STOCK include, while its databindings/default.yaml may now be
    the near-empty builder's file: without this, that install would have no
    bindings at all.  Only a config directory that holds the stock file gets
    it, so a hand-made config elsewhere is left as it is."""
    bindings = config.get("databindings")
    if not isinstance(bindings, list):
        return
    if any(isinstance(b, dict) and b.get("layer") == STOCK_LAYER for b in bindings):
        return
    stock = os.path.join(config_path, preferences["includes"]["DATABINDING_STOCK"])
    if not os.path.exists(stock):
        return
    layer = cfg.from_yaml(stock, preferences=preferences)
    items = [dict(i, layer=layer.get("layer", STOCK_LAYER))
             for i in (layer.get("items") or []) if isinstance(i, dict)]
    config["databindings"] = items + bindings
    _seed_note(f"The config does not load the stock bindings layer; loaded "
               f"{stock} first.  Add '- include: DATABINDING_STOCK' before "
               f"DATABINDING_CONFIG under databindings: in the config file")


def add_panel_bindings_layer(config, config_path, preferences):
    """Load the panel's bindings after stock when the config file does not.

    A top-level default.yaml edited before the panel layer existed has no
    DATABINDING_MANAGED include, so the bindings config-pull writes for a
    panel would never load (BINDPANEL1).  The layer goes after the last stock
    entry and before the builder's, where the include puts it.  A config that
    already loads a panel entry, or a named file that does not exist, is left
    as it is; an empty layer adds nothing either way."""
    bindings = config.get("databindings")
    if not isinstance(bindings, list):
        return
    if any(isinstance(b, dict) and b.get("layer") == PANEL_LAYER for b in bindings):
        return
    name = (preferences.get("includes") or {}).get("DATABINDING_MANAGED")
    if not name:
        return
    panel = os.path.join(config_path, name)
    if not os.path.exists(panel):
        return
    layer = cfg.from_yaml(panel, preferences=preferences)
    items = [dict(i, layer=layer.get("layer", PANEL_LAYER))
             for i in (layer.get("items") or []) if isinstance(i, dict)]
    if not items:
        return
    at = 0
    for n, b in enumerate(bindings):
        if isinstance(b, dict) and b.get("layer") == STOCK_LAYER:
            at = n + 1
    config["databindings"] = bindings[:at] + items + bindings[at:]
    _seed_note(f"The config does not load the panel bindings layer; loaded "
               f"{panel} after the stock layer.  Add '- include: "
               f"DATABINDING_MANAGED' between DATABINDING_STOCK and "
               f"DATABINDING_CONFIG under databindings: in the config file")


def merge_dict(dest,override):
    for k, v in override.items():
        if (k in dest and isinstance(dest[k], dict) and isinstance(override[k], dict)):
            merge_dict(dest[k], override[k])
        else:
            dest[k] = override[k]

def save_screenshot(target, path):
    """Grab *target* (the main window, or a screen) to *path* and return
    whether the save worked.

    AER-6639: on the Beelink (xcb), grab() renders each QOpenGLWidget
    through Qt's own grab path, and after it the window composes that
    widget black the next time anything over it repaints -- a touch on a
    readout, a focus ring. The SVS AI only repaints when its data changes,
    so on a static bus the attitude stayed black until restart. Asking
    every GL widget to repaint right after the grab redraws it before it
    can be composed black."""
    pix = target.grab() if hasattr(target, "grab") else target.grabWindow(0)
    ok = pix.save(path, "PNG")
    find = getattr(target, "findChildren", None)
    if find is not None:
        from PyQt6.QtOpenGLWidgets import QOpenGLWidget
        for glw in find(QOpenGLWidget):
            glw.update()
    return ok


class PendingGeometry:
    """Deliver the move and resize events still pending in *window*, a
    slice at a time, before a screenshot grabs it.

    SHOTSTALL1 (pyEfis#1234): Qt defers a widget's first resize event
    until it is shown, so the instruments of a screen never shown yet have
    never laid themselves out. QWidget.grab() delivers every one of them at
    once, across the whole window (prepareToRender calls
    window()->sendPendingMoveAndResizeEvents(true, ...), qwidget.cpp in Qt
    6.8): on the Pi 5 under labwc the first grab took 1.8 s, most of it the
    altimeter tapes of hidden screens building their text, and later grabs
    0.05 s. step() delivers them in the order and the way Qt would, updates
    off, for about *budget_s* per call, so the GUI thread returns to its
    loop between slices and the grab finds none left."""

    def __init__(self, window):
        self._todo = [window]
        self.delivered = 0
        self.steps = 0
        self.longest_s = 0.0      # the longest step()

    @staticmethod
    def _deliver(w):
        from PyQt6.QtCore import QCoreApplication, QSize
        A = Qt.WidgetAttribute
        move = w.testAttribute(A.WA_PendingMoveEvent)
        resize = w.testAttribute(A.WA_PendingResizeEvent)
        if not (move or resize):
            return False
        quiet = w.updatesEnabled()
        if quiet:
            w.setAttribute(A.WA_UpdatesDisabled)
        try:
            if move:
                QCoreApplication.sendEvent(w, QMoveEvent(w.pos(), w.pos()))
                w.setAttribute(A.WA_PendingMoveEvent, False)
            if resize:
                QCoreApplication.sendEvent(w, QResizeEvent(w.size(), QSize()))
                w.setAttribute(A.WA_PendingResizeEvent, False)
        finally:
            if quiet:
                w.setAttribute(A.WA_UpdatesDisabled, False)
        return True

    def step(self, budget_s=0.05, clock=time.perf_counter):
        """Deliver for up to *budget_s* (at least one widget); return True
        once every widget in the window has been visited."""
        self.steps += 1
        start = clock()
        while self._todo:
            w = self._todo.pop()
            try:
                if self._deliver(w):
                    self.delivered += 1
                # A parent's resize can move its children: read them after it.
                kids = [c for c in w.children() if isinstance(c, QWidget)]
            except RuntimeError:     # deleted since it was queued
                continue
            self._todo.extend(reversed(kids))
            if clock() - start >= budget_s:
                break
        self.longest_s = max(self.longest_s, clock() - start)
        return not self._todo


class ScreenshotJob:
    """One SIGUSR1 screenshot to *path*, advanced a tick at a time by the
    handler's timer: first the window's pending geometry (PendingGeometry),
    then the grab and save in one tick."""

    def __init__(self, path, budget_s=0.05):
        self.path = path
        self.budget_s = budget_s
        self._prep = None

    @property
    def busy(self):
        return self._prep is not None

    def cancel(self):
        self._prep = None

    def tick(self, target, clock=time.perf_counter):
        """Advance the screenshot of *target* (a window, or a screen before
        the window exists); return the line to log once the file is
        written, else None."""
        prep = None
        if isinstance(target, QWidget):
            if self._prep is None:
                self._prep = PendingGeometry(target)
            if not self._prep.step(self.budget_s, clock):
                return None
            prep, self._prep = self._prep, None
        t0 = clock()
        ok = save_screenshot(target, self.path)
        line = f"screenshot save -> {self.path} ({ok}) in {clock() - t0:.2f} s"
        if prep is not None:
            line += (f"; {prep.delivered} pending resizes first, in "
                     f"{prep.steps} steps, longest {prep.longest_s:.2f} s")
        return line

# GLFIN1 (pyEfis#1093): the GL_VENDOR the V3D (Pi 5) reports to Qt.
#
# Before Qt composes a repainted QOpenGLWidget (the AI's viewport) it syncs
# the widget's context with the window's (QOpenGLExtensions::flushShared,
# qopenglfunctions.cpp in Qt 6.8).  It calls glFlush when GL_VENDOR contains
# "Apple", "ATI", "Intel" or "NVIDIA", and glFinish for any other vendor:
# on the V3D, which says "Broadcom", the GUI thread waited for the GPU to
# finish every SVS frame, 12 ms of each (FRAME1, docs/perf/frame1).  On
# Mesa's V3D a glFlush is enough: it submits the widget's jobs, and both
# contexts submit on one DRM fd to the kernel's render queue, which runs one
# job at a time in submission order (v3d_sched.c, credit_limit 1), so the
# window's later read of that texture runs after them.  So we name a
# vendor Qt flushes for, through Mesa's driconf option force_gl_vendor,
# which must be in the environment before the first GL display opens.
# Only GL_VENDOR changes; GL_RENDERER still says V3D.
V3D_GL_VENDOR = "Broadcom (synced like Intel, pyEfis GLFIN1)"


def v3d_flush_sync(environ=None, drm_root="/sys/class/drm"):
    """Set force_gl_vendor for the V3D in *environ* (os.environ by default)
    and return a line to log, or None when nothing was set.  Leaves
    another GPU, an existing force_gl_vendor and PYEFIS_GL_FINISH=1 (keep
    Qt's glFinish) alone."""
    environ = os.environ if environ is None else environ
    if environ.get("PYEFIS_GL_FINISH") == "1" or "force_gl_vendor" in environ:
        return None
    try:
        cards = sorted(os.listdir(drm_root))
    except OSError:
        return None
    for card in cards:
        driver = os.path.join(drm_root, card, "device", "driver")
        if os.path.basename(os.path.realpath(driver)) == "v3d":
            environ["force_gl_vendor"] = V3D_GL_VENDOR
            return ("V3D GPU: GL_VENDOR set to %r so Qt syncs the AI's GL "
                    "widget with glFlush, not glFinish (GLFIN1; "
                    "PYEFIS_GL_FINISH=1 turns it off)" % V3D_GL_VENDOR)
    return None


def main():
    global config_path
    global preferences
    # GLFIN1: before QApplication, so Mesa reads it when the display opens.
    gl_sync_note = v3d_flush_sync()
    # Share GL contexts app-wide (P5): the AI's QOpenGLWidget viewport
    # and any future GL surfaces resolve resources from one share group.
    QApplication.setAttribute(
        Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    app = QApplication(sys.argv)
    # The fonts pyEfis ships (FONT1), so font_family: B612 resolves with no
    # font pack installed. Registered before any widget is built.
    bundled_fonts.register()
    parser = argparse.ArgumentParser(description='pyEfis')
    parser.add_argument('-m', '--mode', choices=['test', 'normal'],
        default='normal', help='Run pyEFIS in specific mode')
    parser.add_argument('--debug', action='store_true',
                        help='Run in debug mode')
    parser.add_argument('--verbose', '-v', action='store_true',
                        help='Run in verbose mode')
    parser.add_argument('--config-file', type=argparse.FileType('r'),
                        help='Alternate configuration file')
    parser.add_argument('--log-config', type=argparse.FileType('r'),
                        help='Alternate logger configuration file')

    args = parser.parse_args()

    # Look for our configuration file in the list of directories
    for directory in path_options:
        # store the first match that we find
        d = directory.format(USER=user_home, PREFIX=prefix_path)
        if os.path.isfile("{}/{}".format(d, config_filename)):
            config_path = d
            break

    config_file = "{}/{}".format(config_path, config_filename)

    #config_file = args.config_file if args.config_file else os.path.join(os.path.dirname(__file__), 'config/default.yaml')

    # if we passed in a configuration file on the command line...
    if args.config_file:
        cf = args.config_file
        config_file = cf.name
        cf.close()
    else:
        # If all else fails or update the configuration from the package
        # to ~/makerplane/fixgw/config
        create_config_dir("{USER}/makerplane/pyefis".format(USER=user_home))
        # Reset this stuff like we found it
        config_file = "{USER}/makerplane/pyefis/config/{FILE}".format(USER=user_home, FILE=config_filename)
    config_path = os.path.dirname(config_file)
    preference_file = f"{config_path}/preferences.yaml"
    with open(preference_file) as cf:
       preferences = yaml.safe_load(cf)
    preference_file = preference_file + ".custom"
    # override preferecnes with customizations
    if os.path.exists(preference_file):
        with open(preference_file) as cf:
            custom = yaml.safe_load(cf)
        merge_dict(preferences,custom)

    # BINDMERGE1: an older or edited preferences.yaml lacks the stock layer's
    # include name; the stock file is always databindings/stock.yaml.
    preferences.setdefault("includes", {}).setdefault(
        "DATABINDING_STOCK", "databindings/stock.yaml")
    # BINDPANEL1: likewise the panel layer's; stock ships it empty.
    preferences["includes"].setdefault(
        "DATABINDING_MANAGED", "databindings/panel_none.yaml")

    config = cfg.from_yaml(config_file,preferences=preferences)
    add_stock_bindings_layer(config, config_path, preferences)
    add_panel_bindings_layer(config, config_path, preferences)

    # If running under systemd
    if environ.get('INVOCATION_ID', False):
        # and autostart is not true, exit
        auto = config.get('auto start', False)
        print(auto)
        if isinstance(auto, str):
            # Check preferecnes
            if 'enabled' in preferences:
                if not preferences['enabled'].get('AUTO_START', False):
                    os._exit(0)
            else:
                # It is a string and we we cannot lookup enabled keys in preferences
                # Assume false
                os._exit(0)
        elif not auto:
            os._exit(0)


    log_config_file = args.log_config if args.log_config else config_file

    # Either load the config file given as a command line argument or
    # look in the configuration for the logging object
    if args.log_config:
        logging.config.fileConfig(args.log_config)
        args.log_config.close()
    elif 'logging' in config:
        # If running in snap write to $SNAP_USER_COMMON directory
        snap_dir = os.environ.get('SNAP_USER_COMMON','')
        if len(snap_dir) > 0: snap_dir = snap_dir + "/"
        log_yaml = yaml.dump(config['logging']).format(SNAP_USER_COMMON = snap_dir)
        logging.config.dictConfig(yaml.load(log_yaml, Loader=yaml.SafeLoader))
    else:
        logging.basicConfig()
    # A warning from a hot loop must not fill the disk: at most `per interval`
    # records per call site per `interval` seconds, the rest counted in one
    # summary line (BRF54).  `per interval: 0` turns it off.
    limit = config.get("log rate limit") or {}
    log_limit = logfilter.install(
        limit.get("per interval", 10), limit.get("interval", 1.0))

    log = logging.getLogger()
    if args.verbose:
        log.setLevel(logging.INFO)
    if args.debug:
        log.setLevel(logging.DEBUG)
    for note in seed_notes:
        log.warning(note)
    seed_notes.clear()
    log.info("Starting pyEFIS")
    if gl_sync_note:
        log.info(gl_sync_note)

    # NFX1: send each write's quality flags in the Net-FIX order.
    fix_watchdog.use_spec_flag_order()
    # AER-8672: a dropped gateway link must come back with its subscriptions.
    fix_reconnect.install()
    # STARTGUARD1: fix.initialize()/hmi.initialize() start non-daemon
    # background threads that block forever waiting on the FIX bus. If any
    # startup step after that lets an exception unwind normally, the main
    # thread dies but those threads keep the process alive (0% CPU, stuck
    # in the interpreter's non-daemon-thread join at shutdown) -- a
    # permanently black display that no supervisor can see or restart: the
    # frame monitor never armed, because nothing ever painted. os._exit()
    # skips that join and kills the process outright so systemd's
    # Restart=always can actually fire. The guard therefore spans every
    # step from the FIX client to app.exec(), not just the GUI build.
    step = "FIX client"
    try:
        fix.initialize(config)
        pyefis_ver = fix.db.get_item('PYEFIS_VERSION')

        # BRF15: which build this device runs, for the service record. The
        # same three lines the About screen shows; never raises.
        from pyefis.instruments.data_status import DEFAULT_STATUS_PATH, load_status
        for text in build_identity.lines(fix.db, load_status(DEFAULT_STATUS_PATH)):
            log.info("Build: %s", text)

        # CERT1: a gateway that hangs with the socket open must not leave the
        # last values on the glass as good.  start() never raises, so it cannot
        # stop the display; when it is off, gui shows that on the glass.
        link_watchdog = fix_watchdog.start(fix.db, config.get("main") or {})

        step = "HMI"
        hmi.initialize(config)

        if 'FMS' in config:
            sys.path.insert(0, config["FMS"]["module_dir"])
            fms = instrument_table.external_module("FixIntf")
            fms.start(config["FMS"]["aircraft_config"])

        # DEMO4: the kiosk lock is read by instruments as they build and paint.
        kiosk.configure(config.get("kiosk"))

        step = "GUI"
        gui.initialize(config,config_path,preferences)

        # Do this after the widgets subscribe to the item
        pyefis_ver.value = __version__

        # CERT12d: a hung GUI thread must not leave a frozen PFD flagged good.
        # The check runs in a supervisor process; after a startup grace it kills
        # pyEfis 3 s after the last frame and systemd restarts it. Built before
        # the kiosk strip and the system menu so both stack above its cue; the
        # system menu reads it from the window for the pilot override.
        step = "frame monitor"
        frame_mon = frame_monitor.start(gui.mainWindow, config.get("main") or {})
        try:
            gui.mainWindow.frameMonitor = frame_mon
        except Exception:
            log.error("frame monitor: no pilot override on this window",
                      exc_info=True)

        # DEMO4: the DEMO marking on every install, the page follower in kiosk
        # mode. After the screens and the startup notice, so it stacks on top.
        step = "kiosk"
        kiosk.initialize(gui.mainWindow, fix, gui.screens)

        # MENU1: the system menu (Data Status, About, Screens), opened by the
        # top-right corner swipe or the SYSMENU key. Built last so it stacks on
        # top of every screen and banner.
        step = "system menu"
        system_menu.initialize(gui.mainWindow, fix, gui.screens)

        step = "keybindings"
        # A kiosk has no keyboard, and a key must not reach exit (brief 6.2).
        if "keybindings" in config and kiosk.locked():
            log.info("kiosk: keybindings not loaded")
        elif "keybindings" in config:
            hmi.keys.initialize(gui.mainWindow, config["keybindings"])
        step = "hooks"
        # A hand-written config may have no hooks: key at all.
        hooks.initialize(config.get("hooks") or {})

        # SIGUSR1 -> dump screenshot of mainWindow to /tmp/pyefis_screenshot.png.
        # Signal-handler runs in the main thread but outside the Qt event loop,
        # so calling QWidget.grab() directly from inside the handler is unsafe.
        # The signal just flips a flag; a QTimer in Qt's loop does the real work.
        #
        # AER-2002: on the Pi 5 (eglfs), grabbing a window that contains a
        # QOpenGLWidget (the SVS AI viewport) forces Qt's internal GL-widget
        # grab path (an FBO resize/readback it owns, not something pyEfis code
        # can hook into or retry). The Pi's CMA pool is chronically ~0 free in
        # steady state (confirmed live: CmaTotal 65536 kB, CmaFree 16 kB with no
        # screenshot involved) -- corroborated independently by
        # /tmp/svs_gl_failure.log entries from days before this issue showing
        # the V3D driver returning a genuine GL_OUT_OF_MEMORY with no screenshot
        # anywhere near them. Any extra GL allocation on this box is a coin
        # flip, and Qt's own grab path has no failure recovery: a failed
        # allocation there leaves the widget's surface black with no exception
        # pyEfis can catch, unlike svs.py's own draw() errors (which retry and
        # fall back to the brown "SVS UNAVAIL" ground). There is no safe way to
        # make that Qt-internal path GL-safe from here, so skip it entirely
        # under eglfs rather than gamble with the live display.
        step = "screenshot handler"
        _is_eglfs = app.platformName() == "eglfs"
        import signal as _signal_mod
        from PyQt6.QtCore import QTimer as _QTimer
        _screenshot_pending = [False]
        _screenshot = ScreenshotJob("/tmp/pyefis_screenshot.png")
        def _on_sigusr1(_signum, _frame):
            _screenshot_pending[0] = True
        def _maybe_screenshot():
            if not _screenshot.busy:
                if not _screenshot_pending[0]:
                    return
                _screenshot_pending[0] = False
                if _is_eglfs:
                    log.warning(
                        "SIGUSR1 screenshot skipped: eglfs platform (AER-2002 -- "
                        "grabbing the SVS QOpenGLWidget here can black it out "
                        "until restart, see pyEfis/CLAUDE.md)")
                    return
            try:
                target = gui.mainWindow if gui.mainWindow else app.primaryScreen()
                line = _screenshot.tick(target)
                if line:
                    log.info(line)
            except Exception as e:
                _screenshot.cancel()
                log.warning(f"screenshot failed: {e}")
        _screenshot_timer = None
        _sigusr1_armed = False
        try:
            _prev_sigusr1 = _signal_mod.signal(_signal_mod.SIGUSR1, _on_sigusr1)
            _sigusr1_armed = True
            _screenshot_timer = _QTimer()
            _screenshot_timer.setInterval(100)
            _screenshot_timer.timeout.connect(_maybe_screenshot)
            _screenshot_timer.start()
            if _is_eglfs:
                log.info(
                    "SIGUSR1 handler armed (eglfs: screenshot disabled, "
                    "AER-2002 -- see pyEfis/CLAUDE.md)")
            else:
                log.info("SIGUSR1 -> /tmp/pyefis_screenshot.png handler armed")
        except Exception as e:
            log.warning(f"could not install SIGUSR1 screenshot handler: {e}")

        # FIXCOAL1: from here on, float values from the FIX client reach the
        # widgets once per frame instead of once per message.  Last, so what
        # the screens read as they build is unchanged and no failed step
        # leaves the client patched.  install() never raises.
        if (config.get("main") or {}).get("FixCoalesce", True):
            fix_coalesce.install()
    except Exception:
        log.critical("Fatal error initializing %s - exiting", step,
                     exc_info=True)
        os._exit(1)

    # Main program loop
    try:
        result = app.exec()
    finally:
        # CERT12d: disarm first. The teardown below can outlast 3 s (the SVS
        # takes up to 90 s to stop), and must not read as a hang.
        if frame_mon is not None:
            frame_mon.stop()
        fix_coalesce.uninstall()
        # AER-7217: the timer is parentless and the handler process-wide, so
        # neither dies with the app. Tests run main() with exec() stubbed, and
        # a live timer then fired _maybe_screenshot inside a later test, on
        # torn-down Qt objects, and segfaulted the xdist worker. Disarm both.
        if _screenshot_timer is not None:
            _screenshot_timer.stop()
            _screenshot_timer.timeout.disconnect(_maybe_screenshot)
        if _sigusr1_armed:
            # None means the old handler was not set from Python.
            _signal_mod.signal(
                _signal_mod.SIGUSR1,
                _signal_mod.SIG_DFL if _prev_sigusr1 is None else _prev_sigusr1)

    # Clean up and get out
    if link_watchdog is not None:
        link_watchdog.stop()
    fix.stop()
    if 'FMS' in config:
        fms.stop()
    if log_limit is not None:
        log_limit.flush()
    log.info("PyEFIS Exiting Normally")
    sys.exit(result)


if __name__ == "__main__":  # pragma: no cover
    main()
