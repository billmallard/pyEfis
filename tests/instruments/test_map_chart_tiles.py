"""SECT7 (pyEfis #819): the VFR chart tile reader and its palette-index
cache (map/chart_tiles.py).

The packs here are built in the test, in the SECT4 layout
(makerplane-data ``docs/charts.md``): ``<tier>/k<k>/<cell>/<i>_<j>.png``,
640 px tiles spanning 2^-k degrees, row 0 north."""
import json
import math
import zipfile

import numpy as np
import pytest
from PyQt6.QtCore import QBuffer, QIODevice
from PyQt6.QtGui import QImage

from pyefis.instruments.map import chart_tiles
from pyefis.instruments.map.chart_tiles import (TILE, ChartTiles, decode_tile,
                                                find_sources, level_for,
                                                member_name)

# The k=2 tile over 39.50-39.75 N, 105.00-104.75 W (Denver), and its TAC
# k=3 child in the north-west corner, 39.625-39.75 N, 105.000-104.875 W.
K2 = (158, -420)
K3 = (317, -840)

RED = 0xFFFF0000          # QRgb, 0xAARRGGBB
GREEN = 0xFF00FF00
BLUE = 0xFF0000FF
WHITE = 0xFFFFFFFF
BLACK = 0xFF000000
CLEAR = 0x00000000


def rgba32(argb):
    """The uint32 a decoded LUT holds for QRgb *argb* (bytes R, G, B, A)."""
    a, r, g, b = (argb >> 24) & 255, (argb >> 16) & 255, (argb >> 8) & 255, argb & 255
    return int(np.array([r, g, b, a], np.uint8).view(np.uint32)[0])


def _save(img):
    buf = QBuffer()
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    assert img.save(buf, "PNG")
    return bytes(buf.data())


def png8(idx, colors):
    """A palette PNG: *idx* (640 x 640 uint8) over *colors* (QRgb list)."""
    img = QImage(TILE, TILE, QImage.Format.Format_Indexed8)
    img.setColorTable(colors)
    ptr = img.bits()
    ptr.setsize(img.sizeInBytes())
    arr = np.frombuffer(ptr, np.uint8).reshape(TILE, img.bytesPerLine())
    arr[:, :TILE] = idx
    return _save(img)


def png_rgba(argb):
    """A truecolour PNG with alpha, from a 640 x 640 array of QRgb."""
    img = QImage(TILE, TILE, QImage.Format.Format_ARGB32)
    ptr = img.bits()
    ptr.setsize(img.sizeInBytes())
    np.frombuffer(ptr, np.uint32).reshape(TILE, TILE)[:] = argb
    return _save(img)


def solid(color_index, colors, marks=()):
    """A PNG-8 tile filled with *color_index*, with ``(row, col, index)``
    marks."""
    idx = np.full((TILE, TILE), color_index, np.uint8)
    for r, c, i in marks:
        idx[r, c] = i
    return png8(idx, colors)


META = {"kind": "charts", "id": "charts-us-central", "cycle": "261029",
        "effective": "2026-10-29", "expires": "2026-12-24"}


def write_pack(path, tiles, meta=META):
    """A charts pack zip at *path*: *tiles* maps ``(tier, k, ty, tx)`` to
    PNG bytes."""
    with zipfile.ZipFile(path, "w", zipfile.ZIP_STORED) as z:
        if meta is not None:
            z.writestr("pack_meta.json", json.dumps(meta))
        z.writestr("charts_index.json", json.dumps({"tile": TILE}))
        for (tier, k, ty, tx), data in tiles.items():
            z.writestr(member_name(tier, k, ty, tx), data)
    return path


def extract(pack, root):
    with zipfile.ZipFile(pack) as z:
        z.extractall(root)
    return root


def centre(k, ty, tx, r, c):
    """(lat, lon) of pixel (r, c)'s centre in tile (k, ty, tx)."""
    n = 1 << k
    step = 1.0 / (n * TILE)
    return (ty + 1) / n - (r + 0.5) * step, tx / n + (c + 0.5) * step


