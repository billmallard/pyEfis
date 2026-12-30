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

"""Single-instrument render service for the End-User Configuration Manager.

Renders ONE screen-builder instrument to a PNG, offscreen, using the real
widget code -- so the editor's palette/canvas thumbnails are faithful without
reimplementing every widget in JS. It wraps the same offscreen path as the
manual screenshot harness (tests/screenshots) plus the in-memory mock FIX
database from the test fixtures, so no fix-gateway is required.

GL / Synthetic Vision widgets (and the weston compositor) do NOT initialise
under the offscreen Qt platform; those, anything carrying an `svs:` option,
unknown types, instruments missing required options, and any render that throws
all fall back to a labelled PLACEHOLDER image -- the service never crashes the
caller, it always returns a PNG.

Usage (run from the repo root)::

    python tools/render_instrument.py airspeed_tape -o asi.png
    python tools/render_instrument.py virtual_vfr -o svs.png          # placeholder
    python tools/render_instrument.py numeric_display \\
        --options '{"dbkey": "VS"}' --seed '{"VS": -350}' -o vs.png
    python tools/render_instrument.py altimeter_tape --width 200 --height 600

Exit status is 0 whether a real render or a placeholder was produced; it prints
which one. This is a dev/companion tool (it imports the test harness), not part
of the shipped runtime.
"""

import argparse
import json
import os
import subprocess
import sys
import time

# Offscreen Qt before any Qt import. Allow an override (e.g. eglfs on the Pi).
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

