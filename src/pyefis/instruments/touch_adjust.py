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

"""Change a focused value by touch alone (TOUCHADJ1, pyEfis #1192).

A touch puts edit focus on a value (pyEfis #308); this module lets the finger
then turn it, for when the knob has failed or a panel has none. Two ways, both
ending on the focus owner's ``wheel_turn(steps, outer)`` and
``wheel_push(pressed)`` -- the path the mouse wheel already takes (#321) -- so
no instrument has edit code of its own for touch and no encoder key is
written:

- **Drag.** With a value already focused, press on it and move: up steps it
  up, one step per :data:`STEP_MM` on the glass, no acceleration and no
  coasting. On a value with an outer ring, the first :data:`LOCK_MM` of travel
  picks the axis for the rest of the drag: up/down is the inner knob (fine),
  left/right the outer ring (coarse), as a horizontal mouse wheel is. Press
  and hold still for :data:`HOLD_MS` is the knob push, held until the finger
  lifts. The first touch on an unfocused value only takes focus: the drag is
  armed only when the press lands on the value that already has it.
- **Pads.** While a value has focus, a strip of pads sits beside it, never
  over it: ``+`` / ``-`` (inner), ``++`` / ``--`` (outer, when the value has
  one) and ``PUSH``. A held pad repeats at a fixed rate.

``main: touchAdjust`` picks ``both`` (default while this is a prototype),
``drag``, ``pads`` or ``off``. Values whose whole surface is already a touch
surface (the flight-plan page, a checklist, a list box) opt out with a class
attribute ``touch_adjust = False``: their list scroll wins.
"""

import logging
import math

from PyQt6.QtCore import QPoint, QPointF, QRect, QRectF, Qt, QTimer
from PyQt6.QtGui import QBrush, QColor, QFont, QPainter, QPen
from PyQt6.QtWidgets import QAbstractButton, QWidget

from pyefis import display_metrics
from pyefis.screens import color_tokens

logger = logging.getLogger(__name__)

# --- drag -------------------------------------------------------------------
# One step per this much travel on the glass. Fixed: no acceleration, so the
# value moves exactly with the finger and stops when it stops.
STEP_MM = 4.0
# Travel that decides the axis (and that a hold-still push must stay inside).
LOCK_MM = 2.5
# Press and hold still this long on the focused value: the knob push.
HOLD_MS = 700

# --- pads -------------------------------------------------------------------
PAD_MM = 20.0          # CAP-1107: at least 20 mm where the panel has room
PAD_MIN_MM = 9.0       # smallest a pad shrinks to on a crowded panel
PAD_GAP_MM = 2.0
PAD_REPEAT_DELAY_MS = 450
PAD_REPEAT_MS = 150    # fixed rate: about 6.7 steps a second

MODES = ("both", "drag", "pads", "off")
_mode = "both"


def set_mode(mode):
    global _mode
    mode = str(mode or "both").strip().lower()
    if mode not in MODES:
        logger.warning("touchAdjust %r is not one of %s; using both", mode,
                       ", ".join(MODES))
        mode = "both"
    _mode = mode


def mode_from_config(main_config):
    return (main_config or {}).get("touchAdjust", "both")


def mode():
    return _mode


def drag_on():
    return _mode in ("both", "drag")


