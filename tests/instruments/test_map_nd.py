#  SPDX-License-Identifier: GPL-2.0-or-later
"""ND mode, EXPANDED MAP (G11a) and CTR MAP (G11b), billmallard/pyEfis#134.

Geometry is pinned closed-form against the spec: ownship at ``h * 0.82``
(the HSI arc's ``own_y``), the selected range reaching the compass arc,
track-up whatever ``orientation`` says, and the vertical deviation pointer
at ``y0 - GSI * half`` (the HSI's sign). The data blocks are asserted through
the model functions, which ``paint`` draws verbatim."""

import calendar
import math

import pytest
from PyQt6.QtGui import QImage

import pyefis.hmi.functions as functions
from pyefis.instruments import hsi
from pyefis.instruments import map as moving_map
from pyefis.instruments.map import nd
from pyefis.screens import screenbuilder_factory as factory

W, H = 800, 480

_DTYPES = {"GS": "float", "TAS": "float", "WINDDIR": "float",
           "WINDSPD": "float", "FPLSTATE": "int", "FPLPHASE": "str",
           "WPNAME": "str", "WPDIS": "float", "WPETE": "int",
           "GSI": "float", "GSV": "float", "MAPNDMODE": "int",
           "TRACKM": "float", "LAT": "float", "LONG": "float",
           "NAVSRC": "float", "GPSSRC": "int", "FPLVMODE": "str",
           "FPLVFLGC": "int"}


def _define(fix, key, value, **flags):
    dtype = _DTYPES[key]
    bounds = (None, None) if dtype == "str" else (-1e6, 1e6)
    fix.db.define_item(key, key, dtype, bounds[0], bounds[1], "", 0, "")
    fix.db.set_value(key, value)
    item = fix.db.get_item(key)
    item.old = item.bad = item.fail = False
    for k, v in flags.items():
        setattr(item, k, v)
    return item


def _reader(fix):
    """A fresh Reader: it caches lookups, and the fix fixture redefines keys."""
    return nd.Reader()


def _texts(lines):
    return [[t for t, _ in line] for line in lines]


def _map(qtbot, **opts):
    m = moving_map.MovingMap(None)
    qtbot.addWidget(m)
    m.resize(W, H)
    for k, v in opts.items():
        setattr(m, k, v)
    return m


# --- mode switch -----------------------------------------------------------

def test_default_is_off_and_registered(fix, qtbot):
    m = _map(qtbot)
    assert m.nd_mode == "off" and not m.nd_active()
    spec = factory.REGISTRY["moving_map"]
    props = {p.name: p for p in spec.properties}
    assert props["nd_mode"].default == "off"
    assert list(props["nd_mode"].enum) == list(nd.ND_MODES)
    assert props["nd_mode"].bindable.key_option == "nd_mode_key"
    assert props["nd_mode_key"].kind == "fixkey"


def test_unknown_mode_reads_as_off(fix, qtbot):
    m = _map(qtbot, nd_mode="plan")
    assert not m.nd_active()
    assert m.view_orientation() == m.orientation


def test_mode_follows_key(fix, qtbot):
    """The orientation_key precedent: the config default seeds the key, then
    the key drives the mode -- 1 = expanded, 0 = off, out of range clamps."""
    _define(fix, "MAPNDMODE", 0)
    m = _map(qtbot, nd_mode="expanded", nd_mode_key="MAPNDMODE")
    m.init_live_bindings(m._live_binding_specs())
    assert fix.db.get_item("MAPNDMODE").value == 1     # seeded from config
    fix.db.set_value("MAPNDMODE", 0)
    assert m.nd_mode == "off" and not m.nd_active()
    fix.db.set_value("MAPNDMODE", 1)
    assert m.nd_mode == "expanded" and m.nd_active()
    fix.db.set_value("MAPNDMODE", 9)
    assert m.nd_mode == nd.ND_MODES[-1]


def test_button_wrap_cycles_modes(fix, qtbot):
    """A button's 'change value wrap' on the key steps off -> expanded -> ctr
    -> off (key max = the highest mode, fix-gateway BRF38)."""
    fix.db.define_item("MAPNDMODE", "MAPNDMODE", "int", 0, len(nd.ND_MODES) - 1,
                       "", 0, "")
    fix.db.set_value("MAPNDMODE", 0)
    item = fix.db.get_item("MAPNDMODE")
    item.bad = item.fail = False
    m = _map(qtbot, nd_mode_key="MAPNDMODE")
    m.init_live_bindings(m._live_binding_specs())
    seen = []
    for _ in range(4):
        seen.append(m.nd_mode)
        functions.changeValueWrap("MAPNDMODE, 1, 3")
    assert seen == ["off", "expanded", "ctr", "off"]


def test_shipped_map_controls_screen_steps_the_nd_mode(fix, qtbot):
    """G11d (AER-5388): the shipped map-controls screen binds MAPNDMODE and
    its ND button steps it. The key is defined as fix-gateway's map.yaml
    ships it (int, 0..2, BRF38)."""
    from pathlib import Path

    import yaml

    import pyefis

    path = (Path(pyefis.__file__).parent / "config" / "screens"
            / "map-controls-test.yaml")
    instruments = yaml.safe_load(path.read_text())["MAP_CTL_TEST"]["instruments"]
    opts = next(i["options"] for i in instruments if i["type"] == "moving_map")
    # A button may name a stock file (config:) instead of carrying its own
    # options, as the DCLTR button does (DCLTR3).
    buttons = [yaml.safe_load((path.parents[1] / i["options"]["config"])
                              .read_text())
               if "config" in i["options"] else i["options"]
               for i in instruments if i["type"] == "button"]
    wraps = [a["change value wrap"] for b in buttons for c in b["conditions"]
             for a in c["actions"] if "change value wrap" in a]
    assert opts["nd_mode_key"] == "MAPNDMODE"
    # The ND button is the stock file since TESSND1, with an explicit span 3,
    # and skips the arc in north up since NDNUP1.
    nd_wrap = "MAPNDMODE, 1, 3, skip 1 while MAPORIENT 1"
    assert wraps.count(nd_wrap) == 1
    assert len({b["dbkey"] for b in buttons}) == len(buttons)

    fix.db.define_item("MAPNDMODE", "MAPNDMODE", "int", 0, 2, "index", 0, "")
    fix.db.set_value("MAPNDMODE", 0)
    fix.db.define_item("MAPORIENT", "MAPORIENT", "int", 0, 1, "index", 0, "")
    fix.db.set_value("MAPORIENT", 0)
    item = fix.db.get_item("MAPNDMODE")
    item.bad = item.fail = False
    m = _map(qtbot, nd_mode_key=opts["nd_mode_key"])
    m.init_live_bindings(m._live_binding_specs())
    seen = []
    for _ in range(4):
        seen.append(m.nd_mode)
        functions.changeValueWrap(nd_wrap)
    assert seen == ["off", "expanded", "ctr", "off"]


# --- geometry --------------------------------------------------------------

def test_off_transform_is_unchanged(qtbot):
    """Off: ownship_position anchors ownship and range reaches the top edge,
    exactly as before the ND existed."""
    m = _map(qtbot, ownship_position=30, orientation="north_up")
    m._track = m._track_true = 72.0
    x = m._transform()
    assert x.cy == pytest.approx(H * 0.7)
    assert x.range_px == pytest.approx(x.cy)
    assert x.nm_to_px(m.range_nm) == pytest.approx(x.cy)
    assert x.rot == 0.0


