#  SPDX-License-Identifier: GPL-2.0-or-later
"""The weather page widget: what it paints from the capture goldens, and
how it behaves when weather is missing.  Requirement IDs:
docs/weather_page_spec.md.
"""

import json
import socket
import threading
import time
from types import SimpleNamespace

import pytest
from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QFontMetricsF, QImage, QPainter
from PyQt6.QtTest import QTest

from pyefis import weather_client
from pyefis.instruments import weather
from pyefis.instruments.weather import model
from tests.instruments.weather.test_model import golden

GOLDENS = {"KCVG": "kcvg_end.json", "CVG": "cvg_end.json", "KSBA": "ksba_end.json"}


class _Ink(QPainter):
    """Each drawText as ``(text, pen colour name)``."""
    log = []

    def drawText(self, *args):
        if len(args) == 3 and isinstance(args[0], QRectF):
            _Ink.log.append((args[2], self.pen().color().name()))
        return super().drawText(*args)


def _answer(files):
    def request(station):
        name = files.get(station)
        if name is None:
            return weather_client.WeatherResult(weather_client.OK, station,
                                                reply={"station": station, "now": "",
                                                       "products": []})
        if isinstance(name, str) and name.endswith(".json"):
            return weather_client.WeatherResult(weather_client.OK, station,
                                                reply=golden(name))
        if isinstance(name, dict):
            return weather_client.WeatherResult(weather_client.OK, station, reply=name)
        return weather_client.WeatherResult(name, station)
    return request


@pytest.fixture
def page(qtbot, monkeypatch):
    w = weather.WeatherPage(None)
    qtbot.addWidget(w)
    w.resize(800, 480)
    w.station_source = weather.TYPED
    w.station = "KCVG"
    monkeypatch.setattr(weather, "QPainter", _Ink)
    yield w
    w.stop()


def paint(w, monkeypatch=None, files=GOLDENS, section=None):
    if files is not None:
        (monkeypatch.setattr if monkeypatch else setattr)(
            weather.weather_client, "request", _answer(files))
        w.fetch_once()
        w.snapshot()
    if section:
        w.select_section(section)
    _Ink.log = []
    img = QImage(w.width(), w.height(), QImage.Format.Format_RGB32)
    w._paint(img)
    return list(_Ink.log)


def colour_of(log, prefix):
    hits = [c for t, c in log if t.startswith(prefix)]
    assert hits, "nothing painted starting %r" % prefix
    return hits


LIVE = weather.LIVE_COLOR.name()
OLD = weather.OLD_COLOR.name()


def test_golden_metar_is_painted_with_its_time_and_state(page, monkeypatch):
    """WX-PAGE-002, WX-PAGE-003: the capture's KCVG METAR, its observation
    time and the gateway's word for its state."""
    log = paint(page, monkeypatch)
    texts = [t for t, _c in log]
    assert "METAR  obs 300852Z  current" in texts
    assert any(t.startswith("METAR KCVG 300852Z 33011KT 10SM OVC019") for t in texts)
    assert "KCVG" in texts and "as of 300900Z" in texts


def test_an_old_golden_metar_is_drawn_old(page, monkeypatch):
    """WX-PAGE-004: 80 minutes on the gateway calls the METAR old, and the
    page draws its heading and its text in the old colour."""
    log = paint(page, monkeypatch, files=dict(GOLDENS, KCVG="kcvg_plus80.json"))
    assert colour_of(log, "METAR  obs 300852Z  old") == [OLD]
    assert set(colour_of(log, "METAR KCVG 300852Z")) == {OLD}
    now = paint(page, monkeypatch)
    assert colour_of(now, "METAR  obs 300852Z  current") == [LIVE]
    assert set(colour_of(now, "METAR KCVG 300852Z")) == {LIVE}


