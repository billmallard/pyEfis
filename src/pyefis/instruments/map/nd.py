#  SPDX-License-Identifier: GPL-2.0-or-later
"""Navigation Display (ND) mode for the moving map (G11a/G11b, billmallard/pyEfis#134).

EXPANDED MAP: the transport-category ND idiom built to the spec posted on
#134 (issuecomment-5552767516) as amended by Bill's G11 rulings (2026-11-07):

- a compass arc centred on ownship, track-up, ownship at ``h * 0.82`` (the
  HSI arc's ``own_y``), the selected range reaching the arc;
- corner data blocks, only the fields the 737 material lists AND the bus
  carries (see ``top_left`` / ``top_right`` / ``bottom_left``);
- a screen-fixed vertical deviation scale at the right edge driven by
  ``GSI``/``GSV``, the HSI's own glideslope keys, so the HSI needle and this
  scale always agree on whether vertical guidance is present;
- no lateral deviation scale (ruling 1: neither the 737 nor Garmin AXIS
  puts one on the map);
- 737 colours on these new elements only (ruling 2): the map's own layers
  and ownship keep their palette.

G11c polish (Bill's review of #420): the corner blocks sit on dark backing
panels and the TRK box is filled, so map labels under them cannot overprint
them; the range-ring label the TRK box would cover is kept out
(``MapTransform.label_keep_out``); and on a portrait panel the arc uses the
height (see ``expanded_geometry``).

Not drawn, because nothing on the bus carries them: the bottom-left VOR1 /
FMC-source line, the bottom-centre RNP/ANP block, the bottom-right VOR2
block, the VNAV digital deviation readout (it is in feet; ``GSI`` is a
normalised deviation) and the RNP band.

CTR MAP (G11b): the same symbol set framed as a full compass rose with
ownship at the centre (the spec's section 5: "a closed compass rose instead
of an arc, no other confirmed differences"). The rose sits at the selected
range, as the EXPANDED arc does, so a feature on either is ``range_nm`` away.

The model functions read through ``read(key)`` -> ``(value, old, bad, fail)``
or None for a key the gateway does not define, so tests assert what is drawn
without scraping pixels (the ``nav_status`` pattern).
"""

import math
import time

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import (QBrush, QColor, QFont, QFontMetrics, QPainterPath,
                         QPen, QPolygonF)

import pyavtools.fix as fix
from pyefis.common import non_finite
from pyefis.common.heading import heading_digits

#: ``nd_mode`` values, in ``nd_mode_key`` index order. Append only: the index
#: is what a button writes.
ND_MODES = ("off", "expanded", "ctr")

#: ownship screen height in EXPANDED, as a fraction of the map height.
EXPANDED_OWN_Y_FRAC = 0.82
#: widest half-sector the compass arc draws (120 deg in all).
ARC_HALF_DEG = 60.0
#: ownship screen height in CTR MAP: the panel centre.
CTR_OWN_Y_FRAC = 0.5
#: narrowest: on a tall or narrow panel the radius grows with the height
#: until the sector reaches this, so the arc never thins to a sliver. G11a
#: held it at 40, which on the bench's 650x1000 panel ended the arc 40% down
#: with map beyond the selected range above it (G11c).
ARC_MIN_HALF_DEG = 20.0

# 737 ND colour code (#134 spec section 4), new ND elements only.
WHITE = QColor("#ffffff")      # status, scales
MAGENTA = QColor("#ff00ff")    # active / fly-to
CYAN = QColor("#00ffff")       # selected map options
RED = QColor("#ff0000")        # failed field, warning flag
GREY = QColor("#808080")       # bad / stale (the nav_status convention)
#: backing behind the corner blocks (G11c): dark enough that a waypoint label
#: under a block cannot be read through it, the map still faintly there.
PANEL = QColor(0, 0, 0, 200)
#: the TRK box is filled opaque, as the 737's is.
TRK_FILL = QColor(0, 0, 0)

FAIL_TEXT = "XXX"
BAD_TIME = "--:--"

#: FIX keys the ND reads beyond what the map already subscribes to.
ND_KEYS = ("GS", "TAS", "WINDDIR", "WINDSPD", "FPLSTATE", "FPLPHASE",
           "WPNAME", "WPDIS", "WPETE", "GSI", "GSV", "HEADBUG", "NAVSRC",
           "GPSSRC", "FPLVMODE", "FPLVFLGC")


def normalize_mode(mode):
    """``nd_mode`` as one of ND_MODES; anything unknown reads as ``off``."""
    mode = str(mode or "off").strip().lower()
    return mode if mode in ND_MODES else "off"


def font_px(w, h):
    """Data-block text size: the map's banner size (``_ui_metrics``)."""
    return max(11, int(min(w, h) * 0.035))


