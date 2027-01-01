"""What each pyEfis widget does with a float key that holds NaN with clean flags.

Each case runs in its own process with a real QApplication and no pytest-qt,
so an exception in a slot or a paintEvent reaches PyQt6 the way it does in the
running display. PyQt6 then calls qFatal and the process aborts (exit -6).

Usage, from a pyEfis checkout:
    python3 nan_probe.py            # run every case, print a table
    python3 nan_probe.py CASE       # run one case in this process
"""
import math
import os
import subprocess
import sys

NAN = float("nan")


def _fixture():
    sys.path.insert(0, os.getcwd())
    import conftest
    gen = conftest.fix.__wrapped__()
    return next(gen)


def _clear(item):
    item.old = item.bad = item.fail = False


def _set_nan(fix, key):
    item = fix.db.get_item(key)
    _clear(item)
    item.value = NAN            # what the client does with "KEY;nan;00000"
    assert math.isnan(item.value), "client stored %r" % item.value
    return item


def _show(w, size=(300, 300)):
    from PyQt6.QtWidgets import QApplication
    w.resize(*size)
    w.show()
    for _ in range(5):
        QApplication.processEvents()
    img = w.grab()              # a real paintEvent into a pixmap
    for _ in range(5):
        QApplication.processEvents()
    return img


def _gauge(cls_name, key):
    def build(fix):
        from pyefis.instruments import gauges
        w = getattr(gauges, cls_name)()
        w.setDbkey(key)
        w.setupGauge()
        return w, [key]
    return build


def _numeric_gauge(fix):
    from pyefis.instruments import gauges
    w = gauges.NumericDisplay()
    w.setDbkey("NUMOK")
    w.setupGauge()
    return w, ["NUMOK"]


def _numeric_hmm(fix):
    """The endurance readout as shipped on the EMS2 fuel page: h:mm."""
    from pyefis.instruments import gauges
    w = gauges.NumericDisplay()
    w.setDbkey("NUMOK")
    w.value_format = "h:mm"
    w.font_mask = "00:00"
    w.setupGauge()
    return w, ["NUMOK"]


def _airspeed_tape(fix):
    from pyefis.instruments import airspeed
    return airspeed.Airspeed_Tape(show_tas=False, show_trend=False), ["IAS"]


def _airspeed_dial(fix):
    from pyefis.instruments import airspeed
    return airspeed.Airspeed(), ["IAS"]


def _airspeed_box(fix):
    import pyefis.hmi as hmi
    hmi.initialize({})
    from pyefis.instruments import airspeed
    return airspeed.Airspeed_Box(), ["IAS"]


def _alt_tape(fix):
    from pyefis.instruments import altimeter
    return altimeter.Altimeter_Tape(show_trend=False, show_baro=False,
                                    alt_bug_enabled=False), ["ALT"]


def _alt_dial(fix):
    from pyefis.instruments import altimeter
    return altimeter.Altimeter(), ["ALT"]


def _vsi_pfd(fix):
    from pyefis.instruments import vsi
    return vsi.VSI_PFD(), ["VS"]


def _vsi_dial(fix):
    from pyefis.instruments import vsi
    return vsi.VSI_Dial(), ["VS"]


def _ai(key):
    def build(fix):
        from pyefis.instruments import ai
        return ai.AI(), [key]
    return build


class _ConfigParent:
    """A screen stand-in: the TC asks its parent for two config items."""
    def get_config_item(self, name):
        return None


def _tc(key):
    def build(fix):
        from pyefis.instruments import tc
        w = tc.TurnCoordinator()
        w.myparent = _ConfigParent()
        return w, [key]
    return build


def _hsi(key):
    def build(fix):
        from pyefis.instruments import hsi
        return hsi.HSI(cdi_enabled=True, gsi_enabled=True), [key]
    return build


def _heading_display(fix):
    from PyQt6.QtCore import Qt
    from pyefis.instruments import hsi
    return hsi.HeadingDisplay(fg_color=Qt.GlobalColor.white), ["HEAD"]


def _dg_tape(fix):
    from pyefis.instruments import hsi
    return hsi.DG_Tape(), ["HEAD"]


def _wind(key):
    def build(fix):
        from pyefis.instruments import wind
        return wind.WindDisplay(), [key]
    return build


def _value_display(fix):
    from pyefis.instruments.misc import ValueDisplay
    w = ValueDisplay()
    w.setDbkey("NUM") if hasattr(w, "setDbkey") else None
    return w, ["NUM"]


# The finite value each key holds before the NaN, chosen away from zero so a
# widget that draws NaN as zero is told apart from one that keeps its last
# frame.
SEED = {
    "NUMOK": 60.0, "IAS": 110.0, "ALT": 4500.0, "VS": 700.0,
    "PITCH": 10.0, "ROLL": 30.0, "ALAT": 0.15, "ROT": 3.0,
    "HEAD": 90.0, "CDI": 0.5, "GSI": 0.5, "HWIND": 12.0, "NUM": 60.0,
}