def test_golden_pireps_old_and_current_side_by_side(page, monkeypatch):
    """WX-PAGE-004: the capture holds a current and an old CVG PIREP; only
    the old one is drawn old."""
    log = paint(page, monkeypatch, section="pirep")
    assert colour_of(log, "PIREP  issued 300731Z  current") == [LIVE]
    assert colour_of(log, "PIREP  issued 300636Z  old") == [OLD]


def test_golden_future_winds_are_live_and_say_future(page, monkeypatch):
    """WX-PAGE-003, WX-PAGE-004: a winds forecast not yet in its for-use
    period is shown with the gateway's ``future`` and is not stale."""
    log = paint(page, monkeypatch, section="winds")
    assert colour_of(log, "WINDS  issued 300800Z  valid 301500Z-310000Z  future") == [LIVE]


def test_the_page_never_ages_a_product_itself(page, monkeypatch):
    """WX-PAGE-005: the drawing follows the gateway's state, not the times.
    A product sent ``current`` with an end time long past is drawn live; one
    sent ``old`` with its end time in the future is drawn old."""
    reply = golden("kcvg_end.json")
    metar = next(p for p in reply["products"] if p["kind"] == "METAR")
    taf = next(p for p in reply["products"] if p["kind"] == "TAF.AMD")
    metar["old_at"] = "2000-01-01T00:00:00Z"
    taf["state"] = "old"
    log = paint(page, monkeypatch, files=dict(GOLDENS, KCVG=reply))
    assert colour_of(log, "METAR  obs 300852Z  current") == [LIVE]
    log = paint(page, None, files=None, section="taf")
    assert colour_of(log, "TAF.AMD  issued 300857Z  until 311200Z  old") == [OLD]


def test_text_is_drawn_as_sent(page, monkeypatch):
    """WX-PAGE-006: the TAF's own line breaks are kept, and wrapping a line
    changes no character."""
    log = paint(page, monkeypatch, section="taf")
    taf = next(p for p in golden("kcvg_end.json")["products"] if p["kind"] == "TAF.AMD")
    drawn = [t for t, _c in log]
    start = drawn.index(next(t for t in drawn if t.startswith("TAF.AMD KCVG")))
    joined = " ".join(drawn[start:start + 40])
    for line in taf["text"].split("\n"):
        assert line.strip() in joined
    assert len(taf["text"].split("\n")) > 1


def test_wrap_breaks_lines_without_changing_them(qtbot):
    """WX-PAGE-006: pieces rejoined at the spaces they broke at give the
    line back, and a word wider than the page is cut, not dropped."""
    from PyQt6.QtGui import QFont, QFontMetricsF
    fm = QFontMetricsF(QFont("DejaVu Sans", 12))
    line = "NOTAM-D KCVG.10/239 261430Z !CVG 10/239 CVG AIRSPACE BLASTING " * 3
    pieces = weather._wrap(line, fm, 150)
    assert len(pieces) > 3
    assert " ".join(pieces) == line or "".join(pieces).replace(" ", "") == line.replace(" ", "")
    assert all(fm.horizontalAdvance(p) <= 150 for p in pieces)
    long = "X" * 80
    cut = weather._wrap(long, fm, 100)
    assert "".join(cut) == long and len(cut) > 1


@pytest.mark.parametrize("status,why", [
    (weather_client.NO_STORE, "the gateway has no FIS-B receiver running"),
    (weather_client.UNKNOWN_COMMAND, "this fix-gateway is too old to send weather"),
    (weather_client.NO_GATEWAY, "no answer from the gateway"),
])
def test_no_fisb_replaces_every_product(page, monkeypatch, status, why):
    """WX-PAGE-009: with no FIS-B the page says NO FIS-B and why, and the
    products of the reply before it are gone."""
    first = paint(page, monkeypatch)
    assert any(t.startswith("METAR KCVG") for t, _c in first)
    log = paint(page, monkeypatch, files={"KCVG": status, "CVG": status})
    texts = [t for t, _c in log]
    assert "NO FIS-B" in texts and why in texts
    assert not any(t.startswith("METAR KCVG") or t.startswith("METAR  obs") for t in texts)
    assert texts.count("NO FIS-B") == 2  # the body and the footer


