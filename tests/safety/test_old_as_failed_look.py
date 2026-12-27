"""IFLAG2 (AER-8756, pyEfis #703): the generic gauges and ``value_text`` show
an old value, and one never written, as removed; a bad value keeps its number,
in amber.

IFLAG1's renders (``docs/instrument_flag_inventory.md``) found these types
drawing old the same as bad: a grey palette with the number kept. A fuel tank
whose sender never reports went old at 0 and read ``0.0`` in dark red, an
empty tank at its alarm limit, not "no data". Bill's ruling (2026-12-23, on
#703): old, or never received, is removed and shown as failed, as the tapes
do; bad keeps its number in amber (FHA A8).

Each type is built on a real ``screenbuilder.Screen`` and grabbed:

- **old in flight**: the key goes old after the build. The grab must be
  pixel-identical to the same screen with the key failed instead, and the
  failed grab must differ from the healthy one, so a reference that never drew
  its fail look cannot pass.
- **never written**: the key at 0 with old set before the build (a key whose
  tol ran out before anything wrote it), against the key at 0 failed before
  the build.
- **bad**: the number is still drawn (the grab differs from the failed one),
  and in the tapes' amber, which the healthy grab never draws.
"""
import pytest
from PyQt6.QtGui import QColor, QFont, QImage, QPainter

from pyefis.instruments import helpers
from tests.safety.test_missing_key_fail_look import (
    _build, _differing, _pixels, _settle)

# type -> size; every one reads NUMOK (50.91, limits 10/20/80/90, flags clear)
CASES = {
    "arc_gauge": (320, 320),
    "horizontal_bar_gauge": (300, 80),
    "numeric_display": (200, 80),
    "value_text": (200, 80),
    "vertical_bar_gauge": (80, 300),
}

KEY = "NUMOK"


@pytest.fixture(autouse=True)
def hmi_actions():
    import pyefis.hmi as hmi
    hmi.initialize({})
    yield


@pytest.fixture(autouse=True)
def glyphs_render(qtbot):
    """These looks differ mostly by text ("0.0" against "xxx"). Without a
    font every glyph draws as the same box and a test here passes with
    nothing compared, so refuse to run without one."""
    def draw(text):
        image = QImage(60, 30, QImage.Format.Format_ARGB32)
        image.fill(0)
        painter = QPainter(image)
        painter.setPen(QColor("white"))
        painter.setFont(QFont("DejaVu Sans Condensed", 14))
        painter.drawText(4, 22, text)
        painter.end()
        return bytes(image.constBits().asarray(image.sizeInBytes()))
    assert draw("0.0") != draw("xxx"), (
        "no font renders glyphs here (set FONTCONFIG_FILE)")


def _grab_with(fix, qtbot, type_, **flags):
    """Build the type, then set ``flags`` on the key and grab."""
    screen = _build(qtbot, type_, {"dbkey": KEY}, CASES[type_])
    item = fix.db.get_item(KEY)
    for name, value in flags.items():
        setattr(item, name, value)
    _settle()
    got = _pixels(screen)
    screen.parent.close()
    for name in flags:
        setattr(item, name, False)
    return got


def _amber(grab):
    """Pixels exactly the suspect amber (ARGB32, little-endian BGRA)."""
    c = helpers.SUSPECT_TAPE_COLOR
    want = bytes((c.blue(), c.green(), c.red(), 255))
    data = grab[1]
    return sum(data[i:i + 4] == want for i in range(0, len(data), 4))


def _old_in_flight_draws_the_fail_look(type_, fix, qtbot):
    healthy = _grab_with(fix, qtbot, type_)
    failed = _grab_with(fix, qtbot, type_, fail=True)
    assert _differing(failed, healthy) > 0, f"{type_}: no fail look drawn"
    old = _grab_with(fix, qtbot, type_, old=True)
    differing = _differing(old, failed)
    assert differing == 0, (
        f"{type_}: old is not the fail look ({differing} pixels differ)")
    # And the value comes back when the key is fresh again.
    assert _differing(_grab_with(fix, qtbot, type_), healthy) == 0


def _a_never_written_key_draws_the_fail_look(type_, fix, qtbot):
    item = fix.db.get_item(KEY)
    item.value = 0.0

    def at_boot(flag):
        setattr(item, flag, True)
        screen = _build(qtbot, type_, {"dbkey": KEY}, CASES[type_])
        got = _pixels(screen)
        screen.parent.close()
        setattr(item, flag, False)
        return got

    failed = at_boot("fail")
    never = at_boot("old")
    differing = _differing(never, failed)
    assert differing == 0, (
        f"{type_}: a never-written key is not the fail look "
        f"({differing} pixels differ)")


