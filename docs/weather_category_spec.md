# METAR Flight Category on Map Airports: Layer Specification

Spec for the moving map's `flight_category` layer (WXD6, billmallard/pyEfis#657;
`FlightCategoryLayer` in `instruments/map/layers/flight_category.py`). It is the third
surface of the CAP-402 spec in the AeroCommons workspace
(`makerplane/product/specs/CAP-402-fisb-weather-display.md`, section 4.3), accepted by Bill
on 2026-11-28. Companions: [`weather_page_spec.md`](weather_page_spec.md) (the text page,
WXD2), [`weather_radar_spec.md`](weather_radar_spec.md) (the radar, WXD4) and
[`moving_map_spec.md`](moving_map_spec.md) section 5.9a. Hazard row:
`docs/safety/fha_avionics_stack.md` WX-2. Tests: `tests/instruments/test_map_flight_category.py`,
and the `@xstations` client tests in `tests/test_weather_client.py`.

Out of scope: a category for a METAR station that is not an airport in the pack, TAF
categories, and the category anywhere but the map (the weather page shows the METAR text).

## 1. Where the category comes from

fix-gateway's `stratux` plugin, with `fisb: true`, keeps every FIS-B METAR and SPECI and owns
their age: a report is old 75 minutes after its observation time. The gateway computes each
station's flight category from its newest current report, per AIM 7-1-7 a (AIM change of
2/20/25, page 7-1-22), and lists every station that has one with the netfix request (WXD5,
fix-gateway `doc/plugins/netfix.rst`, *FIS-B station list with flight category*):

```
@xstations
@xstations;{"now":"...","fisb":{"last_uplink":"...","receiving":true},
            "stations":[{"station":"KSCK","category":"IFR","kind":"METAR",
                         "issued":"...","old_at":"..."}, ...]}
```

through `pyefis.weather_client.request_stations`, on the same netfix connection as the
weather page and the radar. No FIX key is involved. The display never derives a category
and never computes a report's age (roadmap section 9, governing rule): both are the
gateway's.

The reply carries no position, by Bill's ruling on 2026-12-01 (AER-7106): a FIS-B METAR names
its station only, and the gateway reads no navigation data. The layer puts each category on
the airport the airports layer already drew, matched by ident.

## 2. Configuration

```yaml
- type: moving_map
  options:
    layer_flight_category: true     # whether the map starts with the dots on (default off)
    flight_category_refresh_s: 30   # how often the map asks the gateway (default 30)
```

The layer needs a fix-gateway with WXD5 and a `stratux` plugin with `fisb: true`. Without
them the legend says why (WX-CAT-006). It needs the airports layer on, with a NASR pack
(`nasr_db_path`): a dot only ever goes on an airport symbol that layer drew.

## 3. Colours and the mark

| Category (AIM 7-1-7 a) | Ceiling | Visibility | Dot |
|---|---|---|---|
| VFR | above 3,000 ft, or none | above 5 SM | green |
| MVFR | 1,000 to 3,000 ft | 3 to 5 SM | blue |
| IFR | 500 to below 1,000 ft | 1 to below 3 SM | red |
| LIFR | below 500 ft | below 1 SM | magenta |
| none: no current METAR, or the report cannot decide it | | | no dot |

The four colours are Bill's ruling on the CAP-402 spec's recommendation (2026-11-28). The AIM
defines the categories, not their colours; these are the common convention.

The dot sits on the upper-right edge of the airport symbol, at 45 degrees on the ring (or
at the upper-right corner of the runways once they are drawn at true size). Its radius is
0.45 of the symbol's, at least 3 px. It is opaque, inside an opaque dark ring that lies
wholly outside it, so a magenta LIFR dot stands apart from the magenta airport symbol it sits
on, and any dot from a radar cell of its own colour. The symbol itself is unchanged outside
the dot and ring.

## 4. Requirements

