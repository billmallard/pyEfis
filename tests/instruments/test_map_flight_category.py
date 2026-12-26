#  SPDX-License-Identifier: GPL-2.0-or-later
"""METAR flight category on the map's airports (WXD6, CAP-402, pyEfis #657).

Requirements are WX-CAT-* in docs/weather_category_spec.md. The golden
reply, ``weather/data/stations_reply_tg30.json.gz``, is what fix-gateway's
own decoder, store and ``@xstations`` reply give for fisb-decode's tg30
capture (``weather/data/make_stations_reply.py``): 552 stations, 300 VFR,
205 MVFR, 29 IFR, 8 LIFR and 10 with no category.

The airports are drawn by the real airports layer from a NASR-schema pack
built here. Their idents are real tg30 stations, each with a category read
by eye in fix-gateway's own test (KJZP MVFR, KSCX IFR, KLNP LIFR, K2G4 LIFR,
KKY8 none); their positions are made up, a grid round 35N 118W, because the
join is by ident and the reply carries no position.
"""

import gzip
import json
import os
import sqlite3

import pytest
from PyQt6.QtCore import QPointF, QRectF
from PyQt6.QtGui import QColor, QImage, QPainter
from PyQt6.QtWidgets import QWidget

from pyefis import weather_client
from pyefis.instruments import map as moving_map
from pyefis.instruments.map import MapTransform
from pyefis.instruments.map.layers import flight_category as fc
from pyefis.instruments.map.layers import nexrad as nx
from pyefis.instruments.map.layers.airports import AirportsLayer

DATA = os.path.join(os.path.dirname(__file__), "weather", "data",
                    "stations_reply_tg30.json.gz")


@pytest.fixture(scope="module")
def reply():
    with gzip.open(DATA, "rt") as f:
        return json.load(f)


# ---------------------------------------------------------------------------
# the reply and the ident join
# ---------------------------------------------------------------------------
def test_golden_reply_categories(reply):
    """WX-CAT-001/002: every station the gateway gave one of the four
    categories, and only those: the 10 with ``null`` are left out."""
    cats = fc.categories(reply)
    assert len(reply["stations"]) == 552
    assert len(cats) == 542
    counts = {}
    for v in cats.values():
        counts[v] = counts.get(v, 0) + 1
    assert counts == {"VFR": 300, "MVFR": 205, "IFR": 29, "LIFR": 8}
    # read by eye in fix-gateway's test_tg30_capture
    assert cats["KJZP"] == "MVFR" and cats["KSCX"] == "IFR"
    assert cats["KLNP"] == "LIFR" and cats["K2G4"] == "LIFR"
    assert "KKY8" not in cats


@pytest.mark.parametrize("entry", [
    {"station": "KAAA", "category": None},
    {"station": "KAAA", "category": "vfr"},
    {"station": "KAAA", "category": "UNKNOWN"},
    {"station": "KAAA"},
    {"station": "", "category": "VFR"},
    {"category": "VFR"},
    "KAAA VFR",
])
def test_a_category_not_given_is_no_mark_never_vfr(entry):
    """WX-CAT-002: a null, unknown or malformed entry gets no category --
    never VFR, the 'nothing wrong' colour."""
    cats = fc.categories({"stations": [entry]})
    assert cats == {}
    assert fc.category_for("KAAA", cats) is None


@pytest.mark.parametrize("ident,want", [
    ("KLNP", "LIFR"),        # ICAO ident in the pack: exact
    ("klnp", "LIFR"),
    ("2G4", "LIFR"),         # FAA ident, no ICAO ident: K + ident
    ("06C", "VFR"),
    ("LNP", "LIFR"),         # a pack with no ICAO ident for it (or a
                             # legacy pack): KLNP is still its METAR
    ("CA12", None),          # four-character FAA ident: no K form
    ("KKY8", None),          # listed with null
    ("KSBA", None),          # not listed: no current METAR
    ("", None),
    (None, None),
])
def test_ident_join(reply, ident, want):
    """WX-CAT-003: the map's ident to the METAR's station."""
    assert fc.category_for(ident, fc.categories(reply)) == want


