"""SECT7 (pyEfis #819): the moving map's VFR chart layer
(map/layers/charts.py). Packs are built in the test, as in
test_map_chart_tiles. CHARTSMOOTH1 (pyEfis #1102): the window is built at
screen resolution and blitted smooth."""
import math

import numpy as np
from PyQt6.QtGui import QColor, QImage, QPainter

from pyefis.instruments import map as moving_map
from pyefis.instruments.ai.camera import M_PER_DEG_LAT
from pyefis.instruments.map import chart_tiles
from pyefis.instruments.map.chart_tiles import level_for
from pyefis.instruments.map.layers import charts as charts_mod
from pyefis.instruments.map.layers import window_grid
from pyefis.instruments.map.layers.charts import ChartsLayer
from tests.instruments.test_map_chart_tiles import (CLEAR, K2, RED, centre,
                                                    solid, write_pack)


def _tiles_k2():
    return {("sec", 2) + K2: solid(1, [CLEAR, RED])}


# --- the layer ------------------------------------------------------------------

class _Owner:
    def __init__(self, path, **opts):
        self.charts_path = str(path)
        self.__dict__.update(opts)


def _layer(path, **opts):
    lay = ChartsLayer()
    lay.configure(_Owner(path, **opts))
    return lay


def _xf(lat, lon, range_nm, w=400, h=400, rot=0.0):
    x = moving_map.MapTransform(lat, lon, range_nm, rot, w, h, 0.5)
    x.defer_render = True
    return x


def _grid(x):
    """The chart layer's window for *x*: screen resolution, exact."""
    return window_grid(x.lat0, x.lon0, x.range_nm, x.w, x.cover_h,
                       x.range_px, max_n=ChartsLayer._MAX_N, exact=True)


def test_layer_is_registered_off_by_default_between_terrain_and_rivers(fix, qtbot):
    w = moving_map.MovingMap()
    qtbot.addWidget(w)
    w._build_layers()
    order = [layer.id for layer in w._layers]
    assert order.index("terrain") < order.index("charts") < order.index("rivers")
    lay = {layer.id: layer for layer in w._layers}["charts"]
    assert lay.enabled is False and lay.tiles is None
    assert lay.declutter_essential is False
    # CHARTSTYLE1: a LAYERS row that is the VFR style, with no key of its own.
    assert lay.pilot_toggle is True and lay.style == "vfr"


def test_screen_options_reach_the_layer(fix, qtbot, tmp_path):
    pack = write_pack(tmp_path / "p.pack", _tiles_k2())
    w = moving_map.MovingMap()
    qtbot.addWidget(w)
    w.layer_charts = True
    w.charts_path = str(pack)
    w.charts_max_nm = 25
    w.charts_cache_mb = 8
    w.map_style = "vfr"          # CHARTSTYLE1: the chart is the VFR style
    w._build_layers()
    lay = {layer.id: layer for layer in w._layers}["charts"]
    assert lay.enabled is True and lay.tiles.ready
    assert lay._max_nm == 25.0 and lay.tiles.cache_bytes == 8 << 20


