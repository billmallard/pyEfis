# MISSGPS1: Fly the missed takes the needles to GPS and couples, in one press

Design record for pyEfis#1220 (board AER-9723), before the build. The item
asks for pictures of the button and strip in each state before anything is
built, and for Safety and Compliance to review the early press's conditions
before the build. This is that package. Nothing here is built yet; the
pictures are the real FPL page and HSI widgets, with the proposed strip,
button and annunciation painted in by the scripts in
`docs/evidence/missgps1/` at the widgets' real geometry and fonts.

Source records: the item itself (pyEfis#1220, Bill's rulings of
2027-01-01), `docs/going_missed_spike.md` (GOMISS1: options, hazards GM-0
to GM-14, section 7's dropped GOMISS6), GOMISS2 and GOMISS5 (the strip and
the ALT SEL fill, shipped), fix-gateway `guidance/computer.py` (how NAV
reads the needle source) and MISSHDG1 (fix-gateway#908, merged: the heading
leg in the missed is flown coupled).

## 1. What the press does

Today, at the MAP's suspend, Fly the missed sequences the plan into the
missed approach and, under GOMISS5's rules, fills ALT SEL. MISSGPS1 adds
two things to the same press, decided at the press from the bus:

| At the press | Needles | NAV |
|---|---|---|
| Needles on NAV1 or NAV2, GPS position good | to GPS | see the next rows |
| Needles on a radio, no GPS position | stay; said why | not sent |
| Autopilot on, any lateral mode but GPS NAV (HDG, ROL, LVL wings level, VOR NAV) | | NAV sent once the needles read GPS |
| Autopilot off, flight director on | | NAV sent: the bars follow |
| Autopilot and flight director off | | nothing: they stay off (Bill) |
| Any NAV mode (GPS or VOR) active, or any lateral mode armed, after the source change | | nothing: a NAV press would cancel or disarm it |
| Autopilot state stale | | not sent; said before and after the press |

"GPS position good" is the engine's own word on it: `FPLXTK` and `FPLCRS`
current (not old, bad or failed) and `FPLINTEG` not false. Under LOI the
needles stay where they are. The plan still sequences and ALT SEL follows
GOMISS5's rules unchanged: the missed is flown whatever happens to the
needles; only the needles and NAV are withheld, and the page says so.

Writes, as the item's Architecture line has them: `NAVSRC` 2 (the pilot's
own key; the FPL page joins the HSI and the `cdi-source` button as a
writer) and `APCMD NAV` (the existing request). No new FIX key for the
press at the MAP.

### Three engine facts that shape the order of the writes

From fix-gateway `guidance/computer.py` (`_nav_request`, VORNAV1):

1. **NAV on a localizer is refused.** So on an ILS the autopilot is in HDG,
   ROL or LVL at the MAP (Bill's 2026-12-31 log: autopilot on in wings level
   after the press, then HDG). NAV must be sent after the needles change.
2. **A NAV press toggles.** Active, it cancels to ROL; armed, it disarms.
   So the press sends NAV only when `APLAT` is not `GPS` and `APLATARM` is
   not `GPS`, read fresh. If the autopilot state is not fresh, NAV is not
   sent and the page says so; it never guesses.
3. **A source change drops VOR NAV** ("NAV lost: nav source changed").
   With VOR NAV coupled at the press, the change to GPS drops it to ROL, and
   NAV is sent after that drop, not before it.

So the press writes `NAVSRC` first and sends NAV only once the engine has
registered the change: `NAVSRC` reads back 2, and `APLAT` and `APLATARM`,
read fresh after it, show no NAV mode active (`GPS` or `VOR`) and nothing
armed (Safety and Compliance, F1). If that has not happened within 2 s, NAV
is not sent and the page names what did not happen (`Needles did not
change: NAV mode not sent`). The message after the press reports the
engine's state as read back, never the request: `NAV mode on` only when
`APLAT` reads `GPS`, `NAV mode armed` when `APLATARM` reads `GPS` (F2;
GOMISS8's "not closing" cue is not built, so an armed NAV must not be
called engaged). The sequence runs only once the engine
has acknowledged the RESUME (as the ALT SEL fill does today), so a refused
press changes nothing.