# ---------------------------------------------------------------------------
# drawing on the real airports layer
# ---------------------------------------------------------------------------
SCHEMA = """
CREATE TABLE airports (site_no TEXT PRIMARY KEY, icao TEXT NOT NULL, name TEXT,
  lat REAL NOT NULL, lon REAL NOT NULL, elev_ft REAL, mag_var REAL, state TEXT,
  city TEXT, icao_id TEXT);
CREATE TABLE runways (site_no TEXT, rwy_id TEXT, length_ft REAL, width_ft REAL,
  surface TEXT, lighting TEXT, PRIMARY KEY (site_no, rwy_id));
CREATE TABLE runway_ends (site_no TEXT, rwy_id TEXT, end_id TEXT, true_alignment_deg REAL,
  lat REAL, lon REAL, elev_ft REAL, displaced_thr_lat REAL, displaced_thr_lon REAL,
  displaced_thr_len_ft REAL, tdz_elev_ft REAL, marking_type TEXT, apch_lgt_code TEXT,
  end_lgts_flag TEXT, cntrln_lgts_flag TEXT, tdz_lgt_flag TEXT,
  vgsi_code TEXT, visual_gpa REAL,
  PRIMARY KEY (site_no, rwy_id, end_id));
"""

CENTRE = (35.0, -118.0)
#: (FAA ident, ICAO ident or None, lat, lon, surface): 20 NM apart, so the
#: layer's declutter grid keeps every one at 40 NM.
AIRPORTS = (
    ("06C", None, 35.33, -118.40, "ASPH"),     # VFR, through K + ident
    ("JZP", "KJZP", 35.33, -118.00, "ASPH"),   # MVFR
    ("SCX", "KSCX", 35.33, -117.60, "TURF"),   # IFR, a plain ring
    ("LNP", "KLNP", 35.00, -118.40, "ASPH"),   # LIFR
    ("2G4", None, 35.00, -117.60, "ASPH"),     # LIFR, through K + ident
    ("KY8", "KKY8", 34.67, -118.40, "ASPH"),   # listed, category null
    ("SBA", "KSBA", 34.67, -117.60, "ASPH"),   # not listed: no METAR
)
WANT = {"06C": "VFR", "KJZP": "MVFR", "KSCX": "IFR", "KLNP": "LIFR",
        "2G4": "LIFR"}
UNMARKED = ("KKY8", "KSBA")


def _mkdb(path):
    con = sqlite3.connect(path)
    con.executescript(SCHEMA)
    for i, (faa, icao, lat, lon, surf) in enumerate(AIRPORTS):
        site = str(i + 1)
        con.execute("INSERT INTO airports VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (site, faa, faa, lat, lon, 100, 0, "CA", "City", icao))
        con.execute("INSERT INTO runways VALUES (?,?,?,?,?,?)",
                    (site, "09/27", 4000, 75, surf, "MED"))
        for end_id, dlon in (("09", -0.006), ("27", 0.006)):
            con.execute("INSERT INTO runway_ends VALUES "
                        "(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (site, "09/27", end_id, 90, lat, lon + dlon, 100,
                         None, None, 0, None, "", "", "", "", "", None, None))
    con.commit()
    con.close()


class _Owner(QWidget):
    def __init__(self, db=""):
        super().__init__()
        self.nasr_db_path = str(db)
        self.perf = None
        self.flight_category_refresh_s = 30.0
        self.frames = 0

    def request_frame(self):
        self.frames += 1


class _Gateway:
    """Stands in for weather_client.request_stations."""

    def __init__(self, reply, status=weather_client.OK):
        self.reply = reply
        self.status = status
        self.calls = 0

    def __call__(self):
        self.calls += 1
        if self.status != weather_client.OK:
            return weather_client.WeatherResult(self.status, "", detail="test")
        return weather_client.WeatherResult(weather_client.OK, "",
                                            reply=json.loads(json.dumps(self.reply)))