def _old_gateway(name):
    """A golden as a gateway from before the fisb and area fields sends it."""
    reply = golden(name)
    reply.pop("fisb", None)
    reply.pop("area", None)
    return reply


OLD_GATEWAY = {"KCVG": _old_gateway("kcvg_end.json"), "CVG": _old_gateway("cvg_end.json")}


def test_stationless_kinds_from_an_older_gateway_never_read_none(page, monkeypatch):
    """WX-PAGE-011: a gateway that sends no ``area`` cannot send AIRMET, SIGMET,
    CWA or TFRs, so those sections say they are not available; they never
    say none were received."""
    log = paint(page, monkeypatch, files=OLD_GATEWAY, section="advisory")
    texts = [t for t, _c in log]
    assert not any(t.startswith("No AIRMET") for t in texts)
    assert "AIRMET, SIGMET and CWA: not available from this gateway" in texts
    page.select_section("notam")
    page._scroll = 99
    log = paint(page, None, files=None)
    assert "TFRs: not available from this gateway" in [t for t, _c in log]


def test_golden_area_advisories_are_listed(page, monkeypatch):
    """WX-PAGE-011: the capture's 62 AIRMETs reach the AIR/SIG section from the
    reply's ``area``, under a note that they are every one received and are
    not filtered by location; old ones are drawn old."""
    log = paint(page, monkeypatch, section="advisory")
    texts = [t for t, _c in log]
    assert texts.index("All received, not filtered by location") < \
        next(n for n, t in enumerate(texts) if t.startswith("AIRMET  "))
    assert "AIR/SIG 62" in texts
    area = golden("kcvg_end.json")["area"]
    first = next(p for p in area if p["kind"] == "AIRMET")
    head = "AIRMET  %s  %s" % (model.time_text(first), first["state"])
    expect = OLD if model.drawn_old(first["state"]) else LIVE
    assert colour_of(log, head)[0] == expect
    assert not any(t.endswith("not available from this gateway") for t in texts)


def test_golden_tfrs_are_listed_with_the_station_notams(page, monkeypatch):
    """WX-PAGE-011: the capture's 4 TFRs from ``area`` join KCVG's 36 NOTAMs,
    with the note that TFRs are not filtered by location."""
    log = paint(page, monkeypatch, section="notam")
    texts = [t for t, _c in log]
    assert "NOTAM 40" in texts
    assert texts[texts.index("NOTAM 40") + 2] == "TFRs: all received, not filtered by location"


def test_area_advisories_are_listed(page, monkeypatch):
    """WX-PAGE-011: an AIRMET the gateway holds is listed under AIR/SIG, its
    text as sent."""
    reply = golden("kcvg_end.json")
    reply["area"] = [{"kind": "AIRMET", "station": "", "text": "AIRMET TANGO",
                      "issued": "2020-10-30T08:45:00Z", "valid_from": None,
                      "old_at": "2020-10-30T15:00:00Z", "first_received": None,
                      "last_received": None, "state": "current"}]
    log = paint(page, monkeypatch, files={"KCVG": reply, "CVG": reply}, section="advisory")
    assert ("AIRMET TANGO", LIVE) in log


def test_lost_receiver_shows_the_last_uplink(page, monkeypatch):
    """WX-PAGE-010: 80 minutes after the capture's last uplink the gateway
    says fisb.receiving false; the page shows NO FIS-B with the last uplink
    time, in the body and the footer."""
    log = paint(page, monkeypatch, files=dict(GOLDENS, KCVG="kcvg_plus80.json"))
    texts = [t for t, _c in log]
    assert texts.count("NO FIS-B: last uplink 300900Z") == 2
    assert colour_of(log, "NO FIS-B: last uplink 300900Z") == [weather.ALERT_COLOR.name()] * 2


