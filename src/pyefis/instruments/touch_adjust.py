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

"""Change a focused value by dragging a finger on it (TOUCHADJ1, pyEfis #1192).

A touch puts edit focus on a value (pyEfis #308); a drag then turns it, for
when the knob has failed or a panel has none. Bill picked drag alone over
on-screen pads (2026-12-31, on AER-9579). Every step ends on the focus
owner's ``wheel_turn(steps, outer)`` and the push on ``wheel_push(pressed)``,
the path the mouse wheel already takes (#321), so no instrument has edit code
of its own for touch and no encoder FIX key is written.

- **The first touch only focuses.** The drag is armed only when the press lands
  on the value that already has focus; a press anywhere else is the old
  touch-away / touch-focus path, so a stray touch or a long swipe on an
  unfocused value never changes it.
- **Up steps up**, one step per :data:`STEP_MM` of travel on the glass, counted
  from the press point: no acceleration, no coasting, and moving back over the
  same ground steps back exactly as far. The finger may leave the value's box.
- **On a value with an outer ring**, the first :data:`LOCK_MM` of travel picks
  the axis for the rest of the drag: up/down is the inner knob (fine),
  left/right the outer ring (coarse), as a horizontal mouse wheel is.
- **Press and hold still** for :data:`HOLD_MS` is the knob push, held until the
  finger lifts, **only on an instrument that opts in** with a true
  ``touch_hold_push``. Off by default: the hold is how every drag starts, and a
  finger braced on the glass is still by definition, so a push a resting finger
  can reach must never write a new value (Safety and Compliance, 2026-12-31,
  FHA TCH-1 (c)). Only the digit-entry confirm opts in: it commits the value the
  pilot built and is shown. Baro standard, the ALT SEL / HDG / CRS sync and a
  radio's swap are not reachable by a hold.
- **While the finger is down**, a readout beside the value shows it magnified
  (above or below it on a sideways drag), so the finger never hides it (skipped on a GL-backed widget, whose grab is
  unsafe on the Pi: CLAUDE.md, AER-2002).

``main: touchDrag`` (default on) turns it off panel-wide. A value whose whole
surface is already a touch surface (the flight-plan page) opts out with a class
attribute ``touch_adjust = False``; its list scroll wins. A region another
gesture owns (the system menu's corner swipe) registers with
:func:`add_exclusion`, and a press there never arms a drag.
"""

import logging
import math

from PyQt6.QtCore import QPoint, QPointF, QRect, QRectF, Qt, QTimer
from PyQt6.QtGui import QPainter, QPen
from PyQt6.QtWidgets import QWidget

from pyefis import display_metrics
from pyefis.screens import color_tokens

logger = logging.getLogger(__name__)

# One step per this much travel on the glass. Fixed: no acceleration, so the
# value moves exactly with the finger and stops when it stops.
STEP_MM = 4.0
# Travel that decides the axis (and that a hold-still push must stay inside).
LOCK_MM = 2.5
# Press and hold still this long on the focused value: the knob push.
HOLD_MS = 700

# The readout: the value's box at this scale, this far from the value (a
# fingertip is about 10 mm across), refreshed this often while shown.
READOUT_SCALE = 1.6
READOUT_GAP_MM = 12.0
READOUT_REFRESH_MS = 66

_enabled = True
_exclusions = []


def set_enabled(on):
    global _enabled
    _enabled = bool(on)


def enabled_from_config(main_config):
    """``main: touchDrag``; on unless the panel turns it off."""
    return bool((main_config or {}).get("touchDrag", True))


def enabled():
    return _enabled


def add_exclusion(test):
    """``test(global_pos) -> bool``: a press where it answers True never arms a
    drag. The system menu registers its corner-swipe start zone here."""
    if test not in _exclusions:
        _exclusions.append(test)


def remove_exclusion(test):
    if test in _exclusions:
        _exclusions.remove(test)


def _excluded(global_pos):
    for test in list(_exclusions):
        try:
            if test(global_pos):
                return True
        except Exception:   # a dead window's test: ignore it
            logger.debug("touch adjust: exclusion test failed", exc_info=True)
    return False


def _instrument_allows(inst):
    return inst is not None and getattr(inst, "touch_adjust", True) is not False


def _has_outer(inst):
    return callable(getattr(inst, "enc_outer_changed", None))


def px_per_mm(widget=None):
    """Pixels per mm on the panel ``widget`` is drawn on, from the configured
    diagonal, else Qt's physical DPI, else a nominal 96 DPI
    (``display_metrics``)."""
    win = None
    qscreen = None
    try:
        win = widget.window() if widget is not None else None
        qscreen = widget.screen() if widget is not None else None
    except (AttributeError, RuntimeError):
        pass
    return display_metrics.pixels_per_mm(
        getattr(win, "screenWidth", None),
        getattr(win, "screenHeight", None),
        getattr(win, "screenDiagonalInches", None),
        qscreen)


