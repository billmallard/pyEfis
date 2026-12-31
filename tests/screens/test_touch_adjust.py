#  SPDX-License-Identifier: GPL-2.0-or-later
"""Change a focused value by touch alone (TOUCHADJ1, pyEfis #1192).

A drag on the value that already has focus, or a - / + pad beside it, turns
it through ``EncoderController.wheel_turn`` / ``wheel_push``, the mouse
wheel's path. Real Qt mouse events go through the application filter, so the
first-touch, touch-away and focus-loss rules are the shipped ones.
"""

import pytest
from PyQt6.QtCore import QPoint, QPointF, Qt, QTimer
from PyQt6.QtGui import QMouseEvent
from PyQt6.QtCore import QEvent
from PyQt6.QtWidgets import QApplication, QWidget

from pyefis.instruments import edit_focus, touch_adjust
from pyefis.screens.screenbuilder_encoder import EncoderController


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    edit_focus.set_at_rest_hint(False)
    touch_adjust.set_mode("both")
    yield
    owner = edit_focus.owner()
    if owner is not None:
        owner.release_focus()
    edit_focus.release(edit_focus.owner())
    touch_adjust.hide_pads()
    touch_adjust.set_mode("both")


class _Screen(QWidget):
    """A screen with the attributes EncoderController reads."""

    def __init__(self, timeout=10_000):
        super().__init__()
        self.instruments = {}
        self.encoder_list = []
        self.encoder_list_sorted = []
        self.encoder_current_selection = None
        self.encoder_timeout = timeout
        self.encoder_timestamp = 0
        self.encoder_control = False
        self.encoder_timer = QTimer()
        self.encoder = None
        self.encoder_button = None
        self.encoder_controller = EncoderController(self)

    def encoderChanged(self, value=0):
        self.encoder_controller.changed(value)


class _Value(QWidget):
    """A touch-edit value: heading-style (wraps 1..360) or clamped, with an
    optional outer ring and an optional digit-confirm push."""

    touch_edit = True

    def __init__(self, parent, value=100, lo=0, hi=200, wrap=False,
                 outer=True, confirm=False):
        super().__init__(parent)
        self.value = value
        self.lo, self.hi, self.wrap = lo, hi, wrap
        self.confirm = confirm
        self.confirmed = False
        self.pushes = 0
        if not outer:
            self.enc_outer_changed = None

    def mousePressEvent(self, event):
        self.parent().encoder_controller.touch_focus(self)
        event.accept()

    def enc_selectable(self):
        return True

    def enc_highlight(self, onoff):
        pass

    def enc_select(self):
        return True

    def _step(self, d):
        v = self.value + d
        if self.wrap:
            v = (v - 1) % 360 + 1
        else:
            v = max(self.lo, min(self.hi, v))
        self.value = v
        return True

    def enc_changed(self, steps):
        return self._step(steps)

    def enc_outer_changed(self, steps):
        return self._step(10 * steps)

    def enc_clicked(self):
        self.pushes += 1
        if self.confirm and self.pushes >= 2:
            self.confirmed = True
        return self.confirm and not self.confirmed


def _host(qtbot, size=(400, 300), **kw):
    s = _Screen()
    qtbot.addWidget(s)
    s.resize(*size)
    v = _Value(s, **kw)
    v.setGeometry(150, 120, 60, 40)
    s.instruments[0] = v
    s.show()
    qtbot.waitExposed(s)
    return s, v


_HOSTS = []


