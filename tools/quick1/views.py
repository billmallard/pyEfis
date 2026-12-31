#  SPDX-License-Identifier: GPL-2.0-or-later
"""QUICK1 (AER-9542, pyEfis#1180): Qt Quick views of two real instruments.

A spike, not shipped code. The instrument classes are the controllers and are
not changed: each is built by the screen builder from the YAML, binds its FIX
keys, takes ``apply_options`` and keeps every rule about what to show. A view
here reads a controller's state and sets the properties of its QML item
(``qml/Hsi.qml``, ``qml/Airspeed.qml``); Qt Quick's render thread draws it.

What a view may hold, and what it may not:

- geometry and appearance (where a tick goes, a sprite, a font size): view;
- any rule about WHAT to show (valid, failed, which colour for which source):
  read from the controller. Where the controller keeps such a rule inline in
  its paint method rather than in a method of its own, the view has to repeat
  it; each place is marked ``SPLIT:`` and listed in docs/perf/quick1/README.md
  as an extraction the migration owes the controller.

Static art that the controller already bakes (the HSI's rose and overlay) is
taken from the controller's own bake, so it is the same pixels. The airspeed
dial has no bake, so its face is ported here (view code), drawn once.
"""

import math
import os

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QFontMetricsF, QImage, QPainter, QPen

HERE = os.path.dirname(os.path.abspath(__file__))
QML_DIR = os.path.join(HERE, "qml")


def _name(c):
    """QML colour string for a QColor (alpha kept)."""
    c = QColor(c)
    return "#%02x%02x%02x%02x" % (c.alpha(), c.red(), c.green(), c.blue())


def _local(poly, angle_deg, cx, cy):
    """A controller polygon, drawn at ``angle_deg`` about (cx, cy), turned
    back to angle 0 and made relative to the centre: the view rotates it
    itself. Keeps the controller's own shape, not a copy of its formula."""
    a = -math.radians(angle_deg)
    ca, sa = math.cos(a), math.sin(a)
    out = []
    for i in range(poly.count()):
        p = poly.at(i)
        x, y = p.x() - cx, p.y() - cy
        out.append([x * ca - y * sa, x * sa + y * ca])
    return out


class _Images:
    """PNG files for the textures a view hands QML (file URLs)."""

    def __init__(self, tmp, key):
        self.dir = os.path.join(tmp, key)
        os.makedirs(self.dir, exist_ok=True)
        self.n = 0

    def save(self, img, stem):
        self.n += 1
        path = os.path.join(self.dir, "%s-%d.png" % (stem, self.n))
        img.save(path)
        return "file://" + path


class View:
    """One controller and its QML item. ``sync()`` runs on the GUI thread at the
    window's drain point (second.py: its polish pass), before the scene graph
    syncs: it sets only
    the properties whose value changed, and says whether any did."""

    def __init__(self, ctrl, item, images):
        self.ctrl = ctrl
        self.item = item
        self.images = images
        self._last = {}
        self.updates = 0

    def _set(self, props):
        changed = False
        for k, v in props.items():
            if self._last.get(k, _MISSING) != v:
                self._last[k] = v
                self.item.setProperty(k, v)
                changed = True
        return changed

    def sync(self):
        changed = self._set(self.state())
        if changed:
            self.updates += 1
        return changed


_MISSING = object()


# ---------------------------------------------------------------------------
# HSI
# ---------------------------------------------------------------------------
def hsi_readout_segments(h):
    """The top panel's three cells: (label, value text, label colour, value
    colour or None).

    SPLIT: this is HSI._draw_readouts' state-to-appearance block, repeated.
    The controller keeps it inline in the paint; the migration needs it as a
    controller method both views call."""
    from pyefis.instruments.hsi import _DEGRADED_GREY, _deg
    hdg = _deg(h._heading)
    crs = _deg(h._crs_display())
    sel = _deg(getattr(h, "_hdgBug", 0.0) or 0.0)
    white = QColor(h.fg_color)
    magcol, magval = white, None
    if h._HeadFail or h._HeadOld or "HEAD" in h._nonfinite:
        hdg, magcol, magval = "XXX", QColor(255, 0, 0), QColor(255, 0, 0)
    elif h._HeadBad:
        hdg, magcol = "", QColor(255, 150, 0)
    cyan = QColor(getattr(h, "heading_bug_color", "#00ffff"))
    if getattr(h, "_HdgBugFail", False) or getattr(h, "hdgbugdb", None) is None \
            or "HEADBUG" in h._nonfinite:
        sel = "---°"
    elif getattr(h, "_HdgBugOld", False) or getattr(h, "_HdgBugBad", False):
        cyan = QColor(_DEGRADED_GREY)
    return [("HDG", sel, cyan, None), ("MAG", hdg, magcol, magval),
            ("CRS", crs, h._course_pointer_color(), None)]