def sample(tiles, lat, lon, k):
    return int(tiles.compose(np.array([lat]), np.array([lon]), k)[0, 0])


# --- naming and level choice --------------------------------------------------

def test_member_names_match_the_builder_layout():
    # makerplane-data TileKey.member: cell from the SW corner, i rows north
    # of the cell's south edge, j columns east of its west edge.
    assert member_name("sec", 2, *K2) == "sec/k2/N39W105/2_0.png"
    assert member_name("tac", 3, *K3) == "tac/k3/N39W105/5_0.png"
    assert member_name("sec", 0, -34, 18) == "sec/k0/S34E018/0_0.png"
    assert member_name("sec", 1, 79, -209) == "sec/k1/N39W105/1_1.png"


@pytest.mark.parametrize("mpp,k", [(15.0, 3), (21.7, 3), (30.0, 3), (32.0, 2),
                                   (43.5, 2), (60.0, 2), (62.0, 1), (87.0, 1),
                                   (124.0, 0), (174.0, 0), (600.0, 0)])
def test_level_is_the_nearest_pitch(mpp, k):
    # Pitches 21.7 / 43.5 / 87 / 174 m; the switch is at the geometric mean.
    assert level_for(mpp) == k


# --- decode -----------------------------------------------------------------

def test_png8_decodes_to_its_indices_and_palette(qapp):
    idx = (np.arange(TILE * TILE) % 3).astype(np.uint8).reshape(TILE, TILE)
    t = decode_tile(png8(idx, [CLEAR, RED, GREEN]))
    assert t is not None
    got, lut = t
    assert got.dtype == np.uint8 and got.shape == (TILE, TILE)
    assert np.array_equal(got, idx)
    assert lut[0] == 0                       # transparent is always 0
    assert lut[1] == rgba32(RED) and lut[2] == rgba32(GREEN)
    assert got.nbytes == TILE * TILE         # 0.4 MB, not 1.6 MB of RGBA


def test_rgba_tile_reduces_to_its_own_colours(qapp):
    # A seam tile (SECT4): truecolour because two charts' palettes do not
    # fit one PNG-8. Cached as indices all the same.
    argb = np.full((TILE, TILE), RED, np.uint32)
    argb[:, 320:] = GREEN
    argb[100, :] = CLEAR
    argb[200, 5] = 0x00123456                # transparent with stray colour
    got, lut = decode_tile(png_rgba(argb))
    assert got.dtype == np.uint8
    assert lut[got[0, 0]] == rgba32(RED) and lut[got[0, 400]] == rgba32(GREEN)
    assert lut[got[100, 7]] == 0 and lut[got[200, 5]] == 0
    assert len(set(lut.tolist())) == 3


def test_rgba_tile_with_more_than_256_colours_uses_uint16(qapp):
    argb = (0xFF000000 + np.arange(TILE * TILE, dtype=np.uint32) % 1000)
    got, lut = decode_tile(png_rgba(argb.reshape(TILE, TILE)))
    assert got.dtype == np.uint16 and lut.size == 1000


def test_wrong_size_or_garbage_does_not_decode(qapp):
    assert decode_tile(b"not a png") is None
    assert decode_tile(_save(QImage(64, 64, QImage.Format.Format_ARGB32))) is None


# --- sources ------------------------------------------------------------------

def _tiles_k2():
    return {("sec", 2) + K2: solid(1, [CLEAR, RED])}


@pytest.mark.parametrize("form", ["zip", "dir_of_zips", "tree", "current",
                                  "pack_id_current"])
def test_every_install_form_is_read(qapp, tmp_path, form):
    pack = write_pack(tmp_path / "charts-us-central-261029.pack", _tiles_k2())
    if form == "zip":
        path = pack
    elif form == "dir_of_zips":
        path = tmp_path
    elif form == "tree":
        path = extract(pack, tmp_path / "tree")
    elif form == "current":
        # charts/current/ holding the extracted tree
        extract(pack, tmp_path / "charts" / "261029")
        (tmp_path / "charts" / "current").symlink_to("261029")
        path = tmp_path / "charts"
    else:
        # charts/<pack id>/current/<pack>, the other kinds' layout
        d = tmp_path / "charts" / "charts-us-central" / "261029"
        d.mkdir(parents=True)
        pack.rename(d / pack.name)
        (d.parent / "current").symlink_to("261029")
        path = tmp_path / "charts"
    t = ChartTiles(path)
    assert t.ready
    lat, lon = centre(2, *K2, 320, 320)
    assert sample(t, lat, lon, 2) == rgba32(RED)


