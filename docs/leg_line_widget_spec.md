# Leg Line: Widget Specification

The `leg_line` instrument (`LegLine` in `instruments/leg_line/`), backlog item
GOMISS4 (billmallard/pyEfis#1157), from the going-missed study
[`going_missed_spike.md`](going_missed_spike.md), option 1's leg line, which
Bill chose with option 2 on 2026-12-29.

Nothing in the avionics stack is certified, approved or compliant.

## 1. Purpose

When Bill went missed, nothing on the PFD said "straight ahead until 2,000,
then right turn direct BOYVA" (GOMISS1). The mode strip says what the
autopilot is doing, and the `nav_status` chip names the fixes, but a leg
with no fix (`096° until 2,000 ft`) reads as underscores there, and what ends
a leg appeared only in the FPL page's list.

The leg line is one line, meant to sit under the mode strip. It says the leg
being flown and what ends it, then what comes next. On the approach it says
the missed approach in one line, so it is read on final, not found at the
missed approach point (MAP).

```
TO RW09                   MISSED: 096° TO 2000 FT > RIGHT TURN DIRECT BOYVA > HOLD, 4600 FT
STRAIGHT AHEAD 096°       MISSED: 096° TO 2000 FT > RIGHT TURN DIRECT BOYVA > HOLD, 4600 FT
RIGHT TURN DIRECT BOYVA   then HOLD AT BOYVA, RIGHT TURNS, 4600 FT
```

Where it sits on the PFD, its size and its colours are Bill's look.

## 2. What it reads

It reads and never writes. Nothing the engine decides is worked out here
(roadmap section 9, "engine state goes on the bus"):

| Input | Key | Used for |
|---|---|---|
| The route | the slot block, `FPLfID`, `PT`, `CRS`, `ALT`, `TURN`, and the segment table `FPLSk*`, through `flightplan.fixbridge` | the words: plan data, worded |
| The leg being flown | `FPLACTLEG` (the engine's) | which slot is worded |
| The state | `FPLSTATE`; `FPLSUSPMAP` | DIRECT, OBS, the MAP suspend |
| The course past the MAP, an OBS course | `FPLCRS` | `STRAIGHT AHEAD 096°`, `OBS 091°` |
| A direct-to's fix | `WPNAME` | `DIRECT KTRI` |
| The turn a DF is being opened with | `FPLTURN` | `RIGHT TURN DIRECT BOYVA` on the active leg |
| A heading leg being flown, and its turn | `FPLPHASE` `HEADING`; `FPLTURN` | `RIGHT TURN HEADING 340°, THEN JOIN 094° TO BZM` (3.1.1) |
| A heading that will not meet its course | `FPLPHASE` `VECTORS` and `FPLMSG` | `HEADING 340° WILL NOT JOIN 094° TO BZM: MEETS IT PAST BZM` (3.1.1) |
| The route the engine loaded | `FPLLDSEQ` against `FPLSEQ` | blank while they differ |

- **The active DF's turn word is the engine's `FPLTURN`**, never the slot's
  coded turn: the engine does not fly the coded turn after a direct-to or a
  resume off vectors (fix-gateway AER-6294), and once the turn is done the
  leg is direct. With `FPLTURN` absent (an older gateway) the line says
  `DIRECT BOYVA`, the behaviour before the key, not the coded turn.
- **A DF still ahead is worded with its coded turn** (`FPLfTURN`), because
  the engine flies it when it sequences into it.
- The route is read again only when `FixBridge.route_key` moves (a commit,
  or the engine's answer to one), so the words always come from the slots on
  the bus now, never a copy kept from before a change.

## 3. The words

One grammar: `<course, or direct FIX> TO <what ends it>`. A course is
magnetic, three digits and a degree sign, north `360°`. Every altitude says
`FT`. A leg ending on an altitude ends on the number its packed `FPLfALT`
carries; a window (`B2900,4000`) ends on its floor, as the engine reads it
(fix-gateway `_parse_alt_constraint`). An altitude leg with no altitude
reads `--- FT`.

`RIGHT` and `LEFT` are spelled out in the long form and shortened to `R` and
`L` in the short form, used only when the long one does not fit (section 4).

### 3.1 One row per path terminator

Every path terminator the engine flies (fix-gateway `PT_SUPPORTED`) has a
row; `tests/flightplan/test_engine_enums.py` fails when the engine flies one
with no row. The words are `wording.WORDING`; a row changed there changes
here.

| PT | What it is | Long form | Short form |
|---|---|---|---|
| `IF` | initial fix | `TO ZUNAK` | the same |
| `TF` | track to a fix | `TO GVO` | the same |
| `CF` | course to a fix | `096° TO RW09` | the same |
| `DF` | direct to a fix | `DIRECT BOYVA`; with a turn, `RIGHT TURN DIRECT BOYVA` | `R TURN DIRECT BOYVA` |
| `CA` | course to an altitude | `096° TO 2000 FT` | the same |
| `FA` | course from a fix to an altitude | `270° FROM GVO TO 3000 FT` | the same |
| `VA` | heading to an altitude | `HDG 275° TO 1500 FT` | the same |
| `VM` | heading to a manual end | `HDG 180° TO VECTORS` | the same |
| `VI` | heading to intercept the next leg | `HDG 045° TO INTERCEPT` | the same |
| `FM` | course from a fix to a manual end | `330° FROM GVO TO VECTORS` | the same |
| `RF` | radius-to-fix arc | `LEFT ARC TO ZOBUM` | `L ARC TO ZOBUM` |
| `AF` | DME arc | `RIGHT DME ARC TO ZOBUM` | `R DME ARC TO ZOBUM` |
| `HM` | hold, ended by the pilot | `HOLD AT BOYVA, RIGHT TURNS` | `HOLD AT BOYVA, R TURNS` |
| `HF` | hold, one circuit (in lieu of a procedure turn) | `HOLD ONCE AT ZUNAK, LEFT TURNS` | `HOLD ONCE AT ZUNAK, L TURNS` |
| `HA` | hold to an altitude | `HOLD AT BOYVA TO 6000 FT, RIGHT TURNS` | `HOLD AT BOYVA TO 6000 FT, R TURNS` |
| `PI` | procedure turn | `PROC TURN AT ZUNAK, 096° OUTBOUND, THEN LEFT` | `PROC TURN ZUNAK, 096° OUT, THEN L` |

A path terminator with no row (a newer engine's) is named as coded, `FC LEG
TO GVO`, never worded as another leg. A slot with no ident reads `____`.

`HM` has no `TO <what ends it>`: nothing ends it but the pilot's exit. The
FPL page's `Exit hold` is that control.

### 3.1.1 A heading to join the next course (MISSHDG2)

In a missed approach segment a `VI` followed by a `CF` is one heading flown
until the course is met: the fix-gateway engine flies exactly that pair
(MISSHDG1, fix-gateway `doc/flight_guidance.md` 4.5.1). So the pair is
worded as one, with the join as what ends it, and the `CF` is not worded
again after it (in the missed summary, or as what comes next).

| When | Long form | Short form |
|---|---|---|
| Ahead, or on the summary: the `VI`'s coded turn | `RIGHT TURN HEADING 340°, THEN JOIN 094° TO BZM` | `R TURN HDG 340°, JOIN 094° TO BZM` |
| Flown (`FPLPHASE` `HEADING`), the turn to the heading owed the long way (`FPLTURN` `R`) | the same | the same |
| Flown, no turn owed (`FPLTURN` `""`) | `HEADING 340°, THEN JOIN 094° TO BZM` | `HDG 340°, JOIN 094° TO BZM` |
| Will not meet the course (`FPLPHASE` `VECTORS`, `FPLMSG` `HDG 340 NO INTERCEPT BZM: <why>`) | `HEADING 340° WILL NOT JOIN 094° TO BZM: <why>` | `HDG 340° NO JOIN 094° TO BZM: <why>` |
| Any other phase (an older gateway, a pilot SUSP) | `HEADING 340°, THEN JOIN 094° TO BZM` | `HDG 340°, JOIN 094° TO BZM` |

`<why>`, from the engine's reason: `PAST FIX` is `MEETS IT PAST BZM` (short
`PAST BZM`), `DIVERGING` is `NOT CLOSING`, `TOO WIDE` is `INTERCEPT TOO
WIDE` (`TOO WIDE`), `WRONG TURN` is `WRONG WAY TO JOIN` (`WRONG WAY`). A
reason this display does not know is shown as it came. An `FPLMSG` that
names another heading or another fix (a message left from an earlier leg) is
not read. While the heading is flown, what comes next is the leg after the
`CF`, with the missed approach altitude.

The engine writes `FPLTURN` on a heading leg only while the coded turn is
owed the long way: more than 150 deg the coded way round from the track
(fix-gateway `doc/flight_guidance.md` 4.5.1). So KHKY ILS 24's right turn
from 241 to 340, 99 deg and the short way, reads `RIGHT TURN` while the leg
is ahead and no turn word once it is flown (MISSHDG1's bench flight logged
`FPLTURN` `""` throughout), as an active DF names only the engine's turn.
KHSA ILS 18's left turn from 182 to 010, 172 deg, reads `LEFT TURN` until
the short way is the coded way.

An active `VA` the engine flies (`FPLPHASE` `HEADING`) takes `FPLTURN`'s
word the same way: `RIGHT TURN HDG 275° TO 1500 FT`. A `VM`, an `FM`, and a
`VI` outside a missed segment or before anything but a `CF` keep their rows
in 3.1: the engine gives them no guidance.

The words are Bill's to change (the backlog item); Design reviews them.

### 3.2 The line

| When | Leg (left) | What comes next (right) |
|---|---|---|
| No plan, `FPLSTATE` 0 | blank | blank |
| On a leg (`FPLSTATE` 1), enroute | the active slot's words | `then <the next slot's words>`; blank on the last slot |
| On the approach, before the MAP | the active slot's words | the missed approach in one line (3.3) |
| Suspended at the MAP (`FPLSTATE` 3, `FPLSUSPMAP` 1) | `STRAIGHT AHEAD <FPLCRS>` | the missed approach in one line |
| A pilot SUSP, or vectors (`FPLSTATE` 3 otherwise) | the active slot's words | as on a leg |
| On a heading to join the next course (3.1.1) | the heading and the join | `then <the leg after the CF's words>, <the missed approach altitude>` |
| Flying the missed | the active slot's words | `then <the next slot's words>, <the missed approach altitude>` |
| Direct-To (`FPLSTATE` 2) | `DIRECT <WPNAME>` | as for the target slot on a leg or on the approach; blank for a fix off the plan |
| GPS OBS (`FPLSTATE` 4) | `OBS <FPLCRS> TO <WPNAME>` | blank |

"On the approach" is the active slot lying in the approach segment of the
segment table; "flying the missed" is it lying in the missed segment. Both
are plan data. An approach with no missed segment shows the next leg.

### 3.3 The missed approach in one line

`MISSED:` and each missed leg's words, in order, joined by ` > `, then the
missed approach altitude:

```
MISSED: 096° TO 2000 FT > RIGHT TURN DIRECT BOYVA > HOLD, 4600 FT     (KTRI RNAV 09)
MISSED: 049° TO 1698 FT > DIRECT BUYBA > HOLD, 5200 FT                (KTRI RNAV 05)
```

- A hold at the fix the leg before it ends at is `HOLD` alone: the fix was
  just named.
- The missed approach altitude is the highest altitude coded in the missed
  segment (`going_missed_spike.md` option 2). It closes the line unless the
  last leg already ended on it.
- The chart's own words are the authority. The line is the coding, worded.

## 4. Fit

The text is 60 % of the line's height (times `font_percent`). The first of
these that fits is drawn:

1. the long form, made smaller if needed down to 70 % of that size;
2. the short form, the same way;
3. the short form at 70 %, with what comes next cut short by an ellipsis.

So `RIGHT` and `LEFT` are spelled out wherever they fit at a readable size.
The leg being flown is never cut: past every step its text alone is shrunk
to fit. `show_next` off draws the leg alone.

## 5. Quality

GOMISS1 hazard GM-1: the line must never show a leg or an end altitude the
engine is not flying.

- **It is built only from the slot the engine names** (`FPLACTLEG`) and the
  slots after it, read off the bus at each commit.
- **Old or bad greys it.** The line greys when any key or slot field its words
  came from is old or bad: `FPLSTATE`, `FPLACTLEG`, and as used `FPLSUSPMAP`,
  `FPLCRS`, `WPNAME`, `FPLTURN` (on an active DF, or a heading leg being
  flown), `FPLPHASE` (on a heading leg), `FPLMSG` (when its verdict is
  worded), and every field of each slot
  worded. A key it did not read (a slot behind the active one, `FPLCRS` on a
  `CA` leg) does not grey it.
- **Failed is a red `XXX`**: any of those keys failed, or `FPLCRS` not a finite
  number.
- **A refused commit blanks it.** While `FPLLDSEQ` differs from `FPLSEQ`, the
  slots on the bus are a route the engine refused, not the one it flies
  (PA8).
- **No flight plan keys:** blank, and the screen builds.

Tests: `tests/instruments/leg_line/test_wording.py` (a test per path
terminator, the line at the GOMISS1 moments) and `test_leg_line.py` (a
changed slot table changes the line, a refused commit, each flag, the fit).

## 6. Options

| Option | Default | What it does |
|---|---|---|
| `show_next` | on | What comes next, or the missed approach on an approach |
| `active_color` | `#ff00ff` | The leg being flown |
| `text_color` | `#ffffff` | What comes next |

And the common `font_family` and `font_percent`.

## 7. Not covered

- The words are the box's coding, not the chart: a missed coded differently
  from the chart's text reads as coded. The chart is the authority.
- A VS-flown climb's rate (GM-14's suggested go-around rate) is not on the
  line.
- No oracle covers the line's words.