def status_chip_height(w):
    """Height of the map's top-left range chip (paintEvent), so the side
    blocks start below its row instead of under it."""
    return max(9, int(w * 0.03)) + 6


def corner_block_bottom(w, h):
    """Lowest y either top corner block can reach, backing included: the
    top-left block's two lines and wind arrow, or the top-right's three
    lines. Worst case, so the arc does not move when a field drops out."""
    fs = font_px(w, h)
    lh = fs * 1.3
    return (4.0 + status_chip_height(w) + 2.0
            + max(2 * lh + fs * 1.9, 3 * lh) + panel_pad(fs))


def panel_pad(fs):
    return fs * 0.3


def arc_reach(w, h):
    """How far either side of centre the arc may reach: inside the panel,
    and clear of the vertical deviation scale at the right edge."""
    fs = font_px(w, h)
    return max(1.0, min(0.96 * w / 2.0,
                        vdev_geometry(w, h)["x"] - fs - w / 2.0))


#: the widest line each top corner block can hold, for the arc's clearance:
#: the layout must not move when a value changes width.
TL_WORST = ("GS 999 TAS 999", "360°/199")
TR_WORST = ("WWWWW", "2359.9z", "99.9 NM", "9999 NM")


def block_widths(family, fs):
    """Worst-case widths of the top-left and top-right blocks' text, measured
    in *family*, or an em estimate when no family is given."""
    if family is None:
        return fs * 8.5, fs * 4.5
    fm = QFontMetrics(_font(family, fs))
    return (max(fm.horizontalAdvance(t) for t in TL_WORST),
            max(fm.horizontalAdvance(t) for t in TR_WORST))


def expanded_geometry(w, h, family=None):
    """EXPANDED screen geometry. ``own_y`` is the ownship anchor, ``r`` the
    compass-arc radius -- the selected range in px, so a feature on the arc
    is exactly ``range_nm`` away -- ``apex`` the arc's top, ``half`` the
    half-sector it spans, and the TRK box sits ``box_h`` tall over the apex
    with the lubber triangle in the ``fs * 0.5`` between them.

    The radius is the largest that keeps three things clear (G11c):
    the TRK box inside the top edge, the arc out of the top corner blocks
    (worst-case width, see ``block_widths``), and the sector at least
    ARC_MIN_HALF_DEG. On a landscape panel the first binds: the arc reaches
    up to just under the TRK box and spans ARC_HALF_DEG. On a portrait panel
    the second does: the arc uses the height and its sector narrows, so the
    selected range ends near the top rather than mid-screen. The TRK box
    follows the apex."""
    fs = font_px(w, h)
    own_y = h * EXPANDED_OWN_Y_FRAC
    box_h = fs * 1.5
    reach = arc_reach(w, h)
    r = own_y - (4.0 + box_h + fs * 0.5)
    # Corner blocks: over |x - cx| >= dx (the nearer block's inner edge,
    # plus clearance) the arc must stay below the blocks' bottom, d above
    # ownship. The arc is highest where it crosses dx, at sqrt(r^2 - dx^2)
    # above ownship, so r <= hypot(d, dx) -- unless the arc ends short of dx
    # (r * sin(60) < dx), which a radius up to dx / sin(60) still does.
    pad = panel_pad(fs)
    clear = fs * 0.3
    d = own_y - (corner_block_bottom(w, h) + clear)
    tl_w, tr_w = block_widths(family, fs)
    dx = w / 2.0 - (6.0 + max(tl_w, tr_w) + pad + clear)
    if dx < reach:
        r_blocks = math.hypot(d, max(0.0, dx))
        if dx > 0.0:
            r_blocks = max(r_blocks,
                           dx / math.sin(math.radians(ARC_HALF_DEG)))
        r = min(r, r_blocks)
    r = min(r, reach / math.sin(math.radians(ARC_MIN_HALF_DEG)))
    r = max(1.0, r)
    half = ARC_HALF_DEG if reach >= r else min(
        ARC_HALF_DEG, math.degrees(math.asin(reach / r)))
    return {"fs": fs, "own_y": own_y, "r": r, "apex": own_y - r,
            "box_h": box_h, "half": half}


def ctr_geometry(w, h):
    """CTR MAP screen geometry, the keys ``expanded_geometry`` returns, with
    ``half`` = 180 (the closed rose). The radius is the largest that keeps the
    TRK box and lubber over the rose's top inside the panel, the rose's
    bottom ``fs`` clear of the bottom edge, and its sides inside
    ``arc_reach``."""
    fs = font_px(w, h)
    own_y = h * CTR_OWN_Y_FRAC
    box_h = fs * 1.5
    r = min(own_y - (4.0 + box_h + fs * 0.5), h - own_y - fs,
            arc_reach(w, h))
    r = max(1.0, r)
    return {"fs": fs, "own_y": own_y, "r": r, "apex": own_y - r,
            "box_h": box_h, "half": 180.0}


