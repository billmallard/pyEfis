# A pyEfis stand-in for tests/test_gui_displays.py (DSP3b, AER-8906).
#
# Runs the REAL gui.initialize() with a ``main.displays`` list, on Qt's
# offscreen platform given two named outputs by a config file, then prints
# one JSON report of what each window holds. Not a test module (no test_
# prefix): the tests run it with subprocess, because the outputs a Qt
# platform offers are fixed when the QApplication starts.
#
#   QT_QPA_PLATFORM=offscreen:configfile=<two outputs> \
#       python displays_probe.py SCENARIO
#
# SCENARIO:
#   two       LEFT on HDMI-A-1, RIGHT on HDMI-A-2 (named the xcb way)
#   eglfs     the same config, with the platform read as eglfs
#   missing   RIGHT names an output that is not connected
#   none      no ``displays:``; the one implicit display

import json
import logging
import sys
import types

from PyQt6.QtWidgets import QApplication, QWidget

from pyefis import gui, hmi


class Records(logging.Handler):
    def __init__(self):
        super().__init__(logging.WARNING)
        self.lines = []

    def emit(self, record):
        self.lines.append(record.getMessage())


def screen_module(name, svs=False):
    module = types.ModuleType(name)

    class FakeScreen(QWidget):
        def __init__(self, parent=None):
            super().__init__(parent)
            if svs:
                # What an attitude widget with synthetic vision carries.
                child = QWidget(self)
                child._svs_renderer = object()

    module.Screen = FakeScreen
    sys.modules[name] = module
    return name


def config(scenario):
    plain = screen_module("probe_plain")
    terrain = screen_module("probe_svs", svs=True)
    main = {"screenColor": "#000000", "screenFullSize": True,
            "defaultScreen": "PFD", "AuralEnabled": False}
    if scenario != "none":
        main["displays"] = [
            {"name": "LEFT", "output": "HDMI-A-1", "defaultScreen": "PFD",
             "inches": 7.0},
            {"name": "RIGHT",
             "output": "HDMI-A-3" if scenario == "missing" else "HDMI-2",
             "defaultScreen": "MAP"},
        ]
    return {
        "main": main,
        "screens": {
            "PFD": {"module": terrain},
            "MAP": {"module": plain, "display": "RIGHT"},
            "EMS": {"module": plain, "display": "RIGHT", "also": ["LEFT"]},
            "FPL": {"module": plain, "display": "RIGHT"},
            "SYN": {"module": terrain, "display": "LEFT", "also": ["RIGHT"]},
        },
    }


def record_placement():
    """Log, per window, the order of the calls that place it: a Wayland
    client cannot place itself, so the output must be set before show."""
    calls = {}
    for method in ("setScreen", "setGeometry", "showFullScreen", "show"):
        original = getattr(gui.Main, method)

        def wrapped(self, *args, _original=original, _method=method):
            arg = args[0].name() if _method == "setScreen" else None
            calls.setdefault(id(self), []).append(
                _method if arg is None else "%s(%s)" % (_method, arg))
            return _original(self, *args)
        setattr(gui.Main, method, wrapped)
    return calls


def window_report(window, calls=None):
    running = window.running_screen
    return {
        "placement": (calls or {}).get(id(window), []),
        "display": window.displayName(),
        "output": window.screen().name(),
        "geometry": list(window.geometry().getRect()),
        "size": [window.screenWidth, window.screenHeight],
        "inches": window.screenDiagonalInches,
        "fullscreen": window.isFullScreen(),
        "screens": [s.name for s in window.screens],
        "copies": [s.name for s in window.screens if s.copy],
        "running": None if running is None else window.screens[running].name,
        "parents_ok": all(s.object.parentWidget() is window for s in window.screens),
    }


def main():
    scenario = sys.argv[1]
    app = QApplication([])
    records = Records()
    logging.getLogger().addHandler(records)
    if scenario == "eglfs":
        gui._platform_name = lambda: "eglfs"
    hmi.initialize({})
    calls = record_placement()
    gui.initialize(config(scenario), ".", {})
    app.processEvents()
    report = {"outputs": [q.name() for q in app.screens()],
              "windows": [window_report(w, calls) for w in gui.windows],
              "main_is_first": gui.mainWindow is gui.windows[0]}
    if len(gui.windows) > 1:
        # A named jump goes to the screen's home display.
        hmi.actions.showScreen.emit("EMS")
        app.processEvents()
        report["after_show_ems"] = [window_report(w)["running"]
                                    for w in gui.windows]
    report["log"] = records.lines
    print("REPORT " + json.dumps(report), flush=True)


if __name__ == "__main__":
    main()
