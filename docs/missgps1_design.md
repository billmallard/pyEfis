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
| GPS NAV already active or armed | | nothing: a second NAV would cancel it |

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

So the press writes `NAVSRC` first and sends NAV only once `NAVSRC` reads
back 2 from the gateway and the lateral mode is not a NAV mode; if that
has not happened within 2 s, NAV is not sent and the page says "NAV not
engaged: needles did not change". The sequence runs only once the engine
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
| LOC1, autopilot on (HDG or wings level) | `and needles to GPS, NAV` | `map_loc_ap` |
| LOC1, flight director only | `and needles to GPS, NAV` | `map_loc_fd` |
| LOC1, autopilot and flight director off | `and needles to GPS` | `map_loc_off` |
| GPS, autopilot on in HDG | `and NAV` | `map_gps_hdg` |
| GPS, NAV coupled (an RNAV approach) | none: today's button | `map_gps_nav` |
| LOC1, no GPS position | `needles stay: no GPS` | `map_no_gps` |

Every line fits its space at the page's real width (the script's measured
ink widths are in `docs/evidence/missgps1/README.md`; the widest, 184 of
310 px).

### 2.2 After the press: said on the page and on the HSI

The FPL page's message strip says what was done (`Needles now on GPS; NAV
engaged`, or `Needles left on LOC1: no GPS position`). The HSI, where the
pilot is looking, marks the change: the source tab gets a white frame and
`NEEDLES NOW ON GPS` shows under it for ten seconds. No caution colour and
no tone: it is what the press asked for.

![The HSI before the press (LOC1 tab, green needle), just after (GPS tab, magenta needle, white frame and NEEDLES NOW ON GPS under the tab), and ten seconds later (GPS tab, no mark)](evidence/missgps1/hsi_zoom2x.png)

*Top of the HSI at the Pi 5 panel's size: before, just after, ten seconds
after. 2x nearest-neighbour.*

The HSI marks any `NAVSRC` change it did not make itself, for ten seconds,
in the same form. That one rule covers this press, APR's change from GPS to
the localizer (APRILS1, fix-gateway#900), and a change made from another
display head, so the two automatic changes read alike, as the item asks.
It needs no new key: the HSI knows its own taps. The ten seconds is the
spike's own figure for a boxed mode change (GM-10's `CLIMB`); it is
proposed, not sourced, and is Design's and Bill's to change.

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
  `Fly the missed` / `arm it, needles to GPS, NAV`.
- **The press:** needles and NAV exactly as at the MAP (section 1). NAV on
  GPS flies the final approach leg to the MAP, as e1 flew it (spike 3.4).
  The engine arms the missed. Nothing sequences and nothing turns before
  the MAP: the MAP stays the active fix until it is reached (GM-6).
- **While armed** (`armed`): `MISSED ARMED: 241° TO RW24` /
  `Starts at RW24 only if climbing above the DA`, button `Cancel missed`.
  One press cancels; the page says `Missed cancelled: nothing armed`.
  Cancelling leaves the needles on GPS (the pilot goes back with one tap,
  section 2.3).
- **At the MAP, climbing above the DA or MDA:** the engine starts the
  missed by itself; the page says `Missed started at RW24: climbing`
  (`armed_started_at_map`). ALT SEL is decided then, by GOMISS5's rule
  unchanged (never while descending: GM-11).
- **At the MAP otherwise:** the MAP's suspend as today, with the button
  offered, and the arming cleared; the page says
  `Missed not started at RW24: not climbing above the DA`
  (`armed_not_started_at_map`).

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

**Recommendation, for Safety and Compliance to accept or reject:** build
sections 1 and 2 now (they need no engine change and carry no GM-12
exposure), and hold the early press until the floor is ruled. If option 1
is chosen, the early press waits on a separate minimums item.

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

In the spike's form (section 6). Provisional; nothing credited until its
test fails without the mitigation.

| ID | Function | Mode | Mechanism | Mitigation, and its test |
|---|---|---|---|---|
| GM-15 | NAV sent by the press | M | NAV sent while GPS NAV is already active or armed toggles it off (the press is a toggle), silently dropping a coupled missed | Sent only when `APLAT` and `APLATARM` are read fresh and neither is `GPS`; not sent on a stale reading, said. Test: GPS NAV coupled at the press, no `APCMD` written |
| GM-16 | NAV sent by the press | M | NAV sent before the needle change lands is refused on the localizer or re-engages VOR NAV on the radio | NAV only after `NAVSRC` reads back 2 and the lateral mode is not a NAV mode; 2 s timeout, said. Test: `NAVSRC` held at 0 by the gateway, no NAV written, the message shown |
| GM-17 | The needle change | M | The needles change when the pilot meant to keep the radio (a missed flown on the VOR, a GPS that has just lost integrity) | The button says it before the press; LOI or stale GPS guidance blocks the change and says so; the HSI marks it for ten seconds; one tap back to NAV1. Test: LOI at the press, `NAVSRC` unchanged, the message shown |
| GM-12 (reopened) | The early press | M | An armed missed left armed through a landing turns the airplane near the ground | Section 3.2: not buildable as written; held until the floor is ruled |
| GM-6 (reopened) | The early press | M | A turn before the MAP | The engine keeps the MAP active until it is reached. Test: pressed 2 nm early, no leg change and no course change before the MAP |

GM-11 is unchanged: ALT SEL is decided by GOMISS5's rule, at the press at
the MAP, or when an armed missed starts at the MAP.

## 6. Tests (the definition of done, mapped)

pyEfis, against the real widget and a synthetic bus:

- From NAV1 with the autopilot on (HDG, and LVL wings level): `NAVSRC` 2,
  then `APCMD NAV` after the read-back; with the flight director only: the
  same; with both off: `NAVSRC` 2 and no `APCMD`.
- GPS NAV already coupled or armed: no `APCMD` (GM-15).
- No GPS position (LOI, and `FPLXTK` old): `NAVSRC` unchanged, no `APCMD`,
  the message says why (GM-17).
- The read-back never comes: no `APCMD`, the message (GM-16).
- A refused RESUME: nothing written.
- Back to NAV1: one tap on the HSI tab from GPS.
- The HSI mark: shown for an outside change, gone after ten seconds, not
  shown for its own tap.
- Each button line, rendered and measured at the page's width.

fix-gateway (the early press, if Safety clears it): 2 nm early, no leg
change and no course change before the MAP; armed and descending through
the MAP, no turn; armed and climbing above the floor, the missed starts;
cancelled, nothing armed.

Bench: the KHKY ILS 24 missed from the localizer to the BZM hold, the
presses counted against Bill's 2026-12-31 log.

## 7. Build order

1. This record: Design and Safety and Compliance review; then the pictures
   and section 4 to Bill.
2. pyEfis: sections 1 and 2 (the press at the MAP, the button, the
   messages, the HSI mark), `Refs #1220`.
3. fix-gateway: the early press command and its armed state, with its 9.1
   record and the guidance table's MAP row, once the floor is ruled.
4. pyEfis: the early press strip, `Fixes #1220`, with the bench flight.

GOMISS7's GO AROUND key calls the same action when it is built.