def test_expanded_anchor_range_and_track_up(qtbot):
    m = _map(qtbot, nd_mode="expanded", ownship_position=30,
             orientation="north_up")
    m._track = m._track_true = 72.0
    x = m._transform()
    g = nd.expanded_geometry(W, H)
    assert x.cy == pytest.approx(H * 0.82)               # HSI arc own_y
    assert g["own_y"] == pytest.approx(H * 0.82)
    # The selected range ends on the compass arc, below the TRK box.
    assert x.nm_to_px(m.range_nm) == pytest.approx(g["r"])
    assert x.cy - g["r"] == pytest.approx(g["apex"])
    # Landscape: the arc reaches up to just under the TRK box at the top.
    assert g["apex"] == pytest.approx(4.0 + g["box_h"] + g["fs"] * 0.5)
    assert g["half"] == nd.ARC_HALF_DEG
    # Track-up although orientation says north_up; the setting is kept.
    assert x.rot == pytest.approx(math.radians(72.0))
    assert m.orientation == "north_up"
    m.nd_mode = "off"
    assert m._transform().rot == 0.0


def test_ctr_anchor_range_and_track_up(qtbot):
    """CTR MAP: ownship at the panel centre, the selected range on the rose,
    track-up whatever orientation says."""
    m = _map(qtbot, nd_mode="ctr", ownship_position=30,
             orientation="north_up")
    m._track = m._track_true = 72.0
    x = m._transform()
    g = nd.ctr_geometry(W, H)
    assert m.nd_active()
    assert x.cy == pytest.approx(H * 0.5)
    assert x.cx == pytest.approx(W * 0.5)
    assert x.nm_to_px(m.range_nm) == pytest.approx(g["r"])
    assert g["half"] == 180.0
    # Landscape: the height binds -- the TRK box sits on the top edge.
    assert g["apex"] == pytest.approx(4.0 + g["box_h"] + g["fs"] * 0.5)
    assert x.rot == pytest.approx(math.radians(72.0))
    assert m.orientation == "north_up"
    assert x.cover_h == pytest.approx(H)
    m.nd_mode = "expanded"
    assert m._transform().cy == pytest.approx(H * 0.82)


@pytest.mark.parametrize("w,h", [(800, 480), (1024, 600), (650, 1000),
                                 (600, 600), (480, 800)])
def test_ctr_rose_fits_the_panel(w, h):
    """The whole rose and the TRK box over it stay inside the panel, and the
    rose's sides stay clear of the deviation scale, on landscape, square and
    portrait panels alike."""
    g = nd.ctr_geometry(w, h)
    v = nd.vdev_geometry(w, h)
    fs = g["fs"]
    assert g["own_y"] == pytest.approx(h * 0.5)
    assert g["apex"] - fs * 0.5 - g["box_h"] >= 4.0 - 1e-6
    assert g["own_y"] + g["r"] <= h - fs + 1e-6
    assert w / 2.0 + g["r"] <= min(0.96 * w, v["x"] - fs) + 1e-6
    assert w / 2.0 - g["r"] >= 0.0
    # The radius is the largest that meets those: one of them binds.
    assert min(g["apex"] - fs * 0.5 - g["box_h"] - 4.0,
               h - fs - g["own_y"] - g["r"],
               nd.arc_reach(w, h) - g["r"]) == pytest.approx(0.0, abs=1e-6)


def test_geometry_dispatches_on_mode():
    assert nd.geometry("ctr", W, H) == nd.ctr_geometry(W, H)
    assert nd.geometry("expanded", W, H) == nd.expanded_geometry(W, H)
    assert nd.own_y_frac("ctr") == 0.5
    assert nd.own_y_frac("expanded") == nd.EXPANDED_OWN_Y_FRAC


@pytest.mark.parametrize("up", [0.0, 72.0, 137.5, 359.0])
def test_closed_rose_ticks_every_bearing_once(up):
    ticks = list(nd.tick_bearings(up, 180.0))
    assert len(ticks) == 72
    assert sorted(b % 360 for b in ticks) == list(range(0, 360, 5))


def test_arc_ticks_include_both_ends():
    assert list(nd.tick_bearings(90.0, 60.0)) == list(range(30, 151, 5))


def test_expanded_pan_uses_the_nd_scale(qtbot):
    """pan_by converts px to metres with the same scale the transform uses,
    so a drag moves the map with the finger in ND mode too."""
    m = _map(qtbot, nd_mode="expanded")
    m._track = 0.0
    m.pan_by(0.0, 100.0)
    x = m._transform()
    expect_m = 100.0 * (m.range_nm * moving_map.NM_M) / x.range_px
    assert m._pan_n == pytest.approx(expect_m)


def test_layer_jobs_carry_the_scale(qtbot):
    """Terrain/roads rebuild their px/m from the job: it must be range_px,
    which is cy when the ND is off (byte-identical jobs to before)."""
    x = moving_map.MapTransform(34.0, -119.0, 10.0, 0.0, W, H, 0.18,
                                range_px=300.0)
    assert x._px_per_m == pytest.approx(300.0 / (10.0 * moving_map.NM_M))
    plain = moving_map.MapTransform(34.0, -119.0, 10.0, 0.0, W, H, 0.5)
    assert plain.range_px == plain.cy


@pytest.mark.parametrize("w,h", [(650, 1000), (600, 600), (480, 800)])
def test_tall_panel_keeps_the_sector_and_clears_the_scale(w, h):
    """A radius sized from the height would leave a sliver of arc running
    through the top corner blocks on a portrait panel: the radius shrinks
    instead, the sector stays >= ARC_MIN_HALF_DEG, and the arc's ends stay
    clear of the deviation scale and inside the panel."""
    g = nd.expanded_geometry(w, h)
    v = nd.vdev_geometry(w, h)
    assert nd.ARC_MIN_HALF_DEG - 1e-9 <= g["half"] <= nd.ARC_HALF_DEG
    end_x = w / 2.0 + g["r"] * math.sin(math.radians(g["half"]))
    assert end_x <= min(0.96 * w, v["x"] - g["fs"]) + 1e-6
    assert g["apex"] >= 4.0 + g["box_h"] + g["fs"] * 0.5 - 1e-6


def _arc_top_at(g, dx):
    """Screen y of the compass arc at |x - cx| = dx, or None past its ends."""
    if dx > g["r"] * math.sin(math.radians(g["half"])) + 1e-9:
        return None
    return g["own_y"] - math.sqrt(g["r"] ** 2 - dx ** 2)


@pytest.mark.parametrize("family", [None, "DejaVu Sans"])
@pytest.mark.parametrize("w,h", [(800, 480), (1024, 600), (650, 1000),
                                 (600, 600), (480, 800)])
def test_arc_stays_out_of_the_top_corner_blocks(w, h, family, qtbot):
    """G11c: wherever the arc runs under a top corner block's worst-case
    extent (its widest possible line, backing panel and clearance), it is
    below the block's bottom. G11a's first portrait cut ran the arc through
    both blocks; a height-sized radius with no block bound does it again."""
    g = nd.expanded_geometry(w, h, family)
    fs = g["fs"]
    tl_w, tr_w = nd.block_widths(family, fs)
    bottom = nd.corner_block_bottom(w, h)
    for bw in (tl_w, tr_w):
        inner = 6.0 + bw + nd.panel_pad(fs)
        y = _arc_top_at(g, w / 2.0 - inner)
        assert y is None or y >= bottom - 1e-6, (w, h, bw, y, bottom)


@pytest.mark.parametrize("w,h", [(650, 1000), (480, 800)])
def test_portrait_arc_uses_the_height(w, h):
    """G11c: on the bench's 650x1000 panel G11a ended the arc 40% down, with
    map beyond the selected range above it. The radius now grows with the
    height until the blocks bind: the arc's top is in the top sixth."""
    g = nd.expanded_geometry(w, h)
    assert g["apex"] <= h / 6.0
    # It grew past G11a's 40-degree radius, and the sector narrowed to pay.
    assert g["r"] > nd.arc_reach(w, h) / math.sin(math.radians(40.0))
    assert nd.ARC_MIN_HALF_DEG <= g["half"] < 40.0


def test_landscape_geometry_is_g11a_unchanged():
    """The 7-inch landscape panel keeps G11a's arc exactly: the TRK box at
    the top edge binds first, and the sector is the full +/-60."""
    g = nd.expanded_geometry(W, H, "DejaVu Sans")
    assert g["r"] == pytest.approx(H * 0.82 - (4.0 + g["box_h"]
                                               + g["fs"] * 0.5))
    assert g["half"] == nd.ARC_HALF_DEG


