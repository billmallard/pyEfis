# FIS-B Weather Text Page: Widget Specification

Standards-grounded spec for the `weather_page` instrument (WXD2, `WeatherPage` in
`instruments/weather/__init__.py`, its model in `instruments/weather/model.py`).
Companion to [`avionics_reference.md`](avionics_reference.md) §15, which holds the
page-cited standards basis, and to the CAP-402 spec in the AeroCommons workspace
(`makerplane/product/specs/CAP-402-fisb-weather-display.md`, section 4.1), accepted by
Bill on 2026-11-28. Hazard rows: `docs/safety/fha_avionics_stack.md` WX-1 and WX-2.

Out of scope here: radar on the map (WXD4), flight category on airports (WXD6), and
AIRMET, SIGMET and TFR geometry, which the gateway does not decode.

## 1. Purpose

A builder with a dual-band ADS-B receiver (a Stratux) already receives the FAA's free
FIS-B weather, and fix-gateway decodes it: METAR, TAF, PIREP, winds aloft, NOTAM and TFR
text, AIRMET, SIGMET and CWA text, each aged by the gateway. This page puts one
station's products on the glass, by kind, with each product's own time and the
gateway's word for its age.

## 2. Current state (implemented, WXD2)

```yaml
- type: weather_page
  row: 0
  column: 0
  span: {rows: 100, columns: 100}
  options:
    station_source: nearest      # nearest | destination | typed
    station: ""                  # the typed station, for station_source: typed
    nasr_db_path: /data/makerplane-data/nasr/current/airports.sqlite
    refresh_s: 30
```

- **Header:** three source keys, `NRST`, `DEST` and `ENTER`, then the station, then
  `as of DDHHMMZ`, the gateway's clock when it built the reply.
- **Tabs:** `METAR`, `TAF`, `PIREP`, `WINDS`, `NOTAM`, `AIR/SIG`, each with its count;
  `OTHER` appears only when the gateway sends a kind the page does not know.
- **Body:** the section's products, newest first as the gateway orders them. Each is a
  heading line, `KIND  time  state`, then its text as sent. `UP` and `DN` (and the
  wheel) scroll by product.
- **Footer:** `FIS-B` while the gateway says FIS-B is received; `NO FIS-B: last uplink
  DDHHMMZ` when it says it is not; `FIS-B reception: not available` from a gateway that
  does not report reception; or the annunciation when there is no reply (`NO FIS-B`).
- `ENTER` replaces the body with a keypad (A-Z, 0-9, `BKSP`, `CLR`, `CANCEL`, `ENT`).

The page refreshes every `refresh_s` and at once when the station changes. Requests run
on a worker thread; a GUI timer picks up its snapshot once a second.

## 3. Data contract

The page reads weather only through `pyefis.weather_client` (WXD1), the netfix request
`@xweather;<station>` (fix-gateway `doc/plugins/netfix.rst`). No FIX key carries
weather, and the page writes no FIX key.