def geometry(mode, w, h, family=None):
    """The geometry for an ``nd_mode`` that is on (``ctr`` or ``expanded``).
    *family* is the map font, which EXPANDED measures its corner blocks in."""
    if normalize_mode(mode) == "ctr":
        return ctr_geometry(w, h)
    return expanded_geometry(w, h, family)


def own_y_frac(mode):
    """Ownship screen height for an ``nd_mode`` that is on, as a fraction of
    the map height down from the top."""
    return CTR_OWN_Y_FRAC if normalize_mode(mode) == "ctr" \
        else EXPANDED_OWN_Y_FRAC


def trk_box(family, fs, box_h, track, osp_x, apex_y):
    """The TRK box rect and its runs ``[(text, px, width)]``. One function
    for paint and for the label keep-out, so the two cannot drift."""
    sp = QFontMetrics(_font(family, fs, bold=True)).horizontalAdvance(" ")
    runs = []
    for text, px in (("TRK", fs * 0.8), (_fmt_deg(track), fs * 1.05),
                     ("MAG", fs * 0.8)):
        tw = QFontMetrics(_font(family, px, bold=True)).horizontalAdvance(text)
        runs.append((text, px, tw))
    bw = sum(r[2] for r in runs) + sp * 4
    box = QRectF(osp_x - bw / 2.0, apex_y - fs * 0.5 - box_h, bw, box_h)
    return box, runs, sp


def keep_out(widget, x, own=None):
    """Rects the ND draws over, for MapTransform.label_keep_out: the TRK box
    and the lubber under it, where the full-range ring's top label lands
    (G11c). EXPANDED only: CTR MAP keeps the look accepted on #441. *own*
    is ownship ``(lat, lon)``, the widget's by default."""
    if not polished(widget):
        return ()
    g = expanded_geometry(float(x.w), float(x.h), x.font_family)
    lat, lon = own if own is not None else (widget._lat, widget._lon)
    osp = x.to_screen(lat, lon)
    apex_y = osp.y() - g["r"]
    box, _runs, _sp = trk_box(x.font_family, g["fs"], g["box_h"],
                              widget._track, osp.x(), apex_y)
    # Down through the lubber triangle and the arc's tick band at the apex:
    # a ring label anchored on the arc's top lands there.
    return (QRectF(box.left(), box.top(), box.width(),
                   apex_y + g["fs"] * 0.6 - box.top()),)


def polished(widget):
    """True when the G11c backing panels, filled TRK box and ring-label
    keep-out apply: EXPANDED as drawn (``view_nd_mode``). CTR MAP is drawn as
    accepted on #441."""
    return widget.view_nd_mode() == "expanded"


def vdev_geometry(w, h):
    """The vertical deviation scale: x of its centre line, y of its centre
    (zero deviation) and the px for full-scale deviation (``GSI`` = 1)."""
    fs = font_px(w, h)
    return {"x": w - fs * 1.5, "y0": h * 0.5, "half": h * 0.18,
            "fs": fs}


# --- model ---------------------------------------------------------------

def _fmt_int(v):
    return "%d" % int(round(v))


def _fmt_deg(v):
    return heading_digits(v)


def _field(read, key, fmt):
    """One numeric field as ``(text, colour)``, or None when the key is
    absent: fail -> red XXX, bad/old -> grey, otherwise white."""
    r = read(key)
    if r is None:
        return None
    value, old, bad, fail = r
    if fail:
        return (FAIL_TEXT, RED)
    try:
        text = fmt(float(value))
    except (TypeError, ValueError):
        return (FAIL_TEXT, RED)
    return (text, GREY if (old or bad) else WHITE)


def top_left(read):
    """GS / TAS on the first line, wind direction / speed on the second, and
    the wind arrow's from-direction (magnetic, as ``WINDDIR``) or None when
    either wind field is not good."""
    lines = []
    speeds = []
    for label, key in (("GS", "GS"), ("TAS", "TAS")):
        f = _field(read, key, _fmt_int)
        if f is not None:
            speeds += [(label, WHITE), f]
    if speeds:
        lines.append(speeds)
    wdir = _field(read, "WINDDIR", _fmt_deg)
    wspd = _field(read, "WINDSPD", _fmt_int)
    arrow = None
    if wdir is not None and wspd is not None:
        if FAIL_TEXT in (wdir[0], wspd[0]):
            lines.append([(FAIL_TEXT, RED)])
        elif GREY in (wdir[1], wspd[1]):
            lines.append([("%s°/%s" % (wdir[0], wspd[0]), GREY)])
        else:
            lines.append([("%s°/%s" % (wdir[0], wspd[0]), WHITE)])
            arrow = float(read("WINDDIR")[0])
    return lines, arrow