def _ring_layer(m):
    return next(lay for lay in m._layers if lay.id == "range_rings")


@pytest.mark.parametrize("w,h", [(W, H), (650, 1000)])
def test_trk_box_keeps_the_range_ring_label_out(fix, qtbot, w, h):
    """G11c: the full-range ring's top label lands on the lubber, just under
    the TRK box. In EXPANDED it is kept out; the half-range one is drawn."""
    m = _map(qtbot, nd_mode="expanded")
    m.resize(w, h)
    m._build_layers()
    m._track = m._track_true = 72.0
    x = m._transform()
    rings = _ring_layer(m)
    assert rings.label_angle == 0.0          # the default
    radii = dict(zip(rings.fractions, rings.ring_radii_px(x)))
    assert rings.label_kept_out(x, rings.label_rect(x, radii[1.0]))
    assert not rings.label_kept_out(x, rings.label_rect(x, radii[0.5]))
    # The keep-out is the TRK box the paint draws, down through the lubber.
    g = nd.expanded_geometry(float(w), float(h), x.font_family)
    box, _r, _s = nd.trk_box(x.font_family, g["fs"], g["box_h"], 72.0,
                             x.cx, x.cy - g["r"])
    (k,) = x.label_keep_out
    assert (k.left(), k.top(), k.width()) == pytest.approx(
        (box.left(), box.top(), box.width()))
    assert k.bottom() > x.cy - g["r"]
    # And paint honours it: a recording painter sees "5", never "10".
    from unittest.mock import MagicMock
    p = MagicMock()
    rings.paint(p, x)
    drawn = [c.args[-1] for c in p.drawText.call_args_list]
    assert drawn == ["5"]
    # Moved off the top by the option, it is drawn again.
    rings.label_angle = 300.0
    assert not rings.label_kept_out(x, rings.label_rect(x, radii[1.0]))
    p = MagicMock()
    rings.paint(p, x)
    assert [c.args[-1] for c in p.drawText.call_args_list] == ["5", "10"]


def test_no_keep_out_with_the_nd_off(fix, qtbot):
    m = _map(qtbot)
    m._build_layers()
    assert m._transform().label_keep_out == ()


def _render_nd(fix, qtbot, monkeypatch, panel=None):
    for key, value in (("GS", 112.0), ("TAS", 118.0), ("WINDDIR", 300.0),
                       ("WINDSPD", 14.0), ("FPLSTATE", 1),
                       ("FPLPHASE", "TERM"), ("WPNAME", "KSBA"),
                       ("WPDIS", 8.4), ("WPETE", 270)):
        _define(fix, key, value)
    if panel is not None:
        monkeypatch.setattr(nd, "PANEL", panel)
        monkeypatch.setattr(nd, "TRK_FILL", panel)
    m = _map(qtbot, nd_mode="expanded", layer_terrain=False,
             layer_roads=False, layer_rivers=False, layer_range_rings=False)
    m._build_layers()
    m._lat, m._lon = 34.38, -120.0
    m._track = m._track_true = 72.0
    img = QImage(W, H, QImage.Format.Format_ARGB32)
    img.fill(0)
    m.render(img)
    return m, img


def test_blocks_and_trk_box_sit_on_backing(fix, qtbot, monkeypatch):
    """G11c: each corner block has a dark panel under it and the TRK box is
    filled, so a map label under them cannot overprint them. Sampled in the
    panels' padding (no text there) against the same frame with the fills
    made transparent, which shows the bare map background."""
    from PyQt6.QtGui import QColor
    m, img = _render_nd(fix, qtbot, monkeypatch)
    _m, bare = _render_nd(fix, qtbot, monkeypatch, panel=QColor(0, 0, 0, 0))
    g = nd.expanded_geometry(W, H, m.font_family)
    fs = g["fs"]
    lh = fs * 1.3
    top = 4.0 + nd.status_chip_height(W) + 2.0
    x = m._transform()
    box, _r, _s = nd.trk_box(m.font_family, fs, g["box_h"], 72.0, x.cx,
                             x.cy - g["r"])
    probes = {
        "top-left": (2, top + lh * 0.5),
        # right of the wind arrow, below the wind line: only the lines'
        # rect covers it (the chip's rect ends above ``top``)
        "top-left lines": (6.0 + fs * 2.0 + 2, top + lh * 2 + fs * 1.5),
        "top-right": (W - 3, top + lh * 0.5),
        "bottom-left": (2, H - 6.0 - lh * 1.5),
        "TRK box": (box.left() + 4, box.top() + 4),
    }
    for name, (px, py) in probes.items():
        c = img.pixelColor(int(px), int(py))
        b = bare.pixelColor(int(px), int(py))
        assert b.lightness() > 0, name           # the probe sees the map
        assert c.lightness() < b.lightness(), name
    tb = img.pixelColor(int(box.left() + 4), int(box.top() + 4))
    assert (tb.red(), tb.green(), tb.blue()) == (0, 0, 0)


def _window_entry(x, cover_h):
    from pyefis.instruments.map.layers.terrain import TerrainLayer
    n, mpp, _c, _la, _lo = TerrainLayer()._window(
        (None, x.lat0, x.lon0, x.range_nm, x.w, cover_h, x.range_px))
    return (QImage(n, n, QImage.Format.Format_ARGB32), None,
            (x.lat0, x.lon0, mpp))


@pytest.mark.parametrize("track", [0.0, 45.0, 72.0, 135.0])
def test_terrain_window_covers_the_panel_with_ownship_low(fix, qtbot, track):
    """With ownship at 82% down, the far top corners are farther from the
    window centre than half the panel diagonal: the terrain/roads window is
    sized from cover_h so it still reaches them. Sized from h (as before),
    it leaves a corner bare on the bench's portrait panel."""
    from pyefis.instruments.map.layers import window_covers_viewport
    m = _map(qtbot, nd_mode="expanded")
    m.resize(650, 1000)
    m._track = m._track_true = track
    x = m._transform()
    assert x.cover_h == pytest.approx(2 * 0.82 * 1000)
    assert window_covers_viewport(x, _window_entry(x, x.cover_h))
    if track == 45.0:
        assert not window_covers_viewport(x, _window_entry(x, x.h))


def test_cover_h_is_h_at_the_default_anchor(fix, qtbot):
    x = _map(qtbot)._transform()
    assert x.cover_h == pytest.approx(H)


# --- vertical deviation scale ---------------------------------------------

def _absent(_key):
    """A gateway that defines none of the keys."""
    return None


def test_vdev_absent_without_gsi():
    assert nd.vdev(_absent) is None


def test_vdev_pointer_sign_and_peg(fix):
    _define(fix, "GSI", 0.42)
    _define(fix, "GSV", 1.0)
    g = nd.vdev_geometry(W, H)
    st = nd.vdev(_reader(fix))
    assert st == {"pointer": pytest.approx(0.42), "flag": False}
    # Up for positive GSI, the HSI's gy = gy0 - GSI * range.
    assert nd.vdev_pointer_y(g, st["pointer"]) == pytest.approx(
        H * 0.5 - 0.42 * H * 0.18)
    assert g["x"] > W * 0.9                 # screen-fixed, right edge
    fix.db.set_value("GSI", -3.0)
    assert nd.vdev(_reader(fix))["pointer"] == -1.0     # pegged


def test_vdev_hidden_when_gsv_says_no_glidepath(fix):
    _define(fix, "GSI", 0.2)
    _define(fix, "GSV", 0.0)
    assert nd.vdev(_reader(fix)) is None


