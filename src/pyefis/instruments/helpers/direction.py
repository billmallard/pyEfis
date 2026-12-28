"""Candidate house directions, for the direction boards only (AER-9284).

Board-only. This module and every call into it live on the
``aer-9284/direction-boards`` branch and are not meant to merge: they exist so
three candidate looks can be rendered on the real widgets for the project
owner to choose from. The chosen one comes back through the token work
(``briefs/ui_design_program.md`` layer 2), not through this switch.

``PYEFIS_DIRECTION`` picks one of ``DIRECTIONS``. Unset, or unknown, every
``get`` returns the caller's default, so every widget draws exactly as ``dev``
does.

What a direction may set: the theme-mutable tokens (``surface.*``, ``ink.*``,
``line.*``, ``accent``) and shape values (line weight, corner radius, readout
style, type). What it may not: ``nav.*``, ``state.*``, and every fail, old and
bad look. Those stay in the widget code and are never read from here.
"""

import os

#: The five theme decisions, plus the shape values they imply.
DIRECTIONS = {
    # A. Float: instruments float as translucent glass over the full-bleed
    # scene. One face, two weights. The current value is an inverted pill.
    # Almost no colour: white ink, and colour left for meaning.
    "float": {
        "label": "A. Float",
        "surface.base": "#000000",
        "surface.raised": "#0b1016",
        "ink.primary": "#ffffff",
        "ink.secondary": "#d3d9df",
        "ink.muted": "#8e98a2",
        "line.border": "#ffffff",
        "accent": "#ffffff",
        "font.family": "B612",
        "font.value_weight": "bold",
        "font.label_weight": "normal",
        "font.value_family": "B612",
        "tape.fill": "#0b1016",
        "tape.fill_alpha": 0.36,
        "tape.radius": 14.0,
        "tape.frame": None,
        "tape.ink_alpha": 0.95,
        "line.scale": 1.15,
        "readout.style": "pill",
        "readout.panel_radius_ratio": 0.32,
        "readout.fill": "#0b1016",
        "readout.fill_alpha": 0.55,
        "readout.radius_ratio": 0.5,
        "readout.border": None,
        "hsi.bg_opacity": 35,
        "hsi.tick_scale": 1.2,
        "gauge.face": "#0b1016",
        "gauge.card_radius": 14.0,
        "gauge.card_frame": None,
        "gauge.arc_scale": 0.55,
    },
    # B. Frame: solid, framed instruments with square corners and hairline
    # rules. The convention most glass pilots already read; cyan stays the
    # colour of what the pilot set and selected.
    "frame": {
        "label": "B. Frame",
        "surface.base": "#000000",
        "surface.raised": "#000000",
        "ink.primary": "#ffffff",
        "ink.secondary": "#b8bfc6",
        "ink.muted": "#7a838c",
        "line.border": "#66707a",
        "accent": "#00ffff",
        "font.family": "B612",
        "font.value_weight": "normal",
        "font.label_weight": "normal",
        "font.value_family": "B612",
        "tape.fill": "#000000",
        "tape.fill_alpha": 0.94,
        "tape.radius": 0.0,
        "tape.frame": "#66707a",
        "tape.ink_alpha": 1.0,
        "line.scale": 0.85,
        "readout.style": "box",
        "readout.panel_radius_ratio": 0.0,
        "readout.fill": "#000000",
        "readout.fill_alpha": 1.0,
        "readout.radius_ratio": 0.0,
        "readout.border": "#ffffff",
        "hsi.bg_opacity": 90,
        "hsi.tick_scale": 1.0,
        "gauge.face": "#000000",
        "gauge.card_radius": 0.0,
        "gauge.card_frame": "#3b434b",
        "gauge.arc_scale": 1.0,
    },
    # C. Slate: tinted plates in place of black, a warm ink, heavier rules and
    # fixed-width figures. An instrument-maker's feel that sits naturally
    # beside round dials.
    "slate": {
        "label": "C. Slate",
        "surface.base": "#101823",
        "surface.raised": "#1d2836",
        "ink.primary": "#f3ead2",
        "ink.secondary": "#c9bea3",
        "ink.muted": "#867f71",
        "line.border": "#3a4656",
        "accent": "#8db7ff",
        "font.family": "B612",
        "font.value_weight": "bold",
        "font.label_weight": "normal",
        "font.value_family": "B612 Mono",
        "tape.fill": "#1d2836",
        "tape.fill_alpha": 0.86,
        "tape.radius": 6.0,
        "tape.frame": "#46566a",
        "tape.ink_alpha": 1.0,
        "line.scale": 1.9,
        "readout.style": "plate",
        "readout.panel_radius_ratio": 0.12,
        "readout.fill": "#1d2836",
        "readout.fill_alpha": 0.96,
        "readout.radius_ratio": 0.12,
        "readout.border": "#f3ead2",
        "hsi.bg_opacity": 78,
        "hsi.tick_scale": 1.9,
        "gauge.face": "#1d2836",
        "gauge.card_radius": 6.0,
        "gauge.card_frame": "#46566a",
        "gauge.arc_scale": 0.9,
    },
}

