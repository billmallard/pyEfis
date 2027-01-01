#  SPDX-License-Identifier: GPL-2.0-or-later
"""FIS-B NEXRAD radar layer on the moving map (WXD4, CAP-402, pyEfis #656).

Requirements are WX-RADAR-* in docs/weather_radar_spec.md. The golden
reply, ``weather/data/nexrad_reply_tg30.json.gz``, is what fix-gateway's own
decoder, store and ``@xnexrad`` box reply give for fisb-decode's tg30
capture (``weather/data/make_nexrad_reply.py``): 2,274 real blocks, both
products, levels 0 to 7.
"""

import gzip
import hashlib
import json
import math
import os
import random

import numpy as np
import pytest
from PyQt6.QtCore import QPointF
from PyQt6.QtGui import QColor, QFont, QFontMetricsF, QImage, QPainter
from PyQt6.QtWidgets import QWidget

from pyefis import weather_client
from pyefis.instruments import map as moving_map
from pyefis.instruments.map.layers import nexrad as nx
from pyefis.instruments.map.perf import MapPerfStats

DATA = os.path.join(os.path.dirname(__file__), "weather", "data",
                    "nexrad_reply_tg30.json.gz")

# the tg30 capture's radar: regional blocks round 40N 85W, CONUS over the US
LAT, LON = 40.5, -85.0


@pytest.fixture(scope="module")
def reply():
    with gzip.open(DATA, "rt") as f:
        return json.load(f)


def _copy(reply):
    return json.loads(json.dumps(reply))


# ---------------------------------------------------------------------------
# An independent, one-point-at-a-time reading of the reply, for the goldens:
# the newest image's block at the point wins, a CONUS level 0 ("no data")
# never covers what is under it, and an empty block is level 0.
# ---------------------------------------------------------------------------
def _level_at(reply, lat, lon):
    best = None                       # (observed, order, level)
    for b in reply["blocks"]:
        if b["state"] != "current":
            continue
        if not (b["south"] < lat <= b["north"] and b["west"] <= lon < b["east"]):
            continue
        if b["bins"] is None:
            level = 0
        else:
            row = min(3, int((b["north"] - lat) / (b["north"] - b["south"]) * 4))
            col = min(31, int((lon - b["west"]) / (b["east"] - b["west"]) * 32))
            level = int(b["bins"][row * 32 + col])
            if b["product"] == 64 and level == 0:
                continue
        rank = (b["observed"], 0 if b["product"] == 64 else 1)
        if best is None or rank >= best[:2]:
            best = rank + (level,)
    return 0 if best is None else best[2]


def _pixel_latlon(lat0, lon0, n, mpp, i, j):
    half = (n - 1) / 2.0
    lat = lat0 - (j + 0.5 - half) * mpp / nx.M_PER_DEG_LAT
    lon = lon0 + (i + 0.5 - half) * mpp / (
        nx.M_PER_DEG_LAT * math.cos(math.radians(lat0)))
    return lat, lon