def test_vdev_without_gsv_key_follows_gsi_quality(fix):
    """An older gateway publishes no GSV: the scale shows on GSI's own
    quality, as the HSI does, and a bad GSI raises the GS flag there too
    (pyEfis #489)."""
    _define(fix, "GSI", 0.2)
    assert nd.vdev(_reader(fix)) == {"pointer": pytest.approx(0.2),
                                     "flag": False}
    fix.db.get_item("GSI").bad = True
    assert nd.vdev(_reader(fix)) == {"pointer": None, "flag": True}


@pytest.mark.parametrize("gsv", [None, 1.0], ids=["gsv-absent", "gsv-1"])
@pytest.mark.parametrize("flag", ["old", "bad", "fail"])
def test_vdev_quality(fix, flag, gsv):
    """Every reason the pointer is removed raises the GS flag, with or
    without GSV, stale GSI included (pyEfis #489)."""
    _define(fix, "GSI", 0.2, **{flag: True})
    if gsv is not None:
        _define(fix, "GSV", gsv)
    assert nd.vdev(_reader(fix)) == {"pointer": None, "flag": True}


class _HsiGs:
    """The HSI's own GS rule, borrowed unbound, over plain attributes."""
    _gs_expected = hsi.HSI._gs_expected
    _gs_flag_shown = hsi.HSI._gs_flag_shown
    _plan_vertical_flag = hsi.HSI._plan_vertical_flag
    _navsrc_index = hsi.HSI._navsrc_index

    def __init__(self, gsv, old, bad, fail, navsrc=None, gpssrc=None,
                 vmode=None, vflgc=None):
        self.gsi_enabled = True
        self._navsrc, self._gpssrc = navsrc, gpssrc
        self._fplvmode, self._fplvflgc = vmode, vflgc
        # A NaN GSV is kept out of _gsv and marked, as HSI.setGsv does.
        self._nonfinite = {"GSV"} if gsv is not None and gsv != gsv else set()
        self._gsv = None if self._nonfinite else gsv
        self._GsiOld, self._GsiBad, self._GsiFail = old, bad, fail


@pytest.mark.parametrize("gsv", [None, 0.0, 1.0, float("nan")])
@pytest.mark.parametrize("old,bad,fail", [
    (o, b, f) for o in (False, True) for b in (False, True)
    for f in (False, True)])
def test_vdev_matches_the_hsi_gs_rule(fix, gsv, old, bad, fail):
    """The ND's scale and GS flag agree with the HSI's in every GSV and
    GSI quality combination, and the pointer never goes without the
    flag."""
    _define(fix, "GSI", 0.2, old=old, bad=bad, fail=fail)
    if gsv is not None:
        _define(fix, "GSV", gsv)
    ref = _HsiGs(gsv, old, bad, fail)
    st = nd.vdev(_reader(fix))
    assert (st is not None) == ref._gs_expected()
    if st is not None:
        assert st["flag"] == ref._gs_flag_shown()
        assert (st["pointer"] is None) == st["flag"]


# -- the internal plan's vertical flag (VNAV3, billmallard/pyEfis#619) -------
# (NAVSRC, GPSSRC, FPLVMODE, FPLVFLGC); None leaves the key undefined.
_PLAN_CASES = [
    (2.0, 0, "GP", 4, True),        # GPS, internal plan, glidepath, flagged
    (2.0, None, "GP", 1, True),     # no GPSSRC: the internal plan
    (2.0, 0, "GP", 0, False),       # no flag cause: no glidepath shown
    (2.0, 1, "GP", 4, False),       # the external navigator is selected
    (0.0, 0, "GP", 4, False),       # NAV1 is selected
    (2.0, 0, "VPATH", 1, False),    # an en-route path never reaches GSI
    (2.0, 0, "", 1, False),
    (2.0, 0, None, 4, False),       # an older gateway
    (2.0, 0, "GP", None, False),
]


def _plan_keys(fix, navsrc, gpssrc, vmode, vflgc):
    for key, value in (("NAVSRC", navsrc), ("GPSSRC", gpssrc),
                       ("FPLVMODE", vmode), ("FPLVFLGC", vflgc)):
        if value is not None:
            _define(fix, key, value)


@pytest.mark.parametrize("navsrc,gpssrc,vmode,vflgc,flagged", _PLAN_CASES)
def test_vdev_flags_the_plans_held_glidepath(fix, navsrc, gpssrc, vmode,
                                             vflgc, flagged):
    """A held level with a vertical flag: the engine writes FPLGSV 0, so
    GSV reads 0, yet the scale stays up with the GS flag rather than
    vanishing as if the approach had no glidepath. Only on the source the
    gateway routes FPLGSI through."""
    _define(fix, "GSI", 0.0)
    _define(fix, "GSV", 0.0)
    _plan_keys(fix, navsrc, gpssrc, vmode, vflgc)
    st = nd.vdev(_reader(fix))
    if flagged:
        assert st == {"pointer": None, "flag": True}
    else:
        assert st is None
    ref = _HsiGs(0.0, False, False, False, navsrc, gpssrc, vmode, vflgc)
    assert ref._gs_expected() == flagged and ref._gs_flag_shown() == flagged


def test_vdev_a_valid_glidepath_is_unchanged_by_the_plan_keys(fix):
    _define(fix, "GSI", 0.3)
    _define(fix, "GSV", 1.0)
    _plan_keys(fix, 2.0, 0, "GP", 0)
    assert nd.vdev(_reader(fix)) == {"pointer": pytest.approx(0.3),
                                     "flag": False}


def test_vdev_paints_the_pointer_where_the_model_says(fix, qtbot):
    """Paint a frame and find the magenta diamond on the scale's line."""
    _define(fix, "GSI", 0.5)
    _define(fix, "GSV", 1.0)
    m = _map(qtbot, nd_mode="expanded", layer_terrain=False,
             layer_roads=False, layer_rivers=False, layer_range_rings=False,
             layer_airports=False, layer_navaids=False)
    # Build the layers up front: a first paint otherwise schedules the
    # live-binding init on a timer that can outlive the widget.
    m._build_layers()
    img = QImage(W, H, QImage.Format.Format_ARGB32)
    img.fill(0)
    m.render(img)
    g = nd.vdev_geometry(W, H)
    x0 = int(round(g["x"]))
    rows = [y for y in range(H)
            if (lambda c: c.red() > 200 and c.blue() > 200
                and c.green() < 80)(img.pixelColor(x0, y))]
    assert rows, "no magenta pointer on the scale"
    centre = (min(rows) + max(rows)) / 2.0
    assert centre == pytest.approx(nd.vdev_pointer_y(g, 0.5), abs=1.5)


def test_vdev_paints_the_gs_flag_on_a_stale_gsi_without_gsv(fix, qtbot):
    """The case pyEfis #489 found silent: an older gateway (no GSV) and a
    stale GSI. Paint a frame: the red GS box sits on the scale's centre and
    no magenta pointer is left on the scale."""
    _define(fix, "GSI", 0.5, old=True)
    m = _map(qtbot, nd_mode="expanded", layer_terrain=False,
             layer_roads=False, layer_rivers=False, layer_range_rings=False,
             layer_airports=False, layer_navaids=False)
    m._build_layers()
    img = QImage(W, H, QImage.Format.Format_ARGB32)
    img.fill(0)
    m.render(img)
    g = nd.vdev_geometry(W, H)
    x0, y0, half = int(round(g["x"])), g["y0"], g["half"]
    column = [img.pixelColor(x0, y)
              for y in range(int(y0 - half), int(y0 + half) + 1)]
    assert any(c.red() > 200 and c.green() < 60 and c.blue() < 60
               for c in column), "no red GS flag on the scale"
    assert not any(c.red() > 200 and c.blue() > 200 and c.green() < 80
                   for c in column), "pointer still drawn under the flag"


# --- data blocks -----------------------------------------------------------

def test_top_left_speeds_and_wind(fix):
    _define(fix, "GS", 132.4)
    _define(fix, "TAS", 128.0)
    _define(fix, "WINDDIR", 0.2)
    _define(fix, "WINDSPD", 14.0)
    lines, arrow = nd.top_left(_reader(fix))
    assert _texts(lines) == [["GS", "132", "TAS", "128"], ["360°/14"]]
    assert lines[0][1][1] == nd.WHITE
    assert arrow == pytest.approx(0.2)