# Make the repo root (for `tests`) and src (for `pyefis`) importable regardless
# of how the script is invoked.
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (_REPO_ROOT, os.path.join(_REPO_ROOT, "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# Patch pyavtools so FIX runs in memory with no server -- exactly as conftest.py
# does, and BEFORE anything imports pyavtools.fix.client.
import tests.mock_db.client  # noqa: E402
import tests.mock_db.scheduler  # noqa: E402

sys.modules["pyavtools.fix.client"] = tests.mock_db.client
sys.modules["pyavtools.scheduler"] = tests.mock_db.scheduler

import pyavtools.fix as fix  # noqa: E402
from PyQt6.QtCore import Qt, QRect  # noqa: E402
from PyQt6.QtGui import (  # noqa: E402
    QColor, QFont, QFontDatabase, QImage, QPainter, QPen,
)
from PyQt6.QtWidgets import QApplication  # noqa: E402

from pyefis.editor import schema as eschema  # noqa: E402

# Core flight values so attitude/tapes/needles render with believable data.
_DEMO_VALUES = {
    "IAS": 110.0, "TAS": 118.0, "GS": 115.0,
    "ALT": 3500.0, "VS": -350.0, "BARO": 29.92, "OAT": 12.0,
    "HEAD": 75.0, "TRACK": 78.0, "COURSE": 80.0, "CDI": 0.3, "GSI": -0.2,
    "PITCH": -2.0, "ROLL": 4.0, "ALAT": 0.05, "ROT": 3.0,
    "LAT": 34.4275, "LONG": -119.8546,
    "HWIND": 9.0, "XWIND": -4.0,
}


def _needs_dbkey_types(registry=None):
    """Types whose record has a ``dbkey`` ``fixkey`` property with no default.

    Gauges and value displays are generic: with no dbkey they draw nothing, or
    crash at the C++ level. Read from the specs rather than listed here, so a
    new generic type gets the demo key the day its record lands (INS2).
    """
    if registry is None:
        registry = eschema.REGISTRY
    return frozenset(
        t for t, spec in registry.items()
        if any(p.name == "dbkey" and p.kind == "fixkey" and not p.default
               for p in spec.properties))


# When the caller supplies no dbkey, these get a demo key (seeded with bands in
# _setup_fix) so the palette still gets a representative render.
_NEEDS_DBKEY = _needs_dbkey_types()


def _demo_dbkey(instrument_type, options):
    """Inject the demo key (and a gauge name, where the type takes one)."""
    if instrument_type not in _NEEDS_DBKEY or "dbkey" in options:
        return
    options["dbkey"] = "DEMOGAUGE"
    spec = eschema.REGISTRY.get(instrument_type)
    if spec is not None and any(p.name == "name" for p in spec.properties):
        options.setdefault("name", "DEMO")


# The annunciator draws nothing until a tile is bound to a fresh key, so a
# bare palette render would be blank: give it a 2x3 demo block (ANN1) over
# demo keys, one tile per level and binding kind.
_DEMO_ANNUNCIATOR = {
    "rows": 2,
    "tiles": [
        {"label": "GEAR DN", "key": "DEMOANN1", "level": "status"},
        {"label": "PITOT HT", "key": "DEMOANN2", "level": "advisory"},
        {"label": "FUEL PUMP", "key": "DEMOANN3", "level": "status"},
        {"label": "ALT2 ON", "key": "DEMOANN4", "level": "info"},
        {"label": "TRIM", "key": "DEMOANN5", "flag": "annunciate",
         "level": "caution"},
        {"label": "NAV", "key": "DEMOANN6", "level": "info",
         "enum": {0: "VLOC1", 1: "VLOC2", 2: "GPS"}},
    ],
}
_DEMO_ANNUNCIATOR_SEED = {"DEMOANN1": 1, "DEMOANN2": 1, "DEMOANN3": 0,
                          "DEMOANN4": 1, "DEMOANN5": 1, "DEMOANN6": 2}


def _demo_annunciator(instrument_type, options):
    """Fill the demo block (and its keys) when no tiles were given."""
    if instrument_type != "annunciator" or options.get("tiles"):
        return
    for name, value in _DEMO_ANNUNCIATOR.items():
        options.setdefault(name, value)
    for key, value in _DEMO_ANNUNCIATOR_SEED.items():
        it = fix.db.get_item(key)
        fix.db.set_value(key, value)
        it.bad = it.fail = it.old = False
    fix.db.get_item("DEMOANN5").annunciate = True


# The CAS window and marker draw nothing while no alert is active (CAS3), so a
# palette render seeds the CAS2 keys with the spec's sample list: a warning
# and a caution unacknowledged, an advisory acknowledged.
_DEMO_CAS = ["3|0|APLINK|AP LINK LOST|", "2|0|NAVFAIL|NAV FAIL|",
             "1|1|CASTEST|CAS TEST|"]


def _demo_cas(instrument_type):
    if instrument_type not in ("cas_window", "cas_marker"):
        return
    slots = _DEMO_CAS + [""] * (12 - len(_DEMO_CAS))
    keys = [("CASMSG{}".format(n + 1), "str", v) for n, v in enumerate(slots)]
    keys += [("CASCNT", "int", len(_DEMO_CAS)), ("CASTOP", "int", 3),
             ("CASSEQ", "int", 1), ("CASACK", "int", 0)]
    for key, dtype, value in keys:
        fix.db.define_item(key, key, dtype, 0, 2147483647, "", 3000, "")
        it = fix.db.get_item(key)
        it.value = value
        it.bad = it.fail = it.old = False


# The COM radio (TESS6c) reads the COM contract (fix-gateway
# database/com_radio.yaml): frequencies over 100 and string names, which the
# generic 0..100 float auto-define would clamp and mistype. The values are
# the record's preview.
_DEMO_COM = [
    ("COMACTFREQ", "float", 118.0, 137.0, 121.5),
    ("COMACTNAME", "str", None, None, "GUARD"),
    ("COMSTDFREQ", "float", 118.0, 137.0, 124.775),
    ("COMSTDNAME", "str", None, None, "SBA ATIS"),
    ("COMACTTX", "bool", None, None, False),
    ("COMACTRX", "bool", None, None, True),
    ("COMSTDRX", "bool", None, None, False),
    ("COMRXVOL", "float", 0.0, 12.0, 6.0),
    ("COMSQUELCH", "float", 0.0, 10.0, 2.0),
    ("COMSTDFREQSET", "int", 0, 300000, 0),
    ("COMCMD", "str", None, None, ""),
]


# The NAV radio (NAVR3) reads the NAVR1 keys (fix-gateway
# doc/nav_radio_keys.md), the radio id inside the name. The values are the
# record's preview: RZS (San Marcos VORTAC) on 114.90, a VOR, course 090.
_DEMO_NAV = [
    ("NAV{}FREQ", "float", 0.0, 117.95, 114.9),
    ("NAV{}STDFREQ", "float", 0.0, 117.95, 110.3),
    ("NAV{}ID", "str", None, None, "RZS"),
    ("NAV{}TYPE", "float", 0.0, 3.0, 1.0),
    ("NAV{}CRS", "float", 0.0, 359.9, 90.0),
    ("NAV{}STDFREQSET", "int", 0, 300000, 0),
    ("NAVCMD{}", "str", None, None, ""),
]


def _demo_com_radio(instrument_type, options):
    if instrument_type == "com_radio":
        table = [("%s{}" % base,) + tuple(rest) for base, *rest in _DEMO_COM]
    elif instrument_type == "nav_radio":
        table = _DEMO_NAV
    else:
        return
    radio = int(options.get("radio_id", 1) or 1)
    for base, dtype, lo, hi, value in table:
        key = base.format(radio)
        fix.db.define_item(key, key, dtype, lo, hi, "", 50000, "")
        it = fix.db.get_item(key)
        it.value = value
        it.bad = it.fail = it.old = False


# The transponder head (XPDR3) reads the XPDR1 keys (fix-gateway
# doc/transponder_keys.md); two are strings and most are ints, which the
# generic float auto-define would mistype. The values are the record's
# preview: 1200 in ALT, replying, ADS-B Out on, no special code.
_DEMO_XPDR = [
    ("XPDRCODE", "int", 0, 7777, 1200),
    ("XPDRMODE", "int", 0, 5, 3),
    ("XPDRREPLY", "bool", None, None, True),
    ("XPDRIDENT", "bool", None, None, False),
    ("XPDRALT", "int", -1000, 126700, 4500),
    ("XPDRADSB", "bool", None, None, True),
    ("XPDRFLTID", "str", None, None, "N827MP"),
    ("XPDRSPECIAL", "int", 0, 4, 0),
    ("XPDRCMD", "str", None, None, ""),
]


def _demo_xpdr(instrument_type):
    if instrument_type != "xpdr":
        return
    for key, dtype, lo, hi, value in _DEMO_XPDR:
        fix.db.define_item(key, key, dtype, lo, hi, "", 50000, "")
        it = fix.db.get_item(key)
        it.value = value
        it.bad = it.fail = it.old = False


# The audio panel (AUD4) reads the AUD0 key block (fix-gateway
# database/audio_panel.yaml): dB levels below 0 and an AUDCMD string, which
# the generic 0..100 float auto-define would clamp and mistype. Four
# stations, as variables.yaml ships h; the values are the record's preview
# at the pilot's seat (first boot with COM 2 lit, on the sim bench's path)
# and a passenger's first boot at seats 3 and 4.
_DEMO_AUDIO_STATION = [
    ("MIC", "int", 0, 2, 1, 0), ("COM1", "bool", None, None, True, True),
    ("COM2", "bool", None, None, True, False),
    ("NAV1", "bool", None, None, False, False),
    ("NAV2", "bool", None, None, False, False),
    ("ADF1", "bool", None, None, False, False),
    ("MKR", "bool", None, None, True, False),
    ("ALRT", "bool", None, None, True, False),
    ("ISO", "bool", None, None, False, False),
    ("AUX", "bool", None, None, False, False),
    ("VOL", "int", -40, 0, -12, -12), ("ALRTV", "int", 0, 20, 10, 10),
    ("AUXV", "int", -40, 0, -12, -12),
]
_DEMO_AUDIO = [
    ("AUDCMD", "str", None, None, "", 0),
    ("AUDMODE", "int", 1, 3, 3, 0),
    ("AUDSQL", "int", 0, 10, 3, 0),
    ("AUDPATH", "int", 0, 5, 3, 50000),
]


def _demo_audio_panel(instrument_type):
    if instrument_type != "audio_panel":
        return
    rows = [(key, dtype, lo, hi, value, tol)
            for key, dtype, lo, hi, value, tol in _DEMO_AUDIO]
    for s in range(1, 5):
        for suffix, dtype, lo, hi, crew, passenger in _DEMO_AUDIO_STATION:
            rows.append(("AUD%d%s" % (s, suffix), dtype, lo, hi,
                         crew if s <= 2 else passenger, 0))
    for key, dtype, lo, hi, value, tol in rows:
        fix.db.define_item(key, key, dtype, lo, hi, "", tol, "")
        it = fix.db.get_item(key)
        it.value = value
        it.bad = it.fail = it.old = False


# The fuel-load control (FUELC4) reads the fuel command keys (fix-gateway
# doc/fuel_keys.md), two of them strings the generic float auto-define would
# mistype. The values are the record's preview: a load set, FULL accepted.
_DEMO_FUEL = [
    ("FUELCMD", "str", None, None, "1 FULL"),
    ("FUELMSG", "str", None, None, "FULL 48.0"),
    ("FUELCMDACK", "int", -2147483647, 2147483647, 1),
    ("FUELSTAT", "int", 0, 7, 1),
]


def _demo_fuel_load(instrument_type):
    if instrument_type != "fuel_load":
        return
    for key, dtype, lo, hi, value in _DEMO_FUEL:
        fix.db.define_item(key, key, dtype, lo, hi, "", 0, "")
        it = fix.db.get_item(key)
        it.value = value
        it.bad = it.fail = it.old = False


# The leg line (GOMISS4) reads the route block through flightplan.fixbridge,
# which needs every slot key, and the engine's outputs with their own dtypes
# (fix-gateway database/flightplan.yaml), which the generic float
# auto-define would mistype. The route is KTRI RNAV 09's missed, as the
# record's preview: flying the right turn direct BOYVA, the hold next.
_DEMO_LEG_ROUTE = [("RW09", "TF", 0.0, ""), ("", "CA", 96.0, "+2000"),
                   ("BOYVA", "DF", 0.0, "+4600"), ("BOYVA", "HM", 276.0, "")]
_DEMO_LEG_ENGINE = {"FPLSTATE": 1, "FPLACTLEG": 3, "FPLTURN": "R", "FPLSEQ": 1,
                    "FPLLDSEQ": 1, "FPLCOUNT": 4, "FPLSEGCNT": 2}


def _demo_leg_line(instrument_type):
    if instrument_type != "leg_line":
        return
    from pyefis.flightplan import fixbridge, vocab
    strs = {"WPNAME", "WPFROM", "WPNEXT", "FPLPHASE", "FPLTURN"}
    bools = {"FPLINTEG", "FPLALERT"}
    floats = {"CDISCALE", "FPLCRS", "FPLXTK", "FPLCDI", "FPLFRLAT", "FPLFRLON",
              "WPLAT", "WPLON", "WPDIS", "FPLREMDIS", "FPLSEGREM"}
    keys = [(k, d) for k, d, _ in fixbridge.route_key_specs()]
    for k in fixbridge.ENGINE_OUTPUT_KEYS + ("FPLSUSPMAP", "FPLLDSEQ", "FPLTURN"):
        keys.append((k, "str" if k in strs else "bool" if k in bools
                     else "float" if k in floats else "int"))
    for key, dtype in keys:
        lo, hi = (None, None) if dtype in ("str", "bool") else (-1e9, 1e9)
        fix.db.define_item(key, key, dtype, lo, hi, "", 0, "")
        it = fix.db.get_item(key)
        it.bad = it.fail = it.old = False
    for n, (ident, pt, crs, alt) in enumerate(_DEMO_LEG_ROUTE, 1):
        for name, value in (("ID", ident), ("PT", pt), ("CRS", crs), ("ALT", alt),
                            ("TURN", "R" if pt in ("DF", "HM") else "")):
            fix.db.set_value("FPL%d%s" % (n, name), value)
    for k, (kind, first, last) in enumerate((("approach", 1, 1), ("missed", 2, 4)), 1):
        for name, value in (("KIND", vocab.SEGMENT_KINDS.index(kind)), ("ID", "R09"),
                            ("FIRST", first), ("LAST", last)):
            fix.db.set_value("FPLS%d%s" % (k, name), value)
    for key, value in _DEMO_LEG_ENGINE.items():
        fix.db.set_value(key, value)


# Types whose appearance is driven by an external config file (button actions,
# listbox lists) and whose conditions/state aren't meaningful as a standalone
# thumbnail -- always shown as a labelled placeholder in previews.
_CONFIG_DRIVEN = {"button", "listbox"}


def _load_fonts():
    """Register DejaVu under the offscreen platform so text isn't tofu, and
    substitute the families the widgets ask for onto whatever loaded."""
    files = {
        "DejaVu Sans Condensed": [
            "C:/Windows/Fonts/DejaVuSansCondensed.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed.ttf"],
        "DejaVu Sans": [
            "C:/Windows/Fonts/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"],
    }
    loaded = {}
    for requested, paths in files.items():
        for p in paths:
            if os.path.exists(p):
                fid = QFontDatabase.addApplicationFont(p)
                fams = QFontDatabase.applicationFontFamilies(fid) if fid != -1 else []
                if fams:
                    loaded[requested] = fams[0]
                break
    for requested, actual in loaded.items():
        if requested != actual:
            QFont.insertSubstitution(requested, actual)
    fallback = loaded.get("DejaVu Sans Condensed") or loaded.get("DejaVu Sans")
    if fallback:
        for missing in ("DSEG14 Classic", "DSEG7 Classic", "DSEG7", "Open Sans"):
            QFont.insertSubstitution(missing, fallback)


def _setup_fix():
    """Initialise the in-memory FIX db, define any requested key on demand, and
    seed demonstrative values."""
    fix.initialize({"main": {"FixServer": "localhost", "FixPort": "3490"}})
    db = fix.db

    # The airspeed widgets read V-speed *aux* values off IAS and build their
    # coloured arcs/bands from them; auto-define can't know those aux names, so
    # define IAS explicitly with the V-speed aux (as conftest.py does) before
    # the generic fallback takes over.
    db.define_item("IAS", "Indicated Airspeed", "float", 0.0, 2000.0, "knots",
                   50000, "Min,Max,V1,V2,Vne,Vfe,Vmc,Va,Vno,Vs,Vs0,Vx,Vy")
    ias = db.get_item("IAS")
    ias.bad = ias.fail = ias.old = False
    for aux, value in (("Vs", 45.0), ("Vs0", 40.0), ("Vno", 125.0),
                       ("Vne", 140.0), ("Vfe", 70.0)):
        ias.set_aux_value(aux, value)

    # A demo gauge key with warning/alarm bands so a dbkey-less gauge still
    # renders a representative thumbnail (a dbkey is injected for those below).
    bands = "Min,Max,lowWarn,lowAlarm,highWarn,highAlarm"
    db.define_item("DEMOGAUGE", "Demo Gauge", "float", 0.0, 100.0, "", 50000,
                   bands)
    demo = db.get_item("DEMOGAUGE")
    db.set_value("DEMOGAUGE", 72.0)
    demo.bad = demo.fail = demo.old = False
    for aux, value in (("Min", 0.0), ("Max", 100.0), ("lowWarn", 20.0),
                       ("lowAlarm", 10.0), ("highWarn", 80.0), ("highAlarm", 90.0)):
        demo.set_aux_value(aux, value)

    if not getattr(db, "_auto_define_installed", False):
        orig = db.get_item

        # Pass *args/**kwargs through: some widgets call get_item(key, True)
        # (the "create if missing" form), and a key-only wrapper would break
        # them with a TypeError.
        def get_item(key, *args, **kwargs):
            try:
                return orig(key, *args, **kwargs)
            except Exception:
                up = str(key).upper()
                is_bool = up.startswith(("TSBTN", "BTN", "EGTBTN")) or "BUTTON" in up
                aux = "" if is_bool else bands
                db.define_item(key, key, "bool" if is_bool else "float",
                               None if is_bool else 0, None if is_bool else 100,
                               "", 50000, aux)
                it = orig(key, *args, **kwargs)
                it.bad = it.fail = it.old = False
                return it

        db.get_item = get_item
        db._auto_define_installed = True

    for key, value in _DEMO_VALUES.items():
        it = db.get_item(key)  # auto-defines if missing
        db.set_value(key, value)
        it.bad = it.fail = it.old = False


def _parse_color(value):
    """QColor from either a pyEfis '(r,g,b)' triple or anything QColor takes."""
    text = str(value).strip()
    body = text.strip("()")
    parts = [p.strip() for p in body.split(",")]
    if len(parts) == 3 and all(p.lstrip("-").isdigit() for p in parts):
        return QColor(*(int(p) for p in parts))
    return QColor(text)


def _placeholder(text, width, height, out_path):
    """Write a labelled placeholder PNG (for GL/SVS/unknown/error cases)."""
    img = QImage(width, height, QImage.Format.Format_ARGB32)
    img.fill(QColor("#20242b"))
    p = QPainter(img)
    pen = QPen(QColor("#5a6472"))
    pen.setWidth(2)
    p.setPen(pen)
    p.drawRect(1, 1, width - 3, height - 3)
    p.setPen(QColor("#c2c9d2"))
    font = QFont("DejaVu Sans Condensed")
    font.setPixelSize(max(11, min(width, height) // 9))
    p.setFont(font)
    p.drawText(QRect(0, 0, width, height),
               Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, text)
    p.end()
    img.save(out_path)


def _placeholder_reason(instrument_type, options):
    """Return a reason string if this instrument can't be rendered offscreen,
    else None. May mutate `options` to fill trivial required defaults."""
    meta = eschema.build_schema()["instruments"].get(instrument_type)
    if meta is None:
        return f"{instrument_type}\n(unknown type)"
    if not meta["offscreen_renderable"]:
        return f"{instrument_type}\n(GL preview on device)"
    if "svs" in options:
        return f"{instrument_type}\n(SVS preview on device)"
    if instrument_type in _CONFIG_DRIVEN:
        return f"{instrument_type}\n(config-driven)"
    if instrument_type == "static_text" and "text" not in options:
        options["text"] = "Text"
    missing = [o for o in meta["required_options"] if o not in options]
    if missing:
        return f"{instrument_type}\n(needs: {', '.join(missing)})"
    return None


def render_instrument(instrument_type, options=None, seed=None,
                      width=320, height=320, out_path="instrument.png",
                      screen_color="(0,0,0)"):
    """Render one instrument to `out_path`. Returns ("render"|"placeholder",
    out_path).

    `screen_color` is the screen background the instrument is composited over.
    Widgets with translucent fills (the tape readout panels, the HSI readout
    panels) look different over a lit sky than over terrain, so a legibility
    check needs both -- pass e.g. "(150,190,235)" for a sky background.
    """
    options = dict(options or {})
    app = QApplication.instance() or QApplication(sys.argv[:1])
    _load_fonts()
    _setup_fix()

    import pyefis.hmi as hmi
    if hmi.actions is None:
        hmi.initialize({})

    reason = _placeholder_reason(instrument_type, options)
    if reason:
        _placeholder(reason, width, height, out_path)
        return "placeholder", out_path

    for key, value in (seed or {}).items():
        it = fix.db.get_item(key)
        fix.db.set_value(key, value)
        it.bad = it.fail = it.old = False

    _demo_dbkey(instrument_type, options)
    _demo_annunciator(instrument_type, options)
    _demo_cas(instrument_type)
    _demo_com_radio(instrument_type, options)
    _demo_fuel_load(instrument_type)
    _demo_xpdr(instrument_type)
    _demo_leg_line(instrument_type)
    _demo_audio_panel(instrument_type)

    instrument = {"type": instrument_type, "row": 0, "column": 0,
                  "span": {"rows": 10, "columns": 10}}
    if options:
        instrument["options"] = options
    config = {
        "main": {"screenColor": screen_color, "screenWidth": width,
                 "screenHeight": height, "nodeID": 1},
        "screens": {"TEST": {
            "module": "pyefis.screens.screenbuilder",
            "title": "render",
            "layout": {"rows": 10, "columns": 10},
            "instruments": [instrument],
        }},
    }

    from tests.screenshots import gui
    try:
        gui.initialize(config, _REPO_ROOT, {}, fullscreen=False)
        screen = gui.mainWindow.scr.object
        # screenbuilder.Screen hardcodes its own black background, so setting
        # main.screenColor alone does not reach the grab -- repaint the palette
        # directly (this is what makes --screen-color visible).
        palette = screen.palette()
        palette.setColor(screen.backgroundRole(), _parse_color(screen_color))
        screen.setPalette(palette)
        screen.resize(width, height)
        for _ in range(40):  # ~400 ms: let layout + first paint settle
            app.processEvents()
            time.sleep(0.01)
        ok = screen.grab().save(out_path)
        gui.mainWindow.close()
        if not ok:
            raise RuntimeError("QPixmap.save returned False")
    except Exception as exc:  # never let a quirky widget break the caller
        _placeholder(f"{instrument_type}\n(render error)", width, height, out_path)
        print(f"  render failed ({exc!r}); wrote placeholder", file=sys.stderr)
        return "placeholder", out_path
    return "render", out_path


def render_instrument_svg(instrument_type, options=None, seed=None,
                          width=320, height=240, out_path="instrument.svg"):
    """Export one instrument to SVG via QSvgGenerator, reusing the widget's real
    QPainter paint code. Returns ("svg"|"placeholder", out_path). GL widgets,
    weston, config-driven and missing-required-option cases return
    ("placeholder", ...) WITHOUT writing an SVG -- the caller falls back to the
    raster placeholder for those."""
    options = dict(options or {})
    app = QApplication.instance() or QApplication(sys.argv[:1])
    _load_fonts()
    _setup_fix()

    import pyefis.hmi as hmi
    if hmi.actions is None:
        hmi.initialize({})

    reason = _placeholder_reason(instrument_type, options)
    if reason:
        return "placeholder", out_path
    _demo_dbkey(instrument_type, options)
    _demo_annunciator(instrument_type, options)
    _demo_cas(instrument_type)
    _demo_com_radio(instrument_type, options)
    _demo_fuel_load(instrument_type)
    _demo_xpdr(instrument_type)
    _demo_leg_line(instrument_type)
    _demo_audio_panel(instrument_type)
    for key, value in (seed or {}).items():
        it = fix.db.get_item(key)
        fix.db.set_value(key, value)
        it.bad = it.fail = it.old = False

    instrument = {"type": instrument_type, "row": 0, "column": 0,
                  "span": {"rows": 10, "columns": 10}}
    if options:
        instrument["options"] = options
    config = {
        "main": {"screenColor": "(0,0,0)", "screenWidth": width,
                 "screenHeight": height, "nodeID": 1},
        "screens": {"TEST": {
            "module": "pyefis.screens.screenbuilder",
            "title": "render",
            "layout": {"rows": 10, "columns": 10},
            "instruments": [instrument],
        }},
    }

    from tests.screenshots import gui
    from PyQt6.QtCore import QSize
    from PyQt6.QtSvg import QSvgGenerator
    try:
        gui.initialize(config, _REPO_ROOT, {}, fullscreen=False)
        screen = gui.mainWindow.scr.object
        screen.resize(width, height)
        widget = screen.instruments[0]
        widget.move(0, 0)
        widget.resize(width, height)
        for _ in range(40):
            app.processEvents()
            time.sleep(0.01)
        gen = QSvgGenerator()
        gen.setFileName(out_path)
        gen.setSize(QSize(width, height))
        gen.setViewBox(QRect(0, 0, width, height))
        painter = QPainter(gen)
        widget.render(painter)
        painter.end()
        gui.mainWindow.close()
    except Exception as exc:
        print(f"  svg failed ({exc!r})", file=sys.stderr)
        return "placeholder", out_path
    return "svg", out_path


def _write_fallback_png(out_path, width, height,
                        fill=(32, 36, 43), border=(90, 100, 114)):
    """Write a minimal solid PNG with a border using only the stdlib. Used as
    the last-resort fallback when the render subprocess crashes; deliberately
    Qt-free so the parent process can never itself crash producing it."""
    import struct
    import zlib

    fr, fg, fb = fill
    br, bg, bb = border
    rows = bytearray()
    for y in range(height):
        rows.append(0)  # PNG filter type 0 (none) per scanline
        edge_row = y < 2 or y >= height - 2
        for x in range(width):
            if edge_row or x < 2 or x >= width - 2:
                rows += bytes((br, bg, bb))
            else:
                rows += bytes((fr, fg, fb))

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff))

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(rows), 9))
    png += chunk(b"IEND", b"")
    with open(out_path, "wb") as fh:
        fh.write(png)


