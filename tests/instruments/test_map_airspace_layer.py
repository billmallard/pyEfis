"""AIRSP4 (billmallard/pyEfis#757, CAP-204): the moving map's airspace layer.

The layer is the real one over a pack in the published schema
(test_map_airspace_db.make_pack). The window-image tests call the worker's
``_render`` directly and read pixels at projected points; the widget tests
run the real map through ``_paint_layers`` with the worker thread live.
Requirement ids: docs/moving_map_spec.md section 5.14.
"""
import math
import threading

import numpy as np
import pytest
from PyQt6.QtGui import QColor, QImage, QPainter

from pyefis.instruments import map as moving_map
from pyefis.instruments.ai.camera import M_PER_DEG_LAT
from pyefis.instruments.map import airspace_db as adb
from pyefis.instruments.map import layers as map_layers
from pyefis.instruments.map.layers import airspace as asp
from tests.instruments.test_map_airspace_db import circle, make_pack, row
from tests.instruments.test_map_declutter import _new_map
from tests.instruments.test_map_layer_toggles import _tap_toggle

LAT, LON = 34.0, -118.0
W, H = 400, 400


def _rows():
    """A Class B core and shelf at the centre, a Class C to the north, a
    Class D to the south, a restricted area east with a zero-height hole,
    and a MOA west. Radii in NM."""
    return [
        row("B-A", circle(LAT, LON, 3), designation="KLAX",
            lower=("0", "1", "0")),
        row("B-B", circle(LAT, LON, 6), designation="KLAX",
            lower=("2000", "1", "1")),
        row("C-A", circle(LAT + 0.2, LON, 3, n=120), icao_class="2",
            designation="KSBA", upper=("4000", "1", "1")),
        row("D-A", circle(LAT - 0.2, LON, 3, n=120), icao_class="3",
            designation="KTOA", upper=("2999", "1", "1")),
        row("R-1", circle(LAT, LON + 0.25, 4, n=120), icao_class="8",
            type_="1", name="R-2501A", upper=("UNLTD", None, None)),
        row("HOLE", circle(LAT, LON + 0.25, 1), icao_class="8", type_="1",
            name="R-2501A", upper=("0", "1", "0"), zero_height=True),
        row("M-1", circle(LAT, LON - 0.25, 4, n=120), icao_class="8",
            name="BIRCH MOA", lower=("500", "1", "0"),
            upper=("17999", "1", "1")),
    ]


@pytest.fixture
def pack(tmp_path):
    return make_pack(tmp_path / "airspace.sqlite", _rows())


class _Owner:
    def __init__(self, pack, **kw):
        self.airspace_db_path = pack
        self.map_style = "standard"
        for k, v in kw.items():
            setattr(self, k, v)


def _layer(pack, **kw):
    lay = asp.AirspaceLayer()
    lay.configure(_Owner(pack, **kw))
    return lay


def _xform(owner_style="standard", range_nm=20.0, lat=LAT, lon=LON):
    pal = map_layers.NAV_ONLY_PALETTE if owner_style == "nav_only" \
        else map_layers.STANDARD_PALETTE
    return moving_map.MapTransform(lat, lon, range_nm, 0.0, W, H, 0.5,
                                   palette=pal)


def _render(lay, x):
    key = lay._key(x)
    img, meta, labels = lay._render((key, x.lat0, x.lon0, x.range_nm, x.w,
                                     x.cover_h, x.range_px))
    return img, meta, labels


def _px(img, meta, lat, lon):
    """Image pixel of (lat, lon) in a north-up window image."""
    lat0, lon0, mpp = meta
    half = (img.width() - 1) / 2.0
    x = (lon - lon0) * M_PER_DEG_LAT * math.cos(math.radians(lat0)) / mpp + half
    y = (lat0 - lat) * M_PER_DEG_LAT / mpp + half
    return x, y


def _ring_points(img, meta, lat0, lon0, r_nm, n):
    for i in range(n):
        a = 2 * math.pi * i / n
        lat = lat0 + r_nm / 60.0 * math.cos(a)
        lon = lon0 + r_nm / 60.0 * math.sin(a) / math.cos(math.radians(lat0))
        yield _px(img, meta, lat, lon)


def _rgba(c):
    return (c.red(), c.green(), c.blue(), c.alpha())