CASES = {
    "arc_gauge": _gauge("ArcGauge", "NUMOK"),
    "horizontal_bar": _gauge("HorizontalBar", "NUMOK"),
    "vertical_bar": _gauge("VerticalBar", "NUMOK"),
    "numeric_gauge": _numeric_gauge,
    "numeric_hmm": _numeric_hmm,
    "airspeed_tape": _airspeed_tape,
    "airspeed_dial": _airspeed_dial,
    "airspeed_box": _airspeed_box,
    "altimeter_tape": _alt_tape,
    "altimeter_dial": _alt_dial,
    "vsi_pfd": _vsi_pfd,
    "vsi_dial": _vsi_dial,
    "ai_pitch": _ai("PITCH"),
    "ai_roll": _ai("ROLL"),
    "ai_alat": _ai("ALAT"),
    "tc_alat": _tc("ALAT"),
    "tc_rot": _tc("ROT"),
    "hsi_head": _hsi("HEAD"),
    "hsi_cdi": _hsi("CDI"),
    "hsi_gsi": _hsi("GSI"),
    "heading_display": _heading_display,
    "dg_tape": _dg_tape,
    "wind_hwind": _wind("HWIND"),
    "value_display": _value_display,
}


def _alarm_then_nan(cls_name):
    """A gauge in alarm (95 over a high alarm of 90), then NaN, flags clean."""
    def run(fix):
        from pyefis.instruments import gauges
        w = getattr(gauges, cls_name)()
        w.setDbkey("NUMOK")
        w.setupGauge()
        item = fix.db.get_item("NUMOK")
        _clear(item)
        item.value = 95.0
        _show(w)
        before = w.valueColor.name()
        _set_nan(fix, "NUMOK")
        _show(w)
        print("ALARM_COLOR", w.alarmColor.name(), "TEXT_COLOR",
              w.textColor.name(), "BEFORE", before, "AFTER",
              w.valueColor.name(), "VALUE", w.value, flush=True)
    return run


def _ai_pitch_nan_then_roll(fix):
    """PITCH 10 deg, then NaN, then ROLL moves to 30 deg: what does the AI show?"""
    from pyefis.instruments import ai
    w = ai.AI()
    for key, v in (("PITCH", 10.0), ("ROLL", 0.0)):
        _clear(fix.db.get_item(key))
        fix.db.get_item(key).value = v
    out = os.environ.get("NAN_PROBE_OUT")
    _show(w).save(os.path.join(out, "ai_seq_1_pitch10.png"))
    _set_nan(fix, "PITCH")
    _show(w).save(os.path.join(out, "ai_seq_2_pitch_nan.png"))
    fix.db.get_item("ROLL").value = 30.0
    _show(w).save(os.path.join(out, "ai_seq_3_pitch_nan_roll30.png"))
    fix.db.get_item("PITCH").value = -5.0
    _show(w).save(os.path.join(out, "ai_seq_4_pitch_minus5_roll30.png"))
    for key in ("PITCH", "ROLL"):
        fix.db.get_item(key).value = 0.0
    for _ in range(20):
        _show(w)
    _show(w).save(os.path.join(out, "ai_seq_5_level_after_20_frames.png"))
    w.resize(301, 301)
    _show(w, (301, 301)).save(os.path.join(out, "ai_seq_6_after_resize.png"))
    print("ALARM_COLOR n/a; AI sequence saved", flush=True)


def _restart_with_nan(build, key):
    """The key already holds NaN when the widget is built: a restart of the
    display while the gateway still holds the value."""
    def run(fix):
        _set_nan(fix, key)
        w, _ = build(fix)
        _show(w)
        print("ALARM_COLOR n/a; built and painted on a held NaN", flush=True)
    return run


CHECKS = {
    "restart_airspeed_tape": _restart_with_nan(_airspeed_tape, "IAS"),
    "restart_altimeter_tape": _restart_with_nan(_alt_tape, "ALT"),
    "restart_hsi_head": _restart_with_nan(_hsi("HEAD"), "HEAD"),
    "ai_pitch_nan_then_roll": _ai_pitch_nan_then_roll,
    "arc_alarm_then_nan": _alarm_then_nan("ArcGauge"),
    "hbar_alarm_then_nan": _alarm_then_nan("HorizontalBar"),
    "vbar_alarm_then_nan": _alarm_then_nan("VerticalBar"),
    "numeric_alarm_then_nan": _alarm_then_nan("NumericDisplay"),
}


def run_one(name):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PyQt6.QtWidgets import QApplication
    app = QApplication([])
    fix = _fixture()
    if name in CHECKS:
        CHECKS[name](fix)
        return
    w, keys = CASES[name](fix)
    for key in keys:             # a finite, non-zero value first
        item = fix.db.get_item(key)
        if item is not None and key in SEED:
            _clear(item)
            item.value = SEED[key]
    before = _show(w)
    out = os.environ.get("NAN_PROBE_OUT")
    if out:
        before.save(os.path.join(out, name + "_before.png"))
    print("BUILT", flush=True)
    for key in keys:
        if fix.db.get_item(key) is None:
            print("NOKEY", key, flush=True)
            return
        _set_nan(fix, key)
    print("WROTE", flush=True)
    img = _show(w)
    if out:
        img.save(os.path.join(out, name + ".png"))
    print("PAINTED", flush=True)


def main():
    if len(sys.argv) > 1:
        run_one(sys.argv[1])
        return
    for name in list(CASES) + list(CHECKS):
        p = subprocess.run([sys.executable, __file__, name],
                           capture_output=True, text=True, timeout=120)
        stages = [s for s in ("BUILT", "WROTE", "PAINTED") if s in p.stdout]
        last = stages[-1] if stages else "-"
        err = [ln for ln in p.stderr.splitlines()
               if "Error" in ln or "Exception" in ln]
        nokey = [ln for ln in p.stdout.splitlines()
                 if ln.startswith(("NOKEY", "ALARM_COLOR"))]
        print("{:<16} exit={:<4} last={:<8} {}".format(
            name, p.returncode, last,
            (nokey or err[-1:] or [""])[0][:150]))


if __name__ == "__main__":
    main()
