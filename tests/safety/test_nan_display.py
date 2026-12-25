"""NANDISP1 (FHA GW-7, O16): no widget aborts the display on a non-finite
value; it shows the value as unavailable.

Safety and Compliance's survey (``docs/safety/nan_float_key_survey.md``)
found that a NaN on IAS, ALT, HEAD, HWIND or an h:mm endurance key aborted
the pyEfis process, again on every restart while the value was held, and
that other widgets drew a NaN as something wrong and valid.

Each case builds the widget over the test database with its key finite and
flags clean, then writes NaN, then +inf, then the number again, and grabs a
real paint after each. pytest-qt turns an exception in a slot or a paint
into a test failure, where on the glass it was a process abort: on ``dev``
before the change the abort rows fail here with the survey's ``ValueError``.

"Shows unavailable" is held to the widget's own fail look: the NaN and +inf
grabs must be pixel-identical to the same widget with the key's ``fail`` set,
and that fail grab must differ from the healthy one, so a widget that draws
nothing for either cannot pass. The value is written past the client's
setter for +inf, which clamps it to the key's maximum: it stands for a value
reaching the widget some other way.
"""
import math
import time

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QImage
from PyQt6.QtWidgets import QApplication, QGraphicsView

import pyefis.hmi as hmi

NAN = float("nan")
INF = float("inf")


@pytest.fixture(autouse=True)
def hmi_actions():
    hmi.initialize({})
    yield


def _clean(item):
    item.old = item.bad = item.fail = False


def _write(item, value):
    """Store ``value`` as the client stores ``KEY;value;00000``; +inf past
    its clamp."""
    if math.isinf(value):
        item._value = value
        item.valueChanged[float].emit(value)
    else:
        item.value = value
    if math.isnan(value):
        assert math.isnan(item.value), "the client did not store the NaN"


def _settle(qtbot):
    app = QApplication.instance()
    for _ in range(4):
        app.processEvents()
        qtbot.wait(20)
        time.sleep(0.01)


def _grab(w, qtbot):
    _settle(qtbot)
    img = w.grab().toImage().convertToFormat(QImage.Format.Format_RGB32)
    _settle(qtbot)
    return img.size(), bytes(img.constBits().asarray(img.sizeInBytes()))


def _differing(a, b):
    """The number of pixels that differ, as a plain int: pytest's diff of
    two whole images runs for minutes."""
    assert a[0] == b[0], (a[0], b[0])
    return int(sum(a[1][i:i + 4] != b[1][i:i + 4]
                   for i in range(0, len(a[1]), 4)))


class _ConfigParent:
    """A screen stand-in: some widgets ask their parent for config."""
    def get_config_item(self, name):
        return None


def _airspeed_tape(fix):
    from pyefis.instruments import airspeed
    return airspeed.Airspeed_Tape(show_tas=False, show_trend=False)


def _altimeter_tape(fix):
    from pyefis.instruments import altimeter
    return altimeter.Altimeter_Tape(show_trend=False, show_baro=False,
                                    alt_bug_enabled=False)


def _hsi(fix):
    from pyefis.instruments import hsi
    return hsi.HSI(cdi_enabled=True, gsi_enabled=True)


def _heading_display(fix):
    from pyefis.instruments import hsi
    return hsi.HeadingDisplay(fg_color=Qt.GlobalColor.white)


def _dg_tape(fix):
    from pyefis.instruments import hsi
    return hsi.DG_Tape()


def _wind(fix):
    from pyefis.instruments import wind
    return wind.WindDisplay()


def _numeric_hmm(fix):
    """The endurance readout as shipped on the EMS2 fuel page: h:mm."""
    from pyefis.instruments import gauges
    w = gauges.NumericDisplay()
    w.setDbkey("NUMOK")
    w.value_format = "h:mm"
    w.font_mask = "00:00"
    w.setupGauge()
    return w


def _gauge(cls_name):
    def build(fix):
        from pyefis.instruments import gauges
        w = getattr(gauges, cls_name)()
        w.setDbkey("NUMOK")
        w.setupGauge()
        return w
    return build


def _ai(fix):
    from pyefis.instruments import ai
    return ai.AI()


def _airspeed_dial(fix):
    from pyefis.instruments import airspeed
    return airspeed.Airspeed()