def _ring_samples(img, meta, lat0, lon0, r_nm, n=360):
    """The pixels on a circle of *r_nm* about a point, as (r, g, b, a)."""
    return [_rgba(img.pixelColor(int(round(x)), int(round(y))))
            for x, y in _ring_points(img, meta, lat0, lon0, r_nm, n)]


def _near(c, rgb, tol=40):
    return c[3] > 200 and all(abs(a - b) <= tol for a, b in zip(c, rgb))


def _hits(samples, rgb, tol=40):
    return sum(1 for c in samples if _near(c, rgb, tol))


def _outline_hits(img, meta, lat0, lon0, r_nm, rgb, tol=40, n=360):
    """Points round the circle where the outline colour is within 2 px:
    the ring is a 72- or 120-gon, so its chords sag off the true circle,
    and the line's antialiased edge is not the colour."""
    hit = 0
    for x, y in _ring_points(img, meta, lat0, lon0, r_nm, n):
        xi, yi = int(round(x)), int(round(y))
        if any(_near(_rgba(img.pixelColor(xi + dx, yi + dy)), rgb, tol)
               for dx in range(-2, 3) for dy in range(-2, 3)):
            hit += 1
    return hit


STD = map_layers.STANDARD_PALETTE
NAV = map_layers.NAV_ONLY_PALETTE


# --- registration, the toggle and declutter (MAP-ASP-001, MAP-ASP-005) -----

def test_registered_as_a_pilot_toggle_layer_at_declutter_level_4():
    cls = map_layers.LAYER_REGISTRY["airspace"]
    assert cls is asp.AirspaceLayer
    assert cls.pilot_toggle and cls.default_on
    assert cls.declutter_level == 4 and not cls.declutter_essential
    assert cls.label == "Airspace"


def test_airspace_is_second_in_the_layer_panel(fix, qtbot):
    m = _new_map(qtbot, layer_panel=True)
    ids = [la.id for la in m.pilot_toggle_layers()]
    assert ids[:2] == ["airports", "airspace"]


@pytest.mark.parametrize("option,word", [
    ("declutter", "airspace"),      # hides at level 4 with navaids/airports
    ("layer_panel", "airspace"),    # second toggle in the panel
    ("layer_keys", "MAPAIRSPACE"),  # bound with the other layer keys
])
def test_moving_map_help_names_airspace(option, word):
    # The editor and the generated wiki table read these strings (pyEfis#866).
    from pyefis.screens import screenbuilder_factory as factory
    props = {p.name: p for p in factory.REGISTRY["moving_map"].properties}
    assert word in props[option].help


def _define_mapairspace(fix, value=True):
    """fix-gateway AIRSP4's key: bool, initial on, persisted."""
    fix.db.define_item("MAPAIRSPACE", "MAPAIRSPACE", "bool", 0, 1, "", 50000,
                       "")
    fix.db.set_value("MAPAIRSPACE", value)
    item = fix.db.get_item("MAPAIRSPACE")
    item.bad = item.fail = False


def _map(qtbot, pack, **opts):
    m = _new_map(qtbot, **dict(dict(
        layer_nexrad=False, layer_flight_category=False, layer_terrain=False,
        layer_range_rings=False, layer_airports=False, layer_navaids=False,
        layer_fixes=False, layer_airways=False, layer_roads=False,
        layer_rivers=False, layer_traffic=False, layer_flight_plan=False,
        orientation="north_up", range_nm=20.0, layer_panel=True,
        airspace_db_path=pack), **opts))
    m.resize(W, H)
    m._lat, m._lon = LAT, LON
    return m


def _bound(qtbot, fix, pack, value=True, **opts):
    _define_mapairspace(fix, value)
    m = _map(qtbot, pack, layer_keys="MAP", **opts)
    m.init_live_bindings(m._live_binding_specs())
    return m


def _airspace(m):
    layer, = [la for la in m._layers if la.id == "airspace"]
    return layer


def _bind(m, attr):
    (b, _item, _slot), = [e for e in m._live_binds if e[0].attr == attr]
    return b


def _settled_frame(m, qtbot):
    """A frame after the airspace worker has published for it."""
    m.update()
    m.grab()
    lay = _airspace(m)
    qtbot.waitUntil(lambda: lay.is_settled(m._transform()), timeout=10000)
    m.update()
    return m.grab().toImage()