def test_only_current_is_read(qapp, tmp_path):
    # A staged next edition beside current must never supply a tile (BRF2).
    root = tmp_path / "charts"
    old = write_pack(tmp_path / "a.pack", {("sec", 2) + K2: solid(1, [CLEAR, RED])})
    new = write_pack(tmp_path / "b.pack", {("sec", 2) + K2: solid(1, [CLEAR, GREEN])},
                     dict(META, cycle="261224"))
    extract(old, root / "261029")
    extract(new, root / "261224")
    (root / "current").symlink_to("261029")
    assert [p.name for p in find_sources(root)] == ["current"]
    lat, lon = centre(2, *K2, 10, 10)
    assert sample(ChartTiles(root), lat, lon, 2) == rgba32(RED)


def test_missing_or_wrong_kind_is_not_ready(qapp, tmp_path, caplog):
    assert not ChartTiles("").ready
    assert not ChartTiles(tmp_path / "nowhere").ready
    bad = write_pack(tmp_path / "w.pack", _tiles_k2(), dict(META, kind="water"))
    assert not ChartTiles(bad).ready
    assert "pack kind 'water'" in caplog.text
    (tmp_path / "junk.pack").write_bytes(b"PK no zip")
    assert not ChartTiles(tmp_path / "junk.pack").ready
    # Never raises, and a not-ready reader composes an empty window.
    t = ChartTiles(tmp_path / "junk.pack")
    assert not t.compose(np.array([39.6]), np.array([-104.9]), 2).any()


# --- registration: where a tile's pixels land ------------------------------------

@pytest.mark.parametrize("r,c", [(0, 0), (100, 200), (639, 639), (320, 0)])
def test_a_pixel_is_drawn_at_its_own_latitude_and_longitude(qapp, tmp_path, r, c):
    pack = write_pack(tmp_path / "p.pack", {
        ("sec", 2) + K2: solid(1, [CLEAR, RED, BLUE], marks=[(r, c, 2)])})
    t = ChartTiles(pack)
    n, step = 4, 1.0 / (4 * TILE)
    lat, lon = centre(2, *K2, r, c)
    assert sample(t, lat, lon, 2) == rgba32(BLUE)
    # A hair inside each edge of the pixel is still that pixel...
    north, west = (K2[0] + 1) / n - r * step, K2[1] / n + c * step
    eps = step * 1e-3
    assert sample(t, north - eps, west + eps, 2) == rgba32(BLUE)
    assert sample(t, north - step + eps, west + step - eps, 2) == rgba32(BLUE)
    # ...and a hair outside is its neighbour (or no chart past the tile).
    if r > 0:
        assert sample(t, north + eps, lon, 2) == rgba32(RED)
    if c < TILE - 1:
        assert sample(t, lat, west + step + eps, 2) == rgba32(RED)


def test_adjacent_tiles_meet_without_a_gap(qapp, tmp_path):
    east = (K2[0], K2[1] + 1)
    pack = write_pack(tmp_path / "p.pack", {
        ("sec", 2) + K2: solid(1, [CLEAR, RED]),
        ("sec", 2) + east: solid(1, [CLEAR, GREEN])})
    t = ChartTiles(pack)
    lat = centre(2, *K2, 300, 0)[0]
    edge = east[1] / 4.0
    lons = np.linspace(edge - 0.01, edge + 0.01, 401)
    row = t.compose(np.array([lat]), lons, 2)[0]
    assert (row != 0).all()
    assert (row[lons < edge] == rgba32(RED)).all()
    assert (row[lons >= edge] == rgba32(GREEN)).all()