def test_a_lost_receiver_hides_no_product(page, monkeypatch):
    """WX-PAGE-010, WX-PAGE-012: annunciate, never restrict: with FIS-B lost
    the stored products stay listed, each drawn by its own state."""
    log = paint(page, monkeypatch, files=dict(GOLDENS, KCVG="kcvg_plus80.json"))
    texts = [t for t, _c in log]
    assert "METAR 1" in texts and colour_of(log, "METAR  obs 300852Z  old") == [OLD]
    log = paint(page, None, files=None, section="taf")
    assert colour_of(log, "TAF.AMD  issued 300857Z  until 311200Z  current") == [LIVE]


def test_reception_follows_the_gateway_flag_alone(page, monkeypatch):
    """WX-PAGE-010: the page takes "lost" from fisb.receiving only. An old
    last_uplink with receiving true is not lost; a null last_uplink with
    receiving false is, and says no uplink has arrived."""
    reply = golden("kcvg_end.json")
    reply["fisb"] = {"receiving": True, "last_uplink": "2000-01-01T00:00:00Z"}
    texts = [t for t, _c in paint(page, monkeypatch, files=dict(GOLDENS, KCVG=reply, CVG=reply))]
    assert "FIS-B" in texts and not any(t.startswith("NO FIS-B") for t in texts)
    reply["fisb"] = {"receiving": False, "last_uplink": None}
    texts = [t for t, _c in paint(page, monkeypatch, files=dict(GOLDENS, KCVG=reply, CVG=reply))]
    assert "NO FIS-B: no uplink since the gateway started" in texts


def test_an_older_gateway_reports_reception_not_available(page, monkeypatch):
    """WX-PAGE-010: with no ``fisb`` field, reception is not available; the
    page says so and never says NO FIS-B for it."""
    texts = [t for t, _c in paint(page, monkeypatch, files=OLD_GATEWAY)]
    assert "FIS-B reception: not available" in texts
    assert not any(t.startswith("NO FIS-B") for t in texts)


def test_requests_run_on_the_worker_thread(page, monkeypatch, qtbot):
    """WX-PAGE-012: the page asks the gateway off the GUI thread."""
    threads = []

    def request(station):
        threads.append(threading.current_thread())
        return weather_client.WeatherResult(weather_client.OK, station,
                                            reply=golden(GOLDENS.get(station, "ksba_end.json")))
    monkeypatch.setattr(weather.weather_client, "request", request)
    page.start()
    qtbot.waitUntil(lambda: page.snapshot() is not None, timeout=5000)
    assert threads and all(t is not threading.main_thread() for t in threads)
    assert page.snapshot()[4].ok


def test_the_page_writes_no_fix_key(page, monkeypatch, fix):
    """WX-PAGE-012: fetching and painting write nothing to the database."""
    writes = []
    monkeypatch.setattr(fix.db, "set_value", lambda *a, **k: writes.append(a))
    for source in weather.SOURCES:
        page._source = source
        paint(page, monkeypatch)
    assert writes == []


def test_a_page_with_no_answer_for_three_periods_is_drawn_old(page, monkeypatch):
    """WX-PAGE-014: without a new answer for three refresh periods, every
    product is drawn old and the page says when it last heard."""
    paint(page, monkeypatch)
    later = time.monotonic() + 3 * page.refresh_s + 1
    monkeypatch.setattr(weather.time, "monotonic", lambda: later)
    log = paint(page, None, files=None)
    assert colour_of(log, "METAR  obs 300852Z  current") == [OLD]
    assert "NOT UPDATED: last answer 300900Z" in [t for t, _c in log]
    assert colour_of(log, "as of 300900Z") == [OLD]
    texts = [t for t, _c in log]
    assert "NOT UPDATED" in texts and "FIS-B" not in texts


