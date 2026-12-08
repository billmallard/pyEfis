#  SPDX-License-Identifier: GPL-2.0-or-later
"""AIRSP4 (billmallard/pyEfis#757): the airspace layer against the map's
perf budgets (docs/moving_map_spec.md section 9, MAP-ASP-007).

Two rows, the same bounds the other layers are held to:

  ===========================================  ==========================
  row                                          bound
  ===========================================  ==========================
  airspace worker render at 160 NM, the        <= 600 ms (section 9.1's
  widest range on the default ladder           worker render row)
  map paint p95 with the airspace layer and    <= 15 ms (section 9.1's
  its labels at 40 NM, the label range         paint p95 row)
  ===========================================  ==========================

Both are timed against the published ``airspace-conus`` pack, at the three
densest places in it (Los Angeles, Washington, the Nellis ranges). Set
``PYEFIS_AIRSPACE_PACK`` to the pack file; without it the timed rows SKIP,
never pass. The pack is public (navdata.aerocommons.org manifest), so the
bench runs them; CI has no pack and skips.

The rows that run everywhere are the ones that keep the timing honest:

* the measurement sees a stall injected into the real worker render, so the
  number is read off the code under test (the MP8b falsifier pattern);
* paint draws each label's text once, then blits it: a count, not a clock,
  so it gates on any host.
"""

import math
import os
import statistics
import time

import pytest
from PyQt6.QtGui import QColor, QImage, QPainter

from pyefis.instruments import map as moving_map
from pyefis.instruments.map import layers as map_layers
from pyefis.instruments.map.layers import airspace as asp

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

#: section 9.1: worker render at the ladder top, and paint p95
WORKER_RENDER_MS = 600.0
PAINT_P95_MS = 15.0
WIDEST_NM = 160.0
LABEL_NM = 40.0
W, H = 800, 600

#: the densest airspace in the published pack (sectors in a 160 NM window)
SCENES = {
    "los_angeles": (33.94, -118.41),
    "washington": (38.90, -77.00),
    "nellis": (36.50, -115.50),
}


class _Owner:
    def __init__(self, path):
        self.airspace_db_path = path
        self.map_style = "standard"


def _pack():
    path = os.environ.get("PYEFIS_AIRSPACE_PACK", "")
    if not path:
        pytest.skip("PYEFIS_AIRSPACE_PACK not set: no airspace pack to time "
                    "against (a skip, not a pass)")
    if not os.path.isfile(path):
        pytest.skip("PYEFIS_AIRSPACE_PACK=%s does not exist" % path)
    return path


def _layer(path):
    lay = asp.AirspaceLayer()
    lay.configure(_Owner(path))
    assert lay._db is not None and lay._db.ready, path
    lay._db.sectors()            # the one-time load is not a window render
    return lay


def _xform(lat, lon, range_nm):
    return moving_map.MapTransform(lat, lon, range_nm, 0.0, W, H, 0.5,
                                   palette=map_layers.STANDARD_PALETTE)


def _render_ms(lay, x, repeats=3):
    """Median worker render time, label anchors recomputed each time."""
    key = lay._key(x)
    times = []
    for _ in range(repeats):
        lay._anchors.clear()
        t0 = time.perf_counter()
        result = lay._render((key, x.lat0, x.lon0, x.range_nm, x.w,
                              x.cover_h, x.range_px))
        times.append((time.perf_counter() - t0) * 1000.0)
    lay._store((key,), result)
    return statistics.median(times)


def _paint_p95_ms(lay, x, frames=40):
    img = QImage(W, H, QImage.Format.Format_RGB32)
    times = []
    for i in range(frames + 1):
        img.fill(QColor(0, 0, 0))
        p = QPainter(img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        t0 = time.perf_counter()
        lay.paint(p, x)
        dt = (time.perf_counter() - t0) * 1000.0
        p.end()
        if i:                    # the first paint builds the label images
            times.append(dt)
    times.sort()
    return times[int(math.ceil(0.95 * len(times))) - 1]


# --- timed rows (need the pack) ---------------------------------------------

@pytest.mark.parametrize("scene", sorted(SCENES))
def test_worker_render_at_the_widest_range(qapp, scene):
    lay = _layer(_pack())
    ms = _render_ms(lay, _xform(*SCENES[scene], WIDEST_NM))
    print("airspace worker render %s @ %d NM: %.0f ms" % (scene, WIDEST_NM, ms))
    assert ms <= WORKER_RENDER_MS


@pytest.mark.parametrize("scene", sorted(SCENES))
def test_paint_p95_with_labels(qapp, scene):
    lay = _layer(_pack())
    x = _xform(*SCENES[scene], LABEL_NM)
    _render_ms(lay, x, repeats=1)
    assert lay._labels[1], "no labels at the label range: not the hard case"
    ms = _paint_p95_ms(lay, x)
    print("airspace paint p95 %s @ %d NM: %.1f ms" % (scene, LABEL_NM, ms))
    assert ms <= PAINT_P95_MS


# --- falsifiers and counts (run everywhere) ----------------------------------

@pytest.fixture
def small_pack(tmp_path):
    from tests.instruments.test_map_airspace_db import circle, make_pack, row
    rows = [row("B%d" % i, circle(34.0 + 0.05 * i, -118.0, 3),
                designation="K%d" % i) for i in range(6)]
    rows.append(row("R", circle(34.0, -117.8, 5), icao_class="8", type_="1",
                    name="R-1"))
    return make_pack(tmp_path / "airspace.sqlite", rows)


def test_the_render_measurement_sees_a_stall_in_the_worker(qapp, small_pack,
                                                          monkeypatch):
    lay = _layer(small_pack)
    x = _xform(34.0, -118.0, WIDEST_NM)
    quick = _render_ms(lay, x)
    real = asp.AirspaceLayer._draw_sua

    def slow(*a, **kw):
        time.sleep((WORKER_RENDER_MS + 50.0) / 1000.0)
        return real(*a, **kw)
    monkeypatch.setattr(asp.AirspaceLayer, "_draw_sua", staticmethod(slow))
    stalled = _render_ms(lay, x, repeats=1)
    assert quick < WORKER_RENDER_MS < stalled


def test_paint_draws_each_label_once_then_blits_it(qapp, small_pack,
                                                    monkeypatch):
    lay = _layer(small_pack)
    x = _xform(34.0, -118.0, 20.0)
    _render_ms(lay, x, repeats=1)
    n_labels = len(lay._labels[1])
    assert n_labels >= 5
    built = []
    real = asp.label_image
    monkeypatch.setattr(asp, "label_image",
                        lambda *a, **kw: built.append(a[0]) or real(*a, **kw))
    _paint_p95_ms(lay, x, frames=20)
    assert 0 < len(built) <= n_labels
    assert len(built) == len(set(built))
