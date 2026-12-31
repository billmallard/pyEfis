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

"""Touch-select + knob-edit focus: the one shared visual language (pyEfis #308).

Every widget with a settable value (HSI HDG/CRS, baro, selected altitude, a
``numeric_display`` with ``touch_edit``) marks edit focus the same way, by
calling :func:`draw_edit_marks` at the end of its ``paintEvent``:

- **focused**: a ring in :data:`FOCUS_COLOR` outset around the value, plus the
  circular-arrow edit icon (at most :data:`ICON_MAX_PX` square) in the ring's
  top-right corner -- "turn the knob".
- **at rest** (only when the panel-wide :func:`at_rest_hint` is on): the icon
  alone, dimmed, so the pilot can see which values a touch will focus.

The colour, icon and ring live here and nowhere else, so a change to the
language is a change to this file.

The module also holds the panel-wide single-focus registry. Focus itself is
owned by each screen's ``EncoderController`` (it already routes the knob to
the instrument in control); :func:`claim` makes sure only one controller,
panel-wide, holds focus at a time, and while one does it watches the whole
application for a press outside the focused value -- touching anywhere else
clears focus.
"""

import logging

from PyQt6.QtCore import QEvent, QObject, QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QPainterPath, QPen, QBrush
from PyQt6.QtWidgets import QApplication

from pyefis.instruments import touch_adjust

logger = logging.getLogger(__name__)

# Cyan, per docs/gcu_design.md section 3 (Garmin's pilot-selected colour). The
# HSI's selected-heading box is already cyan-bordered, so the focus cue cannot
# rely on hue alone: the ring is OUTSET from the value with a gap, so it reads
# as a second, separate outline even around a cyan box.
FOCUS_COLOR = QColor(0, 255, 255)
ICON_MAX_PX = 10
RING_WIDTH_PX = 2.0
RING_GAP_PX = 2.0
HINT_ALPHA = 110  # at-rest icon, of 255

_at_rest_hint = True


def set_at_rest_hint(on):
    """Panel-wide: show the dim edit icon on every touch-editable value while
    nothing has focus. Set once at start-up from ``main: editIconAtRest``."""
    global _at_rest_hint
    _at_rest_hint = bool(on)


def at_rest_hint_from_config(main_config):
    """``main: editIconAtRest``; on unless the panel turns it off (Bill,
    2026-10-26, pyEfis #308)."""
    return bool((main_config or {}).get("editIconAtRest", True))


def at_rest_hint():
    return _at_rest_hint


def icon_size(value_rect):
    """The icon edge in px: ICON_MAX_PX, smaller only for a tiny value box."""
    return float(max(6, min(ICON_MAX_PX, int(value_rect.height() * 0.6))))


def edit_icon_path(size):
    """A circular arrow inside a ``size`` x ``size`` box at the origin: a 270
    degree arc, open at the top right, with a filled arrowhead on its end.

    Returned as two paths (stroke, head) so the head stays solid at 10 px."""
    s = float(size)
    pen_w = max(1.0, s / 7.0)
    r = s / 2.0 - pen_w
    c = QPointF(s / 2.0, s / 2.0)
    arc = QPainterPath()
    box = QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r)
    # Qt arc angles run counter-clockwise from 3 o'clock. Sweeping 270 deg from
    # 0 goes 3 -> 12 -> 9 -> 6 o'clock, leaving the bottom-right quadrant open;
    # at the 6 o'clock end the direction of travel is +x, so the head points
    # right, into the gap.
    arc.arcMoveTo(box, 0.0)
    arc.arcTo(box, 0.0, 270.0)
    end = arc.currentPosition()
    h = max(2.5, s * 0.36)
    head = QPainterPath()
    head.moveTo(end.x() + h, end.y())
    head.lineTo(end.x() - h * 0.15, end.y() - h * 0.75)
    head.lineTo(end.x() - h * 0.15, end.y() + h * 0.75)
    head.closeSubpath()
    return arc, head, pen_w


def icon_rect(value_rect, bounds=None):
    """Where the icon goes for a value drawn in ``value_rect``: centred on the
    top-right corner of the focus ring, like a badge -- or, when that would
    cross ``bounds`` (the widget's own edge), pulled inside it, sitting in the
    ring's corner."""
    s = icon_size(value_rect)
    ring = ring_rect(value_rect)
    r = QRectF(ring.right() - s / 2.0, ring.top() - s / 2.0, s, s)
    if bounds is not None:
        b = QRectF(bounds)
        dx = min(0.0, b.right() - r.right())
        dy = max(0.0, b.top() - r.top())
        r.translate(dx, dy)
    return r


def ring_rect(value_rect):
    out = RING_GAP_PX + RING_WIDTH_PX / 2.0
    return QRectF(value_rect).adjusted(-out, -out, out, out)


