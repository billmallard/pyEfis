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
#
#  You should have received a copy of the GNU General Public License
#  along with this program; if not, write to the Free Software
#  Foundation, Inc., 59 Temple Place - Suite 330, Boston, MA 02111-1307, USA.

"""The widgets a described type builds (INS9).

``DescribedInstrument`` reads its inputs from the FIX database and, on every
paint, evaluates the description into a display list and paints it. It reads
keys and never writes one (B2). The art ops are drawn once into an image and
the image is drawn each paint (docs/instrument_art_spec.md section 8, INS14).

``InvalidInstrument`` is what a description that failed validation builds:
``INVALID INSTRUMENT`` in its span, never a partial drawing (spec section 4).
"""

import logging

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QImage, QPainter, QPen
from PyQt6.QtWidgets import QWidget

from pyefis.instruments.described import evaluate as ev
from pyefis.instruments.helpers.bugs import BugBinding
from pyefis.instruments.described import paint

log = logging.getLogger(__name__)

INVALID_TEXT = "INVALID INSTRUMENT"


class _ArtCache:
    """The art ops of one key, and the image they were drawn into.

    The key is what the art reads (section 8): the span in device pixels,
    the ``art.visible_if`` option and the font family. The description is
    compared by identity. A value, a flag, any other option and the theme are
    not in it, so none of them redraws the art (INSA-PAINT-001)."""

    def __init__(self, doc, key, ops):
        self.doc = doc
        self.key = key
        self.ops = ops          # a list, or the exception evaluating it raised
        self.image = None
        self.renders = 0        # images drawn under this key (tests read it)


class DescribedInstrument(QWidget):
    """One instance of a ``user.*`` type.

    The screen builder sets each option as an attribute; a declared option
    name is caught here and kept with the instance's options, so an option
    named like a QWidget method (``update``, ``show``) never replaces it."""

    _option_names = frozenset()

    def __init__(self, parent, doc, options=None, font_family=None,
                 theme=None):
        super().__init__(parent)
        self.doc = doc
        self.font_family = font_family or ev.DEFAULT_FONT
        self.theme = theme or {}
        decl = {o["name"]: o for o in doc.get("options") or []}
        self.options = {n: o.get("default") for n, o in decl.items()}
        self.options.update({k: v for k, v in (options or {}).items()
                             if k in decl})
        self._option_names = frozenset(decl)
        self.state = {}
        self._items = {}
        self._failed_paint = None
        self._art = None
        self.art_renders = 0    # art images drawn by this widget, all keys
        for problem in ev.instance_option_problems(doc, self.options):
            log.warning("%s: %s", doc["type"], problem)
        self._bind()

    def __setattr__(self, name, value):
        if name in getattr(self, "_option_names", ()):
            self.set_option(name, value)
            return
        super().__setattr__(name, value)

    def set_option(self, name, value):
        if self.options.get(name) == value:
            return
        self.options[name] = value
        decl = next(o for o in self.doc.get("options") or []
                    if o["name"] == name)
        if decl["kind"] == "fixkey":
            self._bind()
        self.update()

    # -- inputs ------------------------------------------------------------

    def _bind(self):
        self._unbind()
        for name, body in self.doc["inputs"].items():
            key = self.options.get(body["option"])
            # The shared subscription (INS6): value, flags and annunciate.
            # Construction never raises; a missing key leaves item None and
            # the input is drawn failed.
            binding = BugBinding(key, self, warn=False)
            if binding.item is None:
                log.warning("%s: FIX key %r for input %r is not in the "
                            "database; the input is shown failed",
                            self.doc["type"], key, name)
            else:
                binding.changed.connect(self._refresh)
                # Limits and a full report arrive on their own signals.
                binding.item.auxChanged.connect(self._refresh)
                binding.item.reportReceived.connect(self._refresh)
            self._items[name] = binding
        self._refresh()

    def _unbind(self):
        for binding in self._items.values():
            binding.unbind()
            if binding.item is not None:
                for sig in (binding.item.auxChanged,
                            binding.item.reportReceived):
                    try:
                        sig.disconnect(self._refresh)
                    except (TypeError, RuntimeError):
                        pass
        self._items = {}

    def _refresh(self, *args):
        state = {}
        for name, binding in self._items.items():
            item = binding.item
            if item is None:
                continue  # absent from state: the evaluator draws it failed
            aux = dict(item.aux or {})
            # The scale's aux.Min and aux.Max are the key's Min and Max aux
            # values, else its min and max, as AbstractGauge reads them.
            if aux.get("Min") is None:
                aux["Min"] = item.min
            if aux.get("Max") is None:
                aux["Max"] = item.max
            try:
                value = float(item.value)
            except (TypeError, ValueError):
                value = None
            state[name] = {"value": value, "old": bool(item.old),
                           "bad": bool(item.bad), "fail": bool(item.fail),
                           "annunciate": bool(item.annunciate), "aux": aux}
        self.state = state
        self.update()

    # -- drawing -----------------------------------------------------------

    def _art_key(self):
        art = self.doc.get("art") or {}
        switch = art.get("visible_if")
        return (self.width(), self.height(), self.devicePixelRatioF(),
                self.options.get(switch) if switch else None,
                self.font_family)

    def art_ops(self):
        """The art ops for the current key, evaluated once per key."""
        key = self._art_key()
        cache = self._art
        if cache is None or cache.doc is not self.doc or cache.key != key:
            try:
                ops = ev.evaluate_art(self.doc, self.options,
                                      (self.width(), self.height()),
                                      font_family=self.font_family)
            except Exception as exc:  # shown as the placeholder each paint
                ops = exc
            cache = self._art = _ArtCache(self.doc, key, ops)
        if isinstance(cache.ops, Exception):
            raise cache.ops
        return cache.ops

    def _art_image(self):
        """The art ops drawn into a transparent image at the span's device
        pixels, or None when there is no art. Drawn on the first paint after
        the key changes, by the same painter (B8: the same drawText)."""
        cache = self._art
        if not cache.ops:
            return None
        if cache.image is None:
            dpr = self.devicePixelRatioF()
            img = QImage(max(1, round(self.width() * dpr)),
                         max(1, round(self.height() * dpr)),
                         QImage.Format.Format_ARGB32_Premultiplied)
            img.setDevicePixelRatio(dpr)
            img.fill(Qt.GlobalColor.transparent)
            p = QPainter(img)
            try:
                paint.paint_ops(p, cache.ops)
            finally:
                p.end()
            cache.image = img
            cache.renders += 1
            self.art_renders += 1
        return cache.image

    def display_list(self):
        return ev.evaluate(self.doc, self.options, self.state,
                           (self.width(), self.height()),
                           font_family=self.font_family, theme=self.theme,
                           art=self.art_ops())

    def paintEvent(self, event):
        p = QPainter(self)
        try:
            self.paint_frame(p)
        finally:
            p.end()

    def paint_frame(self, p):
        """One frame on the active QPainter ``p``: the art image, then the
        live ops; or the placeholder, never a partial drawing."""
        try:
            dl = self.display_list()
            missing = paint.unsupported(dl)
            if missing:
                raise ValueError(f"this pyEfis cannot draw {missing} yet")
            image = self._art_image()
        except Exception as exc:  # never a partial drawing
            if self._failed_paint != str(exc):
                self._failed_paint = str(exc)
                log.error("%s: cannot draw (%s); showing %s",
                          self.doc["type"], exc, INVALID_TEXT)
            paint_invalid(p, self.width(), self.height(),
                          self.doc["type"], "B5" if isinstance(
                              exc, ev.EvaluationLimit) else "")
            return
        self._failed_paint = None
        if image is not None:
            p.drawImage(QPointF(0, 0), image)
        paint.paint_ops(p, dl["ops"][len(self._art.ops):])

    def closeEvent(self, event):
        self._unbind()
        super().closeEvent(event)


