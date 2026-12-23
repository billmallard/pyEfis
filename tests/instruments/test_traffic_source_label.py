#  SPDX-License-Identifier: GPL-2.0-or-later
"""TFCNET3 (billmallard/pyEfis#966, CAP-401): internet traffic is labelled.

fix-gateway TFCNET2 writes ``TFCSRC`` with the traffic block: 0 nothing,
1 an ADS-B receiver, 2 the internet. The glass says ``TFC (NET)`` on the
map's status chip and in the SVS legend while the internet writes the
block, and ``NO NET TFC`` where a receiver's failure reads ``TFC FAIL``.
An absent ``TFCSRC`` (a gateway before TFCNET2) means ADS-B: no label.
Nothing is hidden or limited for internet traffic.

The bus side is the real pyavtools ``fix`` database, with the block
test_map_traffic defines and ``TFCSRC`` defined the way fix-gateway's
``config/database/traffic.yaml`` defines it."""

from unittest import mock

import pytest
from PyQt6.QtCore import QRectF
from PyQt6.QtGui import QColor, QImage, QPainter

from pyefis import weather_client
from pyefis.instruments import traffic as tfc
from pyefis.instruments.ai import svs_traffic
from pyefis.instruments.ai.ai_widget import AI
from tests.instruments.test_map_traffic import (
    OWN_LAT, OWN_LON, _define_block, _layer, _render, _tags, _write)
from tests.instruments.test_map_traffic_toggle import _frame, _map, _traffic


def _define_source(fix, value, hi=2):
    fix.db.define_item("TFCSRC", "TFCSRC", "int", 0, hi, "", 3000, "")
    fix.db.set_value("TFCSRC", value)
    it = fix.db.get_item("TFCSRC")
    it.bad = it.fail = False


def _block(fix, source):
    """The block, with TFCSRC = *source* (None: no TFCSRC key)."""
    _define_block(fix)
    if source is not None:
        _define_source(fix, source)
    return tfc.TrafficBlock(fix.db)


def _fail(fix):
    fix.db.set_value("TFCCOUNT", 1)                 # seen live
    fix.db.get_item("TFCCOUNT").fail = True


# ---------------------------------------------------------------------------
# the tag, per TFCSRC value
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("source, tag, label, failed", [
    (None, None, None, "TFC FAIL"),             # absent: ADS-B
    (tfc.SOURCE_NONE, None, None, "TFC FAIL"),
    (tfc.SOURCE_RECEIVER, None, None, "TFC FAIL"),
    (tfc.SOURCE_INTERNET, "NET", "TFC (NET)", "NO NET TFC"),
])
def test_each_tfcsrc_value(fix, source, tag, label, failed):
    b = _block(fix, source)
    assert b.source() == source
    assert b.source_tag() == tag
    assert b.source_label() == label
    assert b.fail_label() == failed


def test_the_net_tag_is_the_weather_layers_tag(fix):
    """One table: the same word as METAR (NET) and RADAR (NET)."""
    assert (tfc.source_tag(tfc.SOURCE_INTERNET)
            == weather_client.SOURCE_TAGS[weather_client.INTERNET])
    with mock.patch.dict(weather_client.SOURCE_TAGS,
                         {weather_client.INTERNET: "WEB"}):
        assert tfc.source_label(tfc.source_tag(2)) == "TFC (WEB)"


def test_an_unknown_source_is_shown_verbatim_never_hidden(fix):
    _define_block(fix)
    _define_source(fix, 3, hi=3)          # a later gateway's value
    b = tfc.TrafficBlock(fix.db)
    assert b.source_label() == "TFC (3)"
    assert b.fail_label() == "NO 3 TFC"


@pytest.mark.parametrize("flag", ["bad", "fail"])
def test_an_unusable_tfcsrc_is_not_read(fix, flag):
    b = _block(fix, tfc.SOURCE_INTERNET)
    setattr(fix.db.get_item("TFCSRC"), flag, True)
    assert b.source() is None and b.source_label() is None


def test_an_old_tfcsrc_still_names_the_last_source(fix):
    """A stopped writer is a failure (TFCCOUNT old), not a new source."""
    b = _block(fix, tfc.SOURCE_INTERNET)
    fix.db.get_item("TFCSRC").old = True
    assert b.source_label() == "TFC (NET)"


def test_a_tfcsrc_change_wakes_the_display(fix):
    _define_block(fix)
    _define_source(fix, tfc.SOURCE_RECEIVER)
    woke = []
    b = tfc.TrafficBlock(fix.db, lambda: woke.append(1))
    woke.clear()
    fix.db.set_value("TFCSRC", tfc.SOURCE_INTERNET)
    assert woke and b.source_label() == "TFC (NET)"