def safe_render(instrument_type, options=None, seed=None, width=320,
                height=320, out_path="instrument.png", timeout=45,
                screen_color="(0,0,0)"):
    """Render in an isolated subprocess so even a hard (C++/GL) crash in a
    widget degrades to a placeholder instead of taking down the caller. This is
    the entry point a render backend should use. Returns
    ("render"|"placeholder"|"fallback", out_path)."""
    cmd = [sys.executable, os.path.abspath(__file__), instrument_type,
           "-o", out_path, "--width", str(width), "--height", str(height),
           "--screen-color", str(screen_color)]
    if options:
        cmd += ["--options", json.dumps(options)]
    if seed:
        cmd += ["--seed", json.dumps(seed)]
    try:
        proc = subprocess.run(cmd, timeout=timeout, capture_output=True,
                              text=True)
        produced = os.path.exists(out_path) and os.path.getsize(out_path) > 0
        if proc.returncode == 0 and produced:
            kind = "placeholder" if "placeholder:" in proc.stdout else "render"
            return kind, out_path
    except subprocess.TimeoutExpired:
        pass
    # Worker crashed/timed out/produced nothing -> guarantee a PNG, Qt-free.
    _write_fallback_png(out_path, width, height)
    return "fallback", out_path


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Render one pyEfis instrument to a PNG (offscreen).")
    parser.add_argument("type", help="instrument type (see the editor schema)")
    parser.add_argument("-o", "--out", default=None,
                        help="output PNG path (default render_<type>.png)")
    parser.add_argument("--options", default=None,
                        help="JSON object of instrument options")
    parser.add_argument("--seed", default=None,
                        help="JSON object of FIX key -> value to set")
    parser.add_argument("--width", type=int, default=320)
    parser.add_argument("--height", type=int, default=320)
    parser.add_argument("--screen-color", default="(0,0,0)",
                        help="screen background the instrument is composited "
                             "over, e.g. '(150,190,235)' to check a "
                             "translucent readout panel against a lit sky "
                             "(PNG paths only; ignored by --svg)")
    parser.add_argument("--safe", action="store_true",
                        help="render in an isolated subprocess; a crash/timeout "
                             "degrades to a placeholder")
    parser.add_argument("--svg", action="store_true",
                        help="export an SVG (QSvgGenerator) instead of a PNG")
    args = parser.parse_args(argv)

    options = json.loads(args.options) if args.options else {}
    seed = json.loads(args.seed) if args.seed else {}
    out = args.out or f"render_{args.type}.{'svg' if args.svg else 'png'}"

    kwargs = {}
    if args.svg:
        renderer = render_instrument_svg
    else:
        renderer = safe_render if args.safe else render_instrument
        kwargs["screen_color"] = args.screen_color
    kind, path = renderer(
        args.type, options=options, seed=seed,
        width=args.width, height=args.height, out_path=out, **kwargs)
    size = os.path.getsize(path) if os.path.exists(path) else 0
    print(f"{kind}: wrote {path} ({args.width}x{args.height}, {size} bytes)")


if __name__ == "__main__":
    main()
