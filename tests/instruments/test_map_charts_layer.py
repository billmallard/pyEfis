"""SECT7 (pyEfis #819): the moving map's VFR chart layer
(map/layers/charts.py). Packs are built in the test, as in
test_map_chart_tiles."""
import numpy as np
from PyQt6.QtGui import QImage, QPainter

from pyefis.instruments import map as moving_map
from pyefis.instruments.map import chart_tiles
from pyefis.instruments.map.chart_tiles import level_for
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


def _xf(lat, lon, range_nm, w=400, h=400):
    x = moving_map.MapTransform(lat, lon, range_nm, 0.0, w, h, 0.5)
    x.defer_render = True
    return x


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
    img, meta = lay._work(job)
    n, mpp, _c, lats, lons = window_grid(x.lat0, x.lon0, x.range_nm, x.w,
                                         x.cover_h, x.range_px)
    assert (img.width(), img.height()) == (n, n) and meta == (lat0, lon0, mpp)
    # The k=2 tile spans 0.25 deg (~15 NM): it fills the 5 NM window's
    # centre; pixels off the tile, where the pack has nothing, are clear.
    assert img.pixelColor(n // 2, n // 2).rgba() == RED
    inside = (((lats > K2[0] / 4.0) & (lats < (K2[0] + 1) / 4.0))[:, None]
              & ((lons > K2[1] / 4.0) & (lons < (K2[1] + 1) / 4.0))[None, :])
    assert inside.any() and not inside.all()
    alpha = np.array([[img.pixelColor(c, r).alpha() for c in range(0, n, 37)]
                      for r in range(0, n, 37)])
    assert (alpha[inside[::37, ::37]] == 255).all()
    assert (alpha[~inside[::37, ::37]] == 0).all()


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
        x = _xf(39.6, -104.9, nm)
        mpp = window_grid(x.lat0, x.lon0, x.range_nm, x.w, x.cover_h,
                          x.range_px)[1]
        return level_for(mpp)
    ks = [k_at(nm) for nm in (1, 2, 5, 10, 20, 40)]
    assert ks == sorted(ks, reverse=True)
    assert ks[0] == chart_tiles.TAC_LEVEL and ks[-1] == 0
