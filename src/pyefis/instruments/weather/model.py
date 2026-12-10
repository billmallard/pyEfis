#  Copyright (c) 2026 MakerPlane
#
#  This program is free software; you can redistribute it and/or modify
#  it under the terms of the GNU General Public License as published by
#  the Free Software Foundation; either version 2 of the License, or
#  (at your option) any later version.
#
#  This program is distributed in the hope that it will be useful,
#  but WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#  GNU General Public License for more details.

# What the FIS-B weather page shows, without Qt (WXD2, CAP-402).
# Requirement IDs are WX-PAGE-*, docs/weather_page_spec.md.
#
# The page reads the gateway's @xweather replies (pyefis.weather_client)
# and never works out an age: each product's state is the word the gateway
# sent, computed on the gateway's clock (roadmap section 9, governing rule).

from dataclasses import dataclass, field

from pyefis import weather_client
from pyefis.flightplan import vocab

# The page's sections, in order: (key, tab label, title).  WX-PAGE-001.
SECTIONS = (
    ("metar", "METAR", "METAR / SPECI"),
    ("taf", "TAF", "TAF"),
    ("pirep", "PIREP", "PIREP"),
    ("winds", "WINDS", "Winds aloft"),
    ("notam", "NOTAM", "NOTAM"),
    ("advisory", "AIR/SIG", "AIRMET / SIGMET / CWA"),
    ("other", "OTHER", "Other"),
)
SECTION_KEYS = tuple(s[0] for s in SECTIONS)

# Kinds FIS-B sends with no station.  A gateway since AER-6962 lists every
# one it holds in the reply's ``area``, the same whatever station was asked
# for and not filtered by location (no geometry is decoded); an older
# gateway sends no ``area``, and then their sections say so instead of
# reading "none".  WX-PAGE-011.
STATIONLESS = {
    "notam": "TFRs: not available from this gateway",
    "advisory": "AIRMET, SIGMET and CWA: not available from this gateway",
}
AREA_NOTE = {
    "notam": "TFRs: all received, not filtered by location",
    "advisory": "All received, not filtered by location",
}

CURRENT, FUTURE, OLD = "current", "future", "old"


def section_of(kind):
    """The section a product kind is listed under.  A kind the page does not
    know goes to ``other``: never dropped (WX-PAGE-001)."""
    k = (kind or "").upper()
    if k.startswith("METAR") or k.startswith("SPECI"):
        return "metar"
    if k.startswith("TAF"):
        return "taf"
    if k.startswith("PIREP"):
        return "pirep"
    if k.startswith("WINDS"):
        return "winds"
    if k.startswith("NOTAM"):
        return "notam"
    if k.startswith("AIRMET") or k.startswith("SIGMET") or k.startswith("CWA"):
        return "advisory"
    return "other"


def station_forms(ident):
    """The identifiers to ask the gateway for, for one station.

    FIS-B names a METAR, TAF or NOTAM-D's airport by its ICAO identifier
    (KCVG) and a PIREP or winds-aloft site by three letters (CVG), and the
    gateway matches exactly, so ask for both (WX-PAGE-008).  A four-letter
    K or P identifier also gives its last three letters; a three-character
    FAA identifier also gives its K form (``vocab.k_form``, the rule the map
    and the waypoint index share: ``06C`` gives ``K06C``).
    """
    s = (ident or "").strip().upper()
    if not s:
        return []
    forms = [s]
    if len(s) == 4 and s[0] in "KP" and s[1:].isalnum():
        forms.append(s[1:])
    elif vocab.k_form(s):
        forms.insert(0, vocab.k_form(s))
    return forms


def drawn_old(state):
    """Whether a product is drawn as old.  ``current`` and ``future`` (not
    yet in effect, so not stale) are drawn live; ``old``, and any word the
    page does not know, is drawn as old, never as current (WX-PAGE-004)."""
    return state not in (CURRENT, FUTURE)


def _ddhhmm(iso):
    # "2020-10-30T08:52:00Z" -> "300852Z", the form the products' own text
    # uses.  Anything else is shown as sent.
    if not iso or len(iso) < 16 or iso[10] != "T":
        return iso or ""
    return "%s%s%sZ" % (iso[8:10], iso[11:13], iso[14:16])


def time_text(product):
    """The product's own time, as the page prints it (WX-PAGE-002).

    The issue (observation, report, availability) time where the product has
    one; a NOTAM, dated by its effective period, shows the period.  A
    product with a for-use or valid period also shows its end.
    """
    issued = product.get("issued")
    start = product.get("valid_from")
    end = product.get("old_at")
    kind = (product.get("kind") or "").upper()
    parts = []
    if issued:
        label = "obs" if section_of(kind) == "metar" else "issued"
        parts.append("%s %s" % (label, _ddhhmm(issued)))
    if start or (end and not issued):
        parts.append("valid %s-%s" % (_ddhhmm(start) or "?",
                                      _ddhhmm(end) if end else "PERM"))
    elif end and section_of(kind) in ("taf", "winds", "advisory"):
        parts.append("until %s" % _ddhhmm(end))
    return "  ".join(parts) if parts else "no time"


