"""HorizontalBar against its described twin, op for op (INS9).

``record_horizontal_bar`` paints the shipped widget through a recording
QPainter; ``described_ops`` evaluates ``horizontal_bar_gauge.yaml`` on the
same key. ``summary`` reduces either side to what a pilot sees: the bar's
visible colour runs after overdraw, the indicator, and each text with its
colour. test_horizontal_bar_parity.py pins both sides per state, and
docs/instrument_description_parity.md lists the differences.
"""

from pathlib import Path

import yaml
from PyQt6.QtCore import QRectF
from PyQt6.QtGui import QPainter

HERE = Path(__file__).resolve().parent
DESCRIPTION = HERE / "horizontal_bar_gauge.yaml"
SPAN = (200, 100)


def _hex(c):
    return c.name().lower()


def record_horizontal_bar(widget):
    """Every drawRect and drawText of one paintEvent, in order."""
    import pyefis.instruments.gauges.horizontalBar as hb_module
    calls = []

    class Recording(QPainter):
        def drawRect(self, r):
            r = QRectF(r)
            calls.append(("rect", round(r.x(), 2), round(r.y(), 2),
                          round(r.width(), 2), round(r.height(), 2),
                          _hex(self.brush().color()), _hex(self.pen().color())))
            super().drawRect(r)

        def drawText(self, *args):
            text = next(a for a in args if isinstance(a, str))
            calls.append(("text", text, _hex(self.pen().color())))
            super().drawText(*args)

    original = hb_module.QPainter
    hb_module.QPainter = Recording
    try:
        widget.grab()
    finally:
        hb_module.QPainter = original
    return calls


def described_ops(state):
    from pyefis.instruments.described.evaluate import evaluate
    doc = yaml.safe_load(DESCRIPTION.read_text(encoding="utf-8"))
    return evaluate(doc, {}, {"value": state}, SPAN)["ops"]


def _runs(spans, y_lo, y_hi):
    """Visible colour along the bar after overdraw: ``[(x0, x1, colour)]``.
    ``spans`` are ``(x0, x1, top, bottom, colour)`` in paint order; only
    shapes covering the bar's middle row count."""
    mid = (y_lo + y_hi) / 2
    cover = []
    for x in range(0, 400):
        xc = x / 2 + 0.25
        colour = None
        for x0, x1, top, bottom, c in spans:
            if x0 <= xc < x1 and top <= mid <= bottom:
                colour = c
        cover.append((xc, colour))
    runs = []
    for xc, c in cover:
        if runs and runs[-1][2] == c:
            runs[-1][1] = xc + 0.25
        else:
            runs.append([xc - 0.25, xc + 0.25, c])
    return [tuple(r) for r in runs if r[2] is not None]


BAR_TOP, BAR_BOTTOM = 22.5, 60.0


def summary_widget(calls):
    rects = [c for c in calls if c[0] == "rect"]
    # The indicator is the one rect taller than the bar.
    bar = [(x, x + w, y, y + h, fill) for _, x, y, w, h, fill, _ in rects
           if h <= BAR_BOTTOM - BAR_TOP + 0.01]
    ind = [(round(x + w / 2, 2), fill) for _, x, y, w, h, fill, _ in rects
           if h > BAR_BOTTOM - BAR_TOP + 0.01]
    texts = [(t, c) for _, t, c in (c for c in calls if c[0] == "text")]
    return {"bar": _runs(bar, BAR_TOP, BAR_BOTTOM),
            "indicator": ind[0] if ind else None, "texts": texts}


def summary_described(ops):
    bar, ind, texts = [], None, []
    for op in ops:
        (kind, body), = op.items()
        if kind == "polygon" and body["from"] == "draw[0]":
            xs = [p[0] for p in body["points"]]
            ys = [p[1] for p in body["points"]]
            bar.append((min(xs), max(xs), min(ys), max(ys), body["fill"]))
        elif kind == "polygon":
            xs = [p[0] for p in body["points"]]
            ind = (round((min(xs) + max(xs)) / 2, 2), body.get("fill"))
        elif kind == "text":
            texts.append((body["text"], body["fill"]))
    return {"bar": _runs(bar, BAR_TOP, BAR_BOTTOM), "indicator": ind,
            "texts": texts}
