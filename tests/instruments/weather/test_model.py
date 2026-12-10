#  SPDX-License-Identifier: GPL-2.0-or-later
"""The weather page's model, against goldens from a real FIS-B capture.

The goldens in ``data/`` are fix-gateway's own ``@xweather`` replies, built
by its weather store from fisb-decode's tg30 recording (``data/make_goldens.py``
says how to regenerate them).  Requirement IDs: docs/weather_page_spec.md.
"""

import json
import os

import pytest

from pyefis import weather_client
from pyefis.flightplan import model as fp_model
from pyefis.instruments.weather import model

DATA = os.path.join(os.path.dirname(__file__), "data")


def golden(name):
    with open(os.path.join(DATA, name)) as f:
        return json.load(f)


def ok(station, reply):
    return weather_client.WeatherResult(weather_client.OK, station, reply=reply)


def cvg_state(kcvg="kcvg_end.json", cvg="cvg_end.json"):
    return model.merge("KCVG", [ok("KCVG", golden(kcvg)), ok("CVG", golden(cvg))])


def test_every_golden_product_is_listed_under_its_kind():
    """WX-PAGE-001, WX-PAGE-011: KCVG and CVG from the capture list by kind,
    with the stationless area products, and no product is dropped."""
    state = cvg_state()
    counts = {k: len(v) for k, v in state.sections.items()}
    assert counts == {"metar": 1, "taf": 1, "pirep": 2, "winds": 2, "notam": 40,
                      "advisory": 62, "other": 0}
    # Each form's reply carries the same area list; it is listed once.
    total = (len(golden("kcvg_end.json")["products"]) + len(golden("cvg_end.json")["products"])
             + len(golden("kcvg_end.json")["area"]))
    assert sum(counts.values()) == total
    assert state.has_area and state.fisb == {"last_uplink": "2020-10-30T09:00:17Z",
                                             "receiving": True}


@pytest.mark.parametrize("kind,section", [
    ("METAR", "metar"), ("SPECI", "metar"), ("TAF", "taf"), ("TAF.AMD", "taf"),
    ("TAF COR", "taf"), ("PIREP", "pirep"), ("WINDS", "winds"),
    ("NOTAM-D", "notam"), ("NOTAM-FDC", "notam"), ("NOTAM-TFR", "notam"),
    ("NOTAM-TMOA", "notam"), ("AIRMET", "advisory"), ("SIGMET", "advisory"),
    ("CWA", "advisory"), ("FIS-B", "other"), ("", "other"), (None, "other"),
])
def test_section_of_each_kind(kind, section):
    """WX-PAGE-001: each kind the gateway sends has its section; a kind the
    page does not know is listed under Other, not dropped."""
    assert model.section_of(kind) == section


@pytest.mark.parametrize("ident,forms", [
    ("KCVG", ["KCVG", "CVG"]), ("kcvg", ["KCVG", "CVG"]), ("PHNL", ["PHNL", "HNL"]),
    ("SBA", ["KSBA", "SBA"]), ("L52", ["KL52", "L52"]), ("06C", ["K06C", "06C"]), ("EGLL", ["EGLL"]), ("", []),
])
def test_station_forms(ident, forms):
    """WX-PAGE-008: an ICAO K or P identifier is also asked for in its
    three-letter form (PIREP, winds aloft), and an FAA three-character one
    in its K form (METAR, TAF, NOTAM), digits included (BRF8)."""
    assert model.station_forms(ident) == forms


def test_three_letter_form_brings_the_pireps_and_winds():
    """WX-PAGE-008: the capture's KCVG reply has no PIREP or winds aloft;
    they come only from the CVG form."""
    alone = model.merge("KCVG", [ok("KCVG", golden("kcvg_end.json"))])
    assert not alone.sections["pirep"] and not alone.sections["winds"]
    assert cvg_state().sections["pirep"] and cvg_state().sections["winds"]


def _first(state, section, kind=None):
    return next(p for p in state.sections[section] if kind is None or p["kind"] == kind)


def test_every_product_shows_its_own_time():
    """WX-PAGE-002: the product's own time, in the DDHHMMZ form of the text:
    a METAR's observation, a TAF's issue and end, a winds forecast's issue and
    for-use period, a NOTAM's effective period."""
    state = cvg_state()
    assert model.time_text(_first(state, "metar")) == "obs 300852Z"
    assert model.time_text(_first(state, "taf")) == "issued 300857Z  until 311200Z"
    assert model.time_text(_first(state, "pirep")) == "issued 300731Z"
    assert model.time_text(_first(state, "winds")) == "issued 300800Z  valid 300800Z-301500Z"
    notam = _first(state, "notam", "NOTAM-D")
    assert model.time_text(notam) == "valid 301653Z-162100Z"
    perm = next(p for p in state.sections["notam"] if p["old_at"] is None)
    assert model.time_text(perm) == "valid 061334Z-PERM"
    every = [p for ps in state.sections.values() for p in ps]
    assert all(model.time_text(p) != "no time" for p in every)


