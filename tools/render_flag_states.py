#!/usr/bin/env python3
#  Copyright (c) 2026 Bill Mallard
#
#  This program is free software; you can redistribute it and/or modify
#  it under the terms of the GNU General Public License as published by
#  the Free Software Foundation; either version 2 of the License, or
#  (at your option) any later version.

"""Render every registry instrument in each FIX quality state (IFLAG1).

Evidence for ``docs/instrument_flag_inventory.md``: what each instrument in
``screenbuilder_factory.REGISTRY`` draws when the keys it reads go old, bad or
failed, when they were never written, and when the gateway lacks them. Each
render goes through ``tools/render_instrument.render_instrument`` (the real
widget, offscreen, over the in-memory mock FIX db) in its own subprocess; the
only addition is a hook on ``gui.initialize`` that forces the state.

States, applied to every key the instrument reads at once (a dead source):

``normal``      demo values, all flags clear (render_instrument's own seed)
``normal2``     the same again: a differing pair means the render is not
                deterministic and its diffs prove nothing
``old`` / ``bad`` / ``fail``
                the flag set AFTER the screen is built: a live source that
                goes stale, flagged or failed in flight
``old_boot`` / ``bad_boot`` / ``fail_boot``
                the flag already set when the screen is built
``zero``        every key at 0 (or ""), flags clear: what a never-written key
                with ``tol: 0`` looks like, since nothing ever expires it
``never``       ``zero`` plus old, set before the build: a never-written key
                whose tol has run out (fix-gateway ``db_item.expire``); the
                bus carries no other "never written" signal today
``missing``     the gateway does not define the keys: ``get_item`` raises
                KeyError for them

Usage (from the repo root)::

    python tools/render_flag_states.py --out /tmp/iflag
    python tools/render_flag_states.py --out /tmp/iflag --types wind_display
    python tools/render_flag_states.py --out /tmp/iflag \\
        --types atitude_indicator --keys PITCH
    python tools/render_flag_states.py --out /tmp/iflag \\
        --sheets docs/images/aer6952_iflag

It writes ``<type>__<state>.png`` per render and ``summary.json`` holding, per
type and state, the render kind (``render``, ``placeholder``, or
``raises: <exception>`` when the widget's constructor raised) and the number
of pixels that differ from the state's baseline (``normal`` for the flag
states, ``zero`` for ``never``). Zero differing pixels means the instrument
draws nothing different in that state -- provided its normal render draws the
keys at all, which the inventory checks by eye. ``--sheets`` then composes one
contact sheet per type, with an evidence sidecar.
"""

import argparse
import json
import os
import subprocess
import sys

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

STATES = ("normal", "normal2", "old", "bad", "fail", "old_boot", "bad_boot",
          "fail_boot", "zero", "never", "missing")

# The state each one is compared with.
BASELINE = {s: "normal" for s in STATES}
BASELINE["normal"] = None
BASELINE["never"] = "zero"

# Render size per type: tapes are tall, bars and text rows are wide.
SIZES = {
    "airspeed_tape": (120, 400), "altimeter_tape": (140, 400),
    "airspeed_trend_tape": (60, 400), "altimeter_trend_tape": (60, 400),
    "vsi_pfd": (80, 400), "vertical_bar_gauge": (80, 300),
    "heading_tape": (400, 80), "horizontal_bar_gauge": (300, 80),
    "numeric_display": (200, 80), "value_text": (200, 80),
    "static_text": (200, 80), "heading_display": (160, 80),
    "airspeed_box": (200, 120), "wind_display": (200, 100),
    "nav_status": (800, 60), "ap_annunciator": (400, 80),
    "annunciator": (400, 160), "cas_window": (400, 200),
    "cas_marker": (200, 80), "flight_plan": (400, 400),
    "autopilot_panel": (400, 300), "moving_map": (400, 400),
    "xpdr": (400, 240), "leg_line": (800, 40),
}

