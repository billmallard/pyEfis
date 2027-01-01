#!/usr/bin/env python3
#  Copyright (c) 2026 Bill Mallard
#
#  This program is free software; you can redistribute it and/or modify
#  it under the terms of the GNU General Public License as published by
#  the Free Software Foundation; either version 2 of the License, or
#  (at your option) any later version.

"""Build every registry instrument with NaN or +inf in every float key
(NANDISP1, FHA GW-7 and O16).

pyEfis must not abort on any value it is handed. Each instrument type in
``screenbuilder_factory.REGISTRY`` is built through
``tools/render_instrument.render_instrument`` (the real widget, offscreen,
over the in-memory mock FIX db) in its own subprocess, with no
``sys.excepthook``: an exception in a constructor, a slot or a paint reaches
PyQt6 as it does on the glass, and the process aborts. The sequence, in one
process per type and value:

1. **boot**: every float key already holds the value when the screen is
   built (a display restarted while the gateway still holds it), then a
   paint;
2. **finite**: every key back to a number, delivered through
   ``valueChanged``, then a paint;
3. **live**: every key to the value again, delivered through
   ``valueChanged``, then a paint;
4. **finite** again, then a paint.

The value is written past the client's setter, which clamps +inf to a key's
maximum: it stands for a value that reaches the widget another way (a
computed value inside pyEfis, a source without the gateway's rule).

render_instrument defines every key it does not know as a float. A key the
gateway defines as str, int or bool cannot hold NaN on the bus, so the sweep
defines those with their gateway type, read from fix-gateway's database
files: ``FIXGW_DATABASE_DIR`` (CI), else
``$FIX_GATEWAY_SRC/src/fixgw/config/database``. Without either, the sweep
refuses to run rather than test keys as floats that are not.

Usage (from the repo root)::

    python tools/nan_sweep.py                      # every type, nan and inf
    python tools/nan_sweep.py --types hsi_dial     # some types

It prints one line per type and value, and exits 1 if any process did not
survive. ``tests/safety/test_nan_sweep.py`` runs it.
"""

import argparse
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

VALUES = ("nan", "inf")

# Options a type needs before it draws its keys at all. Every other type gets
# render_instrument's own demo options.
OPTIONS = {
    "value_text": {"dbkey": "DEMOGAUGE"},
    "button": {"dbkey": "TSBTN{id}12", "text": "TEST", "type": "toggle"},
    "listbox": {"lists": [{"name": "List 1", "file": "tests/data/listbox/list1.yaml"}]},
}

# Types render_instrument would draw a placeholder for, built anyway: the
# sweep needs the widget, not a picture of it.
FORCE_BUILD = {"button", "listbox"}

#: Types the sweep cannot build here, and why. Their classes are reached by
#: other types (virtual_vfr is the AI with a GL background) or draw no FIX
#: value.
NOT_BUILT = {
    "virtual_vfr": "the AI under an OpenGL terrain view; the AI itself is "
                   "atitude_indicator",
    "weston": "embeds an external Wayland client; reads no FIX value",
}

#: Classes in ``instrument_table.INSTRUMENTS`` no registry type builds, and
#: why the sweep does not build them. Every other class is built through a
#: registry type (``tests/safety/test_nan_sweep.py`` holds the two lists
#: together).
NOT_SWEPT_CLASSES = {
    "CASNotShownCue": "built by gui.py over the whole window; reads the int "
                      "CAS keys, which cannot hold NaN",
    "TonePlayer": "the CAS aural player: plays tones, draws nothing",
    "DescribedInstrument": "built from a user description file; its "
                           "evaluator already reads a non-finite value or "
                           "limit as missing (described/evaluate.py)",
    "Weston": "the weston type, not built here (see NOT_BUILT)",
}

# Size per type: tapes are tall, bars and text rows are wide.
SIZES = {
    "airspeed_tape": (120, 400), "altimeter_tape": (140, 400),
    "airspeed_trend_tape": (60, 400), "altimeter_trend_tape": (60, 400),
    "vsi_pfd": (80, 400), "vertical_bar_gauge": (80, 300),
    "heading_tape": (400, 80), "horizontal_bar_gauge": (300, 80),
    "heading_display": (160, 80), "airspeed_box": (200, 120),
    "wind_display": (200, 100), "ap_annunciator": (400, 80),
}