class HsiView(View):
    def __init__(self, ctrl, item, images):
        super().__init__(ctrl, item, images)
        self._scene = None
        self._chrome_key = None
        self._bug_angle = None

    # -- static: rebuilt when the controller rebuilds its scene (a resize) --
    def _bake(self):
        h = self.ctrl
        self._scene = h.scene
        fs = h.fontSize
        nsize = max(10, int(fs * getattr(h, "numeral_scale", 1.5)))
        rose = h._rose_image()                       # the controller's own bake
        props = {
            "w": float(h.width()), "h": float(h.height()),
            "cx": float(h.cx), "cy": float(h.cy), "r": float(h.r),
            "fs": float(fs), "tick": float(h.tickSize),
            "cdippw": float(h.cdippw), "gsipph": float(h.gsipph),
            "fg": _name(h.fg_color), "fontFamily": h.font_family,
            "roseSrc": self.images.save(rose, "rose"),
            "overlaySrc": self.images.save(h.overlay, "overlay"),
            "numeralSize": nsize,
            "numeralR": float(h.r - h.tickSize * 1.5 - nsize * 0.55),
            "labelCounts": [float(c) for c, _ in getattr(h, "_rose_labels", ())],
            "labelTexts": [t for _, t in getattr(h, "_rose_labels", ())],
            "cdiEnabled": bool(h.cdi_enabled), "gsiEnabled": bool(h.gsi_enabled),
            "needleWidth": float(max(2, int(getattr(h, "needle_width", 3)))),
            "trackColor": _name(h.track_color),
            "trendColor": _name(getattr(h, "turn_rate_color", "#ff00ff")),
            "trendR": float(h._turn_trend_rose_radius()),
            "trendMarks": [float(m) for m in h._turn_trend_marks()],
            "trendStd": float(h.STANDARD_RATE_DPS * h.TURN_TREND_SECONDS),
        }
        # Card sprites: the controller's polygons, turned back to angle 0.
        if h.hdg_bug_item is not None:
            props["bugPoly"] = _local(h._hdg_bug_polygon(), h._hdgBug, h.cx, h.cy)
        if h.track_item is not None:
            props["trackPoly"] = _local(h._track_diamond_polygon(), h._track, h.cx, h.cy)
        props.update(self._panel_geometry())
        props.update(self._flag_geometry())
        self._static = props
        self._chrome_key = None
        return props

    def _panel_geometry(self):
        """The top_panel layout's rects (HSI._draw_readouts), view geometry."""
        h = self.ctrl
        W, H = h.width(), h.height()
        g = getattr(h, "_gutter", 0.0) or (H * 0.16)
        ph = g * 0.76
        pw = h.fontSize * 12.5
        px = W / 2.0 - pw / 2.0
        py = (g - ph) / 2.0
        self._panel = (px, py, pw, ph)
        fs = h.fontSize
        return {"panelLayout": getattr(h, "readout_layout", "top_panel"),
                "px": px, "py": py, "pw": pw, "ph": ph,
                "labelPx": max(9, int(fs * 0.64)), "valuePx": max(12, int(fs * 1.18))}

    def _flag_geometry(self):
        """Box sizes of the red flags (HSI._draw_flag), from the same metrics."""
        h = self.ctrl
        f = QFont(h.font_family)
        f.setBold(True)
        f.setPixelSize(int(h.fontSize))
        fm = QFontMetricsF(f)
        pad = int(h.fontSize * 0.3)
        out = {"flagPx": int(h.fontSize), "flagPen": float(max(2, int(h.fontSize * 0.12)))}
        for name in ("HDG", "NAV", "GS"):
            out["flag%sW" % name] = float(fm.horizontalAdvance(name) + 2 * pad)
            out["flag%sH" % name] = float(fm.height() + 2 * pad)
        return out

    def _chrome(self):
        """The panel shell, the source and BRG tabs and the at-rest edit icons,
        painted by the controller's own methods into one texture. Rebuilt only
        when what it shows changes (a source change, a focus change)."""
        from pyefis.instruments import edit_focus, helpers
        h = self.ctrl
        if getattr(h, "readout_layout", "top_panel") != "top_panel":
            return None
        px, py, pw, ph = self._panel
        src = h._source_label() if getattr(h, "source_label_enabled", True) else ""
        key = (src, _name(h._source_color() or QColor(h.course_color)),
               h._bearing_tab_label() if any(h._bearing_selectable(n) for n in (1, 2)) else None,
               h._field_editable("hdg"), h._field_editable("crs"), h._edit_field,
               h._supplemental() if hasattr(h, "_supplemental") else None)
        if key == self._chrome_key:
            return None
        self._chrome_key = key
        dpr = 1.0
        img = QImage(h.width(), h.height(), QImage.Format.Format_ARGB32_Premultiplied)
        img.setDevicePixelRatio(dpr)
        img.fill(0)
        c = QPainter(img)
        c.setRenderHint(QPainter.RenderHint.Antialiasing)
        c.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        h._draw_source_tab(c, px, py, ph)
        h._draw_bearing_tab(c, px + pw, py, ph)
        rect = QRectF(px, py, pw, ph)
        pen, _brush = helpers.draw_readout_panel(
            c, rect, ph * helpers.READOUT_RADIUS_RATIO, QColor(h.fg_color),
            pen_width=h.fontSize * helpers.READOUT_PEN_RATIO)
        border = pen.color()
        c.setPen(QPen(border))
        from PyQt6.QtCore import QLineF
        for i in (1, 2):
            sx = px + pw * i / 3.0
            c.drawLine(QLineF(sx, py + ph * 0.14, sx, py + ph * 0.86))
        for field, i in (("hdg", 0), ("crs", 2)):
            if h._field_editable(field):
                cell = QRectF(px + pw * i / 3.0, py, pw / 3.0, ph)
                edit_focus.draw_edit_marks(c, edit_focus.inset_for_marks(cell),
                                           h._edit_field == field, bounds=cell)
        c.end()
        return self.images.save(img, "chrome")

    def state(self):
        h = self.ctrl
        p = {}
        if self._scene is not h.scene:
            p.update(self._bake())
        chrome = self._chrome()
        if chrome:
            p["chromeSrc"] = chrome
        hv = h._heading_valid()
        p["heading"] = float(h._heading)
        p["headingValid"] = hv
        bc = h._hdg_bug_color()
        # SPLIT: the bug's, the track diamond's, the course assembly's and the
        # GS diamond's visibility combine controller predicates inline in
        # HSI.paintEvent; repeated here.
        p["bugVisible"] = bool(h.hdg_bug_item is not None and hv and bc is not None)
        p["bug"] = float(getattr(h, "_hdgBug", 0.0) or 0.0)
        p["bugColor"] = _name(bc) if bc is not None else "#00000000"
        p["trackVisible"] = bool(h.track_item is not None and h.track_item.isVisible() and hv)
        p["track"] = float(h._track)
        tt = h._turn_trend_shown()
        p["trendShown"] = tt
        d, capped = h._turn_trend_deg() if tt else (0.0, False)
        p["trendDeg"] = float(d)
        p["trendCapped"] = bool(capped)
        cv = h._course_valid()
        p["courseValid"] = cv
        p["course"] = float(h._courseSelect)
        p["showCDI"] = bool(h._cdi_shown())
        p["cdi"] = float(h._courseDeviation)
        tf = int(round(h._tofrom)) if h._tofrom else 0
        p["tofrom"] = tf
        p["pointerColor"] = _name(h._course_pointer_color())
        p["gsExpected"] = bool(h._gs_expected())
        p["showGSI"] = bool(h._gs_expected() and not h._gs_flag_shown())
        p["gsi"] = float(h._glideSlopeIndicator)
        p["gsColor"] = _name(h._source_color() or QColor(h.needle_color))
        p["hdgFlag"] = bool(h._hdg_flag_shown())
        p["navFlag"] = bool(h._nav_flag_shown())
        p["gsFlag"] = bool(h._gs_flag_shown())
        segs = hsi_readout_segments(h)
        for i, (label, value, col, vcol) in enumerate(segs):
            p["l%d" % i] = label
            p["v%d" % i] = value
            p["lc%d" % i] = _name(col)
            p["vc%d" % i] = _name(vcol or QColor(h.fg_color))
        return p