#: Tokens a direction's theme block may carry. nav.* and state.* are absent on
#: purpose: color_tokens drops them anyway, and a board must not even try.
THEME_TOKENS = ("surface.base", "surface.raised", "ink.primary",
                "ink.secondary", "ink.muted", "line.border", "accent")

NAME = os.environ.get("PYEFIS_DIRECTION", "").strip().lower()
_ACTIVE = DIRECTIONS.get(NAME, {})
if not _ACTIVE:
    NAME = ""


def active():
    return bool(_ACTIVE)


def get(key, default=None):
    """The active direction's value for ``key``, else ``default``."""
    if key in _ACTIVE:
        return _ACTIVE[key]
    return default


def color(key, default):
    value = get(key, None)
    return default if value is None else value


def preferences():
    """A preferences dict whose theme block carries the direction's tokens,
    through the real theme path (color_tokens.theme_colors)."""
    if not _ACTIVE:
        return {}
    block = {t: _ACTIVE[t] for t in THEME_TOKENS if t in _ACTIVE}
    return {"style": {"direction": True},
            "styles": {"colors": {"direction": block}}}


def line(width):
    """A stroke width in the active direction's line weight."""
    return width * float(get("line.scale", 1.0))


def value_font(font, bold_default=False):
    """Make ``font`` (a QFont) the direction's value face, in place."""
    if not _ACTIVE:
        return font
    font.setFamily(get("font.value_family", font.family()))
    font.setBold(get("font.value_weight") == "bold" or bold_default)
    return font


def paint_card(painter, rect):
    """The gauge card a direction puts behind an engine gauge. Nothing today."""
    if not _ACTIVE:
        return
    from PyQt6.QtCore import QRectF, Qt
    from PyQt6.QtGui import QBrush, QColor, QPen
    r = QRectF(rect).adjusted(2, 2, -2, -2)
    frame = get("gauge.card_frame")
    painter.save()
    painter.setPen(QPen(QColor(frame), 1.0) if frame else Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(QColor(get("gauge.face", "#000000"))))
    radius = float(get("gauge.card_radius", 0.0))
    painter.drawRoundedRect(r, radius, radius)
    painter.restore()


_FONTS_DONE = False


def ensure_fonts():
    """Register the .ttf files in ``PYEFIS_DIRECTION_FONTS`` (B612 is not
    bundled yet: FONT1). Needs a QApplication; harmless to call twice."""
    global _FONTS_DONE
    if _FONTS_DONE or not _ACTIVE:
        return
    folder = os.environ.get("PYEFIS_DIRECTION_FONTS", "")
    if folder and os.path.isdir(folder):
        from PyQt6.QtGui import QFontDatabase
        for name in sorted(os.listdir(folder)):
            if name.lower().endswith(".ttf"):
                QFontDatabase.addApplicationFont(os.path.join(folder, name))
    _FONTS_DONE = True


def paint_tape_back(view):
    """The tape's surface, painted behind the scale (the scene's own flat
    rect is hidden when a direction is active). Nothing today."""
    if not _ACTIVE:
        return
    from PyQt6.QtCore import QRectF, Qt
    from PyQt6.QtGui import QBrush, QColor, QPainter
    p = QPainter(view.viewport())
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    fill = QColor(get("tape.fill", "#202020"))
    fill.setAlphaF(float(get("tape.fill_alpha", 0.3)))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QBrush(fill))
    radius = float(get("tape.radius", 0.0))
    p.drawRoundedRect(QRectF(view.viewport().rect()), radius, radius)
    p.end()


def paint_tape_frame(painter, rect):
    if not _ACTIVE or not get("tape.frame"):
        return
    from PyQt6.QtCore import QRectF, Qt
    from PyQt6.QtGui import QColor, QPen
    painter.save()
    painter.setPen(QPen(QColor(get("tape.frame")), 1.0))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    radius = float(get("tape.radius", 0.0))
    painter.drawRoundedRect(QRectF(rect).adjusted(0.5, 0.5, -0.5, -0.5),
                            radius, radius)
    painter.restore()