@pytest.fixture
def airports(tmp_path, qapp):
    db = tmp_path / "airports.sqlite"
    _mkdb(db)
    lay = AirportsLayer()
    lay.configure(_Owner(db))
    assert lay._db_all.ready
    return lay


def fc_step(lay, state, now):
    """One worker pass with the layer's clock at *now*; the clock stays
    there, so what paint and the legend read is judged at *now* too."""
    lay._clock = lambda: now
    return lay._step(state)


def _cat_layer(gateway, refresh_s=30.0):
    lay = fc.FlightCategoryLayer()
    owner = _Owner()
    owner.flight_category_refresh_s = refresh_s
    lay.configure(owner)
    lay.enabled = True
    lay._request_fn = gateway
    return lay, owner


def _xform(range_nm=40.0, size=600):
    return MapTransform(CENTRE[0], CENTRE[1], range_nm, 0.0, size, size, 0.5)


def _frame(airports, cat=None, x=None):
    """The airports layer, then (when given) the category layer, painted on
    one transform as the map paints them: synchronous collect, no worker."""
    x = x or _xform()
    key = airports._key(x)
    airports._snap = (key, airports._collect((key, x.lat0, x.lon0, x.range_nm)))
    img = QImage(x.w, x.h, QImage.Format.Format_RGB32)
    img.fill(QColor(16, 24, 32))
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    airports.paint(p, x)
    if cat is not None:
        cat._worker = object()          # paint must not start a thread here
        cat.paint(p, x)
    p.end()
    return img, x


def _drawn(x):
    return {ident: (anchor, r) for ident, anchor, r in x.drawn_airports}


def test_each_category_draws_its_colour_on_its_airport(airports, reply):
    """WX-CAT-001/004: the gateway's category, in its colour, centred on the
    upper-right edge of the symbol the airports layer drew."""
    cat, _ = _cat_layer(_Gateway(reply))
    fc_step(cat, {"last_try": None, "shown": None}, 100.0)
    img, x = _frame(airports, cat)
    drawn = _drawn(x)
    assert set(drawn) == {"06C", "KJZP", "KSCX", "KLNP", "2G4", "KKY8", "KSBA"}
    got = {}
    for anchor, _m, c in cat.marks(x):
        ident = next(i for i, (a, _r) in drawn.items() if a == anchor)
        got[ident] = c
        px = QColor(img.pixel(int(anchor.x()), int(anchor.y())))
        assert px == fc.COLOURS[c], (ident, px.name())
    assert got == WANT
    # on the ring at 45 degrees, upper right: radius r from the symbol centre
    r = max(6.0, min(14.0, x.w * 0.018))
    for ident, (anchor, rr) in drawn.items():
        c = x.drawn_points[ident][0][0]
        assert rr == r
        assert anchor.x() - c.x() == pytest.approx(r * 0.5 ** 0.5)
        assert c.y() - anchor.y() == pytest.approx(r * 0.5 ** 0.5)


def test_no_mark_on_an_airport_without_a_category(airports, reply):
    """WX-CAT-002: a station listed with null (KKY8) and an airport with no
    current METAR (KSBA) are drawn exactly as with the layer off: no mark,
    and no green."""
    cat, _ = _cat_layer(_Gateway(reply))
    fc_step(cat, {"last_try": None, "shown": None}, 100.0)
    off, x = _frame(airports)
    on, _ = _frame(airports, cat)
    for ident in UNMARKED:
        c = _drawn(x)[ident][0]
        for dx in range(-25, 26):
            for dy in range(-25, 26):
                assert on.pixel(int(c.x()) + dx, int(c.y()) + dy) == \
                    off.pixel(int(c.x()) + dx, int(c.y()) + dy), ident