def _send(widget, kind, local, buttons=Qt.MouseButton.LeftButton,
          button=Qt.MouseButton.LeftButton):
    """A real mouse event to ``widget`` through QApplication.notify, so the
    application filter sees it as on the glass."""
    local = QPointF(local)
    glob = QPointF(widget.mapToGlobal(local.toPoint()))
    if kind == QEvent.Type.MouseMove:
        button = Qt.MouseButton.NoButton
    if kind == QEvent.Type.MouseButtonRelease:
        buttons = Qt.MouseButton.NoButton
    ev = QMouseEvent(kind, local, glob, button, buttons,
                     Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(widget, ev)


def _press(w, p):
    _send(w, QEvent.Type.MouseButtonPress, p)


def _move(w, p):
    _send(w, QEvent.Type.MouseMove, p)


def _release(w, p):
    _send(w, QEvent.Type.MouseButtonRelease, p)


def _ppm(monkeypatch, ppm):
    monkeypatch.setattr(touch_adjust, "px_per_mm", lambda _w=None: ppm)


def _drag_mm(v, ppm, dy_mm=0.0, dx_mm=0.0, steps=20, release=True):
    start = QPointF(30, 20)
    _press(v, start)
    for i in range(1, steps + 1):
        f = i / steps
        _move(v, start + QPointF(dx_mm * ppm * f, dy_mm * ppm * f))
    if release:
        _release(v, start + QPointF(dx_mm * ppm, dy_mm * ppm))


def test_drag_on_an_unfocused_value_only_takes_focus(qtbot, monkeypatch):
    _ppm(monkeypatch, 5.0)
    s, v = _host(qtbot)
    _drag_mm(v, 5.0, dy_mm=-40)
    assert v.value == 100
    assert s.encoder_controller.focused_instrument() is v


def test_drag_up_steps_once_per_step_mm(qtbot, monkeypatch):
    _ppm(monkeypatch, 5.0)
    s, v = _host(qtbot)
    _press(v, QPointF(30, 20))
    _release(v, QPointF(30, 20))
    _drag_mm(v, 5.0, dy_mm=-(touch_adjust.STEP_MM * 5 + 1))
    assert v.value == 105


@pytest.mark.parametrize("ppm", [3.5, 9.0])
def test_steps_per_mm_are_the_same_at_two_densities(qtbot, monkeypatch, ppm):
    _ppm(monkeypatch, ppm)
    s, v = _host(qtbot, size=(1200, 900))
    v.setGeometry(500, 400, 60, 40)
    _press(v, QPointF(30, 20))
    _release(v, QPointF(30, 20))
    _drag_mm(v, ppm, dy_mm=-(touch_adjust.STEP_MM * 7 + 1))
    assert v.value == 107


def test_reversing_steps_back_over_the_same_ground(qtbot, monkeypatch):
    ppm = 5.0
    _ppm(monkeypatch, ppm)
    s, v = _host(qtbot)
    _press(v, QPointF(30, 20))
    _release(v, QPointF(30, 20))
    start = QPointF(30, 20)
    _press(v, start)
    up = touch_adjust.STEP_MM * 6 * ppm + 1
    for i in range(1, 21):
        _move(v, start - QPointF(0, up * i / 20))
    assert v.value == 106
    for i in range(1, 21):
        _move(v, start - QPointF(0, up * (20 - i) / 20) + QPointF(0, 0.0))
    assert v.value == 100
    _release(v, start)


def test_range_limit_holds(qtbot, monkeypatch):
    _ppm(monkeypatch, 5.0)
    s, v = _host(qtbot, value=198)
    _press(v, QPointF(30, 20))
    _release(v, QPointF(30, 20))
    _drag_mm(v, 5.0, dy_mm=-(touch_adjust.STEP_MM * 10 + 1))
    assert v.value == 200


def test_heading_wraps(qtbot, monkeypatch):
    _ppm(monkeypatch, 5.0)
    s, v = _host(qtbot, value=358, lo=1, hi=360, wrap=True)
    _press(v, QPointF(30, 20))
    _release(v, QPointF(30, 20))
    _drag_mm(v, 5.0, dy_mm=-(touch_adjust.STEP_MM * 4 + 1))
    assert v.value == 2


def test_sideways_drag_is_the_outer_ring(qtbot, monkeypatch):
    _ppm(monkeypatch, 5.0)
    s, v = _host(qtbot)
    _press(v, QPointF(30, 20))
    _release(v, QPointF(30, 20))
    _drag_mm(v, 5.0, dx_mm=touch_adjust.STEP_MM * 2 + 1, dy_mm=-1)
    assert v.value == 120


def test_sideways_without_outer_ring_does_nothing(qtbot, monkeypatch):
    _ppm(monkeypatch, 5.0)
    s, v = _host(qtbot, outer=False)
    _press(v, QPointF(30, 20))
    _release(v, QPointF(30, 20))
    _drag_mm(v, 5.0, dx_mm=touch_adjust.STEP_MM * 5 + 1)
    assert v.value == 100


def test_losing_focus_during_a_drag_stops_it(qtbot, monkeypatch):
    ppm = 5.0
    _ppm(monkeypatch, ppm)
    s, v = _host(qtbot)
    _press(v, QPointF(30, 20))
    _release(v, QPointF(30, 20))
    start = QPointF(30, 20)
    _press(v, start)
    _move(v, start - QPointF(0, touch_adjust.STEP_MM * 2 * ppm + 1))
    assert v.value == 102
    s.encoder_controller.release_focus()      # the timeout, a screen change
    _move(v, start - QPointF(0, touch_adjust.STEP_MM * 8 * ppm + 1))
    _release(v, start)
    assert v.value == 102


def test_finger_may_leave_the_box(qtbot, monkeypatch):
    _ppm(monkeypatch, 5.0)
    s, v = _host(qtbot)
    _press(v, QPointF(30, 20))
    _release(v, QPointF(30, 20))
    # 30 mm up at 5 px/mm leaves the 40 px box far behind.
    _drag_mm(v, 5.0, dy_mm=-(touch_adjust.STEP_MM * 7 + 1))
    assert v.value == 107


def test_hold_still_is_the_push_and_confirms_by_touch_alone(qtbot, monkeypatch):
    _ppm(monkeypatch, 5.0)
    monkeypatch.setattr(touch_adjust, "HOLD_MS", 30)
    s, v = _host(qtbot, confirm=True)
    _press(v, QPointF(30, 20))
    _release(v, QPointF(30, 20))
    for _ in range(2):
        _press(v, QPointF(30, 20))
        qtbot.wait(80)
        _release(v, QPointF(30, 20))
    assert v.confirmed
    assert s.encoder_controller.focused_instrument() is None


def test_pads_show_beside_the_value_and_never_over_it(qtbot, monkeypatch):
    _ppm(monkeypatch, 3.0)
    s, v = _host(qtbot, size=(500, 400))
    _press(v, QPointF(30, 20))
    _release(v, QPointF(30, 20))
    qtbot.waitUntil(lambda: touch_adjust.pads_visible())
    pads = touch_adjust._pads[s.window()]
    assert not pads.geometry().intersects(v.geometry())
    assert pads.pads["up"].width() == int(touch_adjust.PAD_MM * 3.0)


def test_pad_steps_and_does_not_release_focus(qtbot, monkeypatch):
    _ppm(monkeypatch, 3.0)
    s, v = _host(qtbot, size=(500, 400))
    _press(v, QPointF(30, 20))
    _release(v, QPointF(30, 20))
    qtbot.waitUntil(lambda: touch_adjust.pads_visible())
    pads = touch_adjust._pads[s.window()]
    up = pads.pads["up"]
    qtbot.mouseClick(up, Qt.MouseButton.LeftButton)
    qtbot.mouseClick(pads.pads["outer_down"], Qt.MouseButton.LeftButton)
    assert v.value == 91
    assert s.encoder_controller.focused_instrument() is v


def test_pad_push_confirms_by_touch_alone(qtbot, monkeypatch):
    _ppm(monkeypatch, 3.0)
    s, v = _host(qtbot, size=(500, 400), confirm=True)
    _press(v, QPointF(30, 20))
    _release(v, QPointF(30, 20))
    qtbot.waitUntil(lambda: touch_adjust.pads_visible())
    push = touch_adjust._pads[s.window()].pads["push"]
    qtbot.mouseClick(push, Qt.MouseButton.LeftButton)
    qtbot.mouseClick(push, Qt.MouseButton.LeftButton)
    assert v.confirmed
    assert not push.parentWidget().isVisible()


def test_pads_hide_when_focus_goes(qtbot, monkeypatch):
    _ppm(monkeypatch, 3.0)
    s, v = _host(qtbot, size=(500, 400))
    _press(v, QPointF(30, 20))
    _release(v, QPointF(30, 20))
    qtbot.waitUntil(lambda: touch_adjust.pads_visible())
    _press(s, QPointF(5, 5))          # touch-away
    assert not touch_adjust.pads_visible()


def test_held_pad_repeats_at_a_fixed_rate(qtbot, monkeypatch):
    _ppm(monkeypatch, 3.0)
    s, v = _host(qtbot, size=(500, 400))
    _press(v, QPointF(30, 20))
    _release(v, QPointF(30, 20))
    qtbot.waitUntil(lambda: touch_adjust.pads_visible())
    up = touch_adjust._pads[s.window()].pads["up"]
    qtbot.mousePress(up, Qt.MouseButton.LeftButton)
    qtbot.wait(touch_adjust.PAD_REPEAT_DELAY_MS + 4 * touch_adjust.PAD_REPEAT_MS + 60)
    qtbot.mouseRelease(up, Qt.MouseButton.LeftButton)
    # The press, then about four repeats: a fixed rate, not accelerating.
    assert 103 <= v.value <= 107


def test_mode_off_and_opt_out(qtbot, monkeypatch):
    _ppm(monkeypatch, 5.0)
    touch_adjust.set_mode("off")
    s, v = _host(qtbot)
    _press(v, QPointF(30, 20))
    _release(v, QPointF(30, 20))
    _drag_mm(v, 5.0, dy_mm=-30)
    assert v.value == 100
    qtbot.wait(20)
    assert not touch_adjust.pads_visible()
    touch_adjust.set_mode("both")
    v.touch_adjust = False
    _drag_mm(v, 5.0, dy_mm=-30)
    assert v.value == 100


def test_drag_stepper_counts_from_the_press():
    st = touch_adjust.DragStepper(10.0, has_outer=True)
    assert st.moved(0, -10) == (0, False)      # inside the lock circle
    assert st.moved(0, -40) == (1, False)
    assert st.moved(30, -85) == (1, False)     # locked: sideways ignored
    assert st.moved(0, 5) == (-2, False)
