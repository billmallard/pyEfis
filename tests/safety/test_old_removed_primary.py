"""IFLAG7 (AER-8925, pyEfis #706): the primary instruments show an old value,
and one never written, as removed: each draws its own fail look.

IFLAG1's renders (``docs/instrument_flag_inventory.md``) found six primary
types drawing old as a degraded look with the value still there: the attitude
indicator greyed its sky and ground with the attitude drawn, the turn
coordinator and the VSI dial greyed their airplane, ball and needle, the
heading tape showed an amber ``HDG`` box, and the heading display and the
airspeed box blanked the number. The tapes remove an old value (FHA A8,
CERT1b). Bill's ruling (2026-12-25, on #706): no exception for these
instruments; old, or never received, is removed, as the tapes do.

Each type is built on a real ``screenbuilder.Screen`` and grabbed, with the
flag on every key it reads (a dead source):

- **old in flight**: the keys go old after the build. The grab must be
  pixel-identical to the same screen with the keys failed instead, and the
  failed grab must differ from the healthy one, so a reference that never drew
  its fail look cannot pass. The value comes back when old clears.
- **never written**: the keys at 0 with old set before the build (a key whose
  tol ran out before anything wrote it), against the keys at 0 failed before
  the build.
- **bad** is not ruled here: each keeps its degraded look, which must differ
  from the fail look.
"""
import pytest
from PyQt6.QtGui import QColor, QFont, QImage, QPainter

from tests.safety.test_missing_key_fail_look import (
    _build, _differing, _pixels, _settle)

# type -> (the keys it reads, size)
CASES = {
    "airspeed_box": (["IAS", "GS", "TAS"], (200, 120)),
    "atitude_indicator": (["PITCH", "ROLL", "ALAT", "TAS"], (320, 320)),
    "heading_display": (["HEAD"], (160, 80)),
    "heading_tape": (["HEAD"], (400, 80)),
    "turn_coordinator": (["ROT", "ALAT"], (320, 320)),
    "vsi_dial": (["VS"], (320, 320)),
}


@pytest.fixture(autouse=True)
def hmi_actions():
    import pyefis.hmi as hmi
    hmi.initialize({})
    yield


@pytest.fixture(autouse=True)
def glyphs_render(qtbot):
    """Several of these looks differ only by text (a blank box against
    ``XXX``). Without a font every glyph draws as the same box and a test
    here passes with nothing compared, so refuse to run without one."""
    def draw(text):
        image = QImage(60, 30, QImage.Format.Format_ARGB32)
        image.fill(0)
        painter = QPainter(image)
        painter.setPen(QColor("white"))
        painter.setFont(QFont("DejaVu Sans Condensed", 14))
        painter.drawText(4, 22, text)
        painter.end()
        return bytes(image.constBits().asarray(image.sizeInBytes()))
    assert draw("075") != draw("XXX"), (
        "no font renders glyphs here (set FONTCONFIG_FILE)")


def _set(fix, keys, **flags):
    for key in keys:
        item = fix.db.get_item(key)
        for name, value in flags.items():
            setattr(item, name, value)


def _grab_with(fix, qtbot, type_, **flags):
    """Build the type, then set ``flags`` on its keys and grab."""
    keys, size = CASES[type_]
    screen = _build(qtbot, type_, {}, size)
    _set(fix, keys, **flags)
    _settle()
    got = _pixels(screen)
    _set(fix, keys, **{name: False for name in flags})
    _settle()
    cleared = _pixels(screen)
    screen.parent.close()
    return got, cleared


@pytest.mark.parametrize("type_", sorted(CASES))
def test_old_in_flight_draws_the_fail_look(type_, fix, qtbot):
    healthy, _ = _grab_with(fix, qtbot, type_)
    failed, _ = _grab_with(fix, qtbot, type_, fail=True)
    assert _differing(failed, healthy) > 0, f"{type_}: no fail look drawn"
    old, fresh = _grab_with(fix, qtbot, type_, old=True)
    differing = _differing(old, failed)
    assert differing == 0, (
        f"{type_}: old is not the fail look ({differing} pixels differ)")
    # And the value comes back when the keys are fresh again.
    assert _differing(fresh, healthy) == 0, f"{type_}: no recovery from old"


@pytest.mark.parametrize("type_", sorted(CASES))
def test_a_never_written_key_draws_the_fail_look(type_, fix, qtbot):
    keys, size = CASES[type_]
    for key in keys:
        fix.db.get_item(key).value = 0.0

    def at_boot(flag):
        _set(fix, keys, **{flag: True})
        screen = _build(qtbot, type_, {}, size)
        got = _pixels(screen)
        screen.parent.close()
        _set(fix, keys, **{flag: False})
        return got

    failed = at_boot("fail")
    never = at_boot("old")
    differing = _differing(never, failed)
    assert differing == 0, (
        f"{type_}: a never-written key is not the fail look "
        f"({differing} pixels differ)")


@pytest.mark.parametrize("type_", sorted(CASES))
def test_bad_keeps_its_degraded_look(type_, fix, qtbot):
    healthy, _ = _grab_with(fix, qtbot, type_)
    failed, _ = _grab_with(fix, qtbot, type_, fail=True)
    bad, _ = _grab_with(fix, qtbot, type_, bad=True)
    assert _differing(bad, failed) > 0, f"{type_}: bad draws the fail look"
    assert _differing(bad, healthy) > 0, f"{type_}: bad draws no cue"


def test_old_on_one_attitude_key_removes_the_attitude(fix, qtbot):
    """One stopped input is enough, as one failed input is: ``ROLL`` old
    alone shows the fail scene, and the attitude returns when it clears."""
    from PyQt6.QtWidgets import QGraphicsView
    _, size = CASES["atitude_indicator"]
    screen = _build(qtbot, "atitude_indicator", {}, size)
    ai = screen.instruments[0]
    # The widget keeps its live scene in a ``scene`` attribute, which hides
    # QGraphicsView.scene().
    assert QGraphicsView.scene(ai) is ai.scene
    fix.db.get_item("ROLL").old = True
    _settle()
    assert ai.getAIRemoved() and not ai.getAIFail()
    assert QGraphicsView.scene(ai) is ai.fail_scene
    fix.db.get_item("ROLL").old = False
    _settle()
    assert not ai.getAIRemoved()
    assert QGraphicsView.scene(ai) is ai.scene
    screen.parent.close()