def inset_for_marks(rect):
    """The value rect to pass to :func:`draw_edit_marks` (with
    ``bounds=rect``) for a widget whose value fills its own bounds: the ring
    then hugs the widget edge, clear of the value, and the icon sits inside
    the ring's top-right corner."""
    rect = QRectF(rect)
    m = RING_GAP_PX + RING_WIDTH_PX + 0.5
    return rect.adjusted(m, m, -m, -m)


def draw_edit_icon(painter, rect, color=None, dim=False):
    """Draw the circular-arrow icon filling ``rect`` (a square <= 10 px)."""
    col = QColor(color if color is not None else FOCUS_COLOR)
    if dim:
        col.setAlpha(HINT_ALPHA)
    s = min(rect.width(), rect.height())
    arc, head, pen_w = edit_icon_path(s)
    painter.save()
    painter.setRenderHint(painter.RenderHint.Antialiasing, True)
    painter.translate(rect.topLeft())
    # A black backing disc keeps the glyph legible over terrain or a border.
    back = QColor(0, 0, 0, 160 if dim else 200)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(back))
    painter.drawEllipse(QRectF(0, 0, s, s))
    pen = QPen(col, pen_w)
    pen.setCapStyle(Qt.PenCapStyle.FlatCap)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawPath(arc)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(col))
    painter.drawPath(head)
    painter.restore()


def draw_focus_highlight(painter, value_rect, color=None):
    """The focus ring: an outline outset from ``value_rect`` by a gap."""
    col = QColor(color if color is not None else FOCUS_COLOR)
    painter.save()
    painter.setRenderHint(painter.RenderHint.Antialiasing, True)
    painter.setPen(QPen(col, RING_WIDTH_PX))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    r = ring_rect(value_rect)
    painter.drawRoundedRect(r, 3.0, 3.0)
    painter.restore()


def draw_edit_marks(painter, value_rect, focused, bounds=None):
    """The one entry point widgets call: ring + icon when ``focused``, the dim
    icon alone when not focused and the at-rest hint is on, else nothing.

    ``value_rect`` is the value's box in the painter's coordinates. The ring
    is drawn RING_GAP_PX outside it; the icon badges the ring's top-right
    corner, kept inside ``bounds`` when given. A widget whose value fills its
    own bounds passes ``inset_for_marks(self.rect())`` and
    ``bounds=self.rect()``."""
    value_rect = QRectF(value_rect)
    if focused:
        draw_focus_highlight(painter, value_rect)
        draw_edit_icon(painter, icon_rect(value_rect, bounds))
    elif _at_rest_hint:
        draw_edit_icon(painter, icon_rect(value_rect, bounds), dim=True)


# --- panel-wide single focus ------------------------------------------------

# One wheel notch, in QWheelEvent.angleDelta() units (eighths of a degree).
WHEEL_NOTCH = 120

_MIDDLE_PRESS = (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick)