## 2. What the pilot sees

![The FPL page at the MAP, needles on LOC1 and the autopilot on: MAP: STRAIGHT AHEAD 241 degrees; Fly the missed: right turn, ALT SEL 4000; the button reads Fly the missed, and needles to GPS, NAV](evidence/missgps1/map_loc_ap_strip_2x.png)

*At the MAP, needles on LOC1, autopilot on in HDG: the button says what else
it does. 2x nearest-neighbour.*

### 2.1 The button says what it will do

The strip's two lines are GOMISS2's and GOMISS5's, unchanged. The button
gains a second line naming what else the press does:

| State at the MAP | Button's second line | Picture |
|---|---|---|
| LOC1, autopilot on (HDG or wings level) | `and needles to GPS, NAV mode` | `map_loc_ap` |
| LOC1, flight director only | `and needles to GPS, NAV mode` | `map_loc_fd` |
| LOC1, autopilot and flight director off | `and needles to GPS` | `map_loc_off` |
| LOC1, autopilot state stale | `and needles to GPS; NAV: no AP data` | `map_loc_no_ap_data` |
| GPS, autopilot on in HDG | `and NAV mode` | `map_gps_hdg` |
| GPS, NAV coupled (an RNAV approach) | none: today's button | `map_gps_nav` |
| LOC1, no GPS position | `needles stay on LOC1: no GPS` | `map_no_gps` |

"NAV mode", not "NAV": NAV1 and NAV2 are needle sources on the same screen
(Design, R1). Every line fits its space at the page's real width (the
script's measured ink widths are in `docs/evidence/missgps1/README.md`; the
widest button line 259 of 310 px, the widest strip line 297 of 316 px).

### 2.2 After the press: said on the page and on the HSI