def _b_drawn(m, img):
    """Whether the Class B rings (3 and 6 NM about ownship) are drawn in
    the frame: the fraction of their on-screen points with the Class B blue
    within 2 px, on the frame's own transform. Only the rings are looked
    at: another part of the frame may hold a stray near-blue pixel (CI's
    fonts gave 11 anywhere in the frame with the layer off)."""
    x = m._layer_x
    rgb = STD["airspace_b"][:3]
    on_screen = hits = 0
    for r_nm in (3.0, 6.0):
        for i in range(180):
            a = 2 * math.pi * i / 180
            c = x.to_screen(LAT + r_nm / 60.0 * math.cos(a),
                            LON + r_nm / 60.0 * math.sin(a)
                            / math.cos(math.radians(LAT)))
            xi, yi = int(round(c.x())), int(round(c.y()))
            if not (3 <= xi < img.width() - 3 and 3 <= yi < img.height() - 3):
                continue
            on_screen += 1
            if any(_near(_rgba(img.pixelColor(xi + dx, yi + dy)), rgb, 30)
                   for dx in range(-2, 3) for dy in range(-2, 3)):
                hits += 1
    assert on_screen >= 100, on_screen
    return hits / on_screen


def test_layer_keys_binds_airspace_to_mapairspace(fix, qtbot, pack):
    m = _bound(qtbot, fix, pack)
    assert _bind(m, "layer_airspace").key_suffix == "AIRSPACE"
    assert {item.key for b, item, _slot in m._live_binds
            if b.attr == "layer_airspace"} == {"MAPAIRSPACE"}


def test_a_mapairspace_write_turns_the_layer_off_and_on(fix, qtbot, pack):
    m = _bound(qtbot, fix, pack)
    assert _b_drawn(m, _settled_frame(m, qtbot)) > 0.9
    fix.db.set_value("MAPAIRSPACE", False)
    assert not _airspace(m).enabled
    m.update()
    assert _b_drawn(m, m.grab().toImage()) == 0.0
    fix.db.set_value("MAPAIRSPACE", True)
    assert _airspace(m).enabled
    assert _b_drawn(m, _settled_frame(m, qtbot)) > 0.9


def test_a_mapairspace_write_off_the_gui_thread_makes_no_qt_call(fix, qtbot,
                                                                pack):
    m = _bound(qtbot, fix, pack)
    calls = []
    m.update = lambda *a: calls.append(1)
    pose = m._clock_pose()
    t = threading.Thread(target=m._apply_bind,
                         args=(_bind(m, "layer_airspace"), False))
    t.start()
    t.join(5.0)
    assert not t.is_alive()
    assert not _airspace(m).enabled
    assert calls == []
    assert m._clock_pose() != pose


def test_a_tap_on_the_airspace_toggle_publishes_mapairspace(fix, qtbot, pack):
    m = _bound(qtbot, fix, pack)
    _tap_toggle(m, "airspace")
    assert not _airspace(m).enabled
    assert fix.db.get_item("MAPAIRSPACE").value is False
    _tap_toggle(m, "airspace")
    assert _airspace(m).enabled
    assert fix.db.get_item("MAPAIRSPACE").value is True


def test_a_restored_airspace_off_wins_over_the_screen(fix, qtbot, pack):
    m = _bound(qtbot, fix, pack, value=False)
    assert not _airspace(m).enabled
    assert fix.db.get_item("MAPAIRSPACE").value is False


@pytest.mark.parametrize("level, drawn", [(0, True), (3, True), (4, False)])
def test_declutter_level_4_hides_airspace(fix, qtbot, pack, level, drawn):
    m = _map(qtbot, pack)
    _settled_frame(m, qtbot)
    m.declutter = level
    m.update()
    img = m.grab().toImage()
    assert _b_drawn(m, img) == (pytest.approx(1.0, abs=0.1) if drawn else 0.0)
    assert _airspace(m).enabled         # declutter never writes enabled


# --- the chart styles (MAP-ASP-002) ----------------------------------------

