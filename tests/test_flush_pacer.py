"""FLUSH1 (pyEfis#992): the main window flushes once per attitude frame
clock tick, not once per FIX key, and still flushes with no clock running."""
import time

import pytest
from PyQt6.QtCore import QCoreApplication, QEvent, QObject
from PyQt6.QtWidgets import QApplication, QWidget

from pyefis import flush_pacer
from pyefis.instruments import ai


class _Counter(QObject):
    """Counts the UpdateRequests the window actually handles (its flushes)."""

    def __init__(self, window):
        super().__init__(window)
        self.flushes = 0
        window.installEventFilter(self)

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Type.UpdateRequest:
            self.flushes += 1
        return False


class _Painted(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.paints = 0

    def paintEvent(self, ev):
        self.paints += 1


@pytest.fixture
def win(qtbot):
    w = QWidget()
    w.resize(200, 100)
    # Qt runs the filter installed last first: the pacer goes in after the
    # counter, so the counter sees only what the pacer lets through.
    w.counter = _Counter(w)
    w.flush_pacer = flush_pacer.FlushPacer(w)
    w.readout = _Painted(w)
    w.readout.setGeometry(0, 0, 50, 50)
    w.clock = QWidget(w)
    w.clock.setGeometry(100, 0, 50, 50)
    qtbot.addWidget(w)
    w.show()
    qtbot.waitExposed(w)
    _settle()
    return w


def _settle():
    for _ in range(5):
        QCoreApplication.processEvents()


def _fix_keys(w, n):
    """*n* FIX keys arriving one at a time, each repainting the readout."""
    for _ in range(n):
        w.readout.update()
        _settle()


def test_no_clock_every_change_flushes(win):
    """A screen without an attitude indicator is not paced."""
    p0, f0 = win.readout.paints, win.counter.flushes
    _fix_keys(win, 3)
    assert win.readout.paints - p0 == 3
    assert win.counter.flushes - f0 == 3


def test_changes_wait_for_the_tick_and_share_one_flush(win):
    win.flush_pacer.register(win.clock)
    p0, f0 = win.readout.paints, win.counter.flushes
    _fix_keys(win, 4)
    assert win.readout.paints == p0
    assert win.counter.flushes == f0
    win.flush_pacer.tick(win.clock)
    _settle()
    assert win.readout.paints - p0 == 1
    assert win.counter.flushes - f0 == 1


def test_a_tick_with_nothing_held_lets_the_next_flush_through(win):
    """A parked aircraft: the clock ticks with no new pose, and a readout that
    changes afterwards flushes at once rather than waiting a whole tick."""
    win.flush_pacer.register(win.clock)
    win.flush_pacer.tick(win.clock)
    p0 = win.readout.paints
    _fix_keys(win, 1)
    assert win.readout.paints - p0 == 1
    # ...and the one after that waits for the next tick.
    _fix_keys(win, 1)
    assert win.readout.paints - p0 == 1


def test_a_held_change_flushes_without_a_tick(win, qtbot):
    """A stopped or stalled clock cannot freeze the window."""
    win.flush_pacer.register(win.clock)
    p0 = win.readout.paints
    _fix_keys(win, 1)
    assert win.readout.paints == p0
    t0 = time.monotonic()
    qtbot.waitUntil(lambda: win.readout.paints > p0, timeout=1000)
    assert time.monotonic() - t0 < flush_pacer.MAX_HOLD_MS / 1000.0 + 0.2


def test_hiding_the_clock_releases_and_unpaces(win):
    win.flush_pacer.register(win.clock)
    p0 = win.readout.paints
    _fix_keys(win, 1)
    assert win.readout.paints == p0
    win.clock.hide()
    win.flush_pacer.release()
    _settle()
    assert win.readout.paints - p0 == 1
    _fix_keys(win, 2)
    assert win.readout.paints - p0 == 3


def test_other_windows_are_not_paced(win, qtbot):
    other = QWidget()
    qtbot.addWidget(other)
    other.readout = _Painted(other)
    other.readout.resize(50, 50)
    other.show()
    qtbot.waitExposed(other)
    _settle()
    win.flush_pacer.register(win.clock)
    p0 = other.readout.paints
    _fix_keys(other, 2)
    assert other.readout.paints - p0 == 2


def test_for_widget_finds_the_windows_pacer(win):
    assert flush_pacer.for_widget(win.readout) is win.flush_pacer
    loose = QWidget()
    assert flush_pacer.for_widget(loose) is None


# --- the attitude indicator's frame clock ----------------------------------

@pytest.fixture
def ai_win(fix, qtbot):
    w = QWidget()
    w.resize(400, 300)
    w.flush_pacer = flush_pacer.FlushPacer(w)
    w.readout = _Painted(w)
    w.readout.setGeometry(300, 0, 50, 50)
    w.ai = ai.AI(w)
    w.ai.setGeometry(0, 0, 240, 220)
    w.ai._frame_timer.stop()   # the test drives the clock
    qtbot.addWidget(w)
    w.show()
    qtbot.waitExposed(w)
    _settle()
    return w


def test_ai_tick_releases_the_window_even_when_parked(ai_win):
    w = ai_win
    w.ai._frame_tick()           # a frame with a new pose
    _settle()
    w.ai._frame_tick()           # parked: nothing changed
    _settle()
    p0 = w.readout.paints
    _fix_keys(w, 3)
    # The parked tick let one flush through; the rest wait for a tick.
    assert w.readout.paints - p0 == 1
    w.ai._frame_tick()           # still parked
    _settle()
    assert w.readout.paints - p0 == 2


def test_ai_moving_frame_carries_held_readouts_in_one_flush(ai_win):
    w = ai_win
    w.ai._frame_tick()
    _settle()
    _fix_keys(w, 1)              # uses the tick's flush
    p0 = w.readout.paints
    _fix_keys(w, 3)
    assert w.readout.paints == p0
    w.ai.setRollAngle(10)
    w.ai._frame_tick()
    _settle()
    assert w.readout.paints - p0 == 1


def test_ai_hidden_releases_a_held_flush(ai_win):
    w = ai_win
    w.ai._frame_tick()
    _settle()
    _fix_keys(w, 1)
    p0 = w.readout.paints
    _fix_keys(w, 1)
    assert w.readout.paints == p0
    w.ai.hide()
    _settle()
    assert w.readout.paints - p0 == 1
    # With the AI hidden the window is no longer paced.
    _fix_keys(w, 2)
    assert w.readout.paints - p0 == 3


def test_ai_without_a_pacer_ticks_as_before(fix, qtbot):
    widget = ai.AI()
    qtbot.addWidget(widget)
    widget.resize(240, 220)
    widget.show()
    qtbot.waitExposed(widget)
    widget._frame_tick()
    assert flush_pacer.for_widget(widget) is None