class _TouchAwayFilter(QObject):
    """Application event filter, installed only while a value has focus: a
    press that does not land on the focused value releases focus. It never
    consumes the press, so it still reaches whatever was touched (which may
    itself take focus).

    It is also the mouse's knob (pyEfis #321). Over the focused value the
    wheel is the inner knob, Shift + wheel or a horizontal wheel the outer
    ring, and a middle-click the push; those events are consumed. Anywhere
    else they pass through untouched, so the map keeps its wheel zoom."""

    def __init__(self):
        super().__init__()
        self._wheel_acc = {False: 0, True: 0}   # outer? -> pending eighths
        self._middle_down = False
        self._drag = None   # touch_adjust.TouchDrag while a finger drags

    def eventFilter(self, obj, event):
        t = event.type()
        owner = _owner
        if owner is None:
            return False
        if t in (QEvent.Type.MouseButtonPress, QEvent.Type.TouchBegin):
            if not owner.focus_hit(_global_pos(event)):
                owner.release_focus()
                return False
        # The window sees each mouse event before the widget under the
        # pointer does; act once, at the widget.
        if not obj.isWidgetType():
            return False
        if t == QEvent.Type.Wheel:
            return self._wheel(owner, event)
        if t in _MIDDLE_PRESS or t == QEvent.Type.MouseButtonRelease:
            if event.button() == Qt.MouseButton.MiddleButton:
                return self._middle(owner, event, t in _MIDDLE_PRESS)
        return self._touch_drag(owner, event, t)

    def _touch_drag(self, owner, event, t):
        """TOUCHADJ1: a press on the value that already has focus arms a drag
        (``touch_adjust``); moves step it until the release. The press and
        release always reach the widget (a press there restarts the timeout,
        as before); a move is consumed once the drag has picked its axis.

        A finger may arrive as touch events (at a widget that accepts them,
        the map), as the mouse events Qt synthesises from them, or both. The
        drag takes its position from either: steps count from the press
        point, so the same position seen twice never steps twice. A second
        finger cancels it: a pinch is never a turn."""
        T = QEvent.Type
        if t == T.TouchBegin:
            pts = event.points()
            self.drop_drag()
            if len(pts) == 1:
                self._arm(owner, pts[0].globalPosition(), "touch")
            return False
        if t == T.MouseButtonPress:
            if event.button() == Qt.MouseButton.LeftButton \
                    and not self._touch_live():
                self.drop_drag()
                self._arm(owner, _global_pos(event), "mouse")
            return False
        drag = self._drag
        if drag is None:
            return False
        if t == T.TouchUpdate:
            pts = event.points()
            if len(pts) != 1:
                self.drop_drag()
                return False
            return drag.move(pts[0].globalPosition())
        if t == T.MouseMove:
            if not event.buttons() & Qt.MouseButton.LeftButton:
                return False
            return drag.move(_global_pos(event))
        if t == T.TouchCancel:
            self.drop_drag()
        elif t == T.TouchEnd or (t == T.MouseButtonRelease and
                                 event.button() == Qt.MouseButton.LeftButton):
            self._drag = None
            drag.release()
        return False

    def _arm(self, owner, pos, source):
        if owner.focus_hit(pos):
            self._drag = touch_adjust.begin_drag(
                owner, pos, lambda o=owner: _owner is o, source)

    def _touch_live(self):
        return self._drag is not None and self._drag.source == "touch"

    def drop_drag(self):
        if self._drag is not None:
            self._drag.cancel()
            self._drag = None

    def _wheel(self, owner, event):
        turn = getattr(owner, "wheel_turn", None)
        if not callable(turn) or not owner.focus_hit(_global_pos(event)):
            return False
        d = event.angleDelta()
        shift = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
        # Some platforms report Shift + wheel on the x axis; take whichever
        # axis moved. A horizontal wheel alone is the outer ring too.
        outer = shift or not d.y()
        delta = d.y() or d.x()
        if event.inverted():   # natural scrolling: step by the physical wheel
            delta = -delta
        if delta:
            acc = self._wheel_acc[outer]
            if (acc < 0) != (delta < 0):
                acc = 0        # reversing drops the unspent part-notch
            acc += delta
            steps = int(acc / WHEEL_NOTCH)
            self._wheel_acc[outer] = acc - steps * WHEEL_NOTCH
            if steps:
                turn(steps, outer)
        return True

    def _middle(self, owner, event, pressed):
        push = getattr(owner, "wheel_push", None)
        if not callable(push):
            return False
        if pressed:
            if not owner.focus_hit(_global_pos(event)):
                return False
            self._middle_down = True
            push(True)
            return True
        if not self._middle_down:
            return False
        self._middle_down = False
        push(False)
        return True


def _global_pos(event):
    try:
        return event.globalPosition()
    except AttributeError:  # pragma: no cover - older event types
        pts = event.points() if hasattr(event, "points") else []
        return pts[0].globalPosition() if pts else QPointF(-1, -1)


_owner = None
_filter = None


def owner():
    """The controller holding panel-wide focus, or None."""
    return _owner


def claim(controller):
    """``controller`` takes panel-wide focus; any other holder is released
    first (through its ``release_focus()``, which calls :func:`release`). The
    controller must provide ``release_focus()`` and
    ``focus_hit(global_pos) -> bool``; it may provide ``wheel_turn(steps,
    outer)`` and ``wheel_push(pressed)`` to take the mouse wheel and middle
    button over the focused value."""
    global _owner, _filter
    if _owner is not None and _owner is not controller:
        prev = _owner
        prev.release_focus()
        release(prev)  # in case its release_focus() did not
    _owner = controller
    app = QApplication.instance()
    if app is not None and _filter is None:
        _filter = _TouchAwayFilter()
        app.installEventFilter(_filter)


def release_owner(_arg=None):
    """The ``release focus`` HMI action (TESS7, AER-7035): the value holding
    the knob lets go of it, as a touch elsewhere on the glass makes it. A
    panel page that takes the knob for itself pulses it as it opens, so a
    turn there does not also turn a value here. No-op when nothing holds
    focus."""
    owner = _owner
    if owner is None:
        return
    owner.release_focus()
    release(owner)  # in case its release_focus() did not


def release(controller):
    """Clear the registry if ``controller`` holds focus (no-op otherwise).
    Called by the controller from its own ``release_focus()``; this never calls
    back into the controller."""
    global _owner, _filter
    if _owner is not controller:
        return
    _owner = None
    if _filter is not None:
        _filter.drop_drag()
        app = QApplication.instance()
        if app is not None:
            app.removeEventFilter(_filter)
        _filter = None