def test_class_b_is_solid_blue(pack):
    lay = _layer(pack)
    img, meta, _ = _render(lay, _xform())
    for r_nm in (3, 6):                 # core and shelf outlines
        assert _outline_hits(img, meta, LAT, LON, r_nm,
                             STD["airspace_b"][:3]) == 360, r_nm


def test_class_c_is_solid_magenta(pack):
    img, meta, _ = _render(_layer(pack), _xform())
    assert _outline_hits(img, meta, LAT + 0.2, LON, 3,
                         STD["airspace_c"][:3]) == 360


def test_class_d_is_dashed_blue(pack):
    img, meta, _ = _render(_layer(pack), _xform())
    rgb = STD["airspace_d"][:3]
    on = []
    for x, y in _ring_points(img, meta, LAT - 0.2, LON, 3, 720):
        xi, yi = int(round(x)), int(round(y))
        on.append(any(_near(_rgba(img.pixelColor(xi + dx, yi + dy)), rgb)
                      for dx in (-1, 0, 1) for dy in (-1, 0, 1)))
    # A solid line hits at every angle (the Class B and C tests); a dashed
    # one misses in its gaps, which are wider than the 3 px window.
    assert 0.35 * len(on) < sum(on) < 0.9 * len(on)
    # Dashes, not noise: on and off runs alternate many times round.
    flips = sum(1 for a, b in zip(on, on[1:] + on[:1]) if a != b)
    assert flips >= 20


@pytest.mark.parametrize("cat_id, at, key", [
    ("R-1", (LAT, LON + 0.25), "airspace_sua_blue"),
    ("M-1", (LAT, LON - 0.25), "airspace_sua_magenta"),
])
def test_special_use_has_a_hatched_band_inside_its_outline(pack, cat_id, at,
                                                           key):
    img, meta, _ = _render(_layer(pack), _xform())
    rgb = STD[key][:3]
    assert _outline_hits(img, meta, at[0], at[1], 4, rgb) == 360
    # One band width (7 px) inside: hatch, so some pixels and not all.
    mpp_nm = meta[2] / 1852.0
    inside = _ring_samples(img, meta, at[0], at[1], 4 - 4 * mpp_nm, n=720)
    frac = _hits(inside, rgb) / len(inside)
    assert 0.05 < frac < 0.8
    # The band is inside only: past the casing outside, nothing.
    outside = _ring_samples(img, meta, at[0], at[1], 4 + 4 * mpp_nm, n=720)
    assert all(c[3] == 0 for c in outside)
    # Deep inside, nothing either: a border, not a fill.
    deep = _ring_samples(img, meta, at[0], at[1], 2.5)
    assert all(c[3] == 0 for c in deep)


def test_a_zero_height_hole_is_not_drawn(pack):
    img, meta, _ = _render(_layer(pack), _xform())
    s = _ring_samples(img, meta, LAT, LON + 0.25, 1)
    assert all(c[3] == 0 for c in s)


def test_nav_only_uses_its_own_palette(pack):
    lay = _layer(pack, map_style="nav_only")
    img, meta, _ = _render(lay, _xform("nav_only"))
    assert _outline_hits(img, meta, LAT, LON, 6, NAV["airspace_b"][:3],
                         tol=6) == 360
    assert _outline_hits(img, meta, LAT, LON, 6, STD["airspace_b"][:3],
                         tol=6) == 0
    assert _outline_hits(img, meta, LAT + 0.2, LON, 3, NAV["airspace_c"][:3],
                         tol=6) == 360


def test_a_style_change_moves_the_window_key(pack):
    """MAPCTL2: a run-time style change restyles the layer, and the colours
    are part of the window key, so the image is rebuilt."""
    owner = _Owner(pack)
    lay = asp.AirspaceLayer()
    lay.configure(owner)
    k1 = lay._key(_xform())
    owner.map_style = "nav_only"
    lay.restyle(owner)
    assert lay._key(_xform()) != k1


@pytest.mark.parametrize("cat", adb.CATEGORIES)
def test_nav_only_colours_clear_3_to_1_on_black_and_water(cat):
    """Spec 5.6: a nav-only symbol is at least 3:1 against both the
    background and the water fill."""
    def lum(c):
        def ch(v):
            v /= 255.0
            return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
        return 0.2126 * ch(c[0]) + 0.7152 * ch(c[1]) + 0.0722 * ch(c[2])

    def ratio(a, b):
        la, lb = lum(a), lum(b)
        return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)
    col = NAV[asp.PALETTE_KEY[cat]]
    assert ratio(col, NAV["background"]) >= 3.0
    assert ratio(col, NAV["water"]) >= 3.0


