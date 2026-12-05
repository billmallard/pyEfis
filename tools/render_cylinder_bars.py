#!/usr/bin/env python3
#  Copyright (c) 2026 Bill Mallard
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

"""Render a whole stock engine screen with a given cylinder count (CYL2,
billmallard/pyEfis#635).

The FIX database defines exactly ``CHT11..CHT1c`` and ``EGT11..EGT1c``, as
fix-gateway does for its ``c`` variable, so the screen builder sees the count
the way it does on an installed system. Every other key the screen reads is
auto-defined by the render_instrument harness. The screen is the real
``screenbuilder.Screen`` built from the stock config tree, grabbed whole.

Usage (from the repo root)::

    python tools/render_cylinder_bars.py --cylinders 9 -o ems_c9.png
    python tools/render_cylinder_bars.py --cylinders 24 --screen EMS \\
        --width 1024 --height 600 -o ems_c24.png

Run it against another checkout's ``src`` and config tree with
``--config-root`` and ``PYTHONPATH`` to capture a "before".
"""

import argparse
import os
import re
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (os.path.join(_REPO_ROOT, "tools"), _REPO_ROOT,
           os.path.join(_REPO_ROOT, "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import render_instrument as ri  # noqa: E402  (installs the mock FIX client)

from PyQt6.QtWidgets import QApplication, QWidget  # noqa: E402

_CYLINDER_KEY = re.compile(r"^(CHT|EGT)1(\d+)$")


def cylinder_temps(c):
    """Deterministic demo temperatures, degC: CHT 160-205, EGT 690-750, with
    the hottest cylinder last so a capped group has to reach past the cap."""
    cht = [160.0 + (i * 37) % 41 for i in range(c)]
    egt = [690.0 + (i * 23) % 53 for i in range(c)]
    if c:
        cht[-1] = max(cht) + 4.0
        egt[0] = min(egt) - 25.0   # one cool cylinder: EGT span reveals it
    return cht, egt


def setup_db(c):
    ri._setup_fix()
    db = ri.fix.db
    bands = "Min,Max,lowWarn,highWarn,lowAlarm,highAlarm"
    cht, egt = cylinder_temps(c)
    for n in range(1, c + 1):
        for prefix, value in (("CHT", cht[n - 1]), ("EGT", egt[n - 1])):
            key = "%s1%d" % (prefix, n)
            db.define_item(key, key, "float", 0.0, 1000.0, "degC", 2000, bands)
            item = db.get_item(key)
            item.bad = item.fail = item.old = False
            db.set_value(key, value)
            item.set_aux_value("Min", 0.0)
            item.set_aux_value("Max", 300.0 if prefix == "CHT" else 900.0)
    for key, value in (("CHTMAX1", max(cht) if c else 0.0),
                       ("EGTMAX1", max(egt) if c else 0.0),
                       ("EGTSPAN1", (max(egt) - min(egt)) if c else 0.0)):
        db.define_item(key, key, "float", 0.0, 1000.0, "degC", 2000, bands)
        item = db.get_item(key)
        item.bad = item.fail = item.old = False
        db.set_value(key, value)
        item.set_aux_value("Min", 0.0)
        item.set_aux_value("Max", 300.0 if key == "CHTMAX1" else 900.0)

    inner = db.get_item

    def get_item(key, *args, **kwargs):
        match = _CYLINDER_KEY.match(str(key))
        if match and int(match.group(2)) > c:
            raise KeyError(key)
        return inner(key, *args, **kwargs)

    db.get_item = get_item
    return db


class _Parent(QWidget):
    def __init__(self, config, prefs, config_root, screen_name):
        super().__init__()
        self._screen = config["screens"][screen_name]
        self.config_path = config_root
        self.preferences = prefs
        self.nodeID = 1
        self._name = screen_name

    def get_config_item(self, child, key):
        return self._screen.get(key)

    def getRunningScreen(self):
        return self._name


def render(c, screen_name, width, height, config_root, out):
    app = QApplication.instance() or QApplication(sys.argv[:1])
    ri._load_fonts()
    import pyefis.hmi as hmi
    hmi.initialize({})
    setup_db(c)
    from pyefis.editor import resolver
    from pyefis.screens.screenbuilder import Screen
    config, prefs = resolver.assemble_config(config_root)
    parent = _Parent(config, prefs, config_root, screen_name)
    parent.resize(width, height)
    screen = Screen(parent)
    screen.screenName = screen_name   # gui.Main sets this on a real screen
    screen.resize(width, height)
    screen.init_screen()
    screen.grid_layout()
    screen.show()
    for _ in range(5):
        app.processEvents()
    screen.grab().save(out)
    bars = [w for w in screen.instruments.values()
            if type(w).__name__ == "VerticalBar"
            and str(getattr(w, "dbkey", "")).startswith(("CHT", "EGT"))]
    shown = sorted("%s:%s" % (w.dbkey, w.name) for w in bars
                   if not w.isHidden())
    print("c=%d %s %dx%d -> %s" % (c, screen_name, width, height, out))
    print("  visible cylinder bars: %s" % ", ".join(shown))
    return shown


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--cylinders", type=int, required=True)
    parser.add_argument("--screen", default="EMS")
    parser.add_argument("--width", type=int, default=1024)
    parser.add_argument("--height", type=int, default=600)
    parser.add_argument("--config-root",
                        default=os.path.join(_REPO_ROOT, "src", "pyefis",
                                             "config"))
    parser.add_argument("-o", "--out", required=True)
    args = parser.parse_args(argv)
    render(args.cylinders, args.screen, args.width, args.height,
           args.config_root, args.out)


if __name__ == "__main__":
    main()