def test_nothing_on_the_page_claims_certification(page, monkeypatch):
    """WX-PAGE-013: no painted text says or implies certified."""
    texts = []
    for files in (GOLDENS, {"KCVG": weather_client.NO_STORE, "CVG": weather_client.NO_STORE}):
        for key in model.SECTION_KEYS:
            texts += [t for t, _c in paint(page, monkeypatch, files=files, section=key)]
    page.select_source(weather.TYPED)
    texts += [t for t, _c in paint(page, None, files=None)]
    words = " ".join(texts).lower()
    for banned in ("certif", "tso", "approved", "compliant"):
        assert banned not in words


# -- station selection (WX-PAGE-007) ------------------------------------------

class _Index:
    def __init__(self, ident):
        self.ident = ident
        self.asked = []

    def wait_ready(self, timeout=None):
        return True

    def nearest(self, lat, lon, **kw):
        self.asked.append((lat, lon))
        return [(SimpleNamespace(id=self.ident), 1.0, 0.0, 5000)] if self.ident else []


def _position(fix, lat, lon, old=False):
    for key, v in (("LAT", lat), ("LONG", lon)):
        try:
            fix.db.get_item(key)
        except KeyError:
            fix.db.define_item(key, key, "float", -180.0, 180.0, "deg", 0, "")
        fix.db.set_value(key, v)
        item = fix.db.get_item(key)
        item.fail = False
        item.bad = False
        item.old = old


def test_nearest_is_the_nearest_airport_to_the_position(page, monkeypatch, fix):
    """WX-PAGE-007: NRST asks for the airport nearest LAT/LONG."""
    _position(fix, 39.05, -84.66)
    page._source = weather.NEAREST
    page._index = _Index("KCVG")
    page.nasr_db_path = "x"
    log = paint(page, monkeypatch)
    assert page._index.asked == [(39.05, -84.66)]
    assert "KCVG" in [t for t, _c in log]


def test_nearest_with_no_valid_position_asks_nothing(page, monkeypatch, fix):
    """WX-PAGE-007: with LAT/LONG old there is no nearest station, and the
    page says so instead of guessing."""
    _position(fix, 39.05, -84.66, old=True)
    page._source = weather.NEAREST
    page._index = _Index("KCVG")
    page.nasr_db_path = "x"
    asked = []
    monkeypatch.setattr(weather.weather_client, "request", lambda s: asked.append(s))
    page.fetch_once()
    page.snapshot()
    log = paint(page, None, files=None)
    assert asked == [] and page._index.asked == []
    assert "NO POSITION" in [t for t, _c in log]



def test_nearest_with_a_bad_position_asks_nothing(page, monkeypatch, fix):
    """IFLAG10: a bad position is not current either (INS5), so NRST looks
    up no station from it."""
    _position(fix, 39.05, -84.66)
    fix.db.get_item("LAT").bad = True
    page._source = weather.NEAREST
    page._index = _Index("KCVG")
    page.nasr_db_path = "x"
    asked = []
    monkeypatch.setattr(weather.weather_client, "request", lambda s: asked.append(s))
    page.fetch_once()
    page.snapshot()
    log = paint(page, None, files=None)
    assert asked == [] and page._index.asked == []
    assert "NO POSITION" in [t for t, _c in log]

def test_destination_comes_from_the_plan_on_the_bus(page, monkeypatch):
    """WX-PAGE-007: DEST asks for the active plan's destination airport."""
    from pyefis.flightplan import model as fp_model
    plan = fp_model.FlightPlan(waypoints=[
        fp_model.Waypoint(id="KSBA", type="airport", lat=34.4, lon=-119.8),
        fp_model.Waypoint(id="KCVG", type="airport", lat=39.0, lon=-84.7)])
    page._bridge = SimpleNamespace(available=True, read_plan=lambda: plan)
    page._source = weather.DESTINATION
    log = paint(page, monkeypatch)
    assert "KCVG" in [t for t, _c in log]
    page._bridge = SimpleNamespace(available=False, read_plan=lambda: plan)
    log = paint(page, monkeypatch)
    assert "NO FLIGHT PLAN" in [t for t, _c in log]