# ---------------------------------------------------------------------------
# Airspeed dial
# ---------------------------------------------------------------------------
def _speed_angle(v):
    """Needle angle for a speed (Airspeed.paintEvent's scale). View geometry."""
    if v <= 30:
        return v * 0.83
    return (v - 30) * 2.5 + 25


class AirspeedView(View):
    """The dial's face is static per (size, V-speeds, colour), so it is one
    texture; the needle is a QML shape turned by a property. The face is a
    port of the face half of Airspeed.paintEvent (view code, drawn once)."""

    def __init__(self, ctrl, item, images):
        super().__init__(ctrl, item, images)
        self._face_key = None

    def _face(self, mark):
        a = self.ctrl
        w, h = a.width(), a.height()
        s = min(w, h)
        img = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(0)
        dial = QPainter(img)
        dial.setRenderHint(QPainter.RenderHint.Antialiasing)
        bg = QColor(a.bg_color)
        bg.setAlphaF(max(0.0, min(1.0, float(getattr(a, "bg_opacity", 100)) / 100.0)))
        dial.fillRect(0, 0, w, h, bg)
        f = QFont(a.font_family)
        f.setPixelSize(int(round(a.font_percent * s)))
        fm = QFontMetricsF(f)
        dialPen = QPen(mark)
        dialPen.setWidthF(s * 0.01)
        vnePen = QPen(QColor(Qt.GlobalColor.red)); vnePen.setWidthF(s * 0.025)
        vsoPen = QPen(QColor(Qt.GlobalColor.white)); vsoPen.setWidthF(s * 0.015)
        vnoPen = QPen(QColor(Qt.GlobalColor.green)); vnoPen.setWidthF(s * 0.015)
        yellowPen = QPen(QColor(Qt.GlobalColor.yellow)); yellowPen.setWidthF(s * 0.015)
        Vs0_angle = (-(((a.Vs0 - 30) * 2.5) + 26) + 90) * 16
        Vs_angle = (-(((a.Vs - 30) * 2.5) + 26) + 90) * 16
        Vfe_angle = (-(((a.Vfe - 30) * 2.5) + 25) + 90) * 16
        Vno_angle = (-(((a.Vno - 30) * 2.5) + 25) + 90) * 16
        Vne_angle = (-(((a.Vne - 30) * 2.5) + 25) + 90) * 16
        radius = int(round(min(w, h) * 0.45))
        diameter = radius * 2
        inner_offset = 3
        center_x, center_y = w / 2, h / 2
        dial_rect = QRectF(center_x - radius, center_y - radius, diameter, diameter)
        inner_rect = QRectF(center_x - radius + inner_offset, center_y - radius + inner_offset,
                            diameter - inner_offset * 3, diameter - inner_offset * 3)
        qr = lambda v: int(round(v))
        if a.draw_bands:
            dial.setPen(vnoPen)
            dial.drawArc(dial_rect, qr(Vs_angle), qr(-(Vs_angle - Vno_angle)))
            dial.setPen(vsoPen)
            dial.drawArc(inner_rect, qr(Vs0_angle), qr(-(Vs0_angle - Vfe_angle)))
            dial.setPen(yellowPen)
            dial.drawArc(dial_rect, qr(Vno_angle), qr(-(Vno_angle - Vne_angle)))
        dial.setPen(dialPen)
        dial.setFont(f)
        dial.translate(center_x, center_y)
        count = 0
        a_s = 0
        while count < 360:
            if count % 25 == 0 and a_s <= 140:
                dial.drawLine(0, -radius, 0, -(radius - 15))
                x = fm.horizontalAdvance(str(a_s)) / 2
                y = f.pixelSize()
                dial.drawText(qr(-x), qr(-(radius - 15 - y)), str(a_s))
                a_s += 10
                if count == 0:
                    a_s = 30
                    count = count + 19
                    dial.rotate(19)
            elif count % 12.5 == 0 and a_s <= 140:
                dial.drawLine(0, -radius, 0, -(radius - 10))
            if count == (-Vne_angle / 16) + 90:
                dial.setPen(vnePen)
                dial.drawLine(0, -radius, 0, -(radius - 15))
                dial.setPen(dialPen)
            dial.rotate(0.5)
            count += 0.5
        dial.end()
        return img, radius

    def state(self):
        from pyefis.instruments import helpers
        a = self.ctrl
        failed = helpers.tape_invalid(a.item)
        # SPLIT: Airspeed.paintEvent's quality rule (bad -> suspect amber),
        # inline in the paint; repeated here.
        if a.item.bad and not failed:
            mark = QColor(helpers.SUSPECT_TAPE_COLOR)
        else:
            mark = QColor(Qt.GlobalColor.white)
        p = {}
        key = (a.width(), a.height(), a.Vs, a.Vs0, a.Vfe, a.Vno, a.Vne, a.draw_bands,
               mark.name(), str(a.bg_color), getattr(a, "bg_opacity", 100))
        if key != self._face_key:
            self._face_key = key
            img, radius = self._face(mark)
            p.update({"w": float(a.width()), "h": float(a.height()),
                      "faceSrc": self.images.save(img, "face"), "radius": float(radius),
                      "fontFamily": a.font_family})
        p["failed"] = bool(failed)
        p["markColor"] = _name(mark)
        p["needle"] = float(_speed_angle(a._airspeed))
        return p


VIEWS = {"HSI": (HsiView, "Hsi.qml"), "Airspeed": (AirspeedView, "Airspeed.qml")}