def _altimeter_dial(fix):
    from pyefis.instruments import altimeter
    return altimeter.Altimeter()


def _vsi_dial(fix):
    from pyefis.instruments import vsi
    return vsi.VSI_Dial()


def _vsi_pfd(fix):
    from pyefis.instruments import vsi
    return vsi.VSI_PFD()


def _tc(fix):
    from pyefis.instruments import tc
    w = tc.TurnCoordinator()
    w.myparent = _ConfigParent()
    return w


def _value_display(fix):
    from pyefis.instruments.misc import ValueDisplay
    w = ValueDisplay()
    w.setDbkey("NUMOK")
    return w


# case -> (builder, key, finite value, size). The first six are the survey's
# Run rows that aborted; the rest are its Run rows that drew a NaN as a
# wrong or blank value with no flag.
CASES = {
    "airspeed_tape": (_airspeed_tape, "IAS", 110.0, (120, 400)),
    "altimeter_tape": (_altimeter_tape, "ALT", 4500.0, (140, 400)),
    "hsi_head": (_hsi, "HEAD", 90.0, (300, 300)),
    "heading_display": (_heading_display, "HEAD", 90.0, (160, 80)),
    "wind_hwind": (_wind, "HWIND", 12.0, (200, 100)),
    "numeric_hmm": (_numeric_hmm, "NUMOK", 60.0, (200, 80)),
    "ai_pitch": (_ai, "PITCH", 10.0, (300, 300)),
    "ai_roll": (_ai, "ROLL", 30.0, (300, 300)),
    "dg_tape": (_dg_tape, "HEAD", 90.0, (400, 80)),
    "hsi_cdi": (_hsi, "CDI", 0.5, (300, 300)),
    "hsi_gsi": (_hsi, "GSI", 0.5, (300, 300)),
    "airspeed_dial": (_airspeed_dial, "IAS", 110.0, (300, 300)),
    "altimeter_dial": (_altimeter_dial, "ALT", 4500.0, (300, 300)),
    "vsi_dial": (_vsi_dial, "VS", 700.0, (300, 300)),
    "vsi_pfd": (_vsi_pfd, "VS", 700.0, (80, 400)),
    "tc_alat": (_tc, "ALAT", 0.15, (300, 300)),
    "tc_rot": (_tc, "ROT", 3.0, (300, 300)),
    "value_display": (_value_display, "NUMOK", 60.0, (200, 80)),
    "arc_gauge": (_gauge("ArcGauge"), "NUMOK", 60.0, (300, 300)),
    "horizontal_bar": (_gauge("HorizontalBar"), "NUMOK", 60.0, (300, 80)),
    "vertical_bar": (_gauge("VerticalBar"), "NUMOK", 60.0, (80, 300)),
    "numeric_gauge": (_gauge("NumericDisplay"), "NUMOK", 60.0, (200, 80)),
}

#: The keys every case holds finite and clean, so one widget's other inputs
#: are not what fails it.
_HEALTHY = {"IAS": 110.0, "ALT": 4500.0, "HEAD": 90.0, "VS": 700.0,
            "PITCH": 10.0, "ROLL": 30.0, "ALAT": 0.15, "ROT": 3.0,
            "CDI": 0.5, "GSI": 0.5, "COURSE": 80.0, "TAS": 118.0,
            "HWIND": 12.0, "XWIND": -4.0, "NUMOK": 60.0}


def _healthy(fix):
    for key, value in _HEALTHY.items():
        item = fix.db.get_item(key)
        _clean(item)
        item.value = value


def _build(qtbot, fix, case):
    builder, _key, _value, size = CASES[case]
    w = builder(fix)
    qtbot.addWidget(w)
    w.resize(*size)
    w.show()
    qtbot.waitExposed(w)
    return w


#: Cases whose fail look is a scene swapped into a QGraphicsView.
SCENE_FAIL = {"ai_pitch", "ai_roll"}