def test_each_standard_outline_clears_6_to_1_on_its_casing():
    def lum(c):
        def ch(v):
            v /= 255.0
            return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
        return 0.2126 * ch(c[0]) + 0.7152 * ch(c[1]) + 0.0722 * ch(c[2])
    for cat in adb.CATEGORIES:
        col = STD[asp.PALETTE_KEY[cat]]
        assert (lum(col) + 0.05) / 0.05 >= 6.0, cat


# --- range bands and labels (MAP-ASP-003, MAP-ASP-004) ----------------------

def test_default_range_bands(pack):
    lay = _layer(pack)
    assert lay.categories_for_range(80.0) == adb.CATEGORIES
    assert adb.CLASS_D not in lay.categories_for_range(81.0)
    assert set(lay.categories_for_range(160.0)) == set(adb.CATEGORIES) - {
        adb.CLASS_D}
    assert lay.categories_for_range(161.0) == ()
    assert lay.labels_for_range(40.0) and not lay.labels_for_range(41.0)


def test_range_band_options_move_the_gates(pack):
    lay = _layer(pack, airspace_max_nm=60, airspace_d_max_nm=10,
                 airspace_label_max_nm=5)
    assert adb.CLASS_D not in lay.categories_for_range(11.0)
    assert lay.categories_for_range(61.0) == ()
    assert not lay.labels_for_range(6.0)


def test_class_d_is_not_drawn_past_its_band(pack):
    lay = _layer(pack, airspace_d_max_nm=10)
    img, meta, _ = _render(lay, _xform(range_nm=20.0))
    s = _ring_samples(img, meta, LAT - 0.2, LON, 3, n=720)
    assert _hits(s, STD["airspace_d"][:3]) == 0
    assert _outline_hits(img, meta, LAT, LON, 6, STD["airspace_b"][:3]) == 360