def test_top_left_wind_quality(fix):
    _define(fix, "WINDDIR", 300.0, old=True)
    _define(fix, "WINDSPD", 14.0)
    lines, arrow = nd.top_left(_reader(fix))
    assert lines[-1] == [("300°/14", nd.GREY)] and arrow is None
    fix.db.get_item("WINDSPD").fail = True
    lines, arrow = nd.top_left(_reader(fix))
    assert lines[-1] == [(nd.FAIL_TEXT, nd.RED)] and arrow is None


def test_top_left_empty_on_a_gateway_without_the_keys():
    assert nd.top_left(_absent) == ([], None)
    assert nd.top_right(_absent) == []


def _plan(fix, **extra):
    vals = dict(FPLSTATE=1, FPLPHASE="TERM", WPNAME="RZS", WPDIS=23.46,
                WPETE=640)
    vals.update(extra)
    for k, v in vals.items():
        _define(fix, k, v)


NOW = calendar.timegm((2026, 11, 8, 7, 10, 30, 0, 0, 0))


def test_top_right_active_waypoint(fix):
    _plan(fix)
    lines = nd.top_right(_reader(fix), now=NOW)
    # 07:10:30 + 640 s = 07:21:10 -> 0721.1z
    assert _texts(lines) == [["RZS"], ["0721.1z"], ["23.5", "NM"]]
    assert lines[0][0][1] == nd.MAGENTA
    assert lines[1][0][1] == nd.WHITE and lines[2][0][1] == nd.WHITE


def test_top_right_hidden_with_no_plan(fix):
    _plan(fix, FPLSTATE=0, WPNAME="", WPDIS=0.0, WPETE=0)
    assert nd.top_right(_reader(fix), now=NOW) == []


def test_top_right_vectors_blanks_distance_and_eta(fix):
    _plan(fix, FPLPHASE="VECTORS", WPDIS=0.0, WPETE=0)
    assert _texts(nd.top_right(_reader(fix), now=NOW)) == [["RZS"]]


def test_top_right_heading_leg_blanks_the_failed_distance_and_eta(fix):
    # MISSHDG1 flags them failed on a heading leg: no path, not lost position.
    _plan(fix, FPLPHASE="HEADING", WPNAME="")
    fix.db.get_item("WPDIS").fail = True
    fix.db.get_item("WPETE").fail = True
    assert _texts(nd.top_right(_reader(fix), now=NOW)) == [[""]]


def test_top_right_position_lost(fix):
    """Engine lost LAT/LONG: blank ident (no flag) + failed distance/time."""
    _plan(fix, WPNAME="")
    fix.db.get_item("WPDIS").fail = True
    fix.db.get_item("WPETE").fail = True
    lines = nd.top_right(_reader(fix), now=NOW)
    assert _texts(lines) == [[""], [nd.FAIL_TEXT], [nd.FAIL_TEXT]]
    assert lines[1][0][1] == nd.RED


def test_top_right_slow_and_integrity(fix):
    _plan(fix)
    fix.db.get_item("WPETE").bad = True       # GS < 30 kt
    fix.db.get_item("WPDIS").bad = True       # integrity gate not met
    lines = nd.top_right(_reader(fix), now=NOW)
    assert lines[1] == [(nd.BAD_TIME, nd.GREY)]
    assert lines[2] == [("23.5", nd.GREY), ("NM", nd.GREY)]


def test_top_right_stale_engine_greys_the_block(fix):
    _plan(fix)
    fix.db.get_item("FPLSTATE").old = True
    lines = nd.top_right(_reader(fix), now=NOW)
    assert all(c == nd.GREY for line in lines for _, c in line)


def test_bottom_left_lists_enabled_options(qtbot):
    assert _texts(nd.bottom_left({"airports", "navaids", "terrain"})) == \
        [["ARPT"], ["STA"]]
    assert all(c == nd.CYAN for line in nd.bottom_left({"fixes"})
               for _, c in line)


#: (layer id, option) in list order; the first n are on in a run.
_OPTIONS = (("airports", "ARPT"), ("fixes", "WPT"), ("navaids", "STA"),
            ("nexrad", "WXR"))


def _paint_bottom_left(qtbot, monkeypatch, w, h, n, **opts):
    """Paint the ND with the first *n* options on and return ``(map,
    backing rect, y of the first line)`` for the option list, as painted."""
    events = []
    real_backing, real_lines = nd._backing, nd._draw_lines
    monkeypatch.setattr(nd, "_backing", lambda p, rects, fs: (
        events.append(("backing", list(rects))), real_backing(p, rects, fs)))
    monkeypatch.setattr(nd, "_draw_lines", lambda p, lines, x, y, lh, **kw: (
        events.append(("lines", _texts(lines), y)),
        real_lines(p, lines, x, y, lh, **kw))[1])
    m = moving_map.MovingMap(None)
    qtbot.addWidget(m)
    m.resize(w, h)
    m.nd_mode = "expanded"
    for k, v in opts.items():
        setattr(m, k, v)
    for i, (lid, _label) in enumerate(_OPTIONS):
        setattr(m, "layer_" + lid, i < n)
    for lid in ("terrain", "roads", "rivers", "range_rings"):
        setattr(m, "layer_" + lid, False)
    m._build_layers()
    m._lat, m._lon = 34.38, -120.0
    img = QImage(w, h, QImage.Format.Format_ARGB32)
    m.render(img)
    want = [[label] for _lid, label in _OPTIONS[:n]]
    i, = [i for i, e in enumerate(events)
          if e[0] == "lines" and e[1] == want]
    assert events[i - 1][0] == "backing"
    rect, = events[i - 1][1]
    return m, rect, events[i][2]


@pytest.mark.parametrize("w,h", [(800, 272), (W, H), (600, 1024)])
@pytest.mark.parametrize("n", [1, 2, 3, 4])
def test_option_list_stacks_on_the_layers_key(fix, qtbot, monkeypatch, w, h, n):
    """NDLYR1 (billmallard/pyEfis#865): with the LAYERS key drawn, the
    option list and its backing sit above the key with the map's gap, on a
    short and a tall map, however many options are on."""
    m, rect, y = _paint_bottom_left(qtbot, monkeypatch, w, h, n,
                                    layer_panel=True)
    key = m.layer_key_rect()
    assert key is not None
    assert not rect.intersects(key)
    gap = m._ui_metrics()[2]
    assert rect.bottom() == pytest.approx(key.top() - gap)
    assert rect.top() < y                       # the lines are on the panel
    assert rect.top() > 0


@pytest.mark.parametrize("w,h", [(800, 272), (W, H), (600, 1024)])
@pytest.mark.parametrize("n", [1, 4])
@pytest.mark.parametrize("why", ["off", "banner"])
def test_option_list_unmoved_without_the_key(fix, qtbot, monkeypatch, w,
                                             h, n, why):
    """No key drawn (``layer_panel`` off, or hidden under a pointer banner):
    the list sits where it did before NDLYR1, at ``h - 6`` up."""
    opts = {"layer_panel": why == "banner"}
    if why == "banner":
        opts["_pointer"] = {"lat": 34.38, "lon": -120.0, "objects": [],
                            "target": None, "choosing": False,
                            "elev_ft": None}
    m, rect, y = _paint_bottom_left(qtbot, monkeypatch, w, h, n, **opts)
    assert m.layer_key_rect() is None
    g = nd.expanded_geometry(w, h, m.font_family)
    lh, pad = g["fs"] * 1.3, nd.panel_pad(g["fs"])
    assert y == h - 6.0 - lh * n
    assert (rect.left(), rect.top(), rect.height()) == (
        6.0 - pad, h - 6.0 - lh * n - pad, lh * n + 2 * pad)