The FPL page's message strip says what was done, as read back (`Needles now
on GPS; NAV mode on`, `...; NAV mode armed`, `Needles left on LOC1: no GPS
position`, `Needles did not change: NAV mode not sent`). The HSI, where the
pilot is looking, marks the change: a white mark on the source tab's own
rounded outline, open on the right and stopped short of the readout panel,
in the FMA box's pen weight, with `NEEDLES NOW ON GPS` left-aligned under
it (Design, R5 and R6). It lasts as long as the FMA's mode box,
`mode_flash_s` (default 10 s): one number on the glass for how long a
change is marked. Steady, not flashing; no caution colour and no tone: it
is what the press asked for. The build places the words from the tab's
rect in every `readout_layout` and tests that they clear the rose.

![The HSI before the press (LOC1 tab, green needle), just after (GPS tab, magenta needle, white frame and NEEDLES NOW ON GPS under the tab), and ten seconds later (GPS tab, no mark)](evidence/missgps1/hsi_zoom2x.png)

*Top of the HSI at the Pi 5 panel's size: before, just after, ten seconds
after. 2x nearest-neighbour.*

![The three strips in the order the pilot meets them: on final (grey, outlined Fly the missed), armed (cyan, Cancel missed), at the MAP (amber, Fly the missed and needles to GPS, NAV mode)](evidence/missgps1/ladder_2x.png)

*On final, armed, at the MAP. Built on the shipped tokens (`ink.muted`,
`surface.raised`, the page's missed-segment cyan, `state.caution`), no new
colours (Design, R3). 2x nearest-neighbour.*

The HSI marks any `NAVSRC` change it did not make itself, for ten seconds,
in the same form. That one rule covers this press, APR's change from GPS to
the localizer (APRILS1, fix-gateway#900), and a change made from another
display head, so the two automatic changes read alike, as the item asks.
It needs no new key: the HSI knows its own taps.

### 2.3 Back to the radio in one press

A tap on the HSI's source tab goes from GPS to NAV1 today (hsi
`mousePressEvent`), so the pilot who came from NAV1 is one press from the
radio already. From NAV2 it is two (GPS, NAV1, NAV2); see section 4.

## 3. The early press: before the MAP

Bill ruled (2027-01-01) that a press before the MAP changes the needles but
keeps flying the final course to the MAP before any turn. This is GOMISS6,
dropped in the spike for GM-11 and GM-12, back with the spike's own
condition. It needs one engine command in fix-gateway, built first as its
own PR.

### 3.1 What it does

- **Where it is offered:** from the FAF on, while the active leg ends at
  the MAP. The strip shows on final in neutral colours, with an outlined
  button (`final_loc_ap`):
  `FINAL: 241° TO RW24` / `Missed: right turn to BZM`, button
  `Fly the missed` / `arms it; GPS, NAV mode once climbing`.
- **The press:** needles and NAV as at the MAP (section 1), but on a radio
  source only once positive climb is established, otherwise at the MAP
  (GM-18: an early press on an ILS must not take the localizer and
  glideslope away from a pilot still descending on them). NAV on
  GPS flies the final approach leg to the MAP, as e1 flew it (spike 3.4).
  The engine arms the missed. Nothing sequences and nothing turns before
  the MAP: the MAP stays the active fix until it is reached (GM-6).
- **While armed** (`armed`): `MISSED ARMED: 241° TO RW24` /
  `Starts at RW24 if climbing above minimums`, button `Cancel missed`.
  One press cancels; the page says `Missed cancelled: nothing armed`.
  Cancelling leaves the needles on GPS (the pilot goes back with one tap,
  section 2.3).
- **At the MAP, climbing above the pilot-set minimums:** the engine starts the
  missed by itself; the page says `Missed started at RW24: climbing`
  (`armed_started_at_map`). ALT SEL is decided then, by GOMISS5's rule
  unchanged (never while descending: GM-11).
- **At the MAP otherwise:** the MAP's suspend as today, with the button
  offered, and the arming cleared; the page says
  `Missed not started: not climbing` (`armed_not_started_at_map`).

### 3.2 What the engine needs, and the gap Safety must see

The early press needs engine state on the bus (the armed state, and the
reason it did not start), per the governing rule that engine state goes on
the bus. The item says "no new FIX key"; that holds for the press at the
MAP, but the armed state has no existing key to ride on. The fix-gateway
PR will propose either a new key or a value on an existing one, with its
9.1 design record (Architecture drafts it, ORG-019).

**The DA or MDA is not on the bus, and not in the nav data.** Nothing in
fix-gateway or pyEfis carries approach minimums: no key, no setting. The
CIFP codes the MAP at the threshold crossing height (KHKY RW24 at 1,243 ft,
field elevation about 1,190), not at the DA; the DA is on the chart only.
So GM-12's mitigation, "sequences only on a positive climb above the MDA or
DA", cannot be built as written. The ways to give it a floor:

1. **A pilot-set minimums value** (the BARO MINS every comparable EFIS
   has): a new FIX key, its writer, a setting on the PFD and a 9.1 record.
   It mitigates exactly what GM-12 names, and is also the standard
   minimums alert, which is not built. A larger item than MISSGPS1.
2. **A fixed floor above the coded MAP altitude**: the engine has it. The
   number is a safety tolerance, so this record does not propose one. 200
   ft is the stack's existing autopilot minimum-use height (APMUH1) and the
   lowest Category I DA, but picking it is Safety and Compliance's call. A
   single number sits below most MDAs, so it protects less than the
   condition as written.
3. **Positive climb only, no floor**: covers the land-and-forget case GM-12
   names (on the runway there is no climb), but not a balked landing from
   below the DA that climbs away, where the missed's turn would start low.

And what "positive climb" is needs a number too (a sustained `VS` above
some rate for some time, from the monitor's inputs). Both are Safety and
Compliance's to set or reject; this record only lists them.

**Ruled by Safety and Compliance (AER-9730, 2027-01-02):** option 1. The
criterion is the AIM's: 5-4-21 b (fly to the MAP "at or above the MDA or DH
before executing a turning maneuver"), 5-4-21 h and 5-4-5 l.2 (below the
MDA or DA the published missed gives no assured obstacle clearance). An
automatic start at the MAP has to know the minimums. Option 2 is rejected
(a fixed height above the coded MAP sits below nearly every MDA and would
look like a protection it is not); option 3 is rejected as the floor and
kept as a second condition. An unset, stale or bad minimums value starts
nothing: the MAP's suspend with the button, as today.

"Positive climb", proposed by Safety and Compliance and Bill's to change:
the engine's air-data `VS` fresh and valid and at least +300 fpm
continuously for the last 3 s, evaluated once, at the MAP crossing; a
missing, stale or bad `VS` is not climbing. 300 fpm is the AIM 5-4-21 b
minimum missed gradient (200 ft/nm) at 90 kt; the 3 s rejects a flare
balloon. No FAA source quantifies "positive rate of climb" (searched: AFH
FAA-H-8083-3C, IFH -15B, IPH -16B, PHAK -25C, AIM 2026-07-09).

So the early press with its automatic start waits on a pilot-set minimums
value: a new FIX key and a safety cue, so its own item with a 9.1 record
and Bill's ruling. **One form needs no minimums** (Safety and Compliance
has no objection to it): the early press arms nothing automatic. It
changes the needles (under GM-18's condition) and NAV, NAV on GPS flies
the final leg to the MAP, GOMISS3 flies the suspend straight ahead, and
the pilot presses Fly the missed again at the MAP, as today. It costs a
second press under missed-approach workload; that is Bill's call.

Sections 1 and 2 are accepted to build now, with F1 to F3.

## 4. The needle selector (pyEfis#671)

The item asks for one press from NAV1 to GPS without passing NAV2, settled
with #671 (the HSI tab and the `cdi-source` button disagree from GPS2).
Today both cycle GPS, NAV1, NAV2: from NAV1 it is two presses to GPS, the
Garmin G1000's CDI order too. Three ways:

- **A. Keep the cycle; the one-press change is Fly the missed itself** (and
  APR's the other way, APRILS1). Fix #671 by making the button follow the
  HSI (GPS2 goes to NAV1). Recommended: the two automatic changes cover the
  two moments the pilot needs it, and the selector stays in the order
  pilots are trained on.
- **B. NAV1, GPS, NAV2, NAV1:** one press from NAV1 to GPS, but from GPS the
  next press is NAV2, not the ILS on NAV1.
- **C. Toggle GPS and the radio last used**, NAV1 or NAV2 chosen elsewhere
  (a long press, or the radio page): one press each way, one more control.

This is a control-layout call, Bill's.

## 5. Hazards this adds (for Safety and Compliance)

In the spike's form (section 6), with Safety and Compliance's severities
and changes (AER-9730). Provisional; nothing credited until its test fails
without the mitigation.

| ID | Function | Mode | Mechanism | Mitigation, and its test |
|---|---|---|---|---|
| GM-15 | NAV sent by the press | M, **Haz** | NAV sent while a NAV mode is active or armed cancels or disarms it, silently dropping a coupled missed (as GM-0, FHA AP-14) | Sent only when `APLAT` is not `GPS` or `VOR` and `APLATARM` is empty, read fresh after the source change (F1); not sent on a stale reading, said before and after. Tests: GPS NAV coupled, GPS NAV armed, stale `APLAT`: no `APCMD`, the message shown |
| GM-16 | NAV sent by the press | M, **Haz** | NAV sent before the engine registers the needle change is refused on the localizer, re-engages VOR NAV, or only disarms an armed VOR | NAV after `NAVSRC`, `APLAT` and `APLATARM` read back (F1); the message reports the read-back state, `on` or `armed` (F2); 2 s timeout names what did not happen. Tests: VOR NAV coupled at the press (drop to ROL, then GPS NAV), VOR NAV armed at the press, `NAVSRC` held at 0 (no NAV, the message) |
| GM-17 | The needle change | M, **Maj** | The needles change when the pilot meant to keep the radio (a missed flown on the VOR, a GPS that has just lost integrity) | The button says it before the press; LOI or stale GPS guidance blocks it and says so; the HSI marks it; one tap back to NAV1. Tests: `FPLINTEG` false, `FPLXTK` old, `FPLCRS` old: `NAVSRC` unchanged, the message. For analysis, not asserted: a radio tuned to another approach than the plan's; the strip naming the runway is the only guard |
| GM-6 (reopened) | The early press | M, **Cat** | A turn before the MAP: no protection at all (AIM 5-4-21 b, 5-4-5) | The engine keeps the MAP active until it is reached. Tests: pressed 2 nm early, no leg change and no course change before the MAP; also with a turning first missed leg (a DF, a fly-by turn at the MAP); mutation-checked (an engine that sequences on the press fails it) |
| GM-12 (reopened) | The early press | M, **Haz**, held | An armed missed left armed through a landing, or a balk below minimums, turns the airplane near the ground | Automatic start only with a pilot-set minimums value plus positive climb (3.2). Tests: armed and descending through the MAP, no turn; armed and climbing below minimums, no turn; minimums unset or stale, no turn |
| GM-18 (new) | The early press on a radio source | M, **Haz** | A pre-emptive or mistaken early press on an ILS takes the localizer and glideslope off the HSI while the pilot is still descending on them | On a radio source the needles change only once positive climb is established, otherwise at the MAP. Test: early press on LOC1 while descending, `NAVSRC` unchanged until the climb |

F3: GM-15 to GM-17 and their tests are part of the definition of done of
the section 1 and 2 build, not the early press's.

GM-11 is unchanged: ALT SEL is decided by GOMISS5's rule, at the press at
the MAP, or when an armed missed starts at the MAP.

## 6. Tests (the definition of done, mapped)

pyEfis, against the real widget and a synthetic bus:

- From NAV1 with the autopilot on (HDG, and LVL wings level): `NAVSRC` 2,
  then `APCMD NAV` after the read-back; with the flight director only: the
  same; with both off: `NAVSRC` 2 and no `APCMD`.
- GPS NAV coupled, GPS NAV armed, and a stale `APLAT`: no `APCMD`, the
  message (GM-15).
- VOR NAV coupled at the press: dropped to ROL, then GPS NAV; VOR NAV
  armed at the press; `NAVSRC` held at 0: no NAV, the message (GM-16).
- The message says `on` only when `APLAT` reads `GPS`, `armed` when
  `APLATARM` does (F2).
- No GPS position (`FPLINTEG` false, `FPLXTK` old, `FPLCRS` old):
  `NAVSRC` unchanged, no `APCMD`, the message says why (GM-17).
- A refused RESUME: nothing written.
- Back to NAV1: one tap on the HSI tab from GPS.
- The HSI mark: shown for an outside change, gone after ten seconds, not
  shown for its own tap.
- Each button line, rendered and measured at the page's width.

The early press, when built: GM-6's, GM-12's and GM-18's tests above;
armed and climbing above minimums, the missed starts; cancelled, nothing
armed.

Bench: the KHKY ILS 24 missed from the localizer to the BZM hold, the
presses counted against Bill's 2026-12-31 log.

## 7. Build order

1. This record: reviewed (section 8); the pictures, section 4 and the
   early press's form to Bill.
2. pyEfis: sections 1 and 2 (the press at the MAP, the button, the
   messages, the HSI mark), with GM-15 to GM-17, `Refs #1220`.