@dataclass
class PageState:
    """One refresh of the page: what the gateway answered for a station."""
    station: str = ""
    # weather_client status of the refresh as a whole: OK when any form
    # answered with JSON.
    status: str = ""
    # The gateway's clock when it built the reply (``now``), as sent.
    gateway_now: str = ""
    sections: dict = field(default_factory=lambda: {k: [] for k in SECTION_KEYS})
    detail: str = ""
    # The reply's ``fisb`` object (``last_uplink``, ``receiving``), or None
    # from a gateway that does not send it: then reception is not available,
    # never "not receiving" (WX-PAGE-010).
    fisb: dict | None = None
    # The weather source the reply names (WXNET1): "fisb", "internet", or
    # an unknown one as sent.  Absent from an older gateway: "fisb".
    source: str = weather_client.FISB
    # The internet source's reception (``last_fetch``, ``fetching``), in
    # place of ``fisb``, or None.
    internet: dict | None = None
    # Whether the reply carried ``area``.  False from an older gateway: the
    # stationless sections are then not available, not empty (WX-PAGE-011).
    has_area: bool = False

    def _report(self):
        return {"source": self.source, "fisb": self.fisb,
                "internet": self.internet}

    @property
    def reception_reported(self):
        """The reply says how its source's reception is going.  False from an
        older gateway, or for a source this page does not know."""
        return weather_client.reception(self._report())[0]

    @property
    def lost(self):
        """The gateway says its source is not getting weather: FIS-B not
        received, or the internet source's fetches failing."""
        return weather_client.reception(self._report())[1]

    @property
    def last_received(self):
        """The source's last uplink or fetch, as the gateway sent it."""
        return weather_client.reception(self._report())[2]

    @property
    def ok(self):
        return self.status == weather_client.OK


def merge(station, results):
    """A PageState from the WeatherResults of one station's forms.

    Products from every form that answered, and the stationless ``area``
    products, are listed, each once, in the gateway's order within a
    section.  ``fisb`` is taken from the newest reply.  When no form answered with JSON the
    state carries the first form's failure and no products: a failed refresh
    never leaves an earlier reply's products on the page (WX-PAGE-009).
    """
    state = PageState(station=station)
    answered = [r for r in results if r.ok]
    if not answered:
        first = results[0] if results else weather_client.WeatherResult(
            weather_client.BAD_STATION, station, detail="no station")
        state.status, state.detail = first.status, first.detail
        return state
    state.status = weather_client.OK
    newest = max(answered, key=lambda r: r.reply.get("now") or "")
    state.gateway_now = newest.reply.get("now") or ""
    fisb = newest.reply.get("fisb")
    state.fisb = fisb if isinstance(fisb, dict) else None
    state.source = newest.source
    internet = newest.reply.get("internet")
    state.internet = internet if isinstance(internet, dict) else None
    lists = []
    for r in answered:
        lists.append(r.reply.get("products"))
        area = r.reply.get("area")
        if isinstance(area, list):
            state.has_area = True
            lists.append(area)
    seen = set()
    for products in lists:
        if not isinstance(products, list):
            continue
        for p in products:
            if not isinstance(p, dict):
                continue
            key = (p.get("kind"), p.get("station"), p.get("text"), p.get("issued"))
            if key in seen:
                continue
            seen.add(key)
            state.sections[section_of(p.get("kind"))].append(p)
    return state


# What the page says when there is no weather to show (WX-PAGE-009).  The
# first line is the annunciation, the second the reason.
STATUS_TEXT = {
    weather_client.NO_STORE: ("NO FIS-B", "the gateway has no FIS-B receiver running"),
    weather_client.UNKNOWN_COMMAND: ("NO FIS-B", "this fix-gateway is too old to send weather"),
    weather_client.NO_GATEWAY: ("NO FIS-B", "no answer from the gateway"),
    weather_client.PROTOCOL_ERROR: ("NO FIS-B", "the gateway's answer could not be read"),
    weather_client.BAD_STATION: ("NO STATION", "not a station identifier"),
}


def status_text(status):
    return STATUS_TEXT.get(status, ("NO FIS-B", status or "no answer"))


def destination(plan):
    """The destination airport of a flight plan read from the bus, or None.

    The rule the FPL page uses for its PROC page: the last airport among the
    plan's plain waypoint segments.  The first fix of a plan with more than
    one is its departure and is never the destination, so a plan whose only
    airport is the departure has none (WX-PAGE-007).
    """
    if plan is None:
        return None
    slots = []
    for seg in getattr(plan, "segments", []) or []:
        if seg.kind == "waypoint":
            slots.extend(seg.legs)
    first = plan.waypoints[0] if getattr(plan, "waypoints", None) else None
    several = len(getattr(plan, "waypoints", []) or []) > 1
    for wp in reversed(slots):
        if wp.type != "airport":
            continue
        if several and wp is first:
            return None
        return wp.id
    return None