@pytest.mark.parametrize("word,old", [
    ("current", False), ("future", False), ("old", True), ("OLD", True),
    ("stale", True), ("", True), (None, True),
])
def test_only_current_and_future_are_drawn_live(word, old):
    """WX-PAGE-004: ``old``, and any word the page does not know, is drawn as
    old, never as current."""
    assert model.drawn_old(word) is old


def test_states_are_the_gateways():
    """WX-PAGE-005: the model keeps each product's state exactly as sent;
    80 minutes on, the gateway's METAR state is ``old`` and nothing else
    changed."""
    now = cvg_state()
    later = cvg_state(kcvg="kcvg_plus80.json")
    assert _first(now, "metar")["state"] == "current"
    assert _first(later, "metar")["state"] == "old"
    assert [p["state"] for p in now.sections["notam"]] == \
        [p["state"] for p in later.sections["notam"]]


@pytest.mark.parametrize("status", [
    weather_client.NO_STORE, weather_client.UNKNOWN_COMMAND, weather_client.NO_GATEWAY,
    weather_client.PROTOCOL_ERROR,
])
def test_a_failed_refresh_lists_nothing(status):
    """WX-PAGE-009: when no form answered, the state is the failure and holds
    no products, so nothing from an earlier reply survives it."""
    results = [weather_client.WeatherResult(status, "KCVG"),
               weather_client.WeatherResult(status, "CVG")]
    state = model.merge("KCVG", results)
    assert state.status == status and not state.ok
    assert all(not v for v in state.sections.values())
    assert model.status_text(status)[0] == "NO FIS-B"


def test_one_form_answering_is_enough():
    """WX-PAGE-009: a reply to either form is shown."""
    state = model.merge("KCVG", [weather_client.WeatherResult(weather_client.NO_GATEWAY, "KCVG"),
                                 ok("CVG", golden("cvg_end.json"))])
    assert state.ok and len(state.sections["pirep"]) == 2


def test_an_empty_reply_is_not_a_failure():
    """WX-PAGE-009: the store answered and holds nothing for KSBA."""
    state = model.merge("KSBA", [ok("KSBA", golden("ksba_end.json"))])
    assert state.ok
    assert all(not v for k, v in state.sections.items() if k not in ("advisory", "notam"))
    assert len(state.sections["notam"]) == 4  # the capture's TFRs, from area
    assert state.gateway_now == "2020-10-30T09:00:17Z"


def _plan(*fixes):
    return fp_model.FlightPlan(waypoints=[
        fp_model.Waypoint(id=i, type=t, lat=34.0 + n, lon=-120.0)
        for n, (i, t) in enumerate(fixes)])


@pytest.mark.parametrize("fixes,dest", [
    ([("KSBA", "airport"), ("GVO", "vor"), ("KSMX", "airport")], "KSMX"),
    ([("KSBA", "airport"), ("KSMX", "airport"), ("GVO", "vor")], "KSMX"),
    ([("KSBA", "airport"), ("GVO", "vor")], "KSBA"),
    ([("KSBA", "airport")], "KSBA"),
    ([("GVO", "vor"), ("RZS", "vor")], None),
    ([], None),
])
def test_destination_is_the_fpl_pages_destination(fixes, dest):
    """WX-PAGE-007: DEST is the FPL page's destination, the plan's last
    plain airport, which is the departure when that is the only one (BRF8)."""
    assert model.destination(_plan(*fixes)) == dest
    assert model.destination(None) is None


def test_lost_and_area_come_from_the_reply():
    """WX-PAGE-010, WX-PAGE-011: "lost" is the gateway's fisb.receiving false;
    a reply without fisb or area is not lost and has no area."""
    later = cvg_state(kcvg="kcvg_plus80.json")
    assert later.lost and later.fisb["last_uplink"] == "2020-10-30T09:00:17Z"
    assert not cvg_state().lost
    old = golden("kcvg_end.json")
    old.pop("fisb")
    old.pop("area")
    state = model.merge("KCVG", [ok("KCVG", old)])
    assert state.fisb is None and not state.lost and not state.has_area
    assert not state.sections["advisory"]