| Input | Source | Use |
|---|---|---|
| Products, their times and states, the gateway clock | `@xweather` JSON reply | Everything in the body |
| `fisb.receiving`, `fisb.last_uplink` | `@xweather` JSON reply (fix-gateway #339) | `NO FIS-B` and the last uplink time; the gateway decides "receiving" (30 s with no uplink) |
| `area` | `@xweather` JSON reply (fix-gateway #339) | AIRMET, SIGMET, CWA and TFR products, every one held, not filtered by location |
| `LAT`, `LONG` | FIX | `NRST`: the reference position; none when either is old or failed |
| The route (`FPL*` slot keys) | FIX, through `flightplan.fixbridge.FixBridge.read_plan()` | `DEST` |
| Airports | `nasr_db_path` (`flightplan.waypoints.WaypointIndex`) | `NRST` |

The state of a product (`current`, `future`, `old`) is computed by the gateway, on its
clock, when it builds the reply. The page never works out an age (roadmap section 9,
governing rule). The only time the page measures is how long it has gone without a
reply (WX-PAGE-014), which is the display's own link state, not a product's age.

## 4. Requirements

| ID | Requirement | Source | Status |
|---|---|---|---|
| **WX-PAGE-001** | The page lists one station's products by kind, in sections METAR/SPECI, TAF (with amendments and corrections), PIREP, winds aloft, NOTAM (D, FDC, TFR and the rest), and AIRMET/SIGMET/CWA. A kind the page does not know is listed under Other, never dropped. | CAP-402 §4.1; AIM 7-1-9 e.2, TBL 7-1-3 (PDF p.541) | shipped |
| **WX-PAGE-002** | Every product shows its own time in the DDHHMMZ form of the product text: the observation time of a METAR or SPECI, the issue time otherwise, and the effective or for-use period where the product has one (a NOTAM shows its period, `PERM` when it has no end). | AC 00-63B para 8.2.1 (uncorpused); FAA-H-8083-25C p.13-23 (PDF p.333) | shipped |
| **WX-PAGE-003** | Every product shows the gateway's state word as sent. | CAP-402 §4.1; AIM 7-1-9 e.3 (PDF p.541, "product lifecycles") | shipped |
| **WX-PAGE-004** | A product whose state is `old`, or any word other than `current` or `future`, is drawn in the old colour, heading and text both. It is never drawn as current. | AC 23.1311-1C §18.1 (PDF p.45, "not to provide any misleading information") | shipped |
| **WX-PAGE-005** | The page computes no product age: how a product is drawn follows its state in the reply alone, not its times. | Roadmap section 9, governing rule; CAP-402 §4 | shipped |
| **WX-PAGE-006** | A product's text is drawn as the gateway sent it: its own line breaks are kept, and wrapping at the page width breaks a line without changing a character. | CAP-402 §4.1 | shipped |
| **WX-PAGE-007** | The station is the nearest airport to `LAT`/`LONG` (`NRST`), the active flight plan's destination airport (`DEST`: the FPL page's own destination, the last airport among its plain waypoints, which is the departure when that is the plan's only airport), or a typed identifier (`ENTER`). With no valid position, no plan or no destination airport, the page says which, and asks for nothing. The station is always shown. | CAP-402 §4.1 | shipped |
| **WX-PAGE-008** | For a station, the page asks for each form FIS-B files under: an ICAO K or P identifier and its three-letter form (PIREPs and winds aloft use three letters), or a three-character FAA identifier and its K form (`06C` and `K06C`), by the rule the map and the waypoint index share. | fix-gateway `doc/plugins/netfix.rst`, FIS-B weather request | shipped |
| **WX-PAGE-009** | When no form gets a reply, the page shows `NO FIS-B` and the reason (no receiver running, a gateway too old for the request, no answer, an unreadable answer), and no product from an earlier reply. An empty reply is not a failure: the section says none was received for the station. | CAP-402 §9 ("A lost receiver shows no FIS-B"); AIM 7-1-9 e.3 (PDF p.541, "indications of system failure") | shipped |
| **WX-PAGE-010** | When the gateway says FIS-B is not being received (`fisb.receiving` false), the page shows `NO FIS-B` and the time of the last uplink, in the body and the footer, and the stored products stay listed with their own states. The page takes reception from that flag alone. A gateway that sends no `fisb` gets `FIS-B reception: not available`, never `NO FIS-B`. | CAP-402 §9; fix-gateway `doc/plugins/netfix.rst` (AER-6962 addition) | shipped |
| **WX-PAGE-011** | AIRMET, SIGMET, CWA and TFRs carry no station in FIS-B. The gateway lists every one it holds in the reply's `area`; the page lists them under AIR/SIG and NOTAM with the note that they are all received and not filtered by location. From a gateway that sends no `area`, those sections say they are not available, and never say none were received. | fix-gateway `doc/plugins/netfix.rst`; AC 23.1311-1C §18.1 (PDF p.45) | shipped |
| **WX-PAGE-012** | Requests run off the GUI thread, and the page writes no FIX key. Weather that is missing or old is annunciated on this page only: it hides no other data and locks out no function. | CAP-402 §9, "Annunciate, never restrict" | shipped |
| **WX-PAGE-013** | Nothing on the page says or implies that it is certified, approved or compliant. | CAP-402 §8; FAA-H-8083-25C p.13-23 (PDF p.333, "for information only") | shipped |
| **WX-PAGE-014** | With no reply for three refresh periods, every product is drawn old, the page says `NOT UPDATED` with the last reply's gateway time, and `as of` is drawn old. | AC 23.1311-1C §18.1 (PDF p.45) | shipped |
| **WX-PAGE-015** | The page names a weather source other than FIS-B (the reply's `source`, WXNET1): beside the station in the header (`KMEM  NET WX` for the internet source) and in the footer (`NET WX` where FIS-B reads `FIS-B`). Its reception banner is the source's own: `NO NET WX: last fetch DDHHMMZ` from `internet.fetching` false, never `NO FIS-B`. A source the page does not know is named as sent and its reception is not available. Products, states and colours are the same whatever the source. A reply with no `source` reads as FIS-B. On a narrow page the station and `as of` are drawn smaller until they fit side by side, never one over the other. | fix-gateway `doc/plugins/netfix.rst` (WXNET1, #385); CAP-402 §9, "Annunciate, never restrict" | shipped |

## 5. Test cases

`tests/instruments/weather/`. The goldens in `data/` are fix-gateway's own `@xweather`
replies, built by its weather store from a real FIS-B capture (fisb-decode's tg30
recording, 963 uplinks, 2020-10-30). `data/make_goldens.py` regenerates them.

| ID | Tests |
|---|---|
| WX-PAGE-001 | `test_every_golden_product_is_listed_under_its_kind`, `test_section_of_each_kind`, `test_goldens_through_the_real_client` |
| WX-PAGE-002 | `test_every_product_shows_its_own_time`, `test_golden_metar_is_painted_with_its_time_and_state` |
| WX-PAGE-003 | `test_golden_metar_is_painted_with_its_time_and_state`, `test_golden_future_winds_are_live_and_say_future` |
| WX-PAGE-004 | `test_only_current_and_future_are_drawn_live`, `test_an_old_golden_metar_is_drawn_old`, `test_golden_pireps_old_and_current_side_by_side`, `test_golden_future_winds_are_live_and_say_future` |
| WX-PAGE-005 | `test_states_are_the_gateways`, `test_the_page_never_ages_a_product_itself` |
| WX-PAGE-006 | `test_text_is_drawn_as_sent`, `test_wrap_breaks_lines_without_changing_them` |
| WX-PAGE-007 | `test_destination_is_the_fpl_pages_destination`, `test_nearest_is_the_nearest_airport_to_the_position`, `test_nearest_with_no_valid_position_asks_nothing`, `test_destination_comes_from_the_plan_on_the_bus`, `test_typed_station_from_the_keypad`, `test_a_tap_on_dest_selects_the_destination` |
| WX-PAGE-008 | `test_station_forms`, `test_three_letter_form_brings_the_pireps_and_winds`, `test_goldens_through_the_real_client` |
| WX-PAGE-009 | `test_a_failed_refresh_lists_nothing`, `test_one_form_answering_is_enough`, `test_an_empty_reply_is_not_a_failure`, `test_no_fisb_replaces_every_product` |
| WX-PAGE-010 | `test_lost_receiver_shows_the_last_uplink`, `test_a_lost_receiver_hides_no_product`, `test_reception_follows_the_gateway_flag_alone`, `test_an_older_gateway_reports_reception_not_available`, `test_lost_and_area_come_from_the_reply` |
| WX-PAGE-011 | `test_golden_area_advisories_are_listed`, `test_golden_tfrs_are_listed_with_the_station_notams`, `test_area_advisories_are_listed`, `test_stationless_kinds_from_an_older_gateway_never_read_none`, `test_every_golden_product_is_listed_under_its_kind`, `test_lost_and_area_come_from_the_reply` |
| WX-PAGE-012 | `test_requests_run_on_the_worker_thread`, `test_the_page_writes_no_fix_key` |
| WX-PAGE-013 | `test_nothing_on_the_page_claims_certification` |
| WX-PAGE-014 | `test_a_page_with_no_answer_for_three_periods_is_drawn_old` |
| WX-PAGE-015 | `test_a_fisb_page_reads_as_before`, `test_an_internet_page_names_its_source_in_the_header_and_footer`, `test_an_internet_page_lists_its_products_as_fisb_would`, `test_a_failing_internet_source_says_no_net_wx_never_no_fisb`, `test_an_unknown_source_is_shown_verbatim`, `test_the_header_title_and_as_of_never_overlap` |

## 6. Conventions and standards basis

- Old is grey (`#808080`), the pyEfis convention for old or bad data and the colour the
  flight plan page gives a flown leg. Live text is white; the annunciation and the notes
  are amber. These are the defaults pending Bill's look on the glass (CAP-402 §11 keeps
  the weather colours his).
- Times are DDHHMMZ, the form the FIS-B text itself uses, so a product's heading and its
  text read the same way.

## 7. Open items

1. The AIR/SIG list is every AIRMET, SIGMET and CWA the receiver holds, not those near
   the station: the gateway decodes no geometry (fix-gateway `doc/plugins/stratux.md`).
   In the capture that was 62 AIRMETs. Filtering by location waits on geometry decoding.
2. `NRST` is the nearest airport, which may not report weather. A nearest reporting
   station needs the gateway's station list (WXD5).
3. `DEST` cannot name an airport the plan reaches only through an approach procedure
   with no airport fix: the bus carries no airport for an approach segment. The page
   then names the last airport among the plain waypoints (the departure, when it is the
   only one), as the FPL page's PROC page does, or says there is none, rather than guess.
4. A three-character FAA identifier is also asked for with K in front, which is wrong for
   Alaska, Hawaii and the territories (PANC, not KANC). A pack with ICAO identifiers
   (FPA4 onward) gives the right form.
