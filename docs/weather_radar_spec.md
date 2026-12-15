# FIS-B NEXRAD Radar on the Moving Map: Layer Specification

Spec for the moving map's `nexrad` layer (WXD4, billmallard/pyEfis#656; `NexradLayer` in
`instruments/map/layers/nexrad.py`). It is the second surface of the CAP-402 spec in the
AeroCommons workspace (`makerplane/product/specs/CAP-402-fisb-weather-display.md`, section
4.2), accepted by Bill on 2026-11-28. Companion to [`weather_page_spec.md`](weather_page_spec.md)
(the text page, WXD2) and [`moving_map_spec.md`](moving_map_spec.md) section 5.9. Hazard row:
`docs/safety/fha_avionics_stack.md` WX-2. Tests: `tests/instruments/test_map_nexrad.py`, and
the `@xnexrad` client tests in `tests/test_weather_client.py`.

Out of scope: echo tops, lightning, AIRMET/SIGMET/TFR geometry (the gateway decodes none of
it yet), radar in the SVS scene, and an animated loop.

## 1. Where the picture comes from

fix-gateway's `stratux` plugin, with `fisb: true`, decodes the FIS-B NEXRAD products 63
(regional) and 64 (CONUS) into a mosaic of blocks and owns their age: a block is old 30
minutes after its image's observation time and is never sent once old (GDL3, ruled
2026-11-18; fix-gateway `doc/plugins/stratux.md`, *FIS-B NEXRAD*). The layer asks for the
blocks in its window with the netfix box request (WXD3, fix-gateway
`doc/plugins/netfix.rst`, *FIS-B NEXRAD box request*):

```
@xnexrad;<south>,<west>,<north>,<east>
```

through `pyefis.weather_client.request_nexrad`, on the same netfix connection the weather
page uses. No FIX key is involved.

## 2. Configuration

```yaml
- type: moving_map
  options:
    layer_nexrad: true        # whether the map starts with the radar on (default off)
    nexrad_control: true      # the pilot's RADAR toggle on the map (default off)
    nexrad_refresh_s: 15      # how often the map asks the gateway (default 15)
```

The layer needs a fix-gateway with WXD3 and a `stratux` plugin with `fisb: true`. Without
them the legend says why (WX-RADAR-008).

## 3. Colours and levels

| Level (fix-gateway) | dBZ | Drawn |
|---|---|---|
| 0, 1 | below 20 (regional 0 is below 5, 1 is 5-19; CONUS 0 is no data, 1 is below 20) | not drawn |
| 2 | 20-29 | green |
| 3 | 30-39 | yellow |
| 4, 5 | 40-44, 45-49 | red |
| 6, 7 | 50-54, 55 and up | magenta |

The four colours are Bill's ruling on the CAP-402 spec's recommendation (2026-11-28). Joining
levels 4-5 and 6-7 is a modified scaling, so the legend names the dBZ band of each colour
(AIM 7-1-9 f.1(b), pages 7-1-25 and 7-1-26). The bands sit on the AIM's own breakpoints for
radar intensity, heavy above 40 dBZ and extreme above 50 dBZ (AIM, change of 2/20/25,
7-1-12 a.2, page 7-1-40: "LIGHT (< 26 dBZ)", "MODERATE (26 to 40 dBZ)", "HEAVY (> 40 to 50
dBZ)", "EXTREME (> 50 dBZ)"). Green and yellow split at 30 dBZ, not the AIM's 26,
because FIS-B's levels break there (level 2 is 20-29, level 3 is 30-39). The fill
is drawn at alpha 190 of 255, so the map under it stays readable.

## 4. Requirements