def test_the_airport_symbol_is_unchanged_outside_the_mark(airports, reply):
    """WX-CAT-004: the mark covers only its own disc and ring; every other
    pixel of the airport layer is the same with the layer on and off."""
    cat, _ = _cat_layer(_Gateway(reply))
    fc_step(cat, {"last_try": None, "shown": None}, 100.0)
    off, x = _frame(airports)
    on, _ = _frame(airports, cat)
    discs = [(a, m + fc.ring_width(m) + 1.0) for a, m, _c in cat.marks(x)]
    differ = 0
    for j in range(0, x.h):
        for i in range(0, x.w):
            if on.pixel(i, j) == off.pixel(i, j):
                continue
            differ += 1
            assert any((i + 0.5 - a.x()) ** 2 + (j + 0.5 - a.y()) ** 2
                       <= rr * rr for a, rr in discs), (i, j)
    assert differ > 0


def test_lifr_mark_stands_apart_from_the_magenta_symbol(airports, reply):
    """WX-CAT-004: a dark ring round the LIFR dot. Where the magenta
    airport ring runs into the dot, the pixels just outside the dot are
    dark, not the symbol's magenta."""
    import math
    cat, _ = _cat_layer(_Gateway(reply))
    fc_step(cat, {"last_try": None, "shown": None}, 100.0)
    img, x = _frame(airports, cat)
    anchor, m, c = next(t for t in cat.marks(x)
                        if _drawn(x)["KLNP"][0] == t[0])
    assert c == "LIFR"
    centre = x.drawn_points["KLNP"][0][0]
    r = _drawn(x)["KLNP"][1]
    w = fc.ring_width(m)
    checked = 0
    # pixels whose centre lies on the airport ring and inside the dark band
    # round the dot, away from both of its edges
    for j in range(int(anchor.y()) - 10, int(anchor.y()) + 11):
        for i in range(int(anchor.x()) - 10, int(anchor.x()) + 11):
            cx, cy = i + 0.5, j + 0.5
            if abs(math.hypot(cx - centre.x(), cy - centre.y()) - r) > 0.8:
                continue
            d = math.hypot(cx - anchor.x(), cy - anchor.y())
            if not m + 0.5 <= d <= m + w - 0.5:
                continue
            q = QColor(img.pixel(i, j))
            assert max(q.red(), q.green(), q.blue()) < 90, (i, j, q.name())
            checked += 1
    assert checked >= 2


@pytest.mark.parametrize("cat,hue", [("VFR", "green"), ("MVFR", "blue"),
                                     ("IFR", "red"), ("LIFR", "magenta")])
def test_conventional_colours(cat, hue):
    """WX-CAT-004: Bill, 2026-11-28: VFR green, MVFR blue, IFR red, LIFR
    magenta -- each checked by its channels, not against the table."""
    c = fc.COLOURS[cat]
    r, g, b = c.red(), c.green(), c.blue()
    assert {"green": g >= 150 and r < 80 and b < 80,
            "blue": b >= 200 and r < 80 and g < 160,
            "red": r >= 200 and g < 60 and b < 60,
            "magenta": r >= 200 and b >= 200 and g < 60}[hue]
    assert [n for n, _ in fc.CATEGORIES] == ["VFR", "MVFR", "IFR", "LIFR"]


def test_true_size_runways_carry_the_mark_at_their_corner(airports, reply):
    """WX-CAT-004: zoomed in until an airport draws its runways at true
    size, the mark sits on the runways' upper-right corner."""
    cat, _ = _cat_layer(_Gateway(reply))
    fc_step(cat, {"last_try": None, "shown": None}, 100.0)
    x = MapTransform(35.33, -118.0, 1.0, 0.0, 600, 600, 0.5)
    _img, x = _frame(airports, cat, x)
    anchor, _r = _drawn(x)["KJZP"]
    poly = airports._runway_geometry(x, next(
        a for a in airports._snap[1] if a["wp"].id == "KJZP"))[0]["poly"]
    box = poly.boundingRect()
    assert abs(anchor.x() - box.right()) < 1e-6
    assert abs(anchor.y() - box.top()) < 1e-6
    assert [c for a, _m, c in cat.marks(x) if a == anchor] == ["MVFR"]