# Real ranges for the demo keys (render_instrument's auto-define is 0..100).
RANGES = {
    "ALT": (-2000, 60000), "VS": (-6000, 6000), "TAS": (0, 2000),
    "GS": (0, 2000), "BARO": (0, 40), "OAT": (-100, 100),
    "HEAD": (0, 360), "TRACK": (0, 360), "TRACKM": (0, 360),
    "COURSE": (0, 360), "BRG1": (0, 360), "BRG2": (0, 360),
    "CDI": (-10, 10), "GSI": (-10, 10), "PITCH": (-90, 90),
    "ROLL": (-180, 180), "ALAT": (-2, 2), "ROT": (-100, 100),
    "LAT": (-90, 90), "LONG": (-180, 180), "HWIND": (-200, 200),
    "XWIND": (-200, 200),
}

# Options a type needs before it draws its keys at all. Generic types get
# render_instrument's DEMOGAUGE / demo annunciator / demo CAS block.
OPTIONS = {
    "value_text": {"dbkey": "DEMOGAUGE"},
    # The active row's ETE is WPETE: show it (IFLAG8).
    "flight_plan": {"columns": "DTK,DIS,ETE"},
}

# IFLAG8: the navigation text draws nothing without a plan, so these types
# (and the leg line, GOMISS4)
# are rendered flying one (KSBA > GVO > RZS, the leg to GVO active), with the
# engine outputs typed as fix-gateway's flightplan database types them. The
# plan is published through the bridge before the screen is built, as a
# loaded plan is; the zero, never-written and missing states get none.
PLAN_TYPES = ("flight_plan", "nav_status", "leg_line")
PLAN_WAYPOINTS = (("KSBA", "airport", 34.42621, -119.84037),
                  ("GVO", "vor", 34.53142, -120.09106),
                  ("RZS", "vor", 34.50944, -119.77058))
PLAN_ENGINE = {"FPLSTATE": 1, "FPLACTLEG": 2, "FPLPHASE": "TERM",
               "FPLINTEG": True, "FPLCRS": 287.0, "WPFROM": "KSBA",
               "WPNAME": "GVO", "WPNEXT": "RZS", "WPDIS": 12.4, "WPETE": 372,
               "FPLREMDIS": 31.0, "FPLREMETE": 960}
# nav_status's newer keys, as strings (render_instrument would define them
# as floats); left empty so no procedure's expiry date enters a render.
PLAN_STR_KEYS = ("FPLAPRTYPE", "FPLDBCYC", "FPLTURN")
# The engine outputs a plan type draws beyond its registry dbkeys: the
# states are forced on these too.
EXTRA_KEYS = {"flight_plan": ["WPNAME", "WPETE", "FPLREMDIS", "FPLREMETE",
                              "FPLCRS"]}
# ``--nd``: the moving map in ND mode, flying the plan, the states forced on
# the ND block's keys instead of the position (IFLAG8 evidence; the
# inventory's moving_map row stays the position render).
ND_KEYS = ["FPLSTATE", "FPLPHASE", "WPNAME", "WPDIS", "WPETE"]


def _nd_variant(instrument_type):
    return instrument_type == "moving_map" and bool(os.environ.get("IFLAG_ND"))


def state_keys(instrument_type, spec):
    """The FIX keys the state is forced on: ``--keys`` when given, else the
    record's dbkeys, else the demo keys render_instrument binds the generic
    types to."""
    import tools.render_instrument as ri
    if os.environ.get("IFLAG_KEYS"):
        return os.environ["IFLAG_KEYS"].split(",")
    if _nd_variant(instrument_type):
        return list(ND_KEYS)
    if (instrument_type in ri._NEEDS_DBKEY
            or "dbkey" in OPTIONS.get(instrument_type, {})):
        return ["DEMOGAUGE"]
    if instrument_type == "annunciator":
        return sorted(ri._DEMO_ANNUNCIATOR_SEED)
    return list(spec.dbkeys) + EXTRA_KEYS.get(instrument_type, [])


def seed_plan(fix):
    """Type the flightplan keys and publish the plan, then the engine's
    answer to it: a plan loaded and flown."""
    from pyefis.flightplan import fixbridge, model
    from tests.instruments.flight_plan import test_flight_plan as fp_tests
    fp_tests._define_all_fp1_keys(fix)
    for key in PLAN_STR_KEYS:
        fp_tests._define(fix, key, "str", "")
    bridge = fixbridge.FixBridge(fix)
    assert bridge.available, "flightplan keys not defined"
    bridge.publish(model.FlightPlan(waypoints=[
        model.Waypoint(id=i, type=t, lat=la, lon=lo)
        for i, t, la, lo in PLAN_WAYPOINTS]))
    # The engine's write-back: it loaded the route under this FPLSEQ (PA8).
    fp_tests._define(fix, "FPLLDSEQ", "int", fix.db.get_item("FPLSEQ").value)
    for key, value in PLAN_ENGINE.items():
        fix.db.set_value(key, value)
    for key in list(PLAN_ENGINE) + list(PLAN_STR_KEYS):
        item = fix.db.get_item(key)
        item.old = item.bad = item.fail = False


