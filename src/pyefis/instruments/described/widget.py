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
So are the static elements of ``draw`` and ``on_fail`` below and above the
value-bound run, under a key of everything they read but the value (INS20):
each frame evaluates and paints only the run.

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


class _StaticCache:
    """The static ops of ``draw`` and ``on_fail`` under one key: those below
    the value-bound run and those above it, and the images they were drawn
    into.

    The key is everything they read but the value (section 8): the span in
    device pixels, the instance options, the theme, the font family, and each
    input's limits, annunciate and quality (fail or old) state. The
    description is compared by identity."""

    def __init__(self, doc, key, under, over):
        self.doc = doc
        self.key = key
        self.under = under      # lists of ops, or the exception evaluating
        self.over = over        # them raised (both the same then)
        self.missing = None if isinstance(under, Exception) else \
            paint.unsupported({"ops": under + over})
        self.under_image = None
        self.over_image = None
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
        self._static = None
        self._runs = None       # (doc, (start, stop, count)) of ev.runs
        self.static_renders = 0  # static images drawn, all keys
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

    def _image(self, ops):
        """``ops`` drawn into a transparent image at the span's device pixels,
        by the same painter (B8: the same drawText)."""
        dpr = self.devicePixelRatioF()
        img = QImage(max(1, round(self.width() * dpr)),
                     max(1, round(self.height() * dpr)),
                     QImage.Format.Format_ARGB32_Premultiplied)
        img.setDevicePixelRatio(dpr)
        img.fill(Qt.GlobalColor.transparent)
        p = QPainter(img)
        try:
            paint.paint_ops(p, ops)
        finally:
            p.end()
        return img

    def _art_image(self):
        """The art ops' image, or None when there is no art. Drawn on the
        first paint after the key changes."""
        cache = self._art
        if not cache.ops:
            return None
        if cache.image is None:
            cache.image = self._image(cache.ops)
            cache.renders += 1
            self.art_renders += 1
        return cache.image

    def _run(self):
        """``(start, stop, count)`` of ``ev.runs``, once per description."""
        if self._runs is None or self._runs[0] is not self.doc:
            self._runs = (self.doc, ev.runs(self.doc))
        return self._runs[1]

    def _static_key(self):
        quality = []
        for name in self.doc["inputs"]:
            st = ev.input_state(self.state, name)
            quality.append((st["fail"] or st["old"], st["annunciate"],
                            tuple(sorted(st["aux"].items()))))
        return (self.width(), self.height(), self.devicePixelRatioF(),
                dict(self.options), dict(self.theme or {}), self.font_family,
                tuple(quality))

    def static_ops(self):
        """``(under, over)``: the static ops below and above the value-bound
        run for the current key, evaluated once per key."""
        key = self._static_key()
        cache = self._static
        if cache is None or cache.doc is not self.doc or cache.key != key:
            start, stop, count = self._run()
            try:
                under, over = (self._evaluate(range(a, b))["ops"]
                               for a, b in ((0, start), (stop, count)))
            except Exception as exc:  # shown as the placeholder each paint
                under = over = exc
            cache = self._static = _StaticCache(self.doc, key, under, over)
        if isinstance(cache.under, Exception):
            raise cache.under
        return cache.under, cache.over

    def _static_images(self):
        cache = self._static
        if cache.under_image is None and cache.over_image is None and (
                cache.under or cache.over):
            cache.under_image = self._image(cache.under) if cache.under \
                else None
            cache.over_image = self._image(cache.over) if cache.over \
                else None
            cache.renders += 1
            self.static_renders += 1
        return cache.under_image, cache.over_image

    def _evaluate(self, elements):
        return ev.evaluate(self.doc, self.options, self.state,
                           (self.width(), self.height()),
                           font_family=self.font_family, theme=self.theme,
                           elements=elements)

    def _layers(self):
        """``(display_list, art, under, live, over)``: this frame's list as
        its four parts in paint order. The art and the static parts come from
        their caches; only the value-bound run is evaluated. The whole list
        keeps the evaluator's bound on its ops."""
        art = self.art_ops()
        under, over = self.static_ops()
        start, stop, _count = self._run()
        dl = self._evaluate(range(start, stop))
        live = dl["ops"]
        if len(art) + len(under) + len(live) + len(over) > ev.MAX_OPS:
            raise ev.EvaluationLimit(f"more than {ev.MAX_OPS} display-list "
                                     f"ops")
        dl["ops"] = art + under + live + over
        return dl, art, under, live, over

    def display_list(self):
        """The whole display list, as ``ev.evaluate`` gives it."""
        return self._layers()[0]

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
            _dl, _art, _under, live, _over = self._layers()
            missing = self._static.missing or paint.unsupported(
                {"ops": self._art.ops + live})
            if missing:
                raise ValueError(f"this pyEfis cannot draw {missing} yet")
            image = self._art_image()
            under, over = self._static_images()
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
        for img in (image, under):
            if img is not None:
                p.drawImage(QPointF(0, 0), img)
        paint.paint_ops(p, live)
        if over is not None:
            p.drawImage(QPointF(0, 0), over)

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