def gateway_database_dir():
    """fix-gateway's database directory, or None."""
    env = os.environ.get("FIXGW_DATABASE_DIR")
    if env:
        return env
    root = os.environ.get("FIX_GATEWAY_SRC")
    if root:
        return os.path.join(root, "src", "fixgw", "config", "database")
    return None


def _read_gateway_types(directory):
    """``[(pattern, dtype, min, max)]`` for every key fix-gateway defines. A
    lower-case letter in a key is an instance variable (``FPLfSPD`` is
    FPL1SPD, FPL2SPD, ...)."""
    import glob
    import re
    import yaml
    out = []
    for path in sorted(glob.glob(os.path.join(directory, "*.yaml"))):
        with open(path) as fh:
            doc = yaml.safe_load(fh) or {}
        for entry in doc.get("items") or []:
            key = entry.get("key")
            if not key:
                continue
            pattern = "".join(r"\d+" if c.islower() else re.escape(c)
                              for c in key)
            out.append((pattern + "$", entry.get("type", "float"),
                        entry.get("min"), entry.get("max")))
    return out


_TYPES_CACHE = {}


def _types_file(directory):
    """The parsed types as a JSON file, written once per sweep and handed to
    each worker (parsing the YAML in every worker cost most of its time)."""
    import json
    import tempfile
    if directory not in _TYPES_CACHE:
        fd, path = tempfile.mkstemp(prefix="nan_sweep_types_", suffix=".json")
        with os.fdopen(fd, "w") as fh:
            json.dump(_read_gateway_types(directory), fh)
        _TYPES_CACHE[directory] = path
    return _TYPES_CACHE[directory]


def gateway_types(directory):
    """``[(regex, dtype, min, max)]`` for every key fix-gateway defines."""
    import json
    import re
    cached = os.environ.get("NAN_SWEEP_TYPES")
    if cached:
        with open(cached) as fh:
            rows = json.load(fh)
    else:
        rows = _read_gateway_types(directory)
    return [(re.compile(p), t, lo, hi) for p, t, lo, hi in rows]


def _use_gateway_types(fix, types):
    """Define each key render_instrument auto-defines with its gateway
    type. Its auto-define calls ``define_item(key, key, "float", ...)``."""
    define = fix.db.define_item

    def define_item(key, desc, dtype, lo, hi, units, tol, aux):
        if desc == key and dtype == "float":
            for regex, real, rlo, rhi in types:
                if regex.match(key):
                    if real != "float":
                        dtype, lo, hi, aux = real, rlo, rhi, ""
                    break
        return define(key, desc, dtype, lo, hi, units, tol, aux)
    fix.db.define_item = define_item


def _float_items(fix):
    items = fix.db._Database__items
    return [i for i in list(items.values()) if i.dtype is float]


def _force(item, value):
    """Store ``value`` as the client would, past its clamp, and tell the
    widgets."""
    item._value = value
    item.valueChanged[float].emit(value)