def eta_text(ete_s, now=None):
    """ETA as the 737 writes it, UTC ``HHMM.Mz`` (FP7: computed on the
    display as now + ``WPETE``; the bus carries no ETA)."""
    t = (time.time() if now is None else now) + float(ete_s)
    tm = time.gmtime(t)
    tenths = int((tm.tm_sec / 60.0) * 10.0)
    return "%02d%02d.%dz" % (tm.tm_hour, tm.tm_min, tenths)


def top_right(read, now=None):
    """Active waypoint block: ident (magenta), ETA, distance (white), per the
    engine's published rules on #134 (FP7, issuecomment-5985422727):

    - drawn only while ``FPLSTATE`` != 0 (no plan publishes 0 / 0.0 / "");
    - ``FPLPHASE`` VECTORS: ETA and distance blank (the engine writes 0);
      HEADING (a heading leg, MISSHDG1) as well: the engine flags them
      failed there because there is no path, not because position is lost
      (MISSHDG2);
    - ``fail`` on ``WPDIS``/``WPETE``: that field red XXX (position lost);
    - ``bad`` on ``WPDIS``: grey; ``bad`` on ``WPETE``: ETA ``--:--``;
    - ``old`` on ``WPDIS``/``WPETE``, ``old`` or ``bad`` on ``WPNAME``: that
      field grey; ``fail`` on ``WPNAME``: a red ``XXX`` ident (IFLAG8);
    - ``old`` or ``bad`` on ``FPLSTATE``: the whole block grey (a failed
      field keeps its red XXX);
    - ``fail`` on ``FPLSTATE``: no state is known, so the block is a red
      ``XXX`` alone (IFLAG8, billmallard/pyEfis#707);
    - ``fail`` on ``FPLPHASE``: not known to be VECTORS, so the distance and
      ETA follow their own keys.

    Returns a list of lines, each ``[(text, colour)]``; empty = no block."""
    st = read("FPLSTATE")
    if st is None or read("WPNAME") is None:
        return []
    if st[3]:
        return [[(FAIL_TEXT, RED)]]
    try:
        state = int(st[0] or 0)
    except (TypeError, ValueError):
        state = 0
    if state == 0:
        return []
    stale = bool(st[1] or st[2])
    wp = read("WPNAME")
    ident = wp[0].strip() if isinstance(wp[0], str) else ""
    if wp[3]:
        lines = [[(FAIL_TEXT, RED)]]
    else:
        lines = [[(ident, GREY if (wp[1] or wp[2]) else MAGENTA)]]
    ph = read("FPLPHASE")
    phase = (ph[0].strip() if ph is not None and not ph[3]
             and isinstance(ph[0], str) else "")
    if phase not in ("VECTORS", "HEADING"):
        ete = read("WPETE")
        if ete is not None:
            if ete[3]:
                lines.append([(FAIL_TEXT, RED)])
            elif ete[2]:
                lines.append([(BAD_TIME, GREY)])
            else:
                try:
                    lines.append([(eta_text(ete[0], now),
                                   GREY if ete[1] else WHITE)])
                except (TypeError, ValueError):
                    lines.append([(FAIL_TEXT, RED)])
        dis = _field(read, "WPDIS",
                     lambda v: ("%.1f" % v) if v < 100.0 else "%d" % round(v))
        if dis is not None:
            lines.append([dis] if dis[0] == FAIL_TEXT
                         else [dis, ("NM", dis[1])])
    if stale:
        lines = [[(t, c if c == RED else GREY) for t, c in line]
                 for line in lines]
    return lines


#: (map layer id, 737 option label) for the bottom-left option list. WXR
#: is the FIS-B radar layer (WXD4).
OPTION_LABELS = (("airports", "ARPT"), ("fixes", "WPT"), ("navaids", "STA"),
                 ("nexrad", "WXR"))


def bottom_left(enabled_layers):
    """The selected map options, one per line, cyan."""
    return [[(label, CYAN)] for lid, label in OPTION_LABELS
            if lid in enabled_layers]


def bottom_left_block(widget, h, lines_w, n, lh, pad):
    """``(backing rect, y of the first line)`` for the option list: at the
    bottom-left corner, or, while the map draws its LAYERS key there,
    stacked on the key with the map's own gap, so the key never covers a
    line (NDLYR1, billmallard/pyEfis#865)."""
    y = h - 6.0 - lh * n
    key_rect = getattr(widget, "layer_key_rect", None)
    key = key_rect() if key_rect is not None else None
    if key is not None:
        y = key.top() - widget._ui_metrics()[2] - pad - lh * n
    return QRectF(6.0 - pad, y - pad, lines_w + 2 * pad, lh * n + 2 * pad), y