def _zero_value(item):
    try:
        return item.dtype("") if item.dtype is str else item.dtype(0)
    except Exception:
        return 0


_APP = None  # held so the QApplication is not collected mid-render


def _load_fonts_from_env():
    """render_instrument looks for DejaVu at fixed system paths only; let a
    sandbox without them point IFLAG_FONT_DIR at a directory of TTFs."""
    font_dir = os.environ.get("IFLAG_FONT_DIR")
    if not font_dir:
        return
    from PyQt6.QtGui import QFont, QFontDatabase
    from PyQt6.QtWidgets import QApplication
    global _APP
    _APP = QApplication.instance() or QApplication(sys.argv[:1])
    families = set()
    for name in sorted(os.listdir(font_dir)):
        if name.lower().endswith(".ttf"):
            fid = QFontDatabase.addApplicationFont(os.path.join(font_dir, name))
            families.update(QFontDatabase.applicationFontFamilies(fid))
    if "DejaVu Sans" in families:
        for missing in ("DSEG14 Classic", "DSEG7 Classic", "DSEG7",
                        "Open Sans"):
            QFont.insertSubstitution(missing, "DejaVu Sans")


def render_one(instrument_type, state, out_path):
    """Worker: render one type in one state (run in a subprocess)."""
    for p in (_REPO_ROOT, os.path.join(_REPO_ROOT, "src")):
        if p not in sys.path:
            sys.path.insert(0, p)
    import tools.render_instrument as ri
    import pyavtools.fix as fix
    from tests.screenshots import gui
    from PyQt6.QtWidgets import QApplication

    _load_fonts_from_env()
    spec = ri.eschema.REGISTRY[instrument_type]
    keys = state_keys(instrument_type, spec)
    width, height = SIZES.get(instrument_type, (320, 320))
    original_initialize = gui.initialize

    def before_build():
        if (instrument_type in PLAN_TYPES or _nd_variant(instrument_type)) \
                and state not in ("zero", "never", "missing"):
            seed_plan(fix)
        if state in ("zero", "never"):
            for key in keys:
                item = fix.db.get_item(key)
                item.value = _zero_value(item)
        flag = {"old_boot": "old", "bad_boot": "bad", "fail_boot": "fail",
                "never": "old"}.get(state)
        if flag:
            for key in keys:
                setattr(fix.db.get_item(key), flag, True)
        if state == "missing":
            lookup = fix.db.get_item

            def get_item(key, create=False, *args, **kwargs):
                # get_item(key, True) asks pyavtools to create a missing
                # key, as a fresh DB_Item: the widget gets that, not a raise.
                if key in keys and key not in created:
                    if not create:
                        raise KeyError(key)
                    created[key] = fix.DB_Item(key)
                if key in created:
                    return created[key]
                return lookup(key, create, *args, **kwargs)
            created = {}
            fix.db.get_item = get_item

    def after_build():
        # Widgets are built on the screen's first resize, after
        # gui.initialize returns, so this runs just before the grab. Some
        # widgets take their value only from valueChanged (the altimeter
        # dial), so each seeded number is delivered once more through it, as
        # the next write on a live bus would.
        for key in set(keys) | set(RANGES):
            try:
                item = fix.db.get_item(key)
            except KeyError:
                continue
            if item.dtype in (int, float) and item.dtype is not bool:
                value = item.value
                item.value = value + 1
                item.value = value
        if state in ("old", "bad", "fail"):
            for key in keys:
                setattr(fix.db.get_item(key), state, True)
        app = QApplication.instance()
        for _ in range(10):
            app.processEvents()

    def initialize(*args, **kwargs):
        before_build()
        result = original_initialize(*args, **kwargs)
        screen = gui.mainWindow.scr.object
        grab = screen.grab

        def grab_after_state(*a, **kw):
            # The live states mean nothing unless the widget exists by now.
            assert getattr(screen, "instruments", None), "not built yet"
            after_build()
            return grab(*a, **kw)
        screen.grab = grab_after_state
        return result

    gui.initialize = initialize

    setup_fix = ri._setup_fix

    def _setup_fix():
        # render_instrument auto-defines its demo keys 0..100, so ALT 3500 or
        # ROLL -4 would not hold and "normal" would not be the demo pose.
        setup_fix()
        for key, (lo, hi) in RANGES.items():
            item = fix.db.get_item(key)
            fix.db.define_item(key, key, "float", lo, hi, "", 2000,
                               ",".join(item.aux))
            if key in ri._DEMO_VALUES:
                fix.db.set_value(key, ri._DEMO_VALUES[key])
            item.bad = item.fail = item.old = False
            assert key not in ri._DEMO_VALUES or (
                item.value == ri._DEMO_VALUES[key]), key
    ri._setup_fix = _setup_fix

    def excepthook(exc_type, exc, tb):
        # A constructor that raises does so inside the screen's resizeEvent,
        # where PyQt would abort: report it as the outcome instead. In the
        # app the screen fails to build (gui.py, AER-6106).
        print(f"raises: {exc_type.__name__}({exc})")
        sys.stdout.flush()
        os._exit(0)
    sys.excepthook = excepthook
    options = dict(OPTIONS.get(instrument_type, {}))
    if _nd_variant(instrument_type):
        options["nd_mode"] = "expanded"
    kind, _ = ri.render_instrument(
        instrument_type, options=options,
        width=width, height=height, out_path=out_path)
    print(f"{kind}: {out_path}")