def _bad_keeps_the_number_in_amber(type_, fix, qtbot):
    healthy = _grab_with(fix, qtbot, type_)
    failed = _grab_with(fix, qtbot, type_, fail=True)
    bad = _grab_with(fix, qtbot, type_, bad=True)
    assert _differing(bad, failed) > 0, f"{type_}: bad removed the number"
    assert _amber(healthy) == 0
    assert _amber(bad) > 20, f"{type_}: the bad number is not amber"


# numeric_display is the PFD's numeric VS readout, so its cases cite
# VSI-ANN-002 and run apart from the other types.
VS_READOUT = "numeric_display"
GENERIC = sorted(set(CASES) - {VS_READOUT})


@pytest.mark.parametrize("type_", GENERIC)
def test_old_in_flight_draws_the_fail_look(type_, fix, qtbot):
    _old_in_flight_draws_the_fail_look(type_, fix, qtbot)


@pytest.mark.parametrize("type_", GENERIC)
def test_a_never_written_key_draws_the_fail_look(type_, fix, qtbot):
    _a_never_written_key_draws_the_fail_look(type_, fix, qtbot)


@pytest.mark.parametrize("type_", GENERIC)
def test_bad_keeps_the_number_in_amber(type_, fix, qtbot):
    _bad_keeps_the_number_in_amber(type_, fix, qtbot)


def test_vs_readout_old_in_flight_draws_the_fail_look(fix, qtbot):
    """VSI-TC-007 | VSI-ANN-002 | The numeric VS readout shows a value that
    goes old in flight as failed, and the value returns once fresh."""
    _old_in_flight_draws_the_fail_look(VS_READOUT, fix, qtbot)


def test_vs_readout_never_written_draws_the_fail_look(fix, qtbot):
    """VSI-TC-008 | VSI-ANN-002 | The numeric VS readout shows a key that
    went old before anything wrote it as failed, not as 0."""
    _a_never_written_key_draws_the_fail_look(VS_READOUT, fix, qtbot)


def test_vs_readout_bad_keeps_the_number_in_amber(fix, qtbot):
    """VSI-TC-009 | VSI-ANN-002 | The numeric VS readout keeps a bad value's
    number, in amber."""
    _bad_keeps_the_number_in_amber(VS_READOUT, fix, qtbot)


def test_a_vertical_bar_in_peak_mode_shows_old_as_failed(fix, qtbot):
    """In peak mode the bar draws the drop from the peak (a magenta delta) in
    place of the value; old must remove it like fail (verticalBar.py)."""
    def grab(**flags):
        screen = _build(qtbot, "vertical_bar_gauge", {"dbkey": KEY},
                        CASES["vertical_bar_gauge"])
        gauge = screen.instruments[0]
        gauge.peakMode = True
        gauge.peakValue = 90.0
        item = fix.db.get_item(KEY)
        for name, value in flags.items():
            setattr(item, name, value)
        _settle()
        got = _pixels(screen)
        screen.parent.close()
        for name in flags:
            setattr(item, name, False)
        return got

    healthy = grab()
    failed = grab(fail=True)
    assert _differing(failed, healthy) > 0
    assert _differing(grab(old=True), failed) == 0


def test_a_closed_screen_outlives_its_own_flag_slot(fix, qtbot, monkeypatch):
    """CIFLAKE2 (pyEfis #1024): a screen closed earlier in a test still gets
    the key's flag changes. If the collector frees it from inside that slot,
    the slot draws on a deleted widget, and CI failed three unrelated PRs on
    it. Force the collection there: the screen must still be alive."""
    import gc
    from PyQt6 import sip

    screen = _build(qtbot, "arc_gauge", {"dbkey": KEY}, CASES["arc_gauge"])
    closed = screen.instruments[0]
    screen.parent.close()
    del screen
    set_value = type(closed).setValue

    def collecting(self, value):
        set_value(self, value)
        if self is closed:
            gc.collect()

    monkeypatch.setattr(type(closed), "setValue", collecting)
    fix.db.get_item(KEY).fail = True
    _settle()
    assert not sip.isdeleted(closed)