| ID | Requirement | Source | Verified by |
|---|---|---|---|
| WX-CAT-001 | An airport carries the category the gateway gave its station, and no other. The layer computes no category | AIM 7-1-7 a; roadmap section 9, governing rule | `test_golden_reply_categories`, `test_each_category_draws_its_colour_on_its_airport` |
| WX-CAT-002 | A missing category is shown as no dot, never as VFR: a station the gateway does not list (no current METAR), one listed with `null`, and any category the layer does not know. A station that leaves the list loses its dot at the next reply | CAP-402 guardrail; fix-gateway `netfix.rst` ("A display shows null as no category, never as VFR") | `test_a_category_not_given_is_no_mark_never_vfr`, `test_no_mark_on_an_airport_without_a_category`, `test_a_station_leaving_the_list_loses_its_mark` |
| WX-CAT-003 | The airport's map ident is matched to the METAR station exactly, or, for a three-character FAA ident, as K plus that ident (06C is K06C), by the rule the weather page and the waypoint index share (`vocab.k_form`). Nothing else is guessed | NASR `ICAO_ID`; the METAR's ICAO form | `test_ident_join` |
| WX-CAT-004 | The dot is drawn as section 3: the colour of its category, on the symbol's upper-right edge or the true-size runways' upper-right corner, in a dark ring outside it. Pixels outside the dot and ring are the airports layer's own | Bill, 2026-11-28; the compositing rule (#144/#145) | `test_conventional_colours`, `test_each_category_draws_its_colour_on_its_airport`, `test_lifr_mark_stands_apart_from_the_magenta_symbol`, `test_true_size_runways_carry_the_mark_at_their_corner`, `test_the_airport_symbol_is_unchanged_outside_the_mark` |
| WX-CAT-005 | A dot goes only on an airport the airports layer drew this frame: none past its range gate, none when declutter hides it, none for a station that is not an airport in the pack | Bill, 2026-12-01 (AER-7106: no position in the reply) | `test_an_airport_the_airports_layer_did_not_draw_gets_no_mark`, `test_declutter_takes_the_marks_and_legend_off_with_the_airports` |
| WX-CAT-006 | With no good reply for three refresh periods no dot is drawn and the legend says `CATEGORIES NOT UPDATED` and why. A gateway with no FIS-B receiver, or too old to have the request, takes every dot off at once and says so | WX-RADAR-008; WX-PAGE-009/014 | `test_no_good_reply_for_three_periods_takes_the_marks_off`, `test_a_gateway_with_no_categories_takes_the_marks_off_at_once`, `test_a_failed_first_request_draws_nothing_and_says_why` |
| WX-CAT-007 | When the gateway reports FIS-B not received, the legend says `NO FIS-B: last uplink DDHHMMZ`; the stations it still lists are current by its own rule and keep their dots | WX-PAGE-010, WX-RADAR-008 | `test_no_fisb_reception_is_annunciated_and_marks_still_drawn` |
| WX-CAT-008 | The layer asks the gateway every `flight_category_refresh_s`, and only while it is on. A reply that changes nothing on the map costs no repaint | CAP-402 section 6 (MP6 budget) | `test_the_list_is_asked_for_each_refresh_and_a_still_list_costs_no_frame`, `test_off_the_layer_asks_nothing` |
| WX-CAT-009 | Annunciate, never restrict: the layer hides nothing else and locks nothing, and its legend gives no advice or instruction | CAP-402 section 9 | `test_legend_text_carries_no_restriction_or_advice`, `test_the_airport_symbol_is_unchanged_outside_the_mark` |
| WX-CAT-010 | A legend at the bottom right, above the radar's when the radar is on, says `METAR` and names each colour. The layer is off unless a screen turns it on, is a pilot-managed layer (`set_layer`), and declutter level 4 hides it with the airports | AC 00-63B para 8.2.5; AIM 7-1-9 d.5 | `test_legend_names_every_colour`, `test_legend_stacks_above_the_radar_legend`, `test_map_builds_the_layer_off_and_layer_flight_category_turns_it_on`, `test_declutter_takes_the_marks_and_legend_off_with_the_airports` |
| WX-CAT-011 | The legend names a weather source other than FIS-B once, on its colour key: `METAR (NET)` for the gateway's internet source, `METAR (<source>)` for one this display does not know. The dots carry no label of their own and are drawn as for FIS-B. When the internet source reports its fetches failing the legend says `NO NET WX: last fetch DDHHMMZ`, never `NO FIS-B`, and the stations it still lists keep their dots | fix-gateway `doc/plugins/netfix.rst` (WXNET1, #385); WX-RADAR-014 | `test_the_legend_names_the_source_once_and_the_dots_do_not`, `test_a_failing_internet_source_says_no_net_wx_never_no_fisb` |

The `@xstations` request itself (sent bare, with no `;`; the real reply parsed whole; the
`!005`, `!003` and `!001` answers; a line for another command not taken) is tested in
`tests/test_weather_client.py`.

## 5. Known limits

- **A dot can stay up to one refresh period past its report's expiry.** The gateway drops a
  station the moment its METAR is old; the layer holds the last reply until the next one, at
  most `flight_category_refresh_s` (30 s by default) later.
- **A METAR station that is not an airport in the pack gets no dot**, and an airport whose
  METAR is not in the ICAO form above (outside the contiguous US, an airport with a
  four-character FAA ident and no ICAO ident) gets none: shown as absent, not wrong.
- **The airports layer thins airports** (two per declutter grid cell, the longest runways
  first), so a reporting airport it leaves out carries no dot.
- **The category is the METAR's, not a forecast.** It says what the station reported at its
  observation time, up to 75 minutes ago; the weather page shows that time.

## 6. Evidence

The goldens run over a real gateway reply: `tests/instruments/weather/data/
stations_reply_tg30.json.gz`, made by `make_stations_reply.py` beside it from fix-gateway's
own decoder, store and station-list reply over fisb-decode's tg30 capture: 552 stations, 300
VFR, 205 MVFR, 29 IFR, 8 LIFR and 10 with `null`, the counts fix-gateway's own
`test_tg30_capture` pins. The drawing tests use the real airports layer over a NASR-schema
pack whose idents are tg30 stations read by eye in that test (KJZP MVFR, KSCX IFR, KLNP LIFR,
K2G4 LIFR, KKY8 null); their positions are made up, since the join is by ident.

Pi 5 frames with the PR branch staged: `docs/aer-7156-evidence/`.