def _a_non_finite_value_shows_the_fail_look(case, fix, qtbot):
    _builder, key, value, _size = CASES[case]
    _healthy(fix)
    item = fix.db.get_item(key)
    w = _build(qtbot, fix, case)
    normal = _grab(w, qtbot)

    for bad in (NAN, INF, -INF):
        _write(item, bad)
        got = _grab(w, qtbot)
        _write(item, value)
        back = _grab(w, qtbot)
        # The reference is taken from the same state, at once: some fail
        # looks (the AI's) sit where the last frame left the view.
        item.fail = True
        failed = _grab(w, qtbot)
        item.fail = False
        _write(item, value / 2.0)   # a write after the flag, as on the bus
        _write(item, value)
        assert _differing(failed, normal) > 0, f"{case}: no fail look drawn"
        n = _differing(got, failed)
        if case in SCENE_FAIL:
            # Where the fail scene sits in the view is left over from the
            # frame before it, so the two grabs can be offset: hold the
            # scene shown instead (pyEfis's own; not changed here).
            _write(item, bad)
            _settle(qtbot)
            assert QGraphicsView.scene(w) is w.fail_scene, (
                f"{case}: {bad} not failed")
            _write(item, value)
            continue
        assert n == 0, f"{case}: {bad} is not the fail look ({n} px)"
        assert _differing(back, failed) > 0, (
            f"{case}: still failed once {key} is {value} again")



# numeric_gauge is the PFD's numeric VS readout (a number, not numeric_hmm's
# h:mm), so its case cites VSI-ANN-002 and runs apart from the others.
VS_READOUT = "numeric_gauge"


@pytest.mark.parametrize("case", sorted(set(CASES) - {VS_READOUT}))
def test_a_non_finite_value_shows_the_fail_look(case, fix, qtbot):
    _a_non_finite_value_shows_the_fail_look(case, fix, qtbot)


def test_vs_readout_non_finite_value_shows_the_fail_look(fix, qtbot):
    """VSI-TC-011 | VSI-ANN-002 | The numeric VS readout shows NaN, inf and
    -inf as failed, and the value returns once it is finite again."""
    _a_non_finite_value_shows_the_fail_look(VS_READOUT, fix, qtbot)


# The survey's restart rows (a display restarted while the gateway still
# holds the NaN), and the rest of the Run rows that abort.
RESTART = ("airspeed_tape", "altimeter_tape", "hsi_head", "heading_display",
           "wind_hwind", "numeric_hmm", "ai_pitch", "dg_tape")


@pytest.mark.parametrize("bad", [NAN, INF], ids=["nan", "inf"])
@pytest.mark.parametrize("case", RESTART)
def test_building_on_a_held_non_finite_value_shows_the_fail_look(
        case, bad, fix, qtbot):
    _builder, key, value, _size = CASES[case]
    _healthy(fix)
    item = fix.db.get_item(key)

    item.value = 0.0
    item.fail = True
    reference = _build(qtbot, fix, case)
    want = _grab(reference, qtbot)
    reference.close()

    item.fail = False
    _write(item, bad)
    w = _build(qtbot, fix, case)
    got = _grab(w, qtbot)
    n = _differing(got, want)
    assert n == 0, f"{case}: built on {bad}, not the fail look ({n} px)"

    _write(item, value)
    n = _differing(_grab(w, qtbot), want)
    assert n > 0, f"{case}: still failed once {key} is {value} ({n} px)"


@pytest.mark.parametrize("cls_name", ["ArcGauge", "HorizontalBar",
                                      "VerticalBar", "NumericDisplay"])
def test_a_gauge_in_alarm_does_not_go_white_on_a_nan(cls_name, fix, qtbot):
    """The survey's EMS row: a gauge in alarm went from red to the normal
    text colour on a NaN. It now takes the fail path's colours."""
    from pyefis.instruments import gauges
    w = getattr(gauges, cls_name)()
    qtbot.addWidget(w)
    w.setDbkey("NUMOK")
    w.setupGauge()
    item = fix.db.get_item("NUMOK")
    _clean(item)
    item.value = 95.0
    assert w.valueColor == w.alarmColor
    item.fail = True
    want = (w.valueColor.name(), w.textColor.name(), w.valueText)
    item.fail = False
    item.value = 95.0
    assert w.valueColor == w.alarmColor
    item.value = NAN
    assert (w.valueColor.name(), w.textColor.name(), w.valueText) == want
    assert w.valueColor.name() != QColor(w.text_good_color).name()