# --- frame clock and paint -------------------------------------------------

def test_frame_clock_repaints_on_nd_data_only_while_on(fix, qtbot):
    _define(fix, "GSI", 0.1)
    _define(fix, "GSV", 1.0)
    m = _map(qtbot, nd_mode="expanded")
    # _frame_tick no-ops while hidden; fake visibility and stub update()
    # rather than show() it, so no real paint runs (test_map_frame_clock).
    m.isVisible = lambda: True
    m.update = lambda: None
    m._frame_tick()
    seen = (m._frame_last_pose, m._frame_last_overlay)
    fix.db.set_value("GSI", 0.6)
    m._frame_tick()
    assert (m._frame_last_pose, m._frame_last_overlay) != seen
    m.nd_mode = "off"
    m._frame_tick()
    seen = (m._frame_last_pose, m._frame_last_overlay)
    fix.db.set_value("GSI", -0.6)
    m._frame_tick()
    assert (m._frame_last_pose, m._frame_last_overlay) == seen


def test_frame_clock_repaints_on_expanded_to_ctr(fix, qtbot):
    """EXPANDED -> CTR from the key changes the anchor and the compass, but
    neither the orientation nor the data blocks: the pose must carry the
    mode or the switch waits for the aircraft to move."""
    m = _map(qtbot, nd_mode="expanded")
    m.isVisible = lambda: True
    m.update = lambda: None
    m._frame_tick()
    pose = m._frame_last_pose
    m.nd_mode = "ctr"
    m._frame_tick()
    assert m._frame_last_pose != pose


def _white_rows(img, x0, y_from, y_to):
    return [y for y in range(max(0, y_from), min(img.height(), y_to))
            if (lambda c: min(c.red(), c.green(), c.blue()) > 200)(
                img.pixelColor(x0, y))]