# ---------------------------------------------------------------------------
# the moving map
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("source, failed", [
    (None, "TFC FAIL"), (tfc.SOURCE_RECEIVER, "TFC FAIL"),
    (tfc.SOURCE_INTERNET, "NO NET TFC")])
def test_map_failure_box_names_the_source(fix, qtbot, source, failed):
    _define_block(fix)
    if source is not None:
        _define_source(fix, source)
    layer, _owner = _layer(qtbot)
    _p, tags = _tags(layer)
    assert "TFC FAIL" not in tags and "NO NET TFC" not in tags
    _fail(fix)
    _p, tags = _tags(layer)
    assert failed in tags
    assert not ({"TFC FAIL", "NO NET TFC"} - {failed}) & set(tags)


@pytest.mark.parametrize("source, on_chip", [
    (None, False), (tfc.SOURCE_NONE, False), (tfc.SOURCE_RECEIVER, False),
    (tfc.SOURCE_INTERNET, True)])
def test_map_chip_says_tfc_net(fix, qtbot, source, on_chip):
    _define_block(fix)
    if source is not None:
        _define_source(fix, source)
    m = _map(qtbot)
    assert ("TFC (NET)" in m._status_chip_text(False)) is on_chip
    assert "TFC" not in m._status_chip_text(False).replace("TFC (NET)", "")


def test_map_chip_tfc_net_goes_before_dcltr(fix, qtbot):
    _define_block(fix)
    _define_source(fix, tfc.SOURCE_INTERNET)
    m = _map(qtbot)
    m.declutter = 2
    assert m._status_chip_text(True).endswith("NO POS  TFC (NET)  DCLTR -2")


def test_map_chip_with_traffic_off_says_tfc_off(fix, qtbot):
    """Off wins: no traffic picture is drawn to label."""
    _define_block(fix)
    _define_source(fix, tfc.SOURCE_INTERNET)
    m = _map(qtbot, layer_traffic=False)
    chip = m._status_chip_text(False)
    assert chip.endswith("TFC OFF") and "(NET)" not in chip


def test_map_chip_follows_a_source_change(fix, qtbot):
    _define_block(fix)
    _define_source(fix, tfc.SOURCE_RECEIVER)
    m = _map(qtbot)
    assert "TFC (NET)" not in m._status_chip_text(False)
    fix.db.set_value("TFCSRC", tfc.SOURCE_INTERNET)
    assert "TFC (NET)" in m._status_chip_text(False)
    assert _traffic(m).source_label() == "TFC (NET)"


def test_internet_targets_draw_exactly_as_a_receivers(fix, qtbot):
    """Annunciate, never restrict: the same targets, the same pixels."""
    _define_block(fix)
    _define_source(fix, tfc.SOURCE_RECEIVER)
    layer, _owner = _layer(qtbot)
    _write(fix, 1, 0xA1, lat=OWN_LAT + 0.05, lon=OWN_LON)
    _write(fix, 2, 0xA2, lat=OWN_LAT - 0.03, lon=OWN_LON + 0.02, nic=3,
           alrt=1)
    receiver, _x = _render(layer)
    fix.db.set_value("TFCSRC", tfc.SOURCE_INTERNET)
    internet, _x = _render(layer)
    assert len(layer.targets()) == 2
    assert internet == receiver


# ---------------------------------------------------------------------------
# synthetic vision
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("source, live, failed", [
    (None, None, None), (tfc.SOURCE_NONE, None, None),
    (tfc.SOURCE_RECEIVER, None, None),
    (tfc.SOURCE_INTERNET, ("TFC (NET)", False), ("NO NET TFC", True))])
def test_svs_legend(fix, source, live, failed):
    """A receiver's failure is not annunciated in the scene: it never was
    (TFC FAIL is the map's)."""
    _define_block(fix)
    if source is not None:
        _define_source(fix, source)
    t = svs_traffic.SVSTraffic(fix.db)
    assert t.label() == live
    _fail(fix)
    assert t.label() == failed


def test_svs_internet_targets_are_all_drawn(fix):
    _define_block(fix)
    _define_source(fix, tfc.SOURCE_INTERNET)
    t = svs_traffic.SVSTraffic(fix.db)
    _write(fix, 1, 0xA1)
    _write(fix, 2, 0xA2, lat=OWN_LAT + 0.02)
    assert {x.ident for x in t.targets()} == {0xA1, 0xA2}


class _Renderer:
    enabled = True

    def __init__(self, label):
        self._label = label

    def traffic_label(self):
        return self._label