def _differing_pixels(a_path, b_path):
    from PyQt6.QtGui import QImage
    a, b = QImage(a_path), QImage(b_path)
    if a.isNull() or b.isNull() or a.size() != b.size():
        return None
    a = a.convertToFormat(QImage.Format.Format_RGB32)
    b = b.convertToFormat(QImage.Format.Format_RGB32)
    if bytes(a.constBits().asarray(a.sizeInBytes())) == bytes(
            b.constBits().asarray(b.sizeInBytes())):
        return 0
    n = 0
    for y in range(a.height()):
        for x in range(a.width()):
            if a.pixel(x, y) != b.pixel(x, y):
                n += 1
    return n

# The states a sheet shows, left to right, with their column labels.
SHEET_STATES = (("normal", "normal"), ("old", "old"), ("bad", "bad"),
                ("fail", "fail"), ("zero", "zero, clean"),
                ("never", "never written"), ("missing", "missing key"))


# What drew the renders: always the offscreen platform over the mock FIX db,
# so the machine's own CPU state says nothing about them.
SHEET_DEVICE = "Qt offscreen platform, render_instrument mock FIX db"


def _drawing_commit():
    """HEAD, unless a tracked file differs from it. The sheets themselves are
    untracked until committed, so they must not mark the commit dirty."""
    def git(*a):
        return subprocess.run(["git", "-C", _REPO_ROOT, *a], capture_output=True,
                              text=True).stdout.strip()
    head = git("rev-parse", "--short", "HEAD")
    return head if not git("status", "--porcelain", "--untracked-files=no") \
        else head + "-dirty"