@pytest.mark.parametrize("mode", ["expanded", "ctr"])
def test_compass_below_ownship_only_in_ctr(fix, qtbot, mode):
    """Paint a frame: the CTR rose closes below ownship at the selected
    range; the EXPANDED arc draws nothing there."""
    m = _map(qtbot, nd_mode=mode, layer_terrain=False, layer_roads=False,
             layer_rivers=False, layer_range_rings=False,
             layer_airports=False, layer_navaids=False)
    m._track = 0.0
    m._build_layers()
    img = QImage(W, H, QImage.Format.Format_ARGB32)
    img.fill(0)
    m.render(img)
    g = nd.geometry(mode, W, H)
    bottom = int(round(g["own_y"] + g["r"]))
    rows = _white_rows(img, W // 2, bottom - 3, bottom + 4)
    if mode == "ctr":
        assert rows, "no rose at the selected range below ownship"
    else:
        assert rows == []


def test_paint_off_draws_no_nd(fix, qtbot, monkeypatch):
    # Count calls, never keep the args: holding paintEvent's QPainter past
    # render() lets it be destroyed after its device, at monkeypatch undo --
    # a segfault in teardown (CI run 42459264291).
    calls = []
    monkeypatch.setattr(nd, "paint", lambda *a, **k: calls.append(None))
    m = _map(qtbot, layer_terrain=False, layer_roads=False,
             layer_rivers=False)
    m._build_layers()
    img = QImage(W, H, QImage.Format.Format_ARGB32)
    m.render(img)
    assert calls == []
    m.nd_mode = "expanded"
    m.render(img)
    assert len(calls) == 1
    m.nd_mode = "ctr"
    m.render(img)
    assert len(calls) == 2


# --- P3g: the map turns by true track, the rose reads magnetic --------------

_DTYPES.update({"TRACK": "float", "MAGVAR": "float"})


def _var_map(fix, qtbot, **opts):
    """TRACK 034 true, MAGVAR -12 (east, MAG = TRUE + VAR): TRACKM 022, the
    P3b bench case (pyEfis#445)."""
    _define(fix, "TRACK", 34.0)
    _define(fix, "TRACKM", 22.0)
    _define(fix, "MAGVAR", -12.0)
    return _map(qtbot, **opts)


@pytest.mark.parametrize("nd_mode", ["off", "expanded", "ctr"])
def test_track_up_turns_by_true_track(fix, qtbot, nd_mode):
    """The layers project true lat/lon about true north, so the bearing at
    the top of the screen is TRACK, not TRACKM, and the nose points up."""
    m = _var_map(fix, qtbot, orientation="track_up", nd_mode=nd_mode)
    x = m._transform()
    assert math.degrees(x.rot) == pytest.approx(34.0)
    assert m.ownship_screen_deg(x) == pytest.approx(0.0)


def test_north_up_ownship_points_along_true_track(fix, qtbot):
    m = _var_map(fix, qtbot, orientation="north_up")
    x = m._transform()
    assert x.rot == 0.0
    assert m.ownship_screen_deg(x) == pytest.approx(34.0)
    # Under a manual rotation the nose still lands on the true track.
    m.rotate_by(10.0)
    x = m._transform()
    assert m.ownship_screen_deg(x) == pytest.approx(24.0)


def test_track_follows_the_live_track_key(fix, qtbot):
    m = _var_map(fix, qtbot, orientation="track_up")
    fix.db.set_value("TRACK", 100.0)
    fix.db.set_value("TRACKM", 88.0)
    x = m._transform()
    assert math.degrees(x.rot) == pytest.approx(100.0)
    assert m._track == pytest.approx(88.0)          # the TRK box reads mag


@pytest.mark.parametrize("nd_mode", ["expanded", "ctr"])
def test_rose_reads_magnetic_under_the_lubber(fix, qtbot, nd_mode):
    m = _var_map(fix, qtbot, nd_mode=nd_mode)
    x = m._transform()
    assert nd.rose_up(m, x) == pytest.approx(22.0)   # == TRACKM, the box


def _drawn_numerals(m, monkeypatch):
    """``(label, centre x)`` for the rose numerals the ND paints, recorded
    without keeping the painter (see test_paint_off_draws_no_nd)."""
    from PyQt6.QtGui import QPainter
    seen = []
    real = QPainter.drawText

    def spy(self, *args):
        if len(args) == 3 and hasattr(args[0], "center") \
                and isinstance(args[2], str) and args[2].isdigit():
            seen.append((args[2], args[0].center().x(), args[0].center().y()))
        return real(self, *args)

    monkeypatch.setattr(QPainter, "drawText", spy)
    img = QImage(W, H, QImage.Format.Format_ARGB32)
    img.fill(0)
    m.render(img)
    monkeypatch.undo()
    return seen


def test_rose_numerals_painted_magnetic(fix, qtbot, monkeypatch):
    """With TRACKM 022 at the top, the 030 numeral ("3") sits 8 deg right of
    the lubber. Labelled true (034 at the top) it would sit 4 deg left."""
    m = _var_map(fix, qtbot, nd_mode="expanded", layer_terrain=False,
                 layer_roads=False, layer_rivers=False,
                 layer_range_rings=False, layer_airports=False,
                 layer_navaids=False)
    m._build_layers()
    x = m._transform()
    osp = x.to_screen(m._lat, m._lon)
    threes = [(cx, cy) for label, cx, cy in _drawn_numerals(m, monkeypatch)
              if label == "3"]
    assert len(threes) == 1
    cx, cy = threes[0]
    rel = math.degrees(math.atan2(cx - osp.x(), osp.y() - cy))
    assert rel == pytest.approx(8.0, abs=0.5)


def test_without_track_key_the_map_turns_by_trackm(fix, qtbot, monkeypatch):
    """A gateway without TRACK: the map turns by TRACKM as before P3g, and
    the rose takes no MAGVAR on top of an already-magnetic rotation."""
    _define(fix, "TRACKM", 22.0)
    _define(fix, "MAGVAR", -12.0)
    real = fix.db.get_item

    def no_track(key, *a, **k):
        if key == "TRACK":
            raise KeyError(key)
        return real(key, *a, **k)

    monkeypatch.setattr(fix.db, "get_item", no_track)
    m = _map(qtbot, orientation="track_up", nd_mode="expanded")
    assert m._track_true is None
    x = m._transform()
    assert math.degrees(x.rot) == pytest.approx(22.0)
    assert m.ownship_screen_deg(x) == pytest.approx(0.0)
    assert nd.rose_up(m, x) == pytest.approx(22.0)


def test_without_magvar_the_rose_reads_true(fix, qtbot):
    _define(fix, "TRACK", 34.0)
    _define(fix, "TRACKM", 22.0)
    m = _map(qtbot, orientation="track_up", nd_mode="expanded")
    assert nd.rose_up(m, m._transform()) == pytest.approx(34.0)


def test_pan_follows_the_finger_under_true_track_up(fix, qtbot):
    """A drag moves the map content with the finger: ownship lands exactly
    (dx, dy) from where it was. Un-rotating the drag by TRACKM while the map
    turns by TRACK would skew it by MAGVAR."""
    _define(fix, "TRACK", 90.0)
    _define(fix, "TRACKM", 78.0)
    _define(fix, "MAGVAR", -12.0)
    m = _map(qtbot, orientation="track_up")
    m._lat, m._lon = 34.38, -120.0
    before = m._transform().to_screen(m._lat, m._lon)
    m.pan_by(60.0, -40.0)
    after = m._transform().to_screen(m._lat, m._lon)
    assert after.x() - before.x() == pytest.approx(60.0, abs=0.05)
    assert after.y() - before.y() == pytest.approx(-40.0, abs=0.05)


# --- MAPORIENT2: north up over the ND, through orientation_key ----------------

_DTYPES.update({"MAPORIENT": "int"})


def _oriented_map(fix, qtbot, nd_mode="expanded", **opts):
    """A map with MAPORIENT bound, as the FPL and configurator maps ship it,
    and MAPNDMODE bound to the configured mode, on the P3b variation case
    (TRACK 034 true, MAGVAR -12, TRACKM 022)."""
    _define(fix, "MAPORIENT", 0)
    _define(fix, "MAPNDMODE", 0)
    m = _var_map(fix, qtbot, nd_mode=nd_mode, orientation_key="MAPORIENT",
                 nd_mode_key="MAPNDMODE", **opts)
    m.init_live_bindings(m._live_binding_specs())
    return m


def test_north_up_over_expanded_draws_the_ctr_rose_north_up(fix, qtbot):
    """MAPORIENT 1 over a configured EXPANDED ND: the CTR rose, ownship at
    the centre, the map north up; MAPORIENT 0 brings back the EXPANDED arc
    track up. The configured mode, and the key that carries it, never move."""
    m = _oriented_map(fix, qtbot)
    ctr, exp = nd.ctr_geometry(W, H), nd.expanded_geometry(W, H)
    assert fix.db.get_item("MAPNDMODE").value == 1      # seeded: expanded

    fix.db.set_value("MAPORIENT", 1)
    x = m._transform()
    assert m.view_nd_mode() == "ctr"
    assert m.view_orientation() == "north_up"
    assert x.rot == 0.0
    assert x.cy == pytest.approx(H * 0.5)
    assert x.nm_to_px(m.range_nm) == pytest.approx(ctr["r"])
    assert m.ownship_screen_deg(x) == pytest.approx(34.0)
    assert m.nd_mode == "expanded"
    assert fix.db.get_item("MAPNDMODE").value == 1

    fix.db.set_value("MAPORIENT", 0)
    x = m._transform()
    assert m.view_nd_mode() == "expanded"
    assert m.view_orientation() == "track_up"
    assert math.degrees(x.rot) == pytest.approx(34.0)
    assert x.cy == pytest.approx(H * 0.82)
    assert x.nm_to_px(m.range_nm) == pytest.approx(exp["r"])
    assert m.nd_mode == "expanded"
    assert fix.db.get_item("MAPNDMODE").value == 1


def test_north_up_over_ctr_turns_the_rose_north_up(fix, qtbot):
    """A configured CTR ND under N UP: the same rose, turned north up, since
    the rose is drawn over the map and an overlay takes the map's
    orientation (AC 23.1311-1C 17.12b, AC 25-11B 5.7.4.3)."""
    m = _oriented_map(fix, qtbot, nd_mode="ctr")
    fix.db.set_value("MAPORIENT", 1)
    x = m._transform()
    assert m.view_nd_mode() == "ctr" and x.rot == 0.0
    assert x.cy == pytest.approx(H * 0.5)
    fix.db.set_value("MAPORIENT", 0)
    assert math.degrees(m._transform().rot) == pytest.approx(34.0)
    assert m.nd_mode == "ctr"


def test_north_up_with_the_nd_off_is_the_plain_map(fix, qtbot):
    m = _oriented_map(fix, qtbot, nd_mode="off", ownship_position=30)
    fix.db.set_value("MAPORIENT", 1)
    x = m._transform()
    assert not m.nd_active()
    assert x.rot == 0.0
    assert x.cy == pytest.approx(H * 0.7)


@pytest.mark.parametrize("nd_mode", ["expanded", "ctr"])
def test_unbound_map_keeps_the_nd_track_up(fix, qtbot, nd_mode):
    """No orientation_key: north_up in the config (or a touch toggle) leaves
    the ND track up and EXPANDED as configured, as before MAPORIENT2."""
    m = _var_map(fix, qtbot, nd_mode=nd_mode, orientation="north_up")
    x = m._transform()
    assert m.view_orientation() == "track_up"
    assert math.degrees(x.rot) == pytest.approx(34.0)
    assert x.cy == pytest.approx(H * nd.own_y_frac(nd_mode))


def test_frame_clock_repaints_on_north_up_over_expanded(fix, qtbot):
    m = _oriented_map(fix, qtbot)
    m.isVisible = lambda: True
    m.update = lambda: None
    m._frame_tick()
    pose = m._frame_last_pose
    fix.db.set_value("MAPORIENT", 1)
    m._frame_tick()
    assert m._frame_last_pose != pose


def test_north_up_rose_reads_magnetic_with_or_without_track(fix, qtbot,
                                                            monkeypatch):
    """North up the top of the rose is true north, read magnetic by MAGVAR
    (-12, east): 348. A gateway without TRACK turns the map by nothing
    either, so MAGVAR still applies."""
    m = _oriented_map(fix, qtbot)
    fix.db.set_value("MAPORIENT", 1)
    assert nd.rose_up(m, m._transform()) == pytest.approx(-12.0)
    m._track_true = None                    # as on a gateway without TRACK
    assert nd.rose_up(m, m._transform()) == pytest.approx(-12.0)
    fix.db.set_value("MAPORIENT", 0)
    assert nd.rose_up(m, m._transform()) == pytest.approx(22.0)


def test_north_up_keeps_no_trk_box_label_keep_out(fix, qtbot):
    """The ring-label keep-out is EXPANDED's; the CTR rose drawn north up
    keeps CTR's look, which has none."""
    m = _oriented_map(fix, qtbot)
    assert nd.keep_out(m, m._transform()) != ()
    fix.db.set_value("MAPORIENT", 1)
    assert nd.keep_out(m, m._transform()) == ()


def _quiet_layers():
    return dict(layer_terrain=False, layer_roads=False, layer_rivers=False,
                layer_range_rings=False, layer_airports=False,
                layer_navaids=False)


def test_north_up_rose_numerals_and_lubber(fix, qtbot, monkeypatch):
    """Painted north up: magnetic north ("0") sits 12 deg right of the top,
    where MAGVAR -12 puts it, and the lubber leaves the top of the rose for
    the track, 034 true (022 magnetic, the TRK box)."""
    m = _oriented_map(fix, qtbot, **_quiet_layers())
    m._build_layers()
    fix.db.set_value("MAPORIENT", 1)
    x = m._transform()
    osp = x.to_screen(m._lat, m._lon)
    zeros = [(cx, cy) for label, cx, cy in _drawn_numerals(m, monkeypatch)
             if label == "0"]
    assert len(zeros) == 1
    cx, cy = zeros[0]
    assert math.degrees(math.atan2(cx - osp.x(), osp.y() - cy)) \
        == pytest.approx(12.0, abs=0.5)

    g = nd.ctr_geometry(W, H)
    img = QImage(W, H, QImage.Format.Format_ARGB32)
    img.fill(0)
    m.render(img)

    def lit(deg):
        # Mid-way through the lubber, just outside the rose at *deg*.
        rr = g["r"] + g["fs"] * 0.45 * 0.5
        a = math.radians(deg)
        c = img.pixelColor(int(round(osp.x() + rr * math.sin(a))),
                           int(round(osp.y() - rr * math.cos(a))))
        return min(c.red(), c.green(), c.blue()) > 200

    assert lit(34.0)
    assert not lit(0.0)
    fix.db.set_value("MAPORIENT", 0)
    x = m._transform()
    osp = x.to_screen(m._lat, m._lon)
    g = nd.expanded_geometry(W, H, x.font_family)
    img.fill(0)
    m.render(img)
    assert lit(0.0)


# --- NDHB1: the selected-heading bug ----------------------------------------

_DTYPES["HEADBUG"] = "float"


def test_heading_bug_absent_without_the_key():
    assert nd.heading_bug(_absent) is None


@pytest.mark.parametrize("flags, colour", [
    ({}, nd.HDG_BUG),
    ({"old": True}, nd.GREY),
    ({"bad": True}, nd.GREY),
    ({"fail": True}, None),
    ({"old": True, "fail": True}, None),
])
def test_heading_bug_quality_follows_the_hsi(fix, flags, colour):
    """HSI-FAIL-001 (INS5): fail removes the bug, old or bad greys it."""
    _define(fix, "HEADBUG", 372.0, **flags)
    bug = nd.heading_bug(_reader(fix))
    if colour is None:
        assert bug is None
    else:
        assert bug == (pytest.approx(12.0), colour)


@pytest.mark.parametrize("value", [float("nan"), float("inf")])
def test_heading_bug_removed_on_a_non_finite_value(fix, value):
    _define(fix, "HEADBUG", 0.0)
    fix.db.get_item("HEADBUG")._value = value
    assert nd.heading_bug(_reader(fix)) is None


class _HsiBug:
    """The HSI's own colour rule, run on a bare object."""
    _hdg_bug_color = hsi.HSI._hdg_bug_color

    def __init__(self, old, bad, fail):
        self._HdgBugOld, self._HdgBugBad, self._HdgBugFail = old, bad, fail
        self.hdgbugdb = object()
        self._nonfinite = set()
        self.heading_bug_color = "#00ffff"


@pytest.mark.parametrize("old", [False, True])
@pytest.mark.parametrize("bad", [False, True])
@pytest.mark.parametrize("fail", [False, True])
def test_heading_bug_matches_the_hsi_rule(fix, old, bad, fail):
    _define(fix, "HEADBUG", 90.0, old=old, bad=bad, fail=fail)
    bug = nd.heading_bug(_reader(fix))
    ref = _HsiBug(old, bad, fail)._hdg_bug_color()
    assert (bug is None) == (ref is None)
    if bug is not None:
        assert bug[1].name() == ref.name()


@pytest.mark.parametrize("bearing, up, half, rel", [
    (52.0, 22.0, 60.0, 30.0),
    (352.0, 22.0, 60.0, -30.0),
    (82.0, 22.0, 60.0, 60.0),       # on the end of the arc: drawn
    (83.0, 22.0, 60.0, None),       # past it: not drawn
    (202.0, 22.0, 60.0, None),
    (202.0, 22.0, 180.0, 180.0),    # the closed rose always has it
    (112.0, 22.0, 180.0, 90.0),
])
def test_heading_bug_rel(bearing, up, half, rel):
    got = nd.heading_bug_rel(bearing, up, half)
    assert got == (None if rel is None else pytest.approx(rel))


def _bug_probe(osp, r, fs, rel):
    """Screen point inside the bug's left prong, closed form: 0.75 of the
    bug's height out from the circle, mid-prong across, *rel* deg clockwise
    of the top."""
    w = fs * 0.9
    px, out = -(w + w * 0.55) / 2.0, r + fs * 0.5 * 0.75
    a = math.radians(rel)
    return (int(round(osp.x() + px * math.cos(a) + out * math.sin(a))),
            int(round(osp.y() + px * math.sin(a) - out * math.cos(a))))


def _is(c, colour):
    return (abs(c.red() - colour.red()) < 40
            and abs(c.green() - colour.green()) < 40
            and abs(c.blue() - colour.blue()) < 40)


def _render_bug(fix, qtbot, nd_mode, headbug, **flags):
    """TRACKM 022 at the top (the P3g case), HEADBUG *headbug*."""
    _define(fix, "HEADBUG", headbug, **flags)
    m = _var_map(fix, qtbot, nd_mode=nd_mode, **_quiet_layers())
    m._build_layers()
    x = m._transform()
    img = QImage(W, H, QImage.Format.Format_ARGB32)
    img.fill(0)
    m.render(img)
    g = nd.geometry(nd_mode, W, H, x.font_family)
    return img, x.to_screen(m._lat, m._lon), g


@pytest.mark.parametrize("nd_mode", ["expanded", "ctr"])
@pytest.mark.parametrize("flags, colour", [
    ({}, nd.HDG_BUG), ({"old": True}, nd.GREY), ({"bad": True}, nd.GREY)])
def test_heading_bug_painted_at_headbug_minus_track(fix, qtbot, nd_mode,
                                                    flags, colour):
    """HEADBUG 052 under TRACKM 022 paints the bug 30 deg right of the top,
    outside the arc or rose, in the colour its quality gives; nothing sits
    30 deg left (the bug is not mirrored)."""
    img, osp, g = _render_bug(fix, qtbot, nd_mode, 52.0, **flags)
    c = img.pixelColor(*_bug_probe(osp, g["r"], g["fs"], 30.0))
    assert _is(c, colour), c.name()
    c = img.pixelColor(*_bug_probe(osp, g["r"], g["fs"], -30.0))
    assert not _is(c, colour), c.name()


@pytest.mark.parametrize("nd_mode", ["expanded", "ctr"])
def test_heading_bug_not_painted_on_fail(fix, qtbot, nd_mode):
    img, osp, g = _render_bug(fix, qtbot, nd_mode, 52.0, fail=True)
    c = img.pixelColor(*_bug_probe(osp, g["r"], g["fs"], 30.0))
    assert not _is(c, nd.HDG_BUG) and not _is(c, nd.GREY), c.name()


@pytest.mark.parametrize("nd_mode, drawn", [("expanded", False),
                                            ("ctr", True)])
def test_heading_bug_off_the_arc(fix, qtbot, nd_mode, drawn):
    """HEADBUG 112, 90 deg right of the track: past the EXPANDED arc's
    sector, so not drawn there (the HSI arc view's rule); on the CTR rose."""
    img, osp, g = _render_bug(fix, qtbot, nd_mode, 112.0)
    c = img.pixelColor(*_bug_probe(osp, g["r"], g["fs"], 90.0))
    assert _is(c, nd.HDG_BUG) == drawn, c.name()


def test_frame_clock_repaints_on_a_heading_bug_change(fix, qtbot):
    _define(fix, "HEADBUG", 52.0)
    m = _map(qtbot, nd_mode="expanded")
    m.isVisible = lambda: True
    m.update = lambda: None
    m._frame_tick()
    seen = m._frame_last_overlay
    fix.db.set_value("HEADBUG", 90.0)
    m._frame_tick()
    assert m._frame_last_overlay != seen
    seen = m._frame_last_overlay
    fix.db.get_item("HEADBUG").old = True
    m._frame_tick()
    assert m._frame_last_overlay != seen