def test_nothing_past_the_max_range(pack):
    lay = _layer(pack)
    x = _xform(range_nm=200.0)
    img = QImage(W, H, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(0)
    p = QPainter(img)
    lay.paint(p, x)
    p.end()
    assert lay._job is None             # no window was even asked for
    assert lay.is_settled(x)


def test_labels_read_as_the_chart_prints_them(pack):
    _img, _meta, labels = _render(_layer(pack), _xform(range_nm=20.0))
    by_lines = {lab[2]: lab[1] for lab in labels}
    assert by_lines[("100", "SFC")] == adb.CLASS_B      # core
    assert by_lines[("100", "20")] == adb.CLASS_B       # shelf
    assert by_lines[("40", "SFC")] == adb.CLASS_C
    assert by_lines[("-30",)] == adb.CLASS_D            # boxed ceiling
    assert by_lines[("R-2501A", "UNL/SFC")] == adb.SUA_BLUE
    assert by_lines[("BIRCH MOA", "-180/500 AGL")] == adb.SUA_MAGENTA
    # Class B first: it wins an overlap.
    assert labels[0][1] == adb.CLASS_B


def test_the_shelf_label_sits_on_the_shelf(pack):
    _img, _meta, labels = _render(_layer(pack), _xform(range_nm=20.0))
    points, = [pts for pts, _c, lines in labels if lines == ("100", "20")]
    assert points
    for lat, lon in points:         # every place offered is on the shelf
        r = math.hypot((lat - LAT) * 60,
                       (lon - LON) * 60 * math.cos(math.radians(LAT)))
        assert 3.0 < r < 6.0


def test_no_labels_past_the_label_range(pack):
    _img, _meta, labels = _render(_layer(pack), _xform(range_nm=41.0))
    assert labels == []


def _painted(lay, x, labels, img_entry=None):
    lay._img = img_entry
    lay._labels = (None, labels)
    lay._db = type("R", (), {"ready": True})()
    img = QImage(W, H, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(QColor(0, 0, 0, 255))
    p = QPainter(img)
    lay._paint_labels(p, x, labels)
    p.end()
    return img


def _box_at(img, x, lat, lon):
    c = x.to_screen(lat, lon)
    return img.pixelColor(int(c.x()), int(c.y()))


def test_labels_are_painted_upright_and_an_overlap_is_dropped(pack):
    lay = _layer(pack)
    x = _xform(range_nm=20.0)
    labels = [(((LAT, LON),), adb.CLASS_B, ("100", "SFC")),
              (((LAT, LON + 0.001),), adb.CLASS_C, ("40", "SFC")),
              (((LAT + 0.1, LON),), adb.CLASS_D, ("-30",))]
    img = _painted(lay, x, labels)
    # the B label drew; the C label on top of it did not (no magenta)
    a = img.convertToFormat(QImage.Format.Format_RGBA8888)
    buf = a.constBits()
    buf.setsize(a.sizeInBytes())
    px = np.frombuffer(buf, np.uint8).reshape(H, a.bytesPerLine() // 4,
                                              4)[:, :W, :3].astype(int)
    blue = (np.abs(px - np.array(STD["airspace_b"][:3])).max(axis=2) <= 40)
    mag = (np.abs(px - np.array(STD["airspace_c"][:3])).max(axis=2) <= 40)
    assert blue.sum() > 20 and mag.sum() == 0
    # Track up: a rotated map draws the same label image, upright.
    xr = moving_map.MapTransform(LAT, LON, 20.0, 90.0, W, H, 0.5)
    img_r = _painted(lay, xr, labels[:1])
    assert _box_at(img_r, xr, LAT, LON) != QColor(0, 0, 0, 255)


def test_a_label_takes_its_next_place_when_the_first_is_off_screen(pack):
    """Found on the bench glass (AER-7590): on a narrow 10 NM map the LA
    Class B labels' best places were off screen, and nothing showed."""
    lay = _layer(pack)
    x = _xform(range_nm=20.0)
    off = (LAT + 5.0, LON)                      # far off the top
    labels = [((off, (LAT, LON)), adb.CLASS_B, ("100", "SFC"))]
    img = _painted(lay, x, labels)
    assert _box_at(img, x, LAT, LON) != QColor(0, 0, 0, 255)
    # A place whose box would hang off the edge is passed over too.
    c = x.to_screen(LAT, LON)
    hang_lon = LON - (c.x() - 2.0) / x._px_per_m / (
        M_PER_DEG_LAT * math.cos(math.radians(LAT)))
    labels = [(((LAT, hang_lon), (LAT, LON)), adb.CLASS_B, ("100", "SFC"))]
    img = _painted(lay, x, labels)
    assert _box_at(img, x, LAT, LON) != QColor(0, 0, 0, 255)


def test_a_big_sectors_label_places_are_cut_to_the_window(tmp_path):
    """A sector far bigger than the window (a MOA, an outer shelf): its
    places lie inside the window, not at its own widest chord."""
    p = make_pack(tmp_path / "big.sqlite", [
        # its south edge 6 NM south of ownship: every line of latitude
        # across the whole sector is off this 10 NM screen
        row("BIG", circle(LAT + 1.4, LON, 90, n=180), icao_class="8",
            name="BIG MOA")])
    lay = _layer(p)
    x = _xform(range_nm=10.0)
    _img, _meta, labels = _render(lay, x)
    (points, _cat, _lines), = labels
    on = [pt for pt in points
          if 0 <= x.to_screen(*pt).x() <= W and 0 <= x.to_screen(*pt).y() <= H]
    assert on, points


# --- no pack: inert (MAP-ASP-001) ------------------------------------------

@pytest.mark.parametrize("path", ["", "/nonexistent/airspace.sqlite"])
def test_without_a_pack_the_layer_draws_nothing(path):
    lay = _layer(path)
    x = _xform()
    img = QImage(W, H, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(0)
    p = QPainter(img)
    lay.paint(p, x)
    p.end()
    assert lay._worker is None and lay._job is None
    assert lay.is_settled(x)
    assert all(img.pixelColor(i, j).alpha() == 0
               for i in range(0, W, 20) for j in range(0, H, 20))


def test_a_widget_without_a_path_builds_and_paints(fix, qtbot):
    m = _map(qtbot, "")
    m.update()
    m.grab()
    assert _airspace(m)._db is None