def pads_on():
    return _mode in ("both", "pads")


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
    ``wheel_push`` only while ``owner`` still holds focus."""

    def __init__(self, owner, inst, global_pos, still_owner):
        self.owner = owner
        self.start = QPointF(global_pos)
        self._still_owner = still_owner   # () -> is owner still the holder?
        self.stepper = DragStepper(px_per_mm(inst), _has_outer(inst))
        self.pushed = False
        self._last = QPointF(global_pos)
        self._hold = QTimer()
        self._hold.setSingleShot(True)
        self._hold.timeout.connect(self._hold_fired)
        if callable(getattr(owner, "wheel_push", None)):
            self._hold.start(HOLD_MS)

    def active(self):
        return self._still_owner()

    def move(self, global_pos):
        """Returns True once the drag has taken the gesture (the move is
        then consumed, so the widget under the finger does not also pan)."""
        if not self.active():
            self.cancel()
            return False
        self._last = QPointF(global_pos)
        dx = global_pos.x() - self.start.x()
        dy = global_pos.y() - self.start.y()
        if self.pushed:
            return True
        if not self.stepper.still(dx, dy):
            self._hold.stop()
        steps, outer = self.stepper.moved(dx, dy)
        if steps:
            self.owner.wheel_turn(steps, outer)
        return self.stepper.axis is not None

    def _hold_fired(self):
        if not self.active() or self.stepper.axis is not None:
            return
        self.pushed = True
        self.owner.wheel_push(True)

    def release(self):
        self._hold.stop()
        if self.pushed:
            self.pushed = False
            # The push may already have ended focus; the release still goes,
            # as a knob's release does.
            self.owner.wheel_push(False)

    def cancel(self):
        self._hold.stop()


# --- pads -------------------------------------------------------------------

def _token(name):
    return QColor.fromString(color_tokens.default_value(name))


_PAD_FILL = _token("surface.raised")
_PAD_DOWN = _PAD_FILL.lighter(250)
_PAD_EDGE = _token("accent")        # the edit-focus cyan
_PAD_TEXT = _token("ink.primary")


class _Pad(QAbstractButton):
    def __init__(self, label, parent):
        super().__init__(parent)
        self.setText(label)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(QPen(_PAD_EDGE, 2.0))
        p.setBrush(QBrush(_PAD_DOWN if self.isDown() else _PAD_FILL))
        rad = min(r.width(), r.height()) * 0.12
        p.drawRoundedRect(r, rad, rad)
        f = QFont("DejaVu Sans")
        f.setBold(True)
        big = len(self.text()) <= 2
        f.setPixelSize(max(9, int(r.height() * (0.42 if big else 0.24))))
        p.setFont(f)
        p.setPen(_PAD_TEXT)
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, self.text())
        p.end()


class TouchPads(QWidget):
    """The pad strip, a child of the focused value's top-level window. It
    carries no state of its own: each pad turns or pushes whatever owns the
    panel-wide focus at the moment it fires."""

    def __init__(self, window, owner_fn):
        super().__init__(window)
        self._owner_fn = owner_fn
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.pads = {}
        for name, label in (("up", "+"), ("down", "−"),
                            ("outer_up", "++"), ("outer_down", "−−"),
                            ("push", "PUSH")):
            pad = _Pad(label, self)
            if name != "push":
                pad.setAutoRepeat(True)
                pad.setAutoRepeatDelay(PAD_REPEAT_DELAY_MS)
                pad.setAutoRepeatInterval(PAD_REPEAT_MS)
                steps = -1 if "down" in name else 1
                outer = name.startswith("outer")
                # A step on the press itself, then one per auto-repeat (Qt
                # re-emits pressed at each repeat), none on the release.
                pad.pressed.connect(lambda s=steps, o=outer: self._turn(s, o))
            else:
                pad.pressed.connect(lambda: self._push(True))
                pad.released.connect(lambda: self._push(False))
            self.pads[name] = pad
        self.hide()

    def _turn(self, steps, outer):
        owner = self._owner_fn()
        if owner is not None and callable(getattr(owner, "wheel_turn", None)):
            owner.wheel_turn(steps, outer)

    def _push(self, pressed):
        owner = self._owner_fn()
        if owner is not None and callable(getattr(owner, "wheel_push", None)):
            owner.wheel_push(pressed)

    def hit(self, global_pos):
        if not self.isVisible():
            return False
        local = self.mapFromGlobal(QPointF(global_pos))
        return QRectF(self.rect()).contains(local)

    def place(self, value_rect, has_outer):
        """Lay the pads out beside ``value_rect`` (window coordinates), on
        whichever side gives them the most room, never over the value."""
        win = self.parentWidget()
        bounds = QRectF(win.rect())
        ppm = px_per_mm(win)
        gap = max(4.0, PAD_GAP_MM * ppm)
        cols = 2 if has_outer else 1
        rows = 3                       # +, -, PUSH (PUSH spans the columns)

        def fit(w_room, h_room):
            s = min((w_room - (cols - 1) * gap) / cols,
                    (h_room - (rows - 1) * gap) / rows,
                    PAD_MM * ppm)
            return s

        v = QRectF(value_rect)
        sides = {
            "right": (bounds.right() - v.right() - 2 * gap, bounds.height()),
            "left": (v.left() - bounds.left() - 2 * gap, bounds.height()),
            "below": (bounds.width(), bounds.bottom() - v.bottom() - 2 * gap),
            "above": (bounds.width(), v.top() - bounds.top() - 2 * gap),
        }
        best = max(sides, key=lambda k: (fit(*sides[k]), k == "right"))
        s = max(fit(*sides[best]), PAD_MIN_MM * ppm * 0.5, 24.0)
        w = cols * s + (cols - 1) * gap
        h = rows * s + (rows - 1) * gap
        cy = v.center().y() - h / 2.0
        cx = v.center().x() - w / 2.0
        if best == "right":
            x, y = v.right() + gap, cy
        elif best == "left":
            x, y = v.left() - gap - w, cy
        elif best == "below":
            x, y = cx, v.bottom() + gap
        else:
            x, y = cx, v.top() - gap - h
        x = min(max(x, bounds.left()), bounds.right() - w)
        y = min(max(y, bounds.top()), bounds.bottom() - h)
        geo = QRectF(x, y, w, h)
        self.setGeometry(geo.toAlignedRect())
        si = int(s)
        g = int(gap)
        self.pads["up"].setGeometry(0, 0, si, si)
        self.pads["down"].setGeometry(0, si + g, si, si)
        self.pads["outer_up"].setVisible(has_outer)
        self.pads["outer_down"].setVisible(has_outer)
        if has_outer:
            self.pads["outer_up"].setGeometry(si + g, 0, si, si)
            self.pads["outer_down"].setGeometry(si + g, si + g, si, si)
        self.pads["push"].setGeometry(0, 2 * (si + g), self.width(), si)
        self.raise_()
        self.show()
        return best


def value_rect(owner, inst, grid_px=6):
    """The focused value's box in ``inst``'s window coordinates, found by
    asking ``owner.focus_hit`` over a grid on the instrument -- the same test
    that decides a touch-away, so no instrument has to report its own box.
    Falls back to the whole widget."""
    try:
        win = inst.window()
        top_left = inst.mapTo(win, QPoint(0, 0))
        w, h = inst.width(), inst.height()
    except (AttributeError, RuntimeError):
        return None
    x0 = y0 = None
    x1 = y1 = None
    origin = inst.mapToGlobal(QPoint(0, 0))
    for gy in range(0, max(1, h), grid_px):
        for gx in range(0, max(1, w), grid_px):
            gp = QPointF(origin.x() + gx + 0.5, origin.y() + gy + 0.5)
            if owner.focus_hit(gp):
                x0 = gx if x0 is None else min(x0, gx)
                y0 = gy if y0 is None else min(y0, gy)
                x1 = gx if x1 is None else max(x1, gx)
                y1 = gy if y1 is None else max(y1, gy)
    if x0 is None:
        return QRectF(QRect(top_left, inst.size()))
    pad = grid_px
    r = QRectF(x0 - pad, y0 - pad, x1 - x0 + 2 * pad, y1 - y0 + 2 * pad)
    r = r.intersected(QRectF(0, 0, w, h))
    return r.translated(top_left.x(), top_left.y())


_pads = {}   # top-level window -> TouchPads


def pads_hit(global_pos):
    return any(p.hit(global_pos) for p in list(_pads.values())
               if _alive(p))


def pads_visible():
    return any(_alive(p) and p.isVisible() for p in list(_pads.values()))


def _alive(widget):
    try:
        widget.isVisible()
        return True
    except RuntimeError:
        return False


def show_pads(owner, owner_fn):
    """Put the pads beside ``owner``'s focused value (called by
    ``edit_focus`` once focus has settled after a claim)."""
    hide_pads()
    if not pads_on():
        return
    focused = getattr(owner, "focused_instrument", None)
    inst = focused() if callable(focused) else None
    if not _instrument_allows(inst):
        return
    try:
        win = inst.window()
    except (AttributeError, RuntimeError):   # not a widget, or gone
        return
    if not isinstance(win, QWidget):
        return
    pads = _pads.get(win)
    if pads is None or not _alive(pads):
        pads = TouchPads(win, owner_fn)
        _pads[win] = pads
    rect = value_rect(owner, inst)
    if rect is None:
        return
    pads.place(rect, _has_outer(inst))


def hide_pads():
    for win, pads in list(_pads.items()):
        if not _alive(pads):
            del _pads[win]
            continue
        pads.hide()


def begin_drag(owner, global_pos, still_owner):
    """A press landed on the focused value: a :class:`TouchDrag` for it, or
    None when drag is off or the value opts out."""
    if not drag_on():
        return None
    focused = getattr(owner, "focused_instrument", None)
    inst = focused() if callable(focused) else None
    if not _instrument_allows(inst):
        return None
    if not callable(getattr(owner, "wheel_turn", None)):
        return None
    return TouchDrag(owner, inst, global_pos, still_owner)