def sweep_one(instrument_type, value_name):
    """Worker: build one type with one non-finite value (in a subprocess)."""
    for p in (_REPO_ROOT, os.path.join(_REPO_ROOT, "src")):
        if p not in sys.path:
            sys.path.insert(0, p)
    import tools.render_instrument as ri
    import pyavtools.fix as fix
    from tests.screenshots import gui
    from PyQt6.QtWidgets import QApplication

    bad = float(value_name)
    finite = {}     # key -> the number it held before the sweep took it
    state = {"boot": False}

    def take(item):
        if item.key not in finite:
            finite[item.key] = item.value
        _force(item, bad)

    def paint(screen, grab, stage):
        app = QApplication.instance()
        for _ in range(10):
            app.processEvents()
        grab()
        for _ in range(5):
            app.processEvents()
        print("STAGE", stage, flush=True)

    def all_to(value_of):
        for item in _float_items(fix):
            if item.key in finite:
                _force(item, value_of(item))

    original_initialize = gui.initialize

    def initialize(*args, **kwargs):
        # Boot: every float key defined so far holds the value, and so does
        # every float key a widget defines while it is built.
        lookup = fix.db.get_item

        def get_item(key, *a, **kw):
            item = lookup(key, *a, **kw)
            if (state["boot"] and item is not None and item.dtype is float
                    and item.key not in finite):
                take(item)
            return item
        fix.db.get_item = get_item
        state["boot"] = True
        for item in _float_items(fix):
            take(item)
        result = original_initialize(*args, **kwargs)
        screen = gui.mainWindow.scr.object
        grab = screen.grab

        def sequence(*a, **kw):
            assert getattr(screen, "instruments", None), "not built yet"
            paint(screen, grab, "boot")
            state["boot"] = False
            all_to(lambda item: finite[item.key])
            paint(screen, grab, "finite")
            all_to(lambda item: bad)
            paint(screen, grab, "live")
            all_to(lambda item: finite[item.key])
            paint(screen, grab, "finite_again")
            print("FLOAT_KEYS", len(finite), flush=True)
            return grab(*a, **kw)
        screen.grab = sequence
        return result

    gui.initialize = initialize
    types = gateway_types(gateway_database_dir())
    setup_fix = ri._setup_fix

    def _setup_fix():
        setup_fix()
        if not getattr(fix.db, "_gateway_types", False):
            _use_gateway_types(fix, types)
            fix.db._gateway_types = True
    ri._setup_fix = _setup_fix
    if instrument_type in FORCE_BUILD:
        reason = ri._placeholder_reason
        ri._placeholder_reason = (
            lambda t, o: None if t == instrument_type else reason(t, o))
    width, height = SIZES.get(instrument_type, (320, 320))
    out = os.path.join(os.environ.get("NAN_SWEEP_OUT", "/tmp"),
                       f"{instrument_type}__{value_name}.png")
    kind, _ = ri.render_instrument(
        instrument_type, options=dict(OPTIONS.get(instrument_type, {})),
        width=width, height=height, out_path=out)
    print("KIND", kind, flush=True)
    if kind == "render":
        print("SURVIVED", flush=True)


def run(instrument_type, value_name, timeout=180):
    """Run one sweep in a subprocess. Returns (survived, summary line)."""
    env = dict(os.environ)
    env.setdefault("QT_QPA_PLATFORM", "offscreen")
    env["NAN_SWEEP_TYPES"] = _types_file(gateway_database_dir())
    env["PYTHONPATH"] = os.pathsep.join(
        [_REPO_ROOT, os.path.join(_REPO_ROOT, "src"),
         env.get("PYTHONPATH", "")])
    proc = subprocess.run(
        [sys.executable, os.path.abspath(__file__), "--one", instrument_type,
         value_name], capture_output=True, text=True, timeout=timeout,
        cwd=_REPO_ROOT, env=env)
    stages = [ln.split()[1] for ln in proc.stdout.splitlines()
              if ln.startswith("STAGE ")]
    survived = proc.returncode == 0 and "SURVIVED" in proc.stdout.split()
    err = [ln for ln in proc.stderr.splitlines()
           if "Error" in ln or "Exception" in ln or "render failed" in ln]
    line = "{:<32} {:<4} exit={:<4} last={:<13} {}".format(
        instrument_type, value_name, proc.returncode,
        stages[-1] if stages else "-",
        "" if survived else (err[-1:] or [proc.stderr[-200:]])[0][:160])
    return survived, line


def sweep_types():
    for p in (_REPO_ROOT, os.path.join(_REPO_ROOT, "src")):
        if p not in sys.path:
            sys.path.insert(0, p)
    from pyefis.screens.screenbuilder_factory import REGISTRY
    return sorted(t for t in REGISTRY if t not in NOT_BUILT)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--types", nargs="*")
    parser.add_argument("--values", nargs="*", default=list(VALUES))
    parser.add_argument("--jobs", type=int, default=os.cpu_count() or 2)
    parser.add_argument("--one", nargs=2, metavar=("TYPE", "VALUE"),
                        help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if not gateway_database_dir():
        parser.error("set FIX_GATEWAY_SRC to a fix-gateway checkout (or "
                     "FIXGW_DATABASE_DIR to its database directory)")
    if args.one:
        sweep_one(*args.one)
        return 0
    cases = [(t, v) for t in (args.types or sweep_types())
             for v in args.values]
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        results = list(pool.map(lambda c: run(*c), cases))
    for _, line in results:
        print(line)
    return 0 if all(ok for ok, _ in results) else 1


if __name__ == "__main__":
    sys.exit(main())