def test_tac_draws_over_the_sectional_and_shows_it_through_masks(qapp, tmp_path):
    # TAC transparent in its top-left quarter: an inset masked out (SECT3b).
    tac = np.full((TILE, TILE), 1, np.uint8)
    tac[:320, :320] = 0
    pack = write_pack(tmp_path / "p.pack", {
        ("sec", 2) + K2: solid(1, [CLEAR, RED]),
        ("tac", 3) + K3: png8(tac, [CLEAR, BLUE])})
    t = ChartTiles(pack)
    in_tac = centre(3, *K3, 500, 500)
    in_mask = centre(3, *K3, 100, 100)
    beside = centre(2, *K2, 600, 600)        # inside the k2 tile, no TAC
    assert sample(t, *in_tac, 3) == rgba32(BLUE)
    assert sample(t, *in_mask, 3) == rgba32(RED)
    assert sample(t, *beside, 3) == rgba32(RED)
    # Below k=3 the TAC is not drawn at all.
    assert sample(t, *in_tac, 2) == rgba32(RED)


def test_coarse_levels_are_read_at_their_own_level(qapp, tmp_path):
    pack = write_pack(tmp_path / "p.pack", {
        ("sec", 0, 39, -105): solid(1, [CLEAR, GREEN]),
        ("sec", 1, 79, -210): solid(1, [CLEAR, BLUE]),
        ("sec", 2) + K2: solid(1, [CLEAR, RED])})
    t = ChartTiles(pack)
    lat, lon = centre(2, *K2, 320, 320)
    assert sample(t, lat, lon, 0) == rgba32(GREEN)
    assert sample(t, lat, lon, 1) == rgba32(BLUE)
    assert sample(t, lat, lon, 2) == rgba32(RED)


# --- the smooth render (CHARTSMOOTH1, pyEfis #1102) ------------------------------

def grid(k, ty, tx, r0, c0, rows, cols, pitch=1.0):
    """Window row and column centres starting on tile pixel (r0, c0)'s
    centre, *pitch* tile pixels apart."""
    n = 1 << k
    step = 1.0 / (n * TILE)
    lat, lon = centre(k, ty, tx, r0, c0)
    return (lat - np.arange(rows) * pitch * step,
            lon + np.arange(cols) * pitch * step)


def pixels(img):
    """``(rows, cols, 4)`` uint8 B, G, R, A of a 32-bit QImage."""
    b = img.constBits()
    b.setsize(img.sizeInBytes())
    return np.frombuffer(b, np.uint8).reshape(
        img.height(), img.bytesPerLine())[:, :img.width() * 4].reshape(
            img.height(), img.width(), 4).copy()


def test_render_at_the_tile_pitch_is_the_tile(qapp, tmp_path):
    # Window pixels on the tile's own pixel centres take exactly those
    # pixels: the filter blurs nothing that needs no resampling.
    marks = [(r, c, 2) for r, c in ((10, 10), (11, 40), (300, 301))]
    t = ChartTiles(write_pack(tmp_path / "p.pack", {
        ("sec", 2) + K2: solid(1, [CLEAR, RED, BLUE], marks=marks)}))
    lats, lons = grid(2, *K2, 0, 0, 400, 400)
    img, clear = t.render(lats, lons, 2)
    assert not clear.any() and img.format() == QImage.Format.Format_RGB32
    for r, c, _i in marks:
        assert img.pixelColor(c, r).rgba() == BLUE
    assert img.pixelColor(12, 10).rgba() == RED


