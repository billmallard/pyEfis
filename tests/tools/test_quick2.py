"""QUICK2 (AER-9674, pyEfis#1181): a Qt Quick HSI inside the main window.

The controller stays in its place, hidden; the view follows it after each FIX
drain; touches on the Qt Quick surface reach the controller, so its one
``edit_focus`` claim is the only focus model. And the cost the record names
for a window container: its input arrives at a QWindow, which edit_focus's
knob filter passes by."""
import sys
from pathlib import Path

import pytest

pytest.importorskip("PyQt6.QtQuick")
pytest.importorskip("PyQt6.QtQuickWidgets")

# As test_quick1: tools/ on the path (tests/tools is a package named "tools").
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))

from PyQt6.QtCore import QEvent, QPoint, QPointF, Qt  # noqa: E402
from PyQt6.QtGui import QMouseEvent, QWheelEvent  # noqa: E402
from PyQt6.QtWidgets import QApplication, QWidget  # noqa: E402

import pyavtools.fix as fixmod  # noqa: E402
from pyefis import fix_coalesce  # noqa: E402
from pyefis.instruments import edit_focus  # noqa: E402

KEYS = {"HEAD": (0.0, 359.9, 117.0), "COURSE": (0.0, 359.9, 70.0), "CDI": (-1.0, 1.0, -0.3),
        "GSI": (-1.0, 1.0, 0.0), "TRACKM": (0.0, 359.9, 120.0), "GS": (0.0, 999.0, 120.0),
        "NAVSRC": (0.0, 3.0, 2.0), "CDIV": (0.0, 1.0, 1.0), "GSV": (0.0, 1.0, 0.0),
        "TOFROM": (0.0, 2.0, 1.0)}


class _Client:
    def handle_value(self, d):
        pass


def _press(pos):
    return QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(pos), QPointF(pos),
                       Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton,
                       Qt.KeyboardModifier.NoModifier)


@pytest.fixture
def host(qtbot, fix):
    from pyefis.instruments import hsi
    for key, (lo, hi, val) in KEYS.items():
        fixmod.db.define_item(key, key, "float", lo, hi, "", 50000, "")
        fixmod.db.set_value(key, val)
        it = fixmod.db.get_item(key)
        it.old = it.bad = it.fail = False
    w = QWidget()
    qtbot.addWidget(w)
    w.resize(800, 500)
    h = hsi.HSI(w, cdi_enabled=True, gsi_enabled=True)
    h.setGeometry(200, 60, 400, 400)
    w.show()
    qtbot.waitExposed(w)
    yield w, h
    fix_coalesce.uninstall()


def _move(host, mode):
    from quick2 import main_view
    w, h = host
    moved = main_view.build(w, mode)
    assert [type(m.ctrl).__name__ for m in moved] == ["HSI"]
    return moved[0]


def test_the_widget_sits_in_the_controllers_place_and_the_controller_is_hidden(host):
    from PyQt6.QtQuickWidgets import QQuickWidget
    w, h = host
    m = _move(host, "quickwidget")
    assert isinstance(m.surface, QQuickWidget)
    assert m.surface.parentWidget() is w
    assert m.surface.geometry() == h.geometry()
    assert not h.isVisible()
    # Still in its place: the hit tests that map through it keep working.
    assert h.mapTo(w, QPoint(0, 0)) == QPoint(200, 60)


def test_the_view_follows_the_controller_after_each_drain(host):
    m = _move(host, "quickwidget")
    c = fix_coalesce.install(client_class=_Client)
    m.hook(c)
    it = fixmod.db.get_item("HEAD")
    seen = it._value
    it._value = 231.0
    c.mark(it, seen)
    c.drain(clock=True)
    assert m.view.item.property("heading") == pytest.approx(231.0)
    n = m.changes
    c.drain(clock=True)                  # nothing pending: no sync
    assert m.changes == n


def test_a_touch_on_the_surface_reaches_the_controller(host, monkeypatch):
    m = _move(host, "quickwidget")
    got = []
    monkeypatch.setattr(type(m.ctrl), "mousePressEvent",
                        lambda self, ev: got.append((self, ev.position().toPoint())))
    QApplication.sendEvent(m.surface, _press(QPoint(150, 40)))
    assert got == [(m.ctrl, QPoint(150, 40))]
    assert m.forwarder.forwarded == 1


def test_the_container_holds_a_quick_view_in_the_controllers_place(host):
    from PyQt6.QtQuick import QQuickView
    w, h = host
    m = _move(host, "container")
    assert isinstance(m.window, QQuickView)
    assert m.surface.parentWidget() is w and m.surface.geometry() == h.geometry()
    assert m.view.item.property("heading") == pytest.approx(117.0)
    m.window.close()


def test_the_hide_control_draws_nothing(host):
    w, h = host
    m = _move(host, "hide")
    assert m.surface is None and m.view is None and not h.isVisible()


class _Owner:
    def __init__(self):
        self.turns = []

    def focus_hit(self, _pos):
        return True

    def release_focus(self):
        edit_focus.release(self)

    def wheel_turn(self, steps, outer):
        self.turns.append(steps)


def _wheel():
    return QWheelEvent(QPointF(10, 10), QPointF(10, 10), QPoint(0, 0), QPoint(0, 120),
                       Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
                       Qt.ScrollPhase.NoScrollPhase, False)


def test_a_container_s_input_arrives_at_a_window_the_knob_filter_passes_by(host):
    """The cost the record names for a window container: the wheel (the
    mouse's knob) over the focused value reaches edit_focus's filter at the
    QQuickWindow, not a widget, and the filter leaves it. The QQuickWidget's
    surface is a widget, so the same wheel turns the knob."""
    qw = _move(host, "quickwidget")
    owner = _Owner()
    edit_focus.claim(owner)
    try:
        QApplication.sendEvent(qw.surface, _wheel())
        assert owner.turns == [1]
        filt = edit_focus._filter
        assert filt.eventFilter(qw.surface, _wheel()) is True
        from PyQt6.QtQuick import QQuickView
        win = QQuickView()
        assert filt.eventFilter(win, _wheel()) is False
        assert owner.turns == [1, 1]
    finally:
        owner.release_focus()