def vdev(read):
    """The vertical deviation scale's state, or None when it is not drawn:
    no ``GSI`` key, or ``GSV`` published and < 0.5 (no glideslope/glidepath,
    e.g. a VOR). Follows the HSI's ``_gs_expected``/``_gs_flag_shown``: an
    absent ``GSV`` leaves the scale up on ``GSI``'s own quality (an older
    gateway); whenever the scale is up and ``GSI`` is old, bad or failed,
    the pointer is hidden and the red GS flag shows. The pointer never goes
    without the flag (Bill, 2026-11-08: no failure is shown only by taking
    a symbol away; pyEfis #489).

    The internal plan's vertical flag (``plan_vertical_flag``, VNAV3) keeps
    the scale up with ``GSV`` 0, flagged, as the HSI does.

    ``pointer`` is ``GSI`` clamped to the scale's +/-1 (pegged), or None."""
    gsi = read("GSI")
    if gsi is None:
        return None
    gsv = read("GSV")
    gsv_v = None
    plan_flag = plan_vertical_flag(read)
    # A NaN or inf GSV is a failed validity: the scale stays up, flagged,
    # as on the HSI (NANDISP1).
    gsv_nonfinite = gsv is not None and non_finite(gsv[0])
    if gsv is not None and not gsv_nonfinite:
        try:
            gsv_v = float(gsv[0])
        except (TypeError, ValueError):
            gsv_v = 0.0
        if gsv_v < 0.5 and not plan_flag:
            return None
    value, old, bad, fail = gsi
    flag = bool(old or bad or fail or gsv_nonfinite or plan_flag)
    pointer = None
    if not flag:
        try:
            pointer = max(-1.0, min(1.0, float(value)))
        except (TypeError, ValueError):
            pointer = None
    return {"pointer": pointer, "flag": flag}


def plan_vertical_flag(read):
    """True when ``GSI`` carries the internal plan's glidepath and the
    engine has flagged it (VNAV3): ``NAVSRC`` 2 (GPS), ``GPSSRC`` 0 or
    absent (the internal plan), ``FPLVMODE`` ``GP`` and ``FPLVFLGC``
    non-zero. The HSI's ``_plan_vertical_flag``; a key that is absent,
    failed or not a number reads as no flag."""
    def number(key):
        r = read(key)
        if r is None or r[3]:
            return None
        try:
            return int(round(float(r[0])))
        except (TypeError, ValueError):
            return None

    if number("NAVSRC") != 2:
        return False
    gpssrc = read("GPSSRC")
    if gpssrc is not None and number("GPSSRC") != 0:
        return False
    mode = read("FPLVMODE")
    if mode is None or not isinstance(mode[0], str) or mode[0].strip() != "GP":
        return False
    flag = number("FPLVFLGC")
    return flag is not None and flag != 0


#: the selected-heading bug's colour: the HSI's ``heading_bug_color``
#: default, so the bug reads the same on both instruments of a panel.
HDG_BUG = QColor("#00ffff")


def heading_bug(read):
    """The selected-heading bug as ``(bearing, colour)``, or None when it is
    not drawn. Follows the HSI's rule (HSI-FAIL-001, INS5): no ``HEADBUG``
    key or a failed one (NaN and inf read as failed) removes the bug, an
    old or bad one greys it. ``bearing`` is magnetic, as ``HEADBUG`` is."""
    r = read("HEADBUG")
    if r is None:
        return None
    value, old, bad, fail = r
    if fail:
        return None
    try:
        bearing = float(value) % 360.0
    except (TypeError, ValueError):
        return None
    return (bearing, GREY if (old or bad) else HDG_BUG)


def heading_bug_rel(bearing, up, half):
    """The bug's angle from the top of the screen, clockwise, in
    (-180, 180], or None when it is off an arc of ``half`` either side (the
    HSI arc view's rule: drawn in sector only). A closed rose always has it."""
    rel = (bearing - up) % 360.0
    if rel > 180.0:
        rel -= 360.0
    if half < 180.0 and abs(rel) > half:
        return None
    return rel


def heading_bug_polygon(c, r, rel, fs):
    """The notched bug on the outside of the circle of radius *r* round *c*,
    *rel* degrees clockwise from the top: its base on the circle, the notch
    open outward, wide enough to frame the lubber when the bug is under the
    TRK box."""
    w, hgt = fs * 0.9, fs * 0.5
    n = w * 0.55
    pts = [(-w, 0.0), (-w, hgt), (-n, hgt), (-n, hgt * 0.5),
           (n, hgt * 0.5), (n, hgt), (w, hgt), (w, 0.0)]
    a = math.radians(rel)
    sa, ca = math.sin(a), math.cos(a)
    # Local y runs outward from the circle at the top; rotate about c.
    return QPolygonF([QPointF(c.x() + px * ca + (r + py) * sa,
                              c.y() + px * sa - (r + py) * ca)
                      for px, py in pts])