def _ai_frame(qtbot, label, w=400, h=300):
    ai = AI()
    qtbot.addWidget(ai)
    img = QImage(w, h, QImage.Format.Format_RGB32)
    img.fill(QColor(0, 0, 0))
    p = QPainter(img)
    ai._draw_traffic_label(p, w, h, _Renderer(label))
    p.end()
    return img


def _drawn_text(qtbot, label):
    ai = AI()
    qtbot.addWidget(ai)
    p = mock.MagicMock()
    p.fontMetrics.return_value.horizontalAdvance.return_value = 40
    p.fontMetrics.return_value.height.return_value = 12
    ai._draw_traffic_label(p, 400, 300, _Renderer(label))
    return p, [c.args[-1] for c in p.drawText.call_args_list]


@pytest.mark.parametrize("label, text", [
    (("TFC (NET)", False), ["TFC (NET)"]),
    (("NO NET TFC", True), ["NO NET TFC"]),
    (None, []),
    (mock.MagicMock(), []),         # a stand-in renderer is no label
])
def test_ai_draws_the_svs_legend(qtbot, label, text):
    _p, drawn = _drawn_text(qtbot, label)
    assert drawn == text


def test_ai_legend_sits_bottom_left_in_a_box(qtbot):
    """The box shows whether or not this machine renders glyphs."""
    w, h = 400, 300
    img = _ai_frame(qtbot, ("TFC (NET)", False), w, h)
    blank = _ai_frame(qtbot, None, w, h)
    assert img.pixelColor(12, h - 10) != blank.pixelColor(12, h - 10)
    assert img.pixelColor(w - 12, h - 10) == blank.pixelColor(w - 12, h - 10)
    assert img.pixelColor(12, 10) == blank.pixelColor(12, 10)


def test_ai_failed_legend_is_amber(qtbot):
    p, _drawn = _drawn_text(qtbot, ("NO NET TFC", True))
    pens = [c.args[0].color() for c in p.setPen.call_args_list
            if hasattr(c.args[0], "color")]
    assert QColor(255, 190, 60) in pens
    p, _drawn = _drawn_text(qtbot, ("TFC (NET)", False))
    pens = [c.args[0].color() for c in p.setPen.call_args_list
            if hasattr(c.args[0], "color")]
    assert QColor(255, 190, 60) not in pens and QColor(255, 255, 255) in pens


def test_renderer_traffic_label_follows_its_reader(fix):
    from pyefis.instruments.ai.svs import SVSRenderer
    r = SVSRenderer.__new__(SVSRenderer)
    r.traffic = None
    assert r.traffic_label() is None
    _define_block(fix)
    _define_source(fix, tfc.SOURCE_INTERNET)
    r.traffic = svs_traffic.SVSTraffic(fix.db)
    assert r.traffic_label() == ("TFC (NET)", False)


def _diff_box(a, b):
    """The bounding rect of the pixels that differ between two frames."""
    xs, ys = [], []
    for y in range(a.height()):
        for x in range(a.width()):
            if a.pixel(x, y) != b.pixel(x, y):
                xs.append(x)
                ys.append(y)
    if not xs:
        return None
    return QRectF(min(xs), min(ys), max(xs) - min(xs) + 1,
                  max(ys) - min(ys) + 1)


@pytest.mark.parametrize("traffic_on", [True, False])
def test_map_failure_box_is_beside_the_layers_key_never_under(
        fix, qtbot, traffic_on):
    """Bench finding (AER-8790): drawn in the layer image, the failure box
    sat under the LAYERS key, which shares its corner, and the pilot saw
    neither NO NET TFC nor TFC FAIL. It is an overlay now, on the key's
    row, with traffic on or off (MAP-DCL-007)."""
    _define_block(fix)
    _define_source(fix, tfc.SOURCE_INTERNET)
    m = _map(qtbot, layer_traffic=traffic_on)
    m._lat, m._lon = OWN_LAT, OWN_LON
    fix.db.set_value("TFCCOUNT", 1)                 # seen live
    before = _frame(m)
    fix.db.get_item("TFCCOUNT").fail = True
    after = _frame(m)
    box = _diff_box(before, after)
    key = m.layer_key_rect()
    assert box is not None and key is not None
    assert not box.intersects(key)
    assert box.left() >= key.right()
    assert box.top() < key.bottom() and box.bottom() > key.top()


def test_map_failure_box_without_a_layers_key_stays_bottom_left(fix, qtbot):
    _define_block(fix)
    m = _map(qtbot, layer_panel=False)
    fix.db.set_value("TFCCOUNT", 1)
    before = _frame(m)
    fix.db.get_item("TFCCOUNT").fail = True
    box = _diff_box(before, _frame(m))
    assert m.layer_key_rect() is None
    assert box is not None
    assert box.left() < 12 and box.bottom() > m.height() - 12
