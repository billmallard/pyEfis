#  SPDX-License-Identifier: GPL-2.0-or-later
"""One airport-ident alias rule and one destination rule (BRF8, AER-7766).

The FAA-to-ICAO "K plus ident" rule had three copies with three conditions:
the waypoint index (``airport_idents`` for a pack built before FPA4), the
map's flight-category marks (``category_for``) and the weather page
(``station_forms``). For ``06C`` the map tried ``K06C`` and the weather page
did not. All three now take it from ``vocab.k_form``.

The weather page's DEST claimed to be the FPL page's rule and differed when
the departure was the plan's only airport. Both now take
``model.destination_airport``.
"""

import pytest

from pyefis.flightplan import model as fp_model
from pyefis.flightplan import vocab
from pyefis.flightplan.waypoints import airport_idents
from pyefis.instruments.map.layers import flight_category
from pyefis.instruments.weather import model as wx_model


@pytest.mark.parametrize("ident, k", [
    ("06C", "K06C"), ("ANC", "KANC"), ("SBA", "KSBA"), (" sba ", "KSBA"),
    ("9L2", "K9L2"),            # a FIS-B capture's METAR K9L2
    ("CA12", ""), ("KSBA", ""), ("", ""), (None, ""), ("A-1", ""),
])
def test_k_form(ident, k):
    assert vocab.k_form(ident) == k


@pytest.mark.parametrize("ident", ["06C", "ANC"])
def test_the_three_call_sites_give_one_answer(ident):
    """06C and ANC get the K form from the map, the weather page and the
    waypoint index alike. The waypoint index takes it as the airport's
    name only when it is an ICAO ident (all letters): K06C is a METAR
    station name, so 06C stays 06C there."""
    k = vocab.k_form(ident)
    # The map marks the airport labelled *ident* with the K form's METAR.
    assert flight_category.category_for(ident, {k: "IFR"}) == "IFR"
    # The weather page asks for the K form first.
    assert wx_model.station_forms(ident) == [k, ident]
    # The waypoint index, for a pack built before FPA4.
    want = (k, [ident]) if k.isalpha() else (ident, [])
    assert airport_idents(ident, legacy=True) == want


def test_every_call_site_reads_the_one_rule(monkeypatch):
    """Swap the rule and all three follow it: none keeps a copy."""
    monkeypatch.setattr(vocab, "k_form", lambda i: "Q" + vocab.norm(i) if i else "")
    assert flight_category.category_for("06C", {"Q06C": "VFR"}) == "VFR"
    assert wx_model.station_forms("06C") == ["Q06C", "06C"]
    assert airport_idents("ANC", legacy=True) == ("QANC", ["ANC"])


def _plan(*fixes):
    return fp_model.FlightPlan(waypoints=[
        fp_model.Waypoint(id=i, type=t, lat=34.0 + n, lon=-120.0)
        for n, (i, t) in enumerate(fixes)])


@pytest.mark.parametrize("fixes, dest", [
    ([("KSBA", "airport"), ("GVO", "vor"), ("KSMX", "airport")], "KSMX"),
    ([("KSBA", "airport"), ("KSMX", "airport"), ("GVO", "vor")], "KSMX"),
    ([("KSBA", "airport"), ("GVO", "vor")], "KSBA"),
    ([("KSBA", "airport")], "KSBA"),
    ([("GVO", "vor"), ("RZS", "vor")], None),
    ([], None),
])
def test_destination_airport(fixes, dest):
    wp = fp_model.destination_airport(_plan(*fixes))
    assert (wp.id if wp is not None else None) == dest
    assert wx_model.destination(_plan(*fixes)) == dest


def test_procedure_fixes_are_never_the_destination():
    ksba = fp_model.Waypoint(id="KSBA", type="airport", lat=34.4, lon=-119.8)
    rw07 = fp_model.Waypoint(id="KSMX", type="airport", lat=34.9, lon=-120.4)
    plan = fp_model.FlightPlan(segments=[
        fp_model.waypoint_segment(ksba),
        fp_model.Segment(kind="approach", legs=[rw07], ident="I07")])
    assert fp_model.destination_airport(plan) is ksba
    assert fp_model.destination_airport(None) is None
