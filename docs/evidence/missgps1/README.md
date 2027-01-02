# MISSGPS1 evidence: Fly the missed, needles to GPS and NAV (proposed)

Pictures for `docs/missgps1_design.md`, made before the build. The widgets
are real (the FPL page at 649 px in DejaVu Sans Condensed; the HSI at the Pi
5 panel's HSI size, 432 x 425, `top_panel`); the proposed strip, button
lines, messages and HSI mark are painted in by the scripts at the widgets'
own geometry. Nothing here is production code. Positions are synthetic; the
plan is the KHKY ILS RWY 24 coding of cycle 2613.

FPL page, per state: `<name>_page.png` the whole page, `<name>_strip_2x.png`
the strip 2x nearest-neighbour, `<name>_pressed_page.png` and
`<name>_message_2x.png` the page and message after the press.
`armed_started_at_map_*` and `armed_not_started_at_map_*` are what the page
says when an armed missed reaches RW24, with no press.

`ladder_2x.png` stacks the final, armed and MAP strips, in the order the
pilot meets them.

HSI: `hsi_before.png` (LOC1), `hsi_after.png` (GPS, marked),
`hsi_after_later.png` (GPS, ten seconds on), `hsi_zoom2x.png` (the top of
all three, 2x nearest-neighbour).

Made with, from the repository root (Qt's system libraries on
`LD_LIBRARY_PATH` if the host lacks them, and `FONTCONFIG_FILE` pointing at
a fonts.conf that lists a directory holding the DejaVu 2.37 TTFs):

```
QT_QPA_PLATFORM=offscreen PYTHONPATH=src python3 docs/evidence/missgps1/render_strip.py docs/evidence/missgps1
QT_QPA_PLATFORM=offscreen PYTHONPATH=src python3 docs/evidence/missgps1/render_hsi.py docs/evidence/missgps1
```

Measured ink width of each strip line against the width it is given, from
`render_strip.py`'s output:

```
map_loc_ap: At the MAP, needles on LOC1, autopilot on in HDG (or wings level)
  'MAP: STRAIGHT AHEAD 241°': 19 px font, 246 of 316 px fits
  'Fly the missed: right turn, ALT SEL 4000': 15 px font, 274 of 316 px fits
  'and needles to GPS, NAV mode': 15 px font, 208 of 310 px fits
  after the press: 'Needles now on GPS; NAV mode on'
map_loc_fd: At the MAP, needles on LOC1, flight director only: the bars follow NAV
  'MAP: STRAIGHT AHEAD 241°': 19 px font, 246 of 316 px fits
  'Fly the missed: right turn, ALT SEL 4000': 15 px font, 274 of 316 px fits
  'and needles to GPS, NAV mode': 15 px font, 208 of 310 px fits
  after the press: 'Needles now on GPS; NAV mode on'
map_loc_armed: As above, NAV armed rather than engaged (off the path): the message says armed
  'MAP: STRAIGHT AHEAD 241°': 19 px font, 246 of 316 px fits
  'Fly the missed: right turn, ALT SEL 4000': 15 px font, 274 of 316 px fits
  'and needles to GPS, NAV mode': 15 px font, 208 of 310 px fits
  after the press: 'Needles now on GPS; NAV mode armed'
map_loc_off: At the MAP, needles on LOC1, autopilot and flight director off: they stay off
  'MAP: STRAIGHT AHEAD 241°': 19 px font, 246 of 316 px fits
  'Fly the missed: right turn, ALT SEL 4000': 15 px font, 274 of 316 px fits
  'and needles to GPS': 15 px font, 131 of 310 px fits
  after the press: 'Needles now on GPS'
map_loc_no_ap_data: At the MAP, needles on LOC1, autopilot state stale: NAV mode not sent
  'MAP: STRAIGHT AHEAD 241°': 19 px font, 246 of 316 px fits
  'Fly the missed: right turn, ALT SEL 4000': 15 px font, 274 of 316 px fits
  'and needles to GPS; NAV: no AP data': 15 px font, 247 of 310 px fits
  after the press: 'Needles now on GPS; NAV mode not sent: no AP data'
map_gps_hdg: At the MAP, needles already on GPS, autopilot on in HDG
  'MAP: STRAIGHT AHEAD 241°': 19 px font, 246 of 316 px fits
  'Fly the missed: right turn, ALT SEL 4000': 15 px font, 274 of 316 px fits
  'and NAV mode': 15 px font, 99 of 310 px fits
  after the press: 'NAV mode on'
map_gps_nav: At the MAP, needles on GPS and NAV coupled (an RNAV approach): as today
  'MAP: STRAIGHT AHEAD 241°': 19 px font, 246 of 316 px fits
  'Fly the missed: right turn, ALT SEL 4000': 15 px font, 274 of 316 px fits
map_no_gps: At the MAP, needles on LOC1, no GPS position: the missed is flown, the needles stay
  'MAP: STRAIGHT AHEAD 241°': 19 px font, 246 of 316 px fits
  'Fly the missed: right turn, ALT SEL 4000': 15 px font, 274 of 316 px fits
  'needles stay on LOC1: no GPS': 15 px font, 203 of 310 px fits
  after the press: 'Needles left on LOC1: no GPS position'
map_timeout: At the MAP, the needle change never reads back within 2 s
  'MAP: STRAIGHT AHEAD 241°': 19 px font, 246 of 316 px fits
  'Fly the missed: right turn, ALT SEL 4000': 15 px font, 274 of 316 px fits
  'and needles to GPS, NAV mode': 15 px font, 208 of 310 px fits
  after the press: 'Needles did not change: NAV mode not sent'
final_loc_ap: On final from the FAF, needles on LOC1, autopilot on: the early press (GM-18: needles wait for the climb)
  'FINAL: 241° TO RW24': 19 px font, 186 of 316 px fits
  'Missed: right turn to BZM': 15 px font, 173 of 316 px fits
  'arms it; GPS, NAV mode once climbing': 15 px font, 259 of 310 px fits
armed: Armed before the MAP (needs a pilot-set minimums value): 241° to RW24, nothing turns before it
  'MISSED ARMED: 241° TO RW24': 19 px font, 270 of 316 px fits
  'Starts at RW24 if climbing above minimums': 15 px font, 297 of 316 px fits
  after the press: 'Missed cancelled: nothing armed'
armed_not_started: Armed, at RW24 not climbing or below minimums: not started, the strip as today
  'MAP: STRAIGHT AHEAD 241°': 19 px font, 246 of 316 px fits
  'Fly the missed: right turn, ALT SEL 4000': 15 px font, 274 of 316 px fits
armed_started (at RW24, no press): Armed, at RW24 climbing above minimums: the missed starts: 'Missed started at RW24: climbing'
armed_not_started (at RW24, no press): Armed, at RW24 not climbing above minimums: suspended, as today: 'Missed not started: not climbing'
```