def compose_sheets(out_dir, sheet_dir, types=None):
    """One contact sheet per type: every SHEET_STATES render side by side
    under its label, at 1:1. A state that raised or did not render shows its
    outcome as text in the cell instead. Writes ``<type>.png`` and an
    evidence sidecar beside it (docs/evidence.md)."""
    from PyQt6.QtCore import QRect, Qt
    from PyQt6.QtGui import QColor, QFont, QImage, QPainter
    sys.path.insert(0, os.path.join(_REPO_ROOT, "tools"))
    from evidence_sidecar import write_sidecar

    with open(os.path.join(out_dir, "summary.json")) as fh:
        summary = json.load(fh)
    os.makedirs(sheet_dir, exist_ok=True)
    label_h, gap = 22, 6
    for instrument_type in types or sorted(summary):
        row = summary[instrument_type]
        width, height = SIZES.get(instrument_type, (320, 320))
        sheet = QImage(len(SHEET_STATES) * (width + gap) + gap,
                       height + label_h + gap, QImage.Format.Format_RGB32)
        sheet.fill(QColor("#3a3f47"))
        p = QPainter(sheet)
        font = QFont("DejaVu Sans")
        font.setPixelSize(13)
        p.setFont(font)
        for col, (state, label) in enumerate(SHEET_STATES):
            x = gap + col * (width + gap)
            p.setPen(QColor("#ffffff"))
            p.drawText(QRect(x, 0, width, label_h),
                       Qt.AlignmentFlag.AlignCenter, label)
            cell = QRect(x, label_h, width, height)
            kind = row["states"][state]["kind"]
            png = os.path.join(out_dir, f"{instrument_type}__{state}.png")
            if kind in ("render", "placeholder") and os.path.exists(png):
                p.drawImage(cell, QImage(png))
            else:
                p.fillRect(cell, QColor("#20242b"))
                p.setPen(QColor("#ffb000"))
                p.drawText(cell, Qt.AlignmentFlag.AlignCenter
                           | Qt.TextFlag.TextWordWrap, kind)
        p.end()
        out = os.path.join(sheet_dir, f"{instrument_type}.png")
        sheet.save(out)
        write_sidecar(out, commit=_drawing_commit(), device=SHEET_DEVICE)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", required=True)
    parser.add_argument("--types", nargs="*")
    parser.add_argument("--sheets", metavar="DIR",
                        help="compose one contact sheet per type from the "
                             "renders already in --out, into DIR")
    parser.add_argument("--nd", action="store_true",
                        help="render moving_map in ND mode with the states "
                             "on the ND block's keys (into its own --out)")
    parser.add_argument("--keys", metavar="KEY,KEY",
                        help="force the state on these keys only, not on "
                             "every key the type reads (EVIDSITE2: PITCH alone)")
    parser.add_argument("--one", nargs=3, metavar=("TYPE", "STATE", "PNG"),
                        help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.nd:
        os.environ["IFLAG_ND"] = "1"
    if args.keys:
        os.environ["IFLAG_KEYS"] = args.keys
    if args.one:
        render_one(*args.one)
        return

    for p in (_REPO_ROOT, os.path.join(_REPO_ROOT, "src")):
        if p not in sys.path:
            sys.path.insert(0, p)
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PyQt6.QtWidgets import QApplication
    global _APP
    _APP = QApplication.instance() or QApplication(sys.argv[:1])
    if args.sheets:
        _load_fonts_from_env()
        compose_sheets(args.out, args.sheets, args.types)
        return
    from pyefis.screens.screenbuilder_factory import REGISTRY

    os.makedirs(args.out, exist_ok=True)
    summary_path = os.path.join(args.out, "summary.json")
    summary = {}
    if os.path.exists(summary_path):
        with open(summary_path) as fh:
            summary = json.load(fh)
    for instrument_type in args.types or sorted(REGISTRY):
        spec = REGISTRY[instrument_type]
        row = {"offscreen_renderable": spec.offscreen_renderable,
               "keys": state_keys(instrument_type, spec), "states": {}}
        for state in STATES:
            png = os.path.join(args.out, f"{instrument_type}__{state}.png")
            proc = subprocess.run(
                [sys.executable, os.path.abspath(__file__), "--out", args.out,
                 "--one", instrument_type, state, png],
                capture_output=True, text=True, timeout=120)
            kind = "error"
            for line in proc.stdout.splitlines():
                if line.endswith(png):
                    kind = line.split(":")[0]
                elif line.startswith("raises: "):
                    kind = line
            row["states"][state] = {"kind": kind}
            if proc.returncode != 0:
                row["states"][state]["stderr"] = proc.stderr[-400:]
        for state, base in BASELINE.items():
            if base is None:
                continue
            row["states"][state]["diff_vs_" + base] = _differing_pixels(
                os.path.join(args.out, f"{instrument_type}__{base}.png"),
                os.path.join(args.out, f"{instrument_type}__{state}.png"))
        summary[instrument_type] = row
        print(instrument_type, {s: v.get("diff_vs_" + (BASELINE[s] or ""),
                                         v["kind"])
                                for s, v in row["states"].items()})
        with open(summary_path, "w") as fh:
            json.dump(summary, fh, indent=1, sort_keys=True)


if __name__ == "__main__":
    main()