3. The early press, in the form Bill picks: with its automatic start
   after a pilot-set minimums item; or without one (needles and NAV only,
   a second press at the MAP). The fix-gateway part carries its 9.1 record
   and the guidance table's MAP row.
4. The bench flight, with the PR that finishes the item (`Fixes #1220`).

GOMISS7's GO AROUND key calls the same action when it is built.

## 8. Reviews

- **Safety and Compliance, 2027-01-02 (AER-9730), at eb8d82bf:** the
  recommendation accepted with F1 to F3; option 1 required for the early
  press's automatic start, options 2 and 3 rejected as its floor; the
  positive-climb condition; severities GM-15 and GM-16 Haz, GM-17 Maj, GM-6
  raised to Cat, GM-12 Haz and held; GM-18 added; the no-automatic-start
  form of the early press. All folded in above.
- **Design, 2027-01-02 (AER-9731), at eb8d82bf:** the direction approved
  with six changes, all made: "NAV mode" (R1); the stale autopilot row
  (R2); the shipped tokens, no new colours (R3); the armed strip's words
  follow the floor (R4, now "minimums"); the HSI mark on the tab's own
  outline with a gap to the panel and the FMA's pen (R5); the words
  aligned to it, placed in every layout (R6); the mark's duration from
  `mode_flash_s`; the message edits and the timeout message rendered. For
  Bill: cyan for armed (the page's missed colour) where the autopilot
  strip uses white for armed modes; the mark steady, with flashing as the
  alternative.