def test_render_keeps_every_line_nearest_drops(qapp, tmp_path):
    # One-pixel blue lines every fifth tile column, sampled 1.3 tile px a
    # window px: the nearest pick (compose) skips whole lines, the smooth
    # render shows every one at the window column nearest it.
    idx = np.ones((TILE, TILE), np.uint8)
    lines = np.arange(2, TILE - 2, 5)
    idx[:, lines] = 2
    t = ChartTiles(write_pack(tmp_path / "p.pack", {
        ("sec", 2) + K2: png8(idx, [CLEAR, RED, BLUE])}))
    lats, lons = grid(2, *K2, 300, 0, 4, 480, pitch=1.3)
    near = t.compose(lats, lons, 2)[0]
    seen = {int(c * 1.3 + 0.5) for c in np.flatnonzero(near == rgba32(BLUE))}
    assert set(lines.tolist()) - seen          # the defect, pinned
    img, _clear = t.render(lats, lons, 2)
    blue = pixels(img)[0, :, 0]                # B of B, G, R, A
    for line in lines:
        col = int(round(line / 1.3))           # centre 0.5 + 1.3 col
        if col < blue.size:
            assert blue[col] >= 80, (line, col, blue[col])


@pytest.mark.parametrize("pitch", [1.9, 2.6, 5.3])
def test_render_keeps_every_line_where_a_pixel_spans_more(qapp, tmp_path,
                                                          pitch):
    # East-west at high latitude (1.9) and past k=0 at long range: a
    # bilinear pick alone would skip lines, so the tile is halved first
    # (_shrink) and every line still darkens the window column over it.
    idx = np.ones((TILE, TILE), np.uint8)
    lines = np.arange(3, TILE - 3, 7)
    idx[:, lines] = 2
    t = ChartTiles(write_pack(tmp_path / "p.pack", {
        ("sec", 2) + K2: png8(idx, [CLEAR, WHITE, BLACK])}))
    lats, lons = grid(2, *K2, 300, 0, 4, int((TILE - 1) / pitch), pitch=pitch)
    img, _clear = t.render(lats, lons, 2)
    lum = pixels(img)[1, :, 1].astype(int)     # G of B, G, R, A
    for line in lines:
        c = line / pitch                       # centre 0.5 + pitch * col
        if math.ceil(c) < lum.size:
            # Shrunk f-fold to a span of at most 1.5, the shrunk pixel
            # holding the line is 1/f of it and weighs at least a quarter
            # in a column beside it. Bilinear alone can give it no weight.
            f = chart_tiles._shrink(pitch)
            near = min(lum[math.floor(c)], lum[math.ceil(c)])
            assert near <= 255 * (1 - 0.24 / f), (line, near)


def test_shrink_keeps_a_pixel_within_one_and_a_half():
    assert [chart_tiles._shrink(s) for s in (0.7, 1.5, 1.6, 3.0, 3.1, 1e3)] == [
        1, 1, 2, 2, 4, 64]