def test_layer_renders_the_window_from_the_tiles(qapp, tmp_path):
    lat0, lon0 = centre(2, *K2, 320, 320)
    pack = write_pack(tmp_path / "p.pack", _tiles_k2())
    lay = _layer(pack)
    x = _xf(lat0, lon0, 5.0)
    job = (lay._key(x), x.lat0, x.lon0, x.range_nm, x.w, x.cover_h, x.range_px)
    img, meta, _clear = lay._work(job)
    n, mpp, _c, lats, lons = _grid(x)
    assert (img.width(), img.height()) == (n, n) and meta == (lat0, lon0, mpp)
    # One window pixel to a screen pixel (CHARTSMOOTH1).
    assert math.isclose(mpp * x._px_per_m, 1.0)
    assert n >= math.hypot(x.w, x.cover_h) * 1.25
    # The k=2 tile spans 0.25 deg (~15 NM): it fills the 5 NM window's
    # centre; pixels off the tile, where the pack has nothing, are clear.
    assert img.format() == QImage.Format.Format_ARGB32_Premultiplied
    assert img.pixelColor(n // 2, n // 2).rgba() == RED
    # A pixel's centre a pixel or more inside the tile's edge is chart,
    # a pixel or more outside is clear (the edge pixel itself blends).
    dlat, dlon = lats[0] - lats[1], lons[1] - lons[0]

    def band(v, lo, hi, d):
        return (v > lo + d) & (v < hi - d), (v < lo - d) | (v > hi + d)
    r_in, r_out = band(lats, K2[0] / 4.0, (K2[0] + 1) / 4.0, dlat)
    c_in, c_out = band(lons, K2[1] / 4.0, (K2[1] + 1) / 4.0, dlon)
    inside = r_in[:, None] & c_in[None, :]
    outside = r_out[:, None] | c_out[None, :]
    assert inside.any() and outside.any()
    alpha = np.array([[img.pixelColor(c, r).alpha() for c in range(0, n, 37)]
                      for r in range(0, n, 37)])
    assert (alpha[inside[::37, ::37]] == 255).all()
    assert (alpha[outside[::37, ::37]] == 0).all()


def test_a_window_inside_the_chart_is_opaque_rgb32(qapp, tmp_path):
    # Every window pixel covered: blitted as RGB32, which Qt copies.
    lat0, lon0 = centre(2, *K2, 320, 320)
    lay = _layer(write_pack(tmp_path / "p.pack", _tiles_k2()))
    x = _xf(lat0, lon0, 1.0)
    img, _meta, _clear = lay._work((lay._key(x), x.lat0, x.lon0, x.range_nm,
                                    x.w, x.cover_h, x.range_px))
    assert img.format() == QImage.Format.Format_RGB32
    assert img.pixelColor(3, 3).rgba() == RED


def test_the_window_is_built_for_the_range_it_is_shown_at(qapp, tmp_path):
    # Within one range bucket the window is still rebuilt, so a settled
    # map blits it unscaled (CHARTSMOOTH1); the bucket still decides which
    # history entries replace each other.
    lay = _layer(write_pack(tmp_path / "p.pack", _tiles_k2()))
    a, b = _xf(39.6, -104.9, 10.0), _xf(39.6, -104.9, 10.2)
    assert lay._key(a) != lay._key(b)
    assert lay._key(a)[2][0] == lay._key(b)[2][0]


def test_the_layer_blits_smooth_only_where_scaled(qapp, tmp_path, monkeypatch):
    # At its own range the window is 1:1, turned or not: nearest. Shown at
    # another range before the rebuild lands, it is scaled: smooth.
    seen = []
    monkeypatch.setattr(charts_mod, "paint_window_images",
                        lambda *a, **kw: seen.append(kw["smooth"]))
    lat0, lon0 = centre(2, *K2, 320, 320)
    lay = _layer(write_pack(tmp_path / "p.pack", _tiles_k2()))
    x = _xf(lat0, lon0, 5.0, rot=0.4)
    lay._store((lay._key(x),), lay._work((lay._key(x), x.lat0, x.lon0,
                                          x.range_nm, x.w, x.cover_h,
                                          x.range_px)))
    lay.paint(None, x)
    lay.paint(None, _xf(lat0, lon0, 5.3, rot=0.4))
    assert seen == [False, True]


def test_layer_hides_above_its_range_gate(qapp, tmp_path):
    lat0, lon0 = centre(2, *K2, 320, 320)
    lay = _layer(write_pack(tmp_path / "p.pack", _tiles_k2()), charts_max_nm=20)
    posted = []
    lay._post = posted.append
    out = QImage(400, 400, QImage.Format.Format_ARGB32)
    p = QPainter(out)
    x = _xf(lat0, lon0, 30.0)
    x.defer_render = False
    lay.paint(p, x)
    assert posted == [] and lay.is_settled(x)
    x = _xf(lat0, lon0, 20.0)
    x.defer_render = False
    lay.paint(p, x)
    p.end()
    assert len(posted) == 1 and not lay.is_settled(x)


def test_layer_without_a_pack_draws_nothing(qapp, tmp_path):
    lay = _layer(tmp_path / "none")
    assert lay.tiles is None
    x = _xf(39.6, -104.9, 5.0)
    assert lay.is_settled(x)
    lay.paint(None, x)                       # returns before touching p


def test_window_level_follows_range(qapp):
    # The level the layer reads at each range on a 400 px panel: the
    # window's metres per pixel picked through level_for, TAC when close.
    def k_at(nm):
        return level_for(_grid(_xf(39.6, -104.9, nm))[1])
    ks = [k_at(nm) for nm in (1, 2, 5, 10, 20, 40)]
    assert ks == sorted(ks, reverse=True)
    assert ks[0] == chart_tiles.TAC_LEVEL and ks[-1] == 0


def test_window_level_follows_the_screen_not_a_capped_window(qapp):
    # CHARTSMOOTH1: on an 1880 x 1000 map the old 1024 px cap made the
    # window three screen px a pixel and read k=1 at 10 NM, k=0 from
    # 20 NM. At screen resolution it reads the level the screen shows.
    x = _xf(40.45, -105.01, 10.0, w=1880, h=1000)
    capped = window_grid(x.lat0, x.lon0, x.range_nm, x.w, x.cover_h,
                         x.range_px)[1]
    assert level_for(capped) == 1
    assert level_for(_grid(x)[1]) == 2
    x = _xf(40.45, -105.01, 20.0, w=1880, h=1000)
    assert level_for(_grid(x)[1]) == 1


def test_window_grid_exact_and_its_cap():
    # exact: one window pixel is 1/res screen px, the side rounded up.
    n, mpp, _c, lats, lons = window_grid(40.0, -105.0, 10.0, 800, 480, 240,
                                         exact=True, max_n=4096)
    px_per_m = 240 / (10.0 * 1852.0)
    assert math.isclose(mpp, 1.0 / px_per_m)
    assert n == math.ceil(math.hypot(800, 480) * 1.25)
    assert math.isclose((lats[0] - lats[1]) * M_PER_DEG_LAT, mpp)
    # Past max_n it is the capped window, as without exact.
    assert window_grid(40.0, -105.0, 10.0, 800, 480, 240, exact=True,
                       max_n=1024)[:2] == window_grid(
                           40.0, -105.0, 10.0, 800, 480, 240, max_n=1024)[:2]


# --- an opaque chart hides what is under it (CHARTSMOOTH1) ---------------------

class _Under(moving_map.layers.MapLayer):
    """A layer under the chart that paints green and records its calls."""
    id = "under_probe"
    z = 0

    def __init__(self):
        super().__init__()
        self.calls = []

    def paint(self, p, x):
        self.calls.append("paint")
        p.fillRect(0, 0, int(x.w), int(x.h), QColor(0, 255, 0))

    def paint_hidden(self, p, x):
        self.calls.append("hidden")


def _chart_map(qtbot, tiles, range_nm=1.0):
    lat0, lon0 = centre(2, *K2, 320, 320)
    m = moving_map.MovingMap()
    qtbot.addWidget(m)
    m.layer_charts = True
    m.charts_path = str(tiles)
    m.map_style = "vfr"          # CHARTSTYLE1: the chart is on only in VFR
    m.range_nm = range_nm
    m.resize(400, 300)
    m._lat, m._lon, m._track = lat0, lon0, 30.0
    m._build_layers()
    lay = {layer.id: layer for layer in m._layers}["charts"]
    assert m.layer_visible(lay)
    x = m._transform()
    job = (lay._key(x), x.lat0, x.lon0, x.range_nm, x.w, x.cover_h,
           x.range_px)
    lay._store(job, lay._work(job))           # the window, published
    under = _Under()
    m._layers.insert(0, under)
    return m, lay, under


def _paint(m):
    img = QImage(m.width(), m.height(), QImage.Format.Format_RGB32)
    p = QPainter(img)
    m._layer_gen += 1                          # a fresh layer image
    m._paint_layers(p)
    p.end()
    return img


def test_an_opaque_chart_skips_the_layers_under_it(fix, qtbot, tmp_path,
                                                   monkeypatch):
    m, lay, under = _chart_map(qtbot, write_pack(tmp_path / "p.pack",
                                                 _tiles_k2()))
    assert lay.covers(m._transform())
    skipped = _paint(m)
    assert under.calls == ["hidden"]           # kept current, not blitted
    # The same frame with the skip off: the green under it never shows.
    monkeypatch.setattr(lay, "covers", lambda x: False)
    under.calls.clear()
    drawn = _paint(m)
    assert under.calls == ["paint"]
    assert skipped == drawn
    assert skipped.pixelColor(5, 5).rgba() == RED


def test_a_hole_off_the_view_still_hides_what_is_under(fix, qtbot, tmp_path,
                                                       monkeypatch):
    # At 3 NM the turned 400 x 300 view lies inside the one tile, but the
    # window (1.25x the view's diagonal) runs past its edge: the image has
    # clear pixels, none of them on screen, so the skip still holds.
    m, lay, under = _chart_map(qtbot, write_pack(tmp_path / "p.pack",
                                                 _tiles_k2()), range_nm=3.0)
    assert lay._img[0].format() == QImage.Format.Format_ARGB32_Premultiplied
    assert lay._clear.any()
    skipped = _paint(m)
    assert under.calls == ["hidden"]
    monkeypatch.setattr(lay, "covers", lambda x: False)
    assert _paint(m) == skipped


def test_a_chart_with_a_hole_skips_nothing(fix, qtbot, tmp_path):
    # Range wide enough that the window runs off the one tile: clear
    # pixels, so the window is not RGB32 and hides nothing.
    m, lay, under = _chart_map(qtbot, write_pack(tmp_path / "p.pack",
                                                 _tiles_k2()), range_nm=20.0)
    assert not lay.covers(m._transform())
    _paint(m)
    assert under.calls == ["paint"]


def test_terrain_under_a_chart_keeps_requesting_its_window(qapp):
    # Hidden, the relief still asks for the window at the new pose, so it
    # is there the moment the chart stops covering (zoomed past its gate).
    from types import SimpleNamespace

    from pyefis.instruments.map.layers.terrain import TerrainLayer
    t = TerrainLayer()
    t._cache = object()                         # a tile source
    t._owner = SimpleNamespace(_alt_ft=1000.0, terrain_mode="relief")
    posted = []
    t._post = posted.append
    x = _xf(39.6, -104.9, 5.0)
    x.defer_render = False
    t.paint_hidden(None, x)                     # no painter is touched
    assert len(posted) == 1 and posted[0][0] == t._key(x)