def test_typed_station_from_the_keypad(page, monkeypatch):
    """WX-PAGE-007: ENTER opens the keypad; the typed identifier is asked for."""
    page.select_source(weather.TYPED)
    assert page._entry == ""
    for ch in "KSBA":
        page.entry_key(ch)
    page.entry_enter()
    assert page.source == weather.TYPED and page._typed == "KSBA"
    log = paint(page, monkeypatch)
    texts = [t for t, _c in log]
    assert "KSBA" in texts and "No METAR / SPECI received for KSBA" in texts


def test_a_tap_on_dest_selects_the_destination(page, monkeypatch, qtbot):
    """WX-PAGE-007: the source buttons are real touch targets."""
    paint(page, monkeypatch)
    page._bridge = SimpleNamespace(available=False, read_plan=lambda: None)
    page.show()
    paint(page, None, files=None)
    rect = next(r for r, cb in page._taps if r.x() > 0 and r.y() == 0)
    QTest.mouseClick(page, Qt.MouseButton.LeftButton, pos=rect.center().toPoint())
    assert page.source == weather.DESTINATION


# -- end to end, through the real client --------------------------------------

def _serve(goldens):
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)

    def run():
        conn, _ = srv.accept()
        srv.close()
        buf = b""
        with conn:
            while True:
                data = conn.recv(4096)
                if not data:
                    return
                buf += data
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    station = line.decode().split(";", 1)[1]
                    reply = json.dumps(golden(goldens[station]), separators=(",", ":"))
                    conn.sendall(("@xweather;%s;%s\n" % (station, reply)).encode())
    threading.Thread(target=run, daemon=True).start()
    return srv.getsockname()[1]


def test_goldens_through_the_real_client(page, monkeypatch):
    """WX-PAGE-001, WX-PAGE-008: the goldens served on a netfix socket reach
    the page through pyefis.weather_client, both forms of the station."""
    port = _serve({"KCVG": "kcvg_end.json", "CVG": "cvg_end.json"})
    weather_client.configure("127.0.0.1", port, timeout=5)
    try:
        page.fetch_once()
        state = page.snapshot()[4]
    finally:
        weather_client.reset()
    assert state.ok
    assert {k: len(v) for k, v in state.sections.items()}["notam"] == 40
    assert len(state.sections["advisory"]) == 62 and state.fisb["receiving"] is True
    assert len(state.sections["pirep"]) == 2


# --- WXNET2 (pyEfis #735): the page names its weather source ---------------

def _sourced(name, source, fetching=True, last_fetch="2020-10-30T09:00:17Z"):
    """A golden as a WXNET1 gateway sends it: ``source`` absent (None),
    ``"fisb"``, or another source with ``fisb`` null and its own reception."""
    reply = golden(name)
    if source is None:
        return reply
    reply["source"] = source
    if source != "fisb":
        reply["fisb"] = None
        reply["internet"] = {"last_fetch": last_fetch, "fetching": fetching}
    return reply


def _paint_sourced(page, monkeypatch, source, **kw):
    files = {k: _sourced(v, source, **kw) for k, v in GOLDENS.items()}
    return [t for t, _c in paint(page, monkeypatch, files=files)]


@pytest.mark.parametrize("source", [None, "fisb"])
def test_a_fisb_page_reads_as_before(page, monkeypatch, source):
    """WX-PAGE-015: with ``source`` absent or "fisb" the header is the
    station alone and the footer says FIS-B, as before WXNET1."""
    texts = _paint_sourced(page, monkeypatch, source)
    assert "KCVG" in texts and "FIS-B" in texts
    assert not any("NET" in t for t in texts)