def vdev_pointer_y(g, pointer):
    """Screen y of the pointer: up for positive ``GSI``, the HSI's sign
    (``gy = gy0 - GSI * range``), so the two instruments agree."""
    return g["y0"] - pointer * g["half"]


# --- widget glue ---------------------------------------------------------

class Reader:
    """``read(key)`` over the live FIX database, looking each key up once.
    A key the gateway does not define reads as None for the life of the
    widget (construct-never-raises). A key holding NaN or inf reads as
    failed (NANDISP1)."""

    def __init__(self):
        self._items = {}

    def __call__(self, key):
        if key not in self._items:
            try:
                self._items[key] = fix.db.get_item(key)
            except KeyError:
                self._items[key] = None
        item = self._items[key]
        if item is None:
            return None
        return (item.value, item.old, item.bad,
                item.fail or non_finite(item.value))


def enabled_layers(widget):
    """The ids of the layers the map draws: on, and not hidden by the
    declutter level (DCLTR1), so the option list names what is shown."""
    visible = getattr(widget, "layer_visible", lambda layer: layer.enabled)
    return {layer.id for layer in getattr(widget, "_layers", [])
            if visible(layer)}


def signature(widget, read):
    """Everything the ND draws from the bus, as a hashable tuple. The map's
    frame clock repaints only when its pose key changes; adding this keeps a
    moving GSI or a new waypoint from waiting for the aircraft to move."""
    tl, arrow = top_left(read)
    vd = vdev(read)
    bug = heading_bug(read)
    return (repr(tl), None if arrow is None else round(arrow),
            None if bug is None else (round(bug[0], 1), bug[1].name()),
            repr(top_right(read)), tuple(sorted(enabled_layers(widget))),
            None if vd is None else (
                None if vd["pointer"] is None else round(vd["pointer"], 3),
                vd["flag"]))


# --- painting ------------------------------------------------------------

def _font(family, px, bold=False):
    f = QFont(family)
    f.setPixelSize(max(1, int(px)))
    f.setBold(bold)
    return f


def _lines_width(fm, lines):
    space = fm.horizontalAdvance(" ")
    best = 0
    for line in lines:
        runs = [t for t, _ in line if t]
        best = max(best, sum(fm.horizontalAdvance(t) for t in runs)
                   + space * max(0, len(runs) - 1))
    return best


def _backing(p, rects, fs):
    """A dark panel behind a data block, so map labels under it do not
    overprint it (G11c). Several rects fill as one shape, so where they
    overlap the panel is not darker."""
    rad = fs * 0.25
    path = QPainterPath()
    for rect in rects:
        part = QPainterPath()
        part.addRoundedRect(rect, rad, rad)
        path = path.united(part)
    p.save()
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QBrush(PANEL))
    p.drawPath(path)
    p.restore()


def _draw_lines(p, lines, x, y, lh, align_right=False, right=None):
    """Draw ``lines`` of ``(text, colour)`` runs from ``(x, y)`` down, left
    aligned at x, or right aligned at ``right``."""
    fm = p.fontMetrics()
    space = fm.horizontalAdvance(" ")
    for line in lines:
        runs = [(t, c) for t, c in line if t]
        width = sum(fm.horizontalAdvance(t) for t, _ in runs) \
            + space * max(0, len(runs) - 1)
        cx = (right - width) if align_right else x
        for text, col in runs:
            p.setPen(QPen(col))
            p.drawText(QPointF(cx, y + fm.ascent()), text)
            cx += fm.horizontalAdvance(text) + space
        y += lh
    return y