class DragStepper:
    """The drag arithmetic, with no Qt events: feed it the finger's offset
    from the press, in px, and it says how many steps to turn now.

    Steps count from the press point, so moving back over the same ground
    steps back exactly as far. The axis locks once, on the first axis to pass
    ``LOCK_MM``; without an outer ring only the vertical axis counts."""

    def __init__(self, px_per_mm, has_outer=False, step_mm=STEP_MM,
                 lock_mm=LOCK_MM):
        self.ppm = float(px_per_mm)
        self.has_outer = bool(has_outer)
        self.step_px = step_mm * self.ppm
        self.lock_px = lock_mm * self.ppm
        self.axis = None          # None, "inner" or "outer"
        self._done = 0            # steps already turned on the locked axis

    def moved(self, dx, dy):
        """The finger is ``(dx, dy)`` px from the press (y down). Returns
        ``(steps, outer)`` to turn now; ``steps`` may be 0."""
        if self.axis is None:
            if self.has_outer and abs(dx) >= self.lock_px and abs(dx) > abs(dy):
                self.axis = "outer"
            elif abs(dy) >= self.lock_px:
                self.axis = "inner"
            else:
                return 0, False
        outer = self.axis == "outer"
        travel = dx if outer else -dy     # right / up is an increase
        total = int(travel / self.step_px)   # toward zero: no half steps
        steps, self._done = total - self._done, total
        return steps, outer

    def still(self, dx, dy):
        """True while the finger has not left the hold-still circle."""
        return self.axis is None and math.hypot(dx, dy) < self.lock_px


class TouchDrag:
    """One drag on the focused value, from press to release. Built by
    ``edit_focus``'s application filter when a press lands on the value that
    already has focus; it turns ``owner`` through ``wheel_turn`` /
    ``wheel_push`` only while ``owner`` still holds focus. ``source`` is
    ``"mouse"`` or ``"touch"``: touch delivers each contact twice (touch
    events, then the mouse events Qt synthesises), and the filter feeds a drag
    only from the stream that started it."""

    def __init__(self, owner, inst, global_pos, still_owner, source="mouse"):
        self.owner = owner
        self.inst = inst
        self.source = source
        self.start = QPointF(global_pos)
        self._still_owner = still_owner   # () -> is owner still the holder?
        self.stepper = DragStepper(px_per_mm(inst), _has_outer(inst))
        self.pushed = False
        self._hold = QTimer()
        self._hold.setSingleShot(True)
        self._hold.timeout.connect(self._hold_fired)
        if callable(getattr(owner, "wheel_push", None)) \
                and getattr(inst, "touch_hold_push", False) is True:
            self._hold.start(HOLD_MS)
        self.readout = None
        try:
            self.readout = show_readout(owner, inst)
        except Exception:   # an aid; never let it break the drag
            logger.exception("touch adjust: could not show the readout")

    def active(self):
        return self._still_owner()

    def move(self, global_pos):
        """Returns True once the drag has taken the gesture (the move is
        then consumed, so the widget under the finger does not also pan)."""
        if not self.active():
            self.cancel()
            return False
        dx = global_pos.x() - self.start.x()
        dy = global_pos.y() - self.start.y()
        if self.pushed:
            return True
        if not self.stepper.still(dx, dy):
            self._hold.stop()
        was = self.stepper.axis
        steps, outer = self.stepper.moved(dx, dy)
        if self.readout is not None and was is None \
                and self.stepper.axis == "outer":
            self.readout.place("outer")
        if steps:
            self.owner.wheel_turn(steps, outer)
            if self.readout is not None:
                self.readout.refresh()
        return self.stepper.axis is not None

    def _hold_fired(self):
        if not self.active() or self.stepper.axis is not None:
            return
        self.pushed = True
        self.owner.wheel_push(True)

    def release(self):
        self._hold.stop()
        hide_readout()
        if self.pushed:
            self.pushed = False
            # The push may already have ended focus; the release still goes,
            # as a knob's release does.
            self.owner.wheel_push(False)

    def cancel(self):
        self._hold.stop()
        hide_readout()


def begin_drag(owner, global_pos, still_owner, source="mouse"):
    """A press landed on the focused value: a :class:`TouchDrag` for it, or
    None when drag is off, the value opts out, or the press is in a region
    another gesture owns."""
    if not _enabled or _excluded(global_pos):
        return None
    focused = getattr(owner, "focused_instrument", None)
    inst = focused() if callable(focused) else None
    if not _instrument_allows(inst):
        return None
    if not callable(getattr(owner, "wheel_turn", None)):
        return None
    return TouchDrag(owner, inst, global_pos, still_owner, source)


# --- the readout ------------------------------------------------------------

def _token(name):
    from PyQt6.QtGui import QColor
    return QColor.fromString(color_tokens.default_value(name))