def test_an_internet_page_names_its_source_in_the_header_and_footer(page, monkeypatch):
    """WX-PAGE-015: an internet source is named beside the station and in
    the footer; the page never says FIS-B for it."""
    texts = _paint_sourced(page, monkeypatch, "internet")
    assert "KCVG  NET WX" in texts and "NET WX" in texts
    assert not any("FIS-B" in t for t in texts)


def test_an_internet_page_lists_its_products_as_fisb_would(page, monkeypatch):
    """WX-PAGE-015: the label changes; the products, their states and
    colours do not."""
    fisb = paint(page, monkeypatch,
                 files={k: _sourced(v, "fisb") for k, v in GOLDENS.items()})
    net = paint(page, monkeypatch,
                files={k: _sourced(v, "internet") for k, v in GOLDENS.items()})
    def body(log):
        return [(t, c) for t, c in log if "FIS-B" not in t and "NET" not in t
                and t != "KCVG"]
    assert body(fisb) == body(net)


def test_a_failing_internet_source_says_no_net_wx_never_no_fisb(page, monkeypatch):
    """WX-PAGE-015: the internet source's ``fetching`` false is its lost
    banner, with the last fetch, in the body and the footer."""
    texts = _paint_sourced(page, monkeypatch, "internet", fetching=False)
    assert texts.count("NO NET WX: last fetch 300900Z") == 2
    assert not any("FIS-B" in t for t in texts)
    texts = _paint_sourced(page, monkeypatch, "internet", fetching=False,
                           last_fetch=None)
    assert "NO NET WX: no fetch since the gateway started" in texts


def test_an_unknown_source_is_shown_verbatim(page, monkeypatch):
    """WX-PAGE-015: a source this page does not know is named as sent, and
    its reception, which it cannot read, is not available, never lost."""
    texts = _paint_sourced(page, monkeypatch, "xplane")
    assert "KCVG  xplane" in texts and "xplane reception: not available" in texts
    assert not any("FIS-B" in t for t in texts)


class _Extent(QPainter):
    """Each drawText as ``(text, left, right)`` in px: where the text
    itself lies, by its font and its rect's alignment."""
    log = []

    def drawText(self, *args):
        if len(args) == 3 and isinstance(args[0], QRectF):
            rect, align, text = args
            tw = QFontMetricsF(self.font()).horizontalAdvance(text)
            left = rect.right() - tw if align & Qt.AlignmentFlag.AlignRight else rect.left()
            _Extent.log.append((text, left, left + tw))
        return super().drawText(*args)


@pytest.mark.parametrize("size", [(800, 480), (660, 1040), (400, 600)])
@pytest.mark.parametrize("source", ["fisb", "internet"])
def test_the_header_title_and_as_of_never_overlap(qtbot, monkeypatch, size, source):
    """WX-PAGE-015: the station, with its source, and ``as of`` share the
    header; on a narrow page both are drawn smaller, never one over the
    other (the Beelink's WX tab, 660 x 1040, overlapped before)."""
    w = weather.WeatherPage(None)
    qtbot.addWidget(w)
    w.resize(*size)
    w.station_source = weather.TYPED
    w.station = "KCVG"
    files = {k: _sourced(v, source) for k, v in GOLDENS.items()}
    monkeypatch.setattr(weather.weather_client, "request", _answer(files))
    w.fetch_once()
    w.snapshot()
    monkeypatch.setattr(weather, "QPainter", _Extent)
    _Extent.log = []
    w._paint(QImage(w.width(), w.height(), QImage.Format.Format_RGB32))
    w.stop()
    title = "KCVG  NET WX" if source == "internet" else "KCVG"
    ext = dict((t, (l, r)) for t, l, r in _Extent.log)
    assert title in ext and "as of 300900Z" in ext
    assert ext[title][1] <= ext["as of 300900Z"][0]
    assert ext["as of 300900Z"][1] <= size[0]