def paint(widget, p, x, read, now=None, own=None):
    """Paint the ND overlay (EXPANDED arc or CTR rose) over the map layers
    and ownship. *x* is the frame's MapTransform, built with ``range_px`` =
    the compass radius; *own* is ownship ``(lat, lon)`` as the map under
    it was drawn, the widget's by default."""
    w, h = float(x.w), float(x.h)
    g = geometry(widget.view_nd_mode(), w, h, x.font_family)
    fs = g["fs"]
    family = x.font_family
    osp = x.to_screen(*(own if own is not None
                        else (widget._lat, widget._lon)))
    r = x.nm_to_px(x.range_nm)          # == g["r"]: range_px is the arc
    up = rose_up(widget, x)             # magnetic bearing at the top
    half = g["half"]
    lw = max(1.5, w * 0.003)

    p.save()
    p.setBrush(Qt.BrushStyle.NoBrush)

    # Compass arc (EXPANDED) or closed rose (CTR): the circle at the
    # selected range, 5 deg ticks, longer every 10, a numeral every 30 (tens
    # of degrees, 737 style).
    rect = QRectF(osp.x() - r, osp.y() - r, 2 * r, 2 * r)
    path = QPainterPath()
    path.arcMoveTo(rect, 90.0 + half)
    path.arcTo(rect, 90.0 + half, -2.0 * half)     # 360 deg in CTR
    tick = fs * 0.6
    numerals = []
    for b in tick_bearings(up, half):
        rel = math.radians(b - up)
        sx, sy = math.sin(rel), -math.cos(rel)
        tl = tick if b % 10 == 0 else tick * 0.5
        path.moveTo(osp.x() + r * sx, osp.y() + r * sy)
        path.lineTo(osp.x() + (r - tl) * sx, osp.y() + (r - tl) * sy)
        if b % 30 == 0:
            rr = r - tick - fs * 0.7
            numerals.append((osp.x() + rr * sx, osp.y() + rr * sy,
                             "%d" % ((b % 360) // 10)))
    pen = QPen(WHITE, lw)
    p.setPen(pen)
    p.drawPath(path)
    p.setFont(_font(family, fs))
    for nx, ny, label in numerals:
        p.drawText(QRectF(nx - fs * 1.5, ny - fs * 0.7, fs * 3, fs * 1.4),
                   Qt.AlignmentFlag.AlignCenter, label)

    # Selected-heading bug (NDHB1) outside the arc or rose, at HEADBUG
    # against the magnetic bearing at the top. Drawn before the TRK box,
    # which sits over the apex and covers the bug's top there.
    bug = heading_bug(read)
    rel = None if bug is None else heading_bug_rel(bug[0], up, half)
    if rel is not None:
        p.setPen(QPen(bug[1], 1.0))
        p.setBrush(QBrush(bug[1]))
        p.drawPolygon(heading_bug_polygon(osp, r, rel, fs))
        p.setBrush(Qt.BrushStyle.NoBrush)

    # TRK box at the top centre with the lubber triangle under it.
    # The box also greys on a degraded GS (NDTRK1); the lubber does not.
    col = GREY if widget._trk_box_stale() else WHITE
    lubber = GREY if widget._track_stale() else WHITE
    apex_y = osp.y() - r
    box, runs, sp = trk_box(family, fs, g["box_h"], widget._track, osp.x(),
                            apex_y)
    polish = polished(widget)
    p.setPen(QPen(col, lw))
    if polish:
        p.setBrush(QBrush(TRK_FILL))
    p.drawRect(box)
    p.setBrush(Qt.BrushStyle.NoBrush)
    tx = box.left() + sp
    for text, px, tw in runs:
        p.setFont(_font(family, px, bold=True))
        p.drawText(QRectF(tx, box.top(), tw, box.height()),
                   Qt.AlignmentFlag.AlignCenter, text)
        tx += tw + sp
    t = fs * 0.45
    p.setPen(QPen(lubber, lw))
    p.setBrush(QBrush(lubber))
    # North up (MAPORIENT2) the top of the rose is north, not the track: the
    # triangle moves round the rose to the track the TRK box reads, outside
    # it, pointing in.
    p.save()
    if widget.nd_north_up():
        p.translate(osp)
        p.rotate(widget._track - up)
        p.translate(-osp)
    p.drawPolygon(QPolygonF([QPointF(osp.x(), apex_y),
                             QPointF(osp.x() - t, apex_y - t),
                             QPointF(osp.x() + t, apex_y - t)]))
    p.restore()
    p.setBrush(Qt.BrushStyle.NoBrush)

    # Corner blocks, each on a backing panel. The top-left panel also backs
    # the map's range chip, which paintEvent draws over it afterwards.
    p.setFont(_font(family, fs))
    fm = p.fontMetrics()
    lh = fs * 1.3
    pad = panel_pad(fs)
    top = 4.0 + status_chip_height(w) + 2.0
    tl_lines, arrow = top_left(read)
    stale = widget._stale("LAT") or widget._stale("LONG")
    chip_w = QFontMetrics(_font(family, max(9, int(w * 0.03)))) \
        .horizontalAdvance(widget._status_chip_text(stale))
    tl_bottom = top + lh * len(tl_lines) + (fs * 1.9 if arrow is not None
                                            else 0.0)
    tl_w = max(_lines_width(fm, tl_lines),
               fs * 1.9 if arrow is not None else 0.0)
    # The chip row and the lines as one shape: the chip's font scales with
    # the width, not min(w, h), so on a landscape panel it is the wider one
    # and a single rect would reach out over the arc.
    if polish:
        _backing(p, [QRectF(6.0 - pad, 4.0 - pad * 0.5, chip_w + 2 * pad,
                            top - 4.0 + pad * 0.5),
                     QRectF(6.0 - pad, top - pad, tl_w + 2 * pad,
                            tl_bottom - top + 2 * pad)], fs)
    y = _draw_lines(p, tl_lines, 6.0, top, lh)
    if arrow is not None:
        _wind_arrow(p, QPointF(6.0 + fs, y + fs), fs * 0.9,
                    arrow + 180.0 - up, lw)
    tr = top_right(read, now)
    if tr and polish:
        tr_w = _lines_width(fm, tr)
        _backing(p, [QRectF(w - 6.0 - tr_w - pad, top - pad,
                            tr_w + 2 * pad, lh * len(tr) + 2 * pad)], fs)
    _draw_lines(p, tr, 0.0, top, lh, align_right=True, right=w - 6.0)
    bl = bottom_left(enabled_layers(widget))
    bl_rect, bl_y = bottom_left_block(widget, h, _lines_width(fm, bl),
                                      len(bl), lh, pad)
    if bl and polish:
        _backing(p, [bl_rect], fs)
    _draw_lines(p, bl, 6.0, bl_y, lh)

    _paint_vdev(p, vdev_geometry(w, h), vdev(read), family, lw)
    p.restore()


def rose_up(widget, x):
    """The magnetic bearing at the top of the screen, what the rose and the
    wind arrow (``WINDDIR`` is magnetic) are drawn against. The map turns by
    true track (``x.rot``), so the rose is labelled magnetic by ``MAGVAR``,
    the way a Garmin ND does, and the lubber reads the TRK box (P3g). North
    up (MAPORIENT2) ``x.rot`` is 0 and the top is true north, read magnetic
    the same way."""
    return math.degrees(x.rot) + widget.rose_variation()


def tick_bearings(up, half):
    """Bearings that get a tick: every multiple of 5 within ``half`` of the
    bearing at the top of the screen, ends included on an arc. A closed rose
    (``half`` >= 180) lists each bearing once, not both ends."""
    first = int(math.ceil((up - half) / 5.0)) * 5
    if half >= 180.0:
        return range(first, first + 360, 5)
    return range(first, int(math.floor(up + half)) + 1, 5)


def _wind_arrow(p, c, length, screen_deg, lw):
    """The wind arrow: points the way the wind blows, rotated into the
    track-up screen (``WINDDIR`` is where it blows FROM)."""
    p.save()
    p.translate(c)
    p.rotate(screen_deg)
    p.setPen(QPen(WHITE, lw))
    p.drawLine(QPointF(0, length), QPointF(0, -length))
    head = length * 0.4
    p.drawLine(QPointF(0, -length), QPointF(-head * 0.6, -length + head))
    p.drawLine(QPointF(0, -length), QPointF(head * 0.6, -length + head))
    p.restore()


def _paint_vdev(p, g, state, family, lw):
    if state is None:
        return
    x0, y0, half, fs = g["x"], g["y0"], g["half"], g["fs"]
    p.setPen(QPen(WHITE, lw))
    p.setBrush(Qt.BrushStyle.NoBrush)
    # Fixed scale: a long centre reference, short ticks at +/-0.5 and +/-1.
    p.drawLine(QPointF(x0 - fs * 0.6, y0), QPointF(x0 + fs * 0.6, y0))
    for d in (-1.0, -0.5, 0.5, 1.0):
        y = y0 - d * half
        p.drawLine(QPointF(x0 - fs * 0.3, y), QPointF(x0 + fs * 0.3, y))
    if state["pointer"] is not None:
        y = vdev_pointer_y(g, state["pointer"])
        ds = fs * 0.45
        p.setPen(QPen(MAGENTA, lw))
        p.drawPolygon(QPolygonF([QPointF(x0, y - ds), QPointF(x0 + ds, y),
                                 QPointF(x0, y + ds), QPointF(x0 - ds, y)]))
    if state["flag"]:
        f = _font(family, fs, bold=True)
        p.setFont(f)
        fm = p.fontMetrics()
        pad = fs * 0.3
        tw = fm.horizontalAdvance("GS")
        box = QRectF(x0 - tw / 2.0 - pad, y0 - fm.height() / 2.0 - pad,
                     tw + 2 * pad, fm.height() + 2 * pad)
        p.setBrush(QBrush(QColor(0, 0, 0)))
        p.setPen(QPen(RED, max(2.0, fs * 0.12)))
        p.drawRect(box)
        p.drawText(box, Qt.AlignmentFlag.AlignCenter, "GS")