def paint_invalid(p, width, height, type_name="", rule=""):
    """``INVALID INSTRUMENT`` in the span, with the type and the rule under
    it: a configuration fault, drawn in neutral ink, not a flight cue."""
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    ink = QColor("#aaaaaa")
    p.setPen(QPen(ink, 1, Qt.PenStyle.DashLine))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRect(QRectF(0.5, 0.5, max(0, width - 1), max(0, height - 1)))
    p.setPen(ink)
    font = QFont(ev.DEFAULT_FONT)
    font.setPixelSize(max(6, min(int(height / 5), int(width / 11))))
    p.setFont(font)
    top = QRectF(0, 0, width, height / 2)
    p.drawText(top, int(Qt.AlignmentFlag.AlignHCenter
                        | Qt.AlignmentFlag.AlignBottom), INVALID_TEXT)
    detail = " ".join(x for x in (type_name, rule) if x)
    if detail:
        small = QFont(ev.DEFAULT_FONT)
        small.setPixelSize(max(6, int(font.pixelSize() * 0.6)))
        p.setFont(small)
        p.drawText(QRectF(0, height / 2, width, height / 2),
                   int(Qt.AlignmentFlag.AlignHCenter
                       | Qt.AlignmentFlag.AlignTop), detail)


class InvalidInstrument(QWidget):
    """The placeholder a refused description builds."""

    def __init__(self, parent, type_name, rule=""):
        super().__init__(parent)
        self.type_name = type_name
        self.rule = rule

    def paintEvent(self, event):
        p = QPainter(self)
        paint_invalid(p, self.width(), self.height(), self.type_name,
                      self.rule)
        p.end()