| ID | Requirement | Source | Test |
|---|---|---|---|
| WX-RADAR-001 | Each pixel shows the level of the bin under its centre, at the block's edges as the gateway sends them: 32 bins west to east, then 4 rows north to south. The image is registered to the map the way the roads layer is | fix-gateway `netfix.rst` | `test_golden_every_sampled_pixel_matches_the_reply`, `test_bins_run_west_to_east_then_north_to_south`, `test_paint_blits_the_radar_registered_to_the_map` |
| WX-RADAR-002 | Levels are drawn in the colours of section 3; below 20 dBZ is not drawn | Bill, 2026-11-28 | `test_levels_map_to_green_yellow_red_magenta`, `test_golden_window_holds_every_level_band` |
| WX-RADAR-003 | Where the products overlap, the newer image wins, CONUS before regional at the same time. An empty block (radar coverage, no precipitation) clears what an older image drew. A CONUS bin at level 0 (no data) never covers another block | fix-gateway `stratux.md` (the store's own rule per position) | `test_the_newer_image_wins_where_products_overlap`, `test_an_empty_newer_block_clears_older_returns`, `test_conus_no_data_never_covers_an_older_block` |
| WX-RADAR-004 | Only blocks the gateway marks `current` are drawn; any other or unknown state is not. The layer computes no block's age | GDL3; roadmap section 9, governing rule | `test_a_block_not_current_is_never_drawn` |
| WX-RADAR-005 | The legend shows the observation time of the oldest block drawn, as `RADAR DDHHMMZ`. A block counts as drawn when it shows in at least one pixel of the window image | AC 00-63B (6/3/24) para 8.2.1 | `test_legend_names_the_oldest_block_drawn_and_the_caveat`, `test_legend_oldest_follows_the_window`, `test_a_block_a_newer_one_covers_is_not_drawn` |
| WX-RADAR-006 | Under the time the legend says `Echoes may be older than shown`: a radar image is at least 7 to 8 minutes older than its time stamp | AC 00-63B para 8.2.1 | `test_legend_names_the_oldest_block_drawn_and_the_caveat` |
| WX-RADAR-007 | The legend shows the four colours with their dBZ bands: `20`, `30`, `40`, `50+ dBZ` | AC 00-63B para 8.2.5; AIM 7-1-9 f.1(b) | `test_levels_map_to_green_yellow_red_magenta` |
| WX-RADAR-008 | With no good reply for three refresh periods the radar is not drawn and the legend says `RADAR NOT UPDATED`. A gateway with no FIS-B receiver, or too old to have the request, takes the radar off at once and says so. When the gateway reports FIS-B not received, the legend says `NO FIS-B: last uplink DDHHMMZ`; the blocks it still sends are current by its own rule and stay drawn | WX-PAGE-009/010/014 (the weather page's rules) | `test_no_good_reply_for_three_periods_takes_the_radar_off`, `test_a_failed_request_draws_nothing_and_says_why`, `test_no_store_after_a_good_reply_takes_the_radar_off_at_once`, `test_no_fisb_reception_is_annunciated_and_radar_still_drawn` |
| WX-RADAR-009 | The layer asks the gateway every `nexrad_refresh_s`, and when the window leaves the box of the last reply. It re-rasterises only when the window or the reply's blocks change, so a still mosaic costs no render and no repaint. A block that drops out of the reply is a change even if the sequence has not moved | CAP-402 section 6 (MP6 settle budget) | `test_a_still_mosaic_is_rasterised_once`, `test_a_block_that_drops_out_is_a_change_even_at_the_same_sequence`, `test_zooming_in_inside_the_last_box_renders_without_asking` |
| WX-RADAR-010 | The radar is a pilot-managed layer: with `nexrad_control` the legend is a key that turns it off and `RADAR OFF` turns it back on. In an ND mode the option list shows `WXR` while it is on | AIM 7-1-9 d.5, page 7-1-24 | `test_legend_and_toggle_are_drawn_and_tappable`, `test_map_builds_the_layer_off_and_layer_nexrad_turns_it_on`, `test_nd_lists_wxr_while_the_radar_is_on` |
| WX-RADAR-011 | A reply the gateway cut at its block cap (`truncated: true`) is drawn with `PARTIAL: zoom in for all`, never as the whole picture | fix-gateway `netfix.rst` | `test_truncated_reply_says_partial` |
| WX-RADAR-012 | No tactical-use cue: the layer gives no distance, bearing or time to a cell, and draws no alert. Radar is for strategic avoidance | AIM 7-1-9 d.4, page 7-1-24 | `test_legend_text_carries_no_tactical_cue` |
| WX-RADAR-013 | The radar draws under every symbol: it is z 12, over terrain, rivers and roads, under the range rings, airways, airports, fixes, navaids, the flight plan and traffic. While the radar is on, ownship gets an opaque dark ring outside its arrow, `max(2, 0.15 s)` px wide, so it stands out on every radar colour; ownship's own fill is the same pixels with the radar on and off | Bill, 2026-12-01 (AER-7050, WXD4a); the compositing rule (#144/#145) | `test_radar_draws_under_every_symbol_layer`, `test_built_paint_order_puts_radar_before_the_symbols`, `test_radar_on_draws_a_dark_ring_round_ownship`, `test_ownship_interior_is_unchanged_by_the_radar_halo`, `test_halo_ring_lies_wholly_outside_the_arrow` |
| WX-RADAR-014 | The legend names a weather source other than FIS-B on its RADAR line: `RADAR (NET) DDHHMMZ` for the gateway's internet source (`"source":"internet"`), with the age caveat under it as for FIS-B; a source this display does not know is shown as sent, `RADAR (<source>)`, never hidden. FIS-B, and a gateway that names no source, read `RADAR DDHHMMZ` as before. When the internet source reports its fetches failing (`internet.fetching` false) the legend says `NO NET WX: last fetch DDHHMMZ`, never `NO FIS-B`, and the blocks it still holds stay drawn | fix-gateway `doc/plugins/netfix.rst` (WXNET1, #385); CAP-402 section 9, "Annunciate, never restrict" | `test_legend_first_line_names_a_source_other_than_fisb`, `test_legend_with_no_blocks_still_names_the_source`, `test_a_failing_internet_source_says_no_net_wx_never_no_fisb` |

The `@xnexrad` request itself (the box sent, the reply parsed whole, the `!003`, `!005` and
`!001` answers, an answer for another box not taken) is tested in
`tests/test_weather_client.py`.

## 5. Known limits

- **A block can be drawn up to one refresh period past its expiry.** The gateway stops
  sending a block the moment it is old; the layer holds the last reply until the next one,
  at most `nexrad_refresh_s` (15 s by default) later.
- **CONUS level 0 is "no data", and is drawn the same as no precipitation.** A hole in
  CONUS coverage looks like clear air. The legend says nothing about it; a coverage pattern
  is a follow-on for Bill's look.
- **The window is larger than the screen.** The oldest time counts every block that shows
  in the window image, which reaches past the screen's corners so that track-up rotation
  never shows an edge. The time can therefore be older than any block on the screen, never
  newer.
- **North of 60N nothing is drawn**: the gateway refuses those blocks (fix-gateway
  `stratux.md`).

## 6. Evidence

The goldens run over a real gateway reply: `tests/instruments/weather/data/
nexrad_reply_tg30.json.gz`, made by `make_nexrad_reply.py` beside it from fix-gateway's own
decoder, store and box reply over fisb-decode's tg30 capture (2,274 blocks, 861 regional,
1,413 CONUS, levels 0 to 7). The pixel goldens compare the raster against a separate
point-by-point reading of that reply.