def test_an_airport_the_airports_layer_did_not_draw_gets_no_mark(airports,
                                                                 reply):
    """WX-CAT-005: past the airports' range gate nothing is drawn, so no
    category is either; the reply's position-less list draws nothing alone."""
    cat, _ = _cat_layer(_Gateway(reply))
    fc_step(cat, {"last_try": None, "shown": None}, 100.0)
    _img, x = _frame(airports, cat, _xform(range_nm=120.0))
    assert x.drawn_airports == [] and cat.marks(x) == []


# ---------------------------------------------------------------------------
# the worker: refresh, staleness, failures
# ---------------------------------------------------------------------------
def _with_marks(airports, cat):
    _img, x = _frame(airports, cat)
    return cat.marks(x)


def test_no_good_reply_for_three_periods_takes_the_marks_off(airports, reply):
    """WX-CAT-006: the marks stay through two missed refreshes, and are off
    with CATEGORIES NOT UPDATED after the third."""
    g = _Gateway(reply)
    cat, _ = _cat_layer(g, refresh_s=30.0)
    state = {"last_try": None, "shown": None}
    fc_step(cat, state, 0.0)
    assert len(_with_marks(airports, cat)) == 5
    g.status = weather_client.NO_GATEWAY
    fc_step(cat, state, 30.0)
    fc_step(cat, state, 60.0)
    assert len(_with_marks(airports, cat)) == 5
    assert cat.legend_lines(now=60.0) == []
    assert fc_step(cat, state, 90.5) is True
    assert _with_marks(airports, cat) == []
    assert [t for t, _ in cat.legend_lines(now=90.5)] == [
        "CATEGORIES NOT UPDATED", "NO CATEGORIES: no answer from gateway"]
    g.status = weather_client.OK
    fc_step(cat, state, 120.5)
    assert len(_with_marks(airports, cat)) == 5


@pytest.mark.parametrize("status,text", [
    (weather_client.NO_STORE, "NO FIS-B: no receiver on the gateway"),
    (weather_client.UNKNOWN_COMMAND, "NO CATEGORIES: gateway too old"),
])
def test_a_gateway_with_no_categories_takes_the_marks_off_at_once(
        airports, reply, status, text):
    """WX-CAT-006: no store, or a gateway from before WXD5, drops every mark
    on the first such answer, even after a good reply."""
    g = _Gateway(reply)
    cat, _ = _cat_layer(g)
    state = {"last_try": None, "shown": None}
    fc_step(cat, state, 0.0)
    assert _with_marks(airports, cat)
    g.status = status
    fc_step(cat, state, 30.0)
    assert _with_marks(airports, cat) == []
    assert cat.legend_lines(now=30.0) == [(text, nx.ALERT_COLOR)]


def test_a_failed_first_request_draws_nothing_and_says_why(airports):
    cat, _ = _cat_layer(_Gateway(None, weather_client.NO_GATEWAY))
    fc_step(cat, {"last_try": None, "shown": None}, 0.0)
    assert _with_marks(airports, cat) == []
    assert cat.legend_lines(now=0.0) == [
        ("NO CATEGORIES: no answer from gateway", nx.ALERT_COLOR)]


def test_no_fisb_reception_is_annunciated_and_marks_still_drawn(airports,
                                                                reply):
    """WX-CAT-007: the gateway still lists the METARs it holds as current;
    the legend says FIS-B is not received and when it last was."""
    r = json.loads(json.dumps(reply))
    r["fisb"] = {"last_uplink": "2020-10-30T09:00:17Z", "receiving": False}
    cat, _ = _cat_layer(_Gateway(r))
    fc_step(cat, {"last_try": None, "shown": None}, 0.0)
    assert len(_with_marks(airports, cat)) == 5
    assert cat.legend_lines(now=0.0) == [
        ("NO FIS-B: last uplink 300900Z", nx.ALERT_COLOR)]