def test_render_crosses_tile_seams_without_a_gap(qapp, tmp_path):
    east = (K2[0], K2[1] + 1)
    south = (K2[0] - 1, K2[1])
    t = ChartTiles(write_pack(tmp_path / "p.pack", {
        ("sec", 2) + K2: solid(1, [CLEAR, RED]),
        ("sec", 2) + east: solid(1, [CLEAR, GREEN]),
        ("sec", 2) + south: solid(1, [CLEAR, BLUE])}))
    # 0.83 tile px a pixel, over the corner where the three meet.
    lats, lons = grid(2, *K2, 400, 400, 500, 300, pitch=0.83)
    img, clear = t.render(lats, lons, 2)
    a = pixels(img)
    edge_c = int(np.searchsorted(lons, east[1] / 4.0))
    edge_r = int(np.searchsorted(-lats, -K2[0] / 4.0))
    # Opaque everywhere a tile is (the south-east quarter has none).
    assert (a[:edge_r - 1, :, 3] == 255).all()
    assert (a[edge_r + 1:, :edge_c - 1, 3] == 255).all()
    assert (a[edge_r + 1:, edge_c + 1:, 3] == 0).all()
    # The map of uncharted blocks marks that quarter and nothing else.
    b = chart_tiles.CLEAR_BLOCK
    assert clear.shape == (-(-a.shape[0] // b), -(-a.shape[1] // b))
    assert clear[(edge_r + b) // b:, (edge_c + b) // b:].all()
    assert not clear[:(edge_r - b) // b].any()
    assert not clear[:, :(edge_c - b) // b].any()
    # Each colour on its own side of each seam, blended only at it.
    assert img.pixelColor(edge_c - 2, 5).rgba() == RED
    assert img.pixelColor(edge_c + 1, 5).rgba() == GREEN
    assert img.pixelColor(5, edge_r + 1).rgba() == BLUE


def test_render_lays_the_tac_over_the_sectional(qapp, tmp_path):
    tac = np.full((TILE, TILE), 1, np.uint8)
    tac[:320, :320] = 0
    t = ChartTiles(write_pack(tmp_path / "p.pack", {
        ("sec", 2) + K2: solid(1, [CLEAR, RED]),
        ("tac", 3) + K3: png8(tac, [CLEAR, BLUE])}))
    lats, lons = grid(3, *K3, 0, 0, 640, 640)
    img, _clear = t.render(lats, lons, 3)
    assert img.pixelColor(500, 500).rgba() == BLUE
    assert img.pixelColor(100, 100).rgba() == RED      # through the mask
    img, _clear = t.render(lats, lons, 2)              # no TAC below k=3
    assert img.pixelColor(500, 500).rgba() == RED


def test_render_draws_in_bounded_calls(qapp, tmp_path, monkeypatch):
    # PyQt holds the GIL through a QPainter call: no call may fill more
    # than _CALL_PX window pixels, whatever the scale.
    areas = []

    class Spy(chart_tiles.QPainter):
        def drawImage(self, target, img, source):
            areas.append(target.width() * target.height())
            super().drawImage(target, img, source)
    monkeypatch.setattr(chart_tiles, "QPainter", Spy)
    t = ChartTiles(write_pack(tmp_path / "p.pack", _tiles_k2()))
    for pitch in (0.25, 0.7, 1.4):
        side = int((TILE - 1) / pitch)          # inside the tile
        lats, lons = grid(2, *K2, 0, 0, side, side, pitch=pitch)
        areas.clear()
        img, clear = t.render(lats, lons, 2)
        assert not clear.any() and areas
        assert max(areas) <= chart_tiles._CALL_PX * 1.01
        assert sum(areas) >= img.width() * img.height() * 0.99


def test_render_without_a_pack_is_clear(qapp, tmp_path):
    t = ChartTiles(tmp_path / "none")
    img, clear = t.render(np.array([39.6, 39.5]), np.array([-105.0, -104.9]), 2)
    assert clear.all() and img.pixelColor(0, 0).alpha() == 0


# --- the cache ----------------------------------------------------------------

def test_cache_holds_indices_under_its_byte_cap(qapp, tmp_path):
    tiles = {("sec", 2, K2[0], K2[1] + j): solid(1, [CLEAR, RED])
             for j in range(10)}
    one = TILE * TILE + 256 * 4              # a PNG-8 tile's indices + LUT
    t = ChartTiles(write_pack(tmp_path / "p.pack", tiles), cache_bytes=4 * one)
    lat = centre(2, *K2, 320, 0)[0]
    for j in range(10):
        lon = (K2[1] + j) / 4.0 + 0.1
        assert sample(t, lat, lon, 2) == rgba32(RED)
        assert t.cached_bytes <= 4 * one
    assert t.decoded == 10 and t.evicted == 6
    # The most recent four stay; reading them again decodes nothing.
    for j in range(6, 10):
        sample(t, lat, (K2[1] + j) / 4.0 + 0.1, 2)
    assert t.decoded == 10
    sample(t, lat, K2[1] / 4.0 + 0.1, 2)      # evicted, so decoded again
    assert t.decoded == 11


def test_a_tile_that_does_not_decode_is_skipped_and_remembered(qapp, tmp_path,
                                                                caplog):
    t = ChartTiles(write_pack(tmp_path / "p.pack",
                              {("sec", 2) + K2: b"\x89PNG broken"}))
    lat, lon = centre(2, *K2, 1, 1)
    assert sample(t, lat, lon, 2) == 0
    assert sample(t, lat, lon, 2) == 0
    assert t.decoded == 1
    assert "does not decode" in caplog.text