@pytest.mark.parametrize("range_nm", [10.0, 40.0, 160.0])
def test_golden_every_sampled_pixel_matches_the_reply(reply, range_nm):
    """WX-RADAR-001: each pixel shows the level of the bin under its centre,
    against a point-by-point reading of the gateway's reply. 4,000 random
    pixels plus every pixel the raster colours."""
    n, mpp, _half = nx.window_geometry(LAT, LON, range_nm, 800, 480, 240)
    levels, drawn, _ = nx.rasterize(nx.drawable_blocks(reply), LAT, LON, n, mpp)
    assert drawn, "the window holds blocks"
    rng = random.Random(7)
    pts = {(rng.randrange(n), rng.randrange(n)) for _ in range(4000)}
    wet = np.argwhere(levels >= 2)
    pts |= {(int(i), int(j)) for j, i in wet[::max(1, len(wet) // 3000)]}
    bad = []
    for i, j in pts:
        lat, lon = _pixel_latlon(LAT, LON, n, mpp, i, j)
        want = _level_at(reply, lat, lon)
        if levels[j, i] != want:
            bad.append((i, j, int(levels[j, i]), want))
    assert not bad[:5], "%d of %d pixels differ" % (len(bad), len(pts))


def test_golden_window_holds_every_level_band(reply):
    """The 160 NM window over the capture draws all four colour bands, so
    the goldens above are not passing on an empty picture."""
    n, mpp, _ = nx.window_geometry(LAT, LON, 160.0, 800, 480, 240)
    levels, _, _ = nx.rasterize(nx.drawable_blocks(reply), LAT, LON, n, mpp)
    counts = np.bincount(levels.ravel(), minlength=8)
    assert counts[2] and counts[3] and counts[4] + counts[5] \
        and counts[6] + counts[7]


# Pinned level grids: a change to how the reply is drawn shows up here, and
# the point-by-point goldens above say whether it is right.
PINNED = {
    40.0: "590a3f084b26f3155d6d4ae0b316f2214e14c8361b6716440a0d13aef5e3a276",
    160.0: "31a8b60326da9822bdd07d7c7c7ca5ed7bc44931b222dc1f2bf2c801c3394bd1",
}


@pytest.mark.parametrize("range_nm", sorted(PINNED))
def test_golden_level_grid_is_pinned(reply, range_nm):
    n, mpp, _ = nx.window_geometry(LAT, LON, range_nm, 800, 480, 240)
    levels, _, _ = nx.rasterize(nx.drawable_blocks(reply), LAT, LON, n, mpp)
    digest = hashlib.sha256(levels.tobytes()).hexdigest()
    assert digest == PINNED[range_nm]


# ---------------------------------------------------------------------------
# colours and level rules
# ---------------------------------------------------------------------------
def test_levels_map_to_green_yellow_red_magenta():
    """WX-RADAR-002: level 2 green, 3 yellow, 4-5 red, 6-7 magenta; below
    20 dBZ (levels 0 and 1) is not drawn."""
    def rgb(v):
        return ((v >> 16) & 255, (v >> 8) & 255, v & 255, v >> 24)
    lut = [rgb(int(v)) for v in nx.LEVEL_ARGB]
    assert lut[0][3] == 0 and lut[1][3] == 0
    assert lut[2][:3] == (0, 200, 0)
    assert lut[3][:3] == (255, 255, 0)
    assert lut[4][:3] == lut[5][:3] == (255, 0, 0)
    assert lut[6][:3] == lut[7][:3] == (255, 0, 255)
    assert all(c[3] == nx.FILL_ALPHA for c in lut[2:])
    assert [b[3] for b in nx.BANDS] == ["20", "30", "40", "50+"]


def _block(product, north, west, bins, observed="2020-10-30T08:58:00Z",
           state="current", height=None, width=None):
    height = height if height is not None else (4 / 60 if product == 63 else 20 / 60)
    width = width if width is not None else (0.8 if product == 63 else 4.0)
    return {"product": product, "block": 1, "scale": 0 if product == 63 else 1,
            "north": north, "south": north - height, "west": west,
            "east": west + width, "observed": observed, "state": state,
            "bins": bins}


def _raster(blocks, lat0=40.0, lon0=-85.0, n=200, mpp=300.0):
    """``(levels, drawn)``; ``_no_data`` gives the third grid."""
    return nx.rasterize(nx.drawable_blocks({"blocks": blocks}), lat0, lon0,
                        n, mpp)[:2]


def _no_data(blocks, lat0=40.0, lon0=-85.0, n=200, mpp=300.0, **kw):
    return nx.rasterize(nx.drawable_blocks({"blocks": blocks}), lat0, lon0,
                        n, mpp, **kw)[2]


def _at(levels, lat, lon, lat0=40.0, lon0=-85.0, n=200, mpp=300.0):
    half = (n - 1) / 2.0
    j = int((lat0 - lat) * nx.M_PER_DEG_LAT / mpp + half)
    i = int((lon - lon0) * nx.M_PER_DEG_LAT * math.cos(math.radians(lat0))
            / mpp + half)
    return int(levels[j, i])


@pytest.mark.parametrize("state", ["old", "future", "", None, "CURRENT"])
def test_a_block_not_current_is_never_drawn(state):
    """WX-RADAR-004: the gateway sends current blocks only; anything else,
    an unknown state included, is not drawn."""
    levels, drawn = _raster([_block(63, 40.05, -85.2, "7" * 128, state=state)])
    assert not levels.any() and drawn == []


def test_the_newer_image_wins_where_products_overlap():
    conus = _block(64, 40.2, -86.0, "6" * 128, observed="2020-10-30T08:54:00Z")
    regional = _block(63, 40.05, -85.2, "2" * 128, observed="2020-10-30T08:58:00Z")
    levels, _ = _raster([regional, conus])
    assert _at(levels, 40.02, -84.9) == 2           # regional is newer
    assert _at(levels, 39.95, -85.6) == 6           # CONUS outside it
    levels, _ = _raster([dict(regional, observed="2020-10-30T08:50:00Z"), conus])
    assert _at(levels, 40.02, -84.9) == 6           # now CONUS is newer


def test_a_block_a_newer_one_covers_is_not_drawn():
    """The legend's oldest time counts only blocks that show (WX-RADAR-005)."""
    conus = _block(64, 40.2, -86.0, "6" * 128, observed="2020-10-30T08:54:00Z")
    regional = _block(63, 40.05, -85.2, "2" * 128, observed="2020-10-30T08:58:00Z")
    _levels, drawn = _raster([conus, regional], lat0=40.02, lon0=-84.8,
                             n=40, mpp=100.0)
    assert drawn == ["2020-10-30T08:58:00Z"]


def test_an_empty_newer_block_clears_older_returns():
    """The store's rule: the rain has moved on."""
    conus = _block(64, 40.2, -86.0, "6" * 128, observed="2020-10-30T08:54:00Z")
    empty = _block(63, 40.05, -85.2, None, observed="2020-10-30T08:58:00Z")
    levels, drawn = _raster([conus, empty])
    assert _at(levels, 40.02, -84.9) == 0
    assert len(drawn) == 2


def test_conus_no_data_never_covers_an_older_block():
    regional = _block(63, 40.05, -85.2, "3" * 128, observed="2020-10-30T08:50:00Z")
    conus = _block(64, 40.2, -86.0, "0" * 128, observed="2020-10-30T08:54:00Z")
    levels, _ = _raster([regional, conus])
    assert _at(levels, 40.02, -84.9) == 3


@pytest.mark.parametrize("bins", ["9" * 128, "1" * 127, "a" * 128, 5])
def test_a_malformed_block_is_skipped(bins):
    levels, drawn = _raster([_block(63, 40.05, -85.2, bins)])
    assert not levels.any() and drawn == []


def test_bins_run_west_to_east_then_north_to_south():
    bins = ["0"] * 128
    bins[0] = "7"            # north-west bin
    bins[3 * 32 + 31] = "5"  # south-east bin
    b = _block(63, 40.0 + 4 / 60, -85.0, "".join(bins))
    kw = dict(lat0=40.0 + 2 / 60, lon0=-84.6, n=400, mpp=250.0)
    levels, _ = _raster([b], **kw)
    assert _at(levels, 40.0 + 3.5 / 60, -85.0 + 0.75 / 60, **kw) == 7
    assert _at(levels, 40.0 + 0.5 / 60, -84.2 - 0.75 / 60, **kw) == 5
    assert _at(levels, 40.0 + 0.5 / 60, -85.0 + 0.75 / 60, **kw) == 0


# ---------------------------------------------------------------------------
# the layer: worker, legend, staleness, toggle
# ---------------------------------------------------------------------------
class _Owner(QWidget):
    def __init__(self):
        super().__init__()
        self.perf = MapPerfStats()
        self.frames = 0
        self.layer_nexrad = True
        self.nexrad_control = True
        self.nexrad_refresh_s = 15.0
        self.toggled = []

    def request_frame(self):
        self.frames += 1

    def set_layer(self, lid, on=None):
        self.toggled.append(lid)
        self._layer.on_toggle(not self._layer.enabled)
        return True


class _Gateway:
    """Stands in for weather_client.request_nexrad."""

    def __init__(self, reply, status=weather_client.OK):
        self.reply = reply
        self.status = status
        self.boxes = []

    def __call__(self, south, west, north, east):
        box = "%.4f,%.4f,%.4f,%.4f" % (south, west, north, east)
        self.boxes.append((south, west, north, east))
        if self.status != weather_client.OK:
            return weather_client.WeatherResult(self.status, box)
        return weather_client.WeatherResult(weather_client.OK, box,
                                            reply=_copy(self.reply))


def _layer(qtbot, gateway, refresh=15.0):
    owner = _Owner()
    owner.nexrad_refresh_s = refresh
    qtbot.addWidget(owner)
    layer = nx.NexradLayer()
    owner._layer = layer
    layer.configure(owner)
    layer.enabled = True
    layer._request_fn = gateway
    return layer, owner


def _xform(lat=LAT, lon=LON, range_nm=40.0, w=400, h=400):
    return moving_map.MapTransform(lat, lon, range_nm, 0.0, w, h, 0.5)


def _queue(layer, x):
    """What paint() does, without starting the worker thread."""
    with layer._lock:
        layer._job = (layer._key(x), x.lat0, x.lon0, x.range_nm, x.w,
                      x.cover_h, x.range_px)


def _paint(layer, x):
    img = QImage(int(x.w), int(x.h), QImage.Format.Format_RGB32)
    img.fill(QColor(0, 0, 0))
    p = QPainter(img)
    layer._worker = object()            # paint must not start a thread here
    layer.paint(p, x)
    p.end()
    return img


@pytest.fixture
def state():
    return {"rendered": None, "last_try": None, "shown": None}


def test_layer_is_off_by_default_and_named_radar():
    layer = nx.NexradLayer()
    assert layer.enabled is False and layer.id == "nexrad"


def test_a_still_mosaic_is_rasterised_once(qtbot, reply, state, monkeypatch):
    """WX-RADAR-009: the worker asks again every refresh, and re-renders
    only when the blocks or the window change."""
    gw = _Gateway(reply)
    layer, owner = _layer(qtbot, gw, refresh=15.0)
    x = _xform()
    _queue(layer, x)
    t = [1000.0]
    monkeypatch.setattr(nx.time, "monotonic", lambda: t[0])
    assert layer._step(state) is True
    for _ in range(5):
        t[0] += 15.0
        assert layer._step(state) is False      # nothing moved: no repaint
    stats = owner.perf.layer("nexrad")
    assert len(gw.boxes) == 6 and stats.jobs_started == 1
    # a block changes: one render
    gw.reply = _copy(reply)
    gw.reply["blocks"][0]["bins"] = "7" * 128
    gw.reply["sequence"] += 1
    t[0] += 15.0
    assert layer._step(state) is True
    assert stats.jobs_started == 2


def test_a_block_that_drops_out_is_a_change_even_at_the_same_sequence(
        qtbot, reply, state, monkeypatch):
    gw = _Gateway(reply)
    layer, owner = _layer(qtbot, gw)
    _queue(layer, _xform(range_nm=160.0))
    t = [1000.0]
    monkeypatch.setattr(nx.time, "monotonic", lambda: t[0])
    layer._step(state)
    gw.reply = _copy(reply)
    del gw.reply["blocks"][0]                   # went old, not purged yet
    t[0] += 15.0
    layer._step(state)
    assert owner.perf.layer("nexrad").jobs_started == 2


def test_zooming_in_inside_the_last_box_renders_without_asking(
        qtbot, reply, state, monkeypatch):
    gw = _Gateway(reply)
    layer, owner = _layer(qtbot, gw)
    t = [1000.0]
    monkeypatch.setattr(nx.time, "monotonic", lambda: t[0])
    _queue(layer, _xform(range_nm=80.0))
    layer._step(state)
    _queue(layer, _xform(range_nm=20.0))
    t[0] += 1.0
    assert layer._step(state) is True
    assert len(gw.boxes) == 1
    assert owner.perf.layer("nexrad").jobs_started == 2


def test_the_request_box_covers_the_window_image(qtbot, reply, state):
    gw = _Gateway(reply)
    layer, _ = _layer(qtbot, gw)
    x = _xform(range_nm=40.0)
    _queue(layer, x)
    layer._step(state)
    s, w, n, e = gw.boxes[0]
    for px, py in ((0, 0), (x.w, 0), (0, x.h), (x.w, x.h)):
        lat, lon = x.to_world(px, py)
        assert s < lat < n and w < lon < e


def test_paint_blits_the_radar_registered_to_the_map(qtbot, state):
    """A level-7 block drawn where the map puts its corner coordinates."""
    blk = _block(63, LAT + 0.2, LON - 0.4, "7" * 128)
    gw = _Gateway({"now": "2020-10-30T09:00:00Z", "fisb": {"receiving": True},
                   "sequence": 1, "truncated": False, "blocks": [blk]})
    layer, _ = _layer(qtbot, gw)
    x = _xform(range_nm=40.0)
    _queue(layer, x)
    layer._step(state)
    img = _paint(layer, x)
    inside = x.to_screen(LAT + 0.2 - 2 / 60, LON)
    outside = x.to_screen(LAT + 0.2 + 2 / 60, LON)
    c = img.pixelColor(int(inside.x()), int(inside.y()))
    assert c.red() > 150 and c.blue() > 150 and c.green() < 60   # magenta
    assert img.pixelColor(int(outside.x()), int(outside.y())) == QColor(0, 0, 0)


def test_legend_names_the_oldest_block_drawn_and_the_caveat(qtbot, reply, state):
    """WX-RADAR-005/006: the oldest time among the blocks drawn, and that
    radar is older than its time stamp (AC 00-63B 8.2.1), in the words Bill
    settled on AER-7050: under the time, ``Echoes may be older than shown``."""
    gw = _Gateway(reply)
    layer, _ = _layer(qtbot, gw)
    _queue(layer, _xform(range_nm=160.0))
    layer._step(state)
    lines = [t for t, _ in layer.legend_lines()]
    assert lines == ["RADAR 300854Z", "Echoes may be older than shown"]
    assert nx.CAVEAT == "Echoes may be older than shown"


def test_legend_oldest_follows_the_window(qtbot, reply, state):
    """Over the regional blocks only (a 2 NM window inside one), the oldest
    drawn is the regional image, 08:58."""
    gw = _Gateway(reply)
    layer, _ = _layer(qtbot, gw)
    regional = [b for b in reply["blocks"] if b["product"] == 63]
    b = regional[len(regional) // 2]
    lat = (b["north"] + b["south"]) / 2
    lon = (b["west"] + b["east"]) / 2
    _queue(layer, _xform(lat=lat, lon=lon, range_nm=1.0, w=100, h=100))
    layer._step(state)
    assert layer.legend_lines()[0][0] == "RADAR 300858Z"


def test_truncated_reply_says_partial(qtbot, reply, state):
    r = _copy(reply)
    r["truncated"] = True
    layer, _ = _layer(qtbot, _Gateway(r))
    _queue(layer, _xform(range_nm=160.0))
    layer._step(state)
    assert ("PARTIAL: zoom in for all", nx.ALERT_COLOR) in layer.legend_lines()


def test_no_fisb_reception_is_annunciated_and_radar_still_drawn(qtbot, reply, state):
    r = _copy(reply)
    r["fisb"] = {"last_uplink": "2020-10-30T09:00:17Z", "receiving": False}
    layer, _ = _layer(qtbot, _Gateway(r))
    x = _xform(range_nm=160.0)
    _queue(layer, x)
    layer._step(state)
    assert layer.legend_lines()[0] == ("NO FIS-B: last uplink 300900Z", nx.ALERT_COLOR)
    assert not layer.stale()


@pytest.mark.parametrize("status,text", [
    (weather_client.NO_STORE, "NO FIS-B: no receiver on the gateway"),
    (weather_client.UNKNOWN_COMMAND, "NO RADAR: gateway too old"),
    (weather_client.NO_GATEWAY, "NO RADAR: no answer from gateway"),
])
def test_a_failed_request_draws_nothing_and_says_why(qtbot, reply, state, status, text):
    layer, _ = _layer(qtbot, _Gateway(reply, status=status))
    x = _xform()
    _queue(layer, x)
    layer._step(state)
    assert layer.legend_lines() == [(text, nx.ALERT_COLOR)]
    assert layer.stale()
    img = _paint(layer, x)
    assert not _radar_colours(img)
    assert _hatched_share(img) > 0.1             # WX-RADAR-015: unknown


def test_no_store_after_a_good_reply_takes_the_radar_off_at_once(
        qtbot, reply, state, monkeypatch):
    gw = _Gateway(reply)
    layer, _ = _layer(qtbot, gw)
    t = [1000.0]
    monkeypatch.setattr(nx.time, "monotonic", lambda: t[0])
    _queue(layer, _xform(range_nm=160.0))
    layer._step(state)
    assert not layer.stale()
    gw.status = weather_client.NO_STORE
    t[0] += 15.0
    assert layer._step(state) is True
    assert layer.stale()


def test_no_good_reply_for_three_periods_takes_the_radar_off(
        qtbot, reply, state, monkeypatch):
    """WX-RADAR-008: the picture is held through a missed answer or two, and
    taken off, with NOT UPDATED, after three refresh periods."""
    gw = _Gateway(reply)
    layer, owner = _layer(qtbot, gw, refresh=10.0)
    t = [1000.0]
    monkeypatch.setattr(nx.time, "monotonic", lambda: t[0])
    x = _xform(range_nm=160.0)
    _queue(layer, x)
    layer._step(state)
    gw.status = weather_client.NO_GATEWAY
    t[0] += 29.0
    layer._step(state)
    assert not layer.stale()
    lit = _paint(layer, x)
    assert _radar_colours(lit)
    t[0] += 2.0                                  # 31 s since the good reply
    assert layer._step(state) is True            # a repaint is asked for
    assert layer.stale()
    assert layer.legend_lines()[0] == ("RADAR NOT UPDATED", nx.ALERT_COLOR)
    # no returns are drawn, and the window is hatched no radar data
    # (WX-RADAR-015)
    dark = _paint(layer, x)
    assert not _radar_colours(dark)
    assert _hatched_share(dark) > 0.1


def test_legend_and_toggle_are_drawn_and_tappable(qtbot, reply, state):
    """WX-RADAR-010: with nexrad_control the legend toggles the layer off
    and RADAR OFF toggles it back on."""
    layer, owner = _layer(qtbot, _Gateway(reply))
    x = _xform(range_nm=160.0)
    _queue(layer, x)
    layer._step(state)
    img = QImage(400, 400, QImage.Format.Format_RGB32)
    img.fill(QColor(0, 0, 0))
    p = QPainter(img)
    targets = []
    layer.paint_overlay(p, x, targets)
    p.end()
    assert len(targets) == 1
    rect, cb = targets[0]
    assert rect.right() <= 400 and rect.bottom() <= 400
    assert rect.left() > 0 and rect.top() > 200            # bottom right
    cb()
    assert owner.toggled == ["nexrad"] and layer.enabled is False
    targets = []
    p = QPainter(img)
    layer.paint_overlay(p, x, targets)
    p.end()
    assert len(targets) == 1
    targets[0][1]()
    assert layer.enabled is True


def test_without_control_the_off_layer_draws_nothing(qtbot, reply):
    layer, owner = _layer(qtbot, _Gateway(reply))
    owner.nexrad_control = False
    layer.configure(owner)
    layer.enabled = False
    img = QImage(400, 400, QImage.Format.Format_RGB32)
    img.fill(QColor(0, 0, 0))
    p = QPainter(img)
    targets = []
    layer.paint_overlay(p, _xform(), targets)
    p.end()
    assert targets == []
    assert img.pixelColor(390, 390) == QColor(0, 0, 0)


def test_legend_text_carries_no_tactical_cue(qtbot, reply, state):
    """AIM 7-1-9 d.4: the radar is strategic. The legend never gives a
    distance, bearing or time to a cell."""
    layer, _ = _layer(qtbot, _Gateway(reply))
    _queue(layer, _xform(range_nm=160.0))
    layer._step(state)
    text = " ".join(t for t, _ in layer.legend_lines()).upper()
    for word in ("NM", "BRG", "CELL", "AHEAD", "AVOID", "MIN"):
        assert word not in text.split()


# ---------------------------------------------------------------------------
# the map widget
# ---------------------------------------------------------------------------
def test_map_builds_the_layer_off_and_layer_nexrad_turns_it_on(fix, qtbot):
    w = moving_map.MovingMap()
    qtbot.addWidget(w)
    w._build_layers()
    lay = {layer.id: layer for layer in w._layers}["nexrad"]
    assert lay.enabled is False
    w2 = moving_map.MovingMap()
    qtbot.addWidget(w2)
    w2.layer_nexrad = True
    w2.nexrad_control = True
    w2._build_layers()
    lay = {layer.id: layer for layer in w2._layers}["nexrad"]
    assert lay.enabled is True and lay.control is True
    assert w2.set_layer("nexrad") is True and lay.enabled is False


def test_nd_lists_wxr_while_the_radar_is_on():
    from pyefis.instruments.map import nd
    assert [[t for t, _ in line] for line in nd.bottom_left({"nexrad"})] == [["WXR"]]


# --- WXNET2 (pyEfis #735): the legend names a source other than FIS-B ------

def _sourced(reply, source, fetching=True):
    r = _copy(reply)
    if source is not None:
        r["source"] = source
    if source not in (None, "fisb"):
        r["fisb"] = None
        r["internet"] = {"last_fetch": "2020-10-30T09:00:17Z", "fetching": fetching}
    return r


@pytest.mark.parametrize("source,first", [
    (None, "RADAR 300854Z"),
    ("fisb", "RADAR 300854Z"),
    ("internet", "RADAR (NET) 300854Z"),
    ("xplane", "RADAR (xplane) 300854Z"),
])
def test_legend_first_line_names_a_source_other_than_fisb(qtbot, reply, state,
                                                          source, first):
    """WX-RADAR-014: FIS-B, or a gateway that names no source, reads as
    before; the internet source is ``RADAR (NET)``, an unknown one shown as
    sent. The age caveat stays."""
    layer, _ = _layer(qtbot, _Gateway(_sourced(reply, source)))
    _queue(layer, _xform(range_nm=160.0))
    layer._step(state)
    assert [t for t, _ in layer.legend_lines()] == [first, nx.CAVEAT]
    assert not layer.stale()


def test_legend_with_no_blocks_still_names_the_source(qtbot, state):
    gw = _Gateway({"now": "2020-10-30T09:00:00Z", "source": "internet",
                   "fisb": None, "internet": {"fetching": True},
                   "sequence": 1, "truncated": False, "blocks": []})
    layer, _ = _layer(qtbot, gw)
    _queue(layer, _xform(range_nm=40.0))
    layer._step(state)
    assert layer.legend_lines()[0][0] == "RADAR (NET): no blocks in view"


def test_a_failing_internet_source_says_no_net_wx_never_no_fisb(qtbot, reply, state):
    """WX-RADAR-014: the internet source's ``fetching`` false is its own
    banner, with the last fetch; the blocks it still holds stay drawn."""
    layer, _ = _layer(qtbot, _Gateway(_sourced(reply, "internet", fetching=False)))
    _queue(layer, _xform(range_nm=160.0))
    layer._step(state)
    lines = layer.legend_lines()
    assert lines[0] == ("NO NET WX: last fetch 300900Z", nx.ALERT_COLOR)
    assert lines[1][0] == "RADAR (NET) 300854Z"
    assert not any("FIS-B" in t for t, _ in lines)
    assert not layer.stale()


# --- WXD4b (pyEfis #710): no radar data is drawn as no data ----------------

def _rgb(img):
    img = img.convertToFormat(QImage.Format.Format_RGB32)
    a = np.frombuffer(img.constBits().asstring(img.sizeInBytes()), np.uint8)
    return a.reshape(img.height(), img.bytesPerLine() // 4, 4)[:, :img.width(), 2::-1]


def _radar_colours(img):
    """Pixels in a radar colour (green, yellow, red, magenta: saturated)."""
    a = _rgb(img).astype(int)
    return int(((a.max(axis=2) - a.min(axis=2)) > 100).sum())


def _hatched_share(img):
    """The share of pixels in the crosshatch's grey, over black."""
    a = _rgb(img).astype(int)
    grey = (a[..., 0] == a[..., 1]) & (a[..., 1] == a[..., 2]) \
        & (a[..., 0] > 40) & (a[..., 0] < 200)
    return float(grey.mean())


def _no_data_at(reply, lat, lon):
    """The independent reading: a point has no radar data when no current
    block covers it, or only CONUS bins at level 0 do."""
    for b in reply["blocks"]:
        if b["state"] != "current":
            continue
        if not (b["south"] < lat <= b["north"] and b["west"] <= lon < b["east"]):
            continue
        if b["bins"] is None or b["product"] == 63:
            return False
        row = min(3, int((b["north"] - lat) / (b["north"] - b["south"]) * 4))
        col = min(31, int((lon - b["west"]) / (b["east"] - b["west"]) * 32))
        if b["bins"][row * 32 + col] != "0":
            return False
    return True


# the Gulf of Mexico off Louisiana: the CONUS image's level-0 bins over the
# water south of the radars' reach, beside measured clear air inland
GULF = (27.0, -92.0)


@pytest.mark.parametrize("centre,range_nm", [
    ((LAT, LON), 160.0), (GULF, 160.0), (GULF, 40.0), ((52.5, -95.0), 160.0)])
def test_golden_no_data_is_where_no_block_speaks(reply, centre, range_nm):
    """WX-RADAR-015 over the tg30 reply: a pixel is no radar data exactly
    when the point-by-point reading finds no block, or only CONUS level 0,
    under its centre. 4,000 random pixels plus a sample of every no-data
    one."""
    lat0, lon0 = centre
    n, mpp, _half = nx.window_geometry(lat0, lon0, range_nm, 800, 480, 240)
    levels, _drawn, no_data = nx.rasterize(nx.drawable_blocks(reply), lat0,
                                           lon0, n, mpp)
    rng = random.Random(11)
    pts = {(rng.randrange(n), rng.randrange(n)) for _ in range(4000)}
    holes = np.argwhere(no_data)
    pts |= {(int(i), int(j)) for j, i in holes[::max(1, len(holes) // 3000)]}
    bad = []
    for i, j in pts:
        lat, lon = _pixel_latlon(lat0, lon0, n, mpp, i, j)
        if bool(no_data[j, i]) != _no_data_at(reply, lat, lon):
            bad.append((i, j, bool(no_data[j, i])))
    assert not bad[:5], "%d of %d pixels differ" % (len(bad), len(pts))
    assert not levels[no_data].any()        # no data is never a return


def test_golden_gulf_window_holds_a_hole_beside_clear_air(reply):
    """The goldens above are not passing on a window of one kind: off
    Louisiana the tg30 reply has CONUS level-0 bins, empty blocks and
    returns in one 160 NM window, and the whole capture holds 89,422 CONUS
    level-0 bins (WXD4b's 'no data')."""
    zeros = sum(b["bins"].count("0") for b in reply["blocks"]
                if b["product"] == 64 and b["bins"])
    assert zeros == 89422
    n, mpp, _ = nx.window_geometry(*GULF, 160.0, 800, 480, 240)
    levels, _, no_data = nx.rasterize(nx.drawable_blocks(reply), *GULF, n, mpp)
    assert 0.05 < no_data.mean() < 0.95
    assert ((levels == 0) & ~no_data).any()  # measured clear air
    assert (levels >= 2).any()


NO_DATA_PINNED = {
    (GULF, 160.0): "e0b5719ed1c3c89d9a3a2dabd63076b1a8fcd0ac7d8c2a4badd362b9cae3d07b",
}


def test_golden_no_data_grid_is_pinned(reply):
    n, mpp, _ = nx.window_geometry(*GULF, 160.0, 800, 480, 240)
    _, _, no_data = nx.rasterize(nx.drawable_blocks(reply), *GULF, n, mpp)
    digest = hashlib.sha256(np.packbits(no_data).tobytes()).hexdigest()
    assert digest == NO_DATA_PINNED[(GULF, 160.0)]


def test_a_synthetic_hole_is_hatched_and_clear_air_is_not():
    """WX-RADAR-015: one CONUS block whose west half is level 0 (no data)
    and east half level 1 (measured, under 20 dBZ); an empty CONUS block
    south of it; a regional block of level 0 (under 5 dBZ) north of it.
    Only the level-0 half, and the ground no block reaches, are no data."""
    west = ("0" * 16 + "1" * 16) * 4
    conus = _block(64, 40.2, -86.0, west)
    empty = _block(64, 40.2 - 20 / 60, -86.0, None)
    regional = _block(63, 40.2 + 4 / 60, -85.6, "0" * 128)
    kw = dict(lat0=40.0, lon0=-84.5, n=400, mpp=800.0)
    nd = _no_data([conus, empty, regional], **kw)

    def at(lat, lon):
        half = (kw["n"] - 1) / 2.0
        j = int((kw["lat0"] - lat) * nx.M_PER_DEG_LAT / kw["mpp"] + half)
        i = int((lon - kw["lon0"]) * nx.M_PER_DEG_LAT
                * math.cos(math.radians(kw["lat0"])) / kw["mpp"] + half)
        return bool(nd[j, i])

    assert at(40.1, -85.5)                  # CONUS level 0: the hole
    assert not at(40.1, -83.0)              # CONUS level 1: clear air
    assert not at(39.7, -85.5)              # empty block: clear air
    assert not at(40.2 + 2 / 60, -85.2)     # regional level 0: clear air
    assert at(40.6, -84.5)                  # no block at all: unknown


def test_a_newer_conus_hole_leaves_an_older_block_showing():
    """A CONUS level 0 never covers another block (WX-RADAR-003), so the
    older block's returns show and nothing there is hatched."""
    regional = _block(63, 40.05, -85.2, "3" * 128, observed="2020-10-30T08:50:00Z")
    conus = _block(64, 40.2, -86.0, "0" * 128, observed="2020-10-30T08:54:00Z")
    kw = dict(lat0=40.02, lon0=-84.8, n=40, mpp=100.0)
    levels, _ = _raster([regional, conus], **kw)
    nd = _no_data([regional, conus], **kw)
    assert (levels == 3).all() and not nd.any()


def test_internet_source_conus_level_0_is_not_hatched():
    """fix-gateway wx_online: IEM's missing value is both clear air and no
    coverage, so its CONUS level 0 is not "no data" here. Ground with no
    block is still hatched."""
    conus = _block(64, 40.2, -86.0, "0" * 128)
    kw = dict(lat0=40.0, lon0=-84.0, n=400, mpp=1000.0)
    nd = _no_data([conus], conus_no_data=False, **kw)
    half = (kw["n"] - 1) / 2.0
    j_in = int((kw["lat0"] - 40.1) * nx.M_PER_DEG_LAT / kw["mpp"] + half)
    j_out = int((kw["lat0"] - 40.6) * nx.M_PER_DEG_LAT / kw["mpp"] + half)
    i = int((-85.5 - kw["lon0"]) * nx.M_PER_DEG_LAT
            * math.cos(math.radians(kw["lat0"])) / kw["mpp"] + half)
    assert not nd[j_in, i] and nd[j_out, i]
    assert _no_data([conus], **kw)[j_in, i]  # the FIS-B reading hatches it


@pytest.mark.parametrize("lat0,lon0", [(40.0, -85.0), (40.1234, -85.4321)])
def test_the_hatch_is_anchored_to_the_ground(lat0, lon0):
    """Moving the window's centre by whole pixels moves the hatch with the
    ground, so a re-render about a new centre does not make it jump. (The
    first try counted columns from 180W at the window's own scale: a move
    of 7 pixels north slid the pattern about 7 pixels, 64% matching.)"""
    n, mpp = 300, 250.0
    a = nx.hatch_lines(lat0, lon0, n, mpp)
    for dj, di in ((7, 12), (0, 12), (7, 0)):
        b = nx.hatch_lines(lat0 - dj * mpp / nx.M_PER_DEG_LAT,
                           lon0 + di * mpp / (nx.M_PER_DEG_LAT
                                              * math.cos(math.radians(lat0))),
                           n, mpp)
        assert (a[dj:, di:] == b[:n - dj, :n - di]).mean() > 0.98
    assert 0.15 < a.mean() < 0.25           # two diagonals, 10 px apart


def test_hatch_pixels_are_the_hatch_colour_and_returns_are_not():
    levels = np.array([[0, 2], [0, 7]], dtype=np.uint8)
    hatched = np.array([[True, False], [False, False]])
    img = nx.levels_image(levels, hatched)
    assert img.pixel(0, 0) == int(nx.HATCH_ARGB)
    assert img.pixel(1, 0) == int(nx.LEVEL_ARGB[2])
    assert img.pixel(0, 1) == 0             # clear air: transparent
    c = QColor.fromRgba(img.pixel(0, 0))
    assert c.red() == c.green() == c.blue() and c.alpha() == nx.HATCH_ALPHA


def test_paint_hatches_the_hole_and_not_the_clear_air(qtbot, state):
    """On the map: a CONUS block, west half no data, east half clear;
    the hatch shows on the west half only, and on the ground beyond."""
    west = ("0" * 16 + "1" * 16) * 4
    blk = _block(64, LAT + 10 / 60, LON - 2.0, west, height=20 / 60, width=4.0)
    gw = _Gateway({"now": "2020-10-30T09:00:00Z", "fisb": {"receiving": True},
                   "sequence": 1, "truncated": False, "blocks": [blk],
                   "held": 1})
    layer, _ = _layer(qtbot, gw)
    x = _xform(range_nm=10.0)
    _queue(layer, x)
    layer._step(state)
    img = _paint(layer, x)
    a = _rgb(img).astype(int)
    grey = (a[..., 0] == a[..., 1]) & (a[..., 0] > 40)
    w_ = x.to_screen(LAT, LON - 0.1)
    e_ = x.to_screen(LAT, LON + 0.1)
    assert grey[int(w_.y()) - 15:int(w_.y()) + 15,
                int(w_.x()) - 15:int(w_.x()) + 15].mean() > 0.1
    assert not grey[int(e_.y()) - 15:int(e_.y()) + 15,
                    int(e_.x()) - 15:int(e_.x()) + 15].any()


def test_before_the_first_reply_the_window_is_hatched(qtbot, state):
    """At power-up, before the gateway answers, no position has a current
    block: the window is hatched and the legend waits for the gateway."""
    gw = _Gateway({}, status=weather_client.NO_GATEWAY)
    layer, _ = _layer(qtbot, gw)
    x = _xform()
    _queue(layer, x)
    assert layer.legend_lines()[0][0] == "RADAR: waiting for gateway"
    layer._step(state)
    assert _hatched_share(_paint(layer, x)) > 0.1


@pytest.mark.parametrize("held,line", [
    (0, "RADAR: waiting for radar"),
    (5, "RADAR: no blocks in view"),
    (None, "RADAR: no blocks in view"),     # a gateway before the field
])
def test_legend_waits_for_radar_until_the_gateway_holds_an_image(
        qtbot, state, held, line):
    """Bill, 2026-12-25 (#710): until the first image the legend says
    waiting for radar. The gateway says how many current blocks it holds
    anywhere (``held``); the display does not guess it."""
    r = {"now": "2020-10-30T09:00:00Z", "fisb": {"receiving": True},
         "sequence": 0, "truncated": False, "blocks": []}
    if held is not None:
        r["held"] = held
    layer, _ = _layer(qtbot, _Gateway(r))
    x = _xform()
    _queue(layer, x)
    layer._step(state)
    assert layer.legend_lines()[0][0] == line
    assert _hatched_share(_paint(layer, x)) > 0.1


def test_legend_names_the_hatch(qtbot, reply, state):
    """WX-RADAR-015: a key row under the dBZ bands, the crosshatch swatch
    and ``no radar data``."""
    layer, _ = _layer(qtbot, _Gateway(reply))
    x = _xform(range_nm=160.0)
    _queue(layer, x)
    layer._step(state)
    img = QImage(400, 400, QImage.Format.Format_RGB32)
    img.fill(QColor(0, 0, 0))
    p = QPainter(img)
    targets = []
    layer.paint_overlay(p, x, targets)
    p.end()
    rect = targets[0][0]
    fs = max(9, int(x.w * 0.022))
    f = QFont(x.font_family)
    f.setPixelSize(fs)
    lh = QFontMetricsF(f).height()
    pad = max(3.0, fs * 0.35)
    assert nx.NO_DATA_LABEL == "no radar data"
    # 2 text lines, the band row and the hatch row
    assert rect.height() == pytest.approx(4 * lh + 2 * pad)
    sw = int(fs * 1.1)
    swatch = nx.hatch_swatch(sw)
    assert swatch.width() == sw
    assert any(swatch.pixel(i, j) == int(nx.HATCH_ARGB)
               for i in range(sw) for j in range(sw))
    row = img.copy(int(rect.left() + pad), int(rect.bottom() - pad - lh),
                   int(sw), int(lh))
    assert _hatched_share(row) > 0.05       # the swatch, drawn