def value_rect(owner, inst, grid_px=6):
    """The focused value's box in ``inst``'s own coordinates, found by asking
    ``owner.focus_hit`` over a grid on the instrument -- the same test that
    decides a touch-away, so no instrument has to report its own box. None
    when nothing on the instrument answers."""
    try:
        w, h = inst.width(), inst.height()
        origin = inst.mapToGlobal(QPoint(0, 0))
    except (AttributeError, RuntimeError):
        return None
    x0 = y0 = x1 = y1 = None
    for gy in range(0, max(1, h), grid_px):
        for gx in range(0, max(1, w), grid_px):
            gp = QPointF(origin.x() + gx + 0.5, origin.y() + gy + 0.5)
            if owner.focus_hit(gp):
                x0 = gx if x0 is None else min(x0, gx)
                y0 = gy if y0 is None else min(y0, gy)
                x1 = gx if x1 is None else max(x1, gx)
                y1 = gy if y1 is None else max(y1, gy)
    if x0 is None:
        return None
    pad = grid_px
    r = QRect(x0 - pad, y0 - pad, x1 - x0 + 2 * pad, y1 - y0 + 2 * pad)
    return r.intersected(QRect(0, 0, w, h))


def _gl_backed(inst):
    """True when ``inst`` draws through a QOpenGLWidget (the attitude widget's
    viewport): its grab is an FBO operation that blacked out the live SVS on
    the Pi (AER-2002), so it gets no readout."""
    try:
        from PyQt6.QtOpenGLWidgets import QOpenGLWidget
    except ImportError:   # pragma: no cover - no GL module at all
        return False
    if isinstance(inst, QOpenGLWidget):
        return True
    vp = getattr(inst, "viewport", None)
    try:
        return callable(vp) and isinstance(vp(), QOpenGLWidget)
    except RuntimeError:
        return False


class TouchReadout(QWidget):
    """The focused value, magnified, clear of the finger while it is on it. A copy
    of the instrument's own pixels (``QWidget.grab`` of the value's box), so
    it reads exactly as the value does and no instrument draws anything new.
    Mouse-transparent: it never takes a touch."""

    def __init__(self, window):
        super().__init__(window)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._inst = None
        self._src = None
        self._pix = None
        self._edge = _token("accent")       # the edit-focus cyan
        self._ground = _token("surface.base")
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.refresh)
        self.hide()

    def show_for(self, inst, src, axis="inner"):
        """Show ``inst``'s box ``src`` (instrument coordinates) clear of the
        finger's path: beside the value while the drag is (or may yet be)
        up/down, above or below it once it locks sideways."""
        self._inst, self._src = inst, QRect(src)
        self.place(axis)
        self.refresh()
        self.raise_()
        self.show()
        self._timer.start(READOUT_REFRESH_MS)

    def place(self, axis):
        inst, src = self._inst, self._src
        if inst is None:
            return
        win = self.parentWidget()
        ppm = px_per_mm(win)
        w = int(src.width() * READOUT_SCALE) + 4
        h = int(src.height() * READOUT_SCALE) + 4
        box = QRect(inst.mapTo(win, src.topLeft()), src.size())
        gap = int(READOUT_GAP_MM * ppm)
        bounds = win.rect()
        if axis == "outer":
            x = box.center().x() - w // 2
            y = box.top() - gap - h
            if y < bounds.top():
                y = box.bottom() + gap
        else:
            y = box.center().y() - h // 2
            if bounds.right() - box.right() >= box.left() - bounds.left():
                x = box.right() + gap
            else:
                x = box.left() - gap - w
        x = min(max(x, bounds.left()), bounds.right() - w)
        y = min(max(y, bounds.top()), bounds.bottom() - h)
        self.setGeometry(x, y, w, h)

    def refresh(self):
        inst = self._inst
        if inst is None:
            return
        try:
            self._pix = inst.grab(self._src)
        except RuntimeError:   # the instrument is gone
            self.stop()
            return
        self.update()

    def stop(self):
        self._timer.stop()
        self._inst = None
        self._pix = None
        self.hide()

    def paintEvent(self, _event):
        p = QPainter(self)
        r = QRectF(self.rect())
        p.fillRect(r, self._ground)
        if self._pix is not None and not self._pix.isNull():
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
            p.drawPixmap(r.adjusted(2, 2, -2, -2), self._pix,
                         QRectF(self._pix.rect()))
        p.setPen(QPen(self._edge, 2.0))
        p.drawRect(r.adjusted(1, 1, -1, -1))
        p.end()


_readouts = {}   # top-level window -> TouchReadout


def _alive(widget):
    try:
        widget.isVisible()
        return True
    except RuntimeError:
        return False


def show_readout(owner, inst):
    """Show the readout for ``owner``'s focused value ``inst``; returns it, or
    None when there is nothing safe to copy."""
    if _gl_backed(inst):
        return None
    try:
        win = inst.window()
    except (AttributeError, RuntimeError):
        return None
    if not isinstance(win, QWidget) or not isinstance(inst, QWidget):
        return None
    src = value_rect(owner, inst)
    if src is None or src.isEmpty():
        return None
    readout = _readouts.get(win)
    if readout is None or not _alive(readout):
        readout = TouchReadout(win)
        _readouts[win] = readout
    readout.show_for(inst, src)
    return readout


def hide_readout():
    for win, readout in list(_readouts.items()):
        if not _alive(readout):
            del _readouts[win]
            continue
        readout.stop()


def readout_visible():
    return any(_alive(r) and r.isVisible() for r in list(_readouts.values()))