def test_the_list_is_asked_for_each_refresh_and_a_still_list_costs_no_frame(
        reply):
    """WX-CAT-008: one request per refresh period; a reply that changes
    nothing on the map asks for no repaint, a changed category does."""
    g = _Gateway(reply)
    cat, _ = _cat_layer(g, refresh_s=30.0)
    state = {"last_try": None, "shown": None}
    assert fc_step(cat, state, 0.0) is True
    assert fc_step(cat, state, 10.0) is False and g.calls == 1
    assert fc_step(cat, state, 30.0) is False and g.calls == 2
    r = json.loads(json.dumps(reply))
    next(s for s in r["stations"] if s["station"] == "KJZP")["category"] = "IFR"
    g.reply = r
    assert fc_step(cat, state, 60.0) is True and g.calls == 3


def test_a_station_leaving_the_list_loses_its_mark(airports, reply):
    """WX-CAT-002: the gateway drops a station whose METAR went old; the
    next reply takes its mark off."""
    g = _Gateway(reply)
    cat, _ = _cat_layer(g)
    state = {"last_try": None, "shown": None}
    fc_step(cat, state, 0.0)
    r = json.loads(json.dumps(reply))
    r["stations"] = [s for s in r["stations"] if s["station"] != "KLNP"]
    g.reply = r
    assert fc_step(cat, state, 30.0) is True
    _img, x = _frame(airports, cat)
    lnp = _drawn(x)["KLNP"][0]
    assert all(a != lnp for a, _m, _c in cat.marks(x))
    assert len(cat.marks(x)) == 4


def test_off_the_layer_asks_nothing(reply):
    g = _Gateway(reply)
    cat, _ = _cat_layer(g)
    cat.enabled = False
    assert fc_step(cat, {"last_try": None, "shown": None}, 0.0) is False
    assert g.calls == 0


def test_legend_text_carries_no_restriction_or_advice(reply):
    """WX-CAT-009: annunciate, never restrict. Nothing in the legend tells
    the pilot what to do, and no state locks or hides anything else."""
    for status in (weather_client.OK, weather_client.NO_STORE,
                   weather_client.NO_GATEWAY, weather_client.UNKNOWN_COMMAND):
        cat, _ = _cat_layer(_Gateway(reply, status))
        fc_step(cat, {"last_try": None, "shown": None}, 0.0)
        words = " ".join(t for t, _ in cat.legend_lines(now=0.0)).upper().split()
        for w in ("AVOID", "DIVERT", "UNSAFE", "DO", "MUST", "CLOSED"):
            assert w not in words


# ---------------------------------------------------------------------------
# legend and the map widget
# ---------------------------------------------------------------------------
class _Rec(QPainter):
    def __init__(self, dev):
        super().__init__(dev)
        self.texts = []
        self.rounded = []

    def drawText(self, *a):
        self.texts.append(a[-1])
        return super().drawText(*a)

    def drawRoundedRect(self, rect, *a):
        self.rounded.append(QRectF(rect))
        return super().drawRoundedRect(rect, *a)


def _overlay(layers, x):
    img = QImage(x.w, x.h, QImage.Format.Format_ARGB32)
    img.fill(0)
    p = _Rec(img)
    x.legend_floor = None
    for lay in layers:
        lay.paint_overlay(p, x, [])
    p.end()
    return p, img


def test_legend_names_every_colour(reply):
    """WX-CAT-010: the legend says what the dots are, METAR, and names each
    category beside its colour."""
    cat, _ = _cat_layer(_Gateway(reply))
    fc_step(cat, {"last_try": None, "shown": None}, 0.0)
    p, img = _overlay([cat], _xform())
    assert p.texts == ["METAR", "VFR", "MVFR", "IFR", "LIFR"]
    box = p.rounded[0]
    colours = {img.pixelColor(i, j).rgb()
               for i in range(int(box.left()), int(box.right()))
               for j in range(int(box.top()), int(box.bottom()))}
    for _name, col in fc.CATEGORIES:
        assert col.rgb() in colours


def test_legend_stacks_above_the_radar_legend(reply):
    """WX-CAT-010: with the radar on, the category legend sits above the
    radar's at the bottom right, not over it."""
    cat, _ = _cat_layer(_Gateway(reply))
    fc_step(cat, {"last_try": None, "shown": None}, 0.0)
    radar = nx.NexradLayer()
    radar.enabled = True
    x = _xform()
    p, _img = _overlay([radar, cat], x)
    radar_box, cat_box = p.rounded
    assert cat_box.bottom() < radar_box.top()
    assert abs(cat_box.right() - radar_box.right()) < 1e-6
    p, _img = _overlay([cat], x)
    assert p.rounded[0].bottom() == pytest.approx(x.h - 6.0)


def test_map_builds_the_layer_off_and_layer_flight_category_turns_it_on(
        fix, qtbot):
    w = moving_map.MovingMap()
    qtbot.addWidget(w)
    w._build_layers()
    by_id = {layer.id: layer for layer in w._layers}
    assert by_id["flight_category"].enabled is False
    assert fc.FlightCategoryLayer().enabled is False
    order = [layer.id for layer in w._layers]
    assert order.index("flight_category") == order.index("airports") + 1
    w2 = moving_map.MovingMap()
    qtbot.addWidget(w2)
    w2.layer_flight_category = True
    w2.flight_category_refresh_s = 45
    w2._build_layers()
    lay = {layer.id: layer for layer in w2._layers}["flight_category"]
    assert lay.enabled is True and lay.refresh_s == 45.0
    assert w2.set_layer("flight_category") is True and lay.enabled is False


def test_declutter_takes_the_marks_and_legend_off_with_the_airports(
        fix, qtbot, reply):
    w = moving_map.MovingMap()
    qtbot.addWidget(w)
    w.layer_flight_category = True
    w._build_layers()
    lay = {layer.id: layer for layer in w._layers}["flight_category"]
    lay._request_fn = _Gateway(reply)
    fc_step(lay, {"last_try": None, "shown": None}, 0.0)
    w.declutter = 4
    assert not w.layer_visible(lay)
    p, _img = _overlay([lay], _xform())
    assert p.rounded == []
    w.declutter = 3
    p, _img = _overlay([lay], _xform())
    assert len(p.rounded) == 1


# --- WXNET2 (pyEfis #735): the legend names a source other than FIS-B ------

def _sourced(reply, source, fetching=True):
    r = json.loads(json.dumps(reply))
    if source is not None:
        r["source"] = source
    if source not in (None, "fisb"):
        r["fisb"] = None
        r["internet"] = {"last_fetch": "2020-10-30T09:00:17Z", "fetching": fetching}
    return r


@pytest.mark.parametrize("source,key", [
    (None, "METAR"), ("fisb", "METAR"),
    ("internet", "METAR (NET)"), ("xplane", "METAR (xplane)"),
])
def test_the_legend_names_the_source_once_and_the_dots_do_not(airports, reply,
                                                             source, key):
    """WX-CAT-011: the colour key says the source once; the dots are drawn
    as for FIS-B, with no label of their own."""
    cat, _ = _cat_layer(_Gateway(_sourced(reply, source)))
    fc_step(cat, {"last_try": None, "shown": None}, 0.0)
    assert cat.key_label() == key
    assert cat.legend_lines(now=0.0) == []
    assert len(_with_marks(airports, cat)) == 5


def test_a_failing_internet_source_says_no_net_wx_never_no_fisb(airports, reply):
    """WX-CAT-011: the internet source's ``fetching`` false is its own
    banner; the stations it still lists keep their dots."""
    cat, _ = _cat_layer(_Gateway(_sourced(reply, "internet", fetching=False)))
    fc_step(cat, {"last_try": None, "shown": None}, 0.0)
    assert len(_with_marks(airports, cat)) == 5
    assert cat.legend_lines(now=0.0) == [
        ("NO NET WX: last fetch 300900Z", nx.ALERT_COLOR)]
