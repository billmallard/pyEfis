# Flight plan widget

Status: ACTIVE (FP5c, 2026-10-05) — touch, physical keyboard and encoder.
All five pages (FPL, Entry, Direct To, Catalog, WPT Info), the
physical-keyboard input path and the encoder path are live. Full plan:
`makerplane/briefs/flight_plan_plan.md` section 3.4-3.5; tracking epic
pyEfis#181; the data layer is pyEfis#183 (AER-804), FP5a is pyEfis#185
(AER-805), FP5b is pyEfis#187 (AER-807), FP5c is pyEfis#188 (AER-810).

## Data layer (`src/pyefis/flightplan/`)

Qt-free (no `PyQt6` import anywhere in the package — the instrument (FP5a)
and the map layer (FP6) wrap these plain-Python classes in Qt signals
themselves). Every DB-backed object is construct-never-raises with
`.available`/`.ready` reporting the actual state.

- **`geo.py`** (FP3, extended FP4) — spherical-earth bearing, distance,
  cross-track and along-track distance (`R = 3440.065` nm). Matches the
  formulas fix-gateway's `flightplan` engine (FP2) uses, asserted against the
  same reference-fixture table in both repos so the two implementations
  cannot drift apart.
- **`waypoints.py`** (FP3) — `WaypointIndex`: in-memory identifier index over
  the on-device `airports.sqlite`/`navaids.sqlite` packs, FastFind (`prefix`),
  `nearest`, plus `UserWaypointStore` and `RecentList`. Each `Waypoint`
  carries `region` (the NASR state, else the country) and `icao_region`
  (fixes only) from packs built since FPA5; `lookup(ident, region=)`
  narrows by either. `RecentList` stores each pick's type and position, so
  `recent_waypoints()` returns that place, not the first of its ident.
- **`airways.py`** (PA2, procedures epic) — `AirwayGraph`: lookup + expansion
  over the `procedures` pack's `airways`/`airway_legs` tables. `expand()`
  emits `type="fix"` legs, each carrying the MEA of the airway leg that ends
  at it as its packed altitude constraint (`"+7000"`); `cycle(ident)` reports
  the AIRAC cycle an airway was built from.
- **`procedures.py`** (PA5, procedures epic) — `ProcedureIndex`: lookup over
  the same pack's `procedures`/`transitions`/`legs` tables (departures,
  arrivals, approaches) by airport/kind/runway/transition. Query-only — it
  does not assemble a transition into a flyable leg sequence (PA7/PA9, needs
  the PA3 leg model) and does not enforce the whole-procedure-rejection
  guardrail (the engine, PA4). Wired into this widget via the
  `procedures_db_path` option and `_ensure_procedure_index()`, lazily, the
  same pattern as `nasr_db_path`/`navaid_db_path` -> `_ensure_waypoint_index`
  — PA7's PROC page is the first real consumer.
- **`plates.py`** (PA12, procedures epic) — `PlateIndex`: the FAA d-TPP
  charts in one or more `plates` packs (makerplane-data PA11,
  `docs/plates.md`), by airport, and `plate_for_approach()`, which finds the
  one chart for a CIFP approach by comparing names (type letter, runway,
  suffix, circling letter; a plain chart beats a `CAT`/`COPTER`/`HI-`/
  `CONVERGING` one). Nothing in the d-TPP catalog links a chart to its CIFP
  procedure. Over cycle 2611 it finds exactly one chart for 8,293 of the
  8,297 CIFP approaches at airports with charts; for the other four it
  answers None and the page shows the list. It never reads `plate_georef`.
- **`proc_load.py`** (PA7, procedures epic) — turns a `ProcedureIndex`
  selection into route segments and places them in a plan. `assemble()`
  returns one `departure`/`arrival` segment, or an `approach` segment and its
  `missed` segment. Every leg keeps its path terminator (guardrail 1: an `FC`
  reaches the engine, which refuses the route whole); IAF/FAF/MAP/MAHP come
  from the pack's flags as roles and every slot gets `0x20` (from a coded
  procedure). A leg with no fix (`CA`, `VA`) gets an empty ident and a point
  2 nm along its course from the fix before it; a time-coded hold becomes a
  distance at `hold_speed_kt`, because the bus carries no leg time; an `RF`
  centre and radius come from the pack, an `AF` centre from its navaid, and a
  value the data lacks is left empty for the engine to refuse. `insert()`
  places the block in the guide's order (departure after the departure
  airport, arrival before the approach, approach before a trailing
  destination airport) and replaces the loaded one of that kind. Where it
  meets the route at the same fix, the fix is kept once: a plain waypoint
  there is dropped, a procedure's leading `IF` is merged into the procedure
  before it (and `remove()` puts it back). Two slots at one fix are a
  zero-length leg, which the engine flies as course 000 until it sequences.
- **`model.py`** (FP4, RS2) — `Waypoint`, `Segment` and `FlightPlan`, the
  editor's working copy of a route. A route is an ordered list of segments
  (RS2, billmallard/pyEfis#305, route segments brief section 4): a plain
  waypoint is a one-leg `waypoint` segment, an airway is one `airway`
  segment holding every fix from its entry to its exit inclusive, and the
  procedure kinds (`departure`/`arrival`/`approach`/`missed`) are reserved for
  PA7. A segment's `entry`/`exit` are its first and last legs, so they can
  never disagree with them. `waypoints` is the derived flat view (a tuple;
  every pre-RS2 reader keeps working). Each `Waypoint` carries the PA3 leg
  fields (`pt`, coded `crs`, `dst`, packed `alt` constraint, `spd`, non-role
  `flags`, arc centre, `turn`). Edits mutate in place (the editor commits
  every edit immediately, per section 3.4): `insert_before`/`insert_after`/
  `remove` on flat indices (landing inside an airway cuts it in two; a
  remnant too short to be an airway becomes a plain waypoint — no leg is ever
  orphaned), and the segment operations `insert_airway`, `remove_segment`
  (an airway leaves its entry fix behind — the undo of `insert_airway`),
  `change_exit`, `change_entry` and `split_at`. `invert(graph)` returns a new
  plan: segments and legs reversed, roles cleared, each airway's entry and
  exit swapped with the one-way direction check re-run — a reversal across a
  one-way leg, or any airway with no pack to check it against, is refused
  with the reason; a procedure segment comes back as plain waypoints.
  `set_role()` (at most one FAF and one MAP, the MAP must follow the FAF),
  `approach()`, `leg(i)`/`cumulative(i)`/`total_nm` (the FPL page's
  DTK/DIS/CUM columns), and `to_json()`/`from_json()` for the `"mp-route/2"`
  schema (segments, each airway with its AIRAC cycle), preserving any field
  neither this version nor the schema currently knows about. `"mp-route/1"`
  (Appendix B of the brief) still loads, as plain waypoints, and is
  rewritten as v2 on the next save.
- **`catalog.py`** (FP4) — `Catalog(dir)` over
  `<userdir>/routes/<slug>.json` (atomic tmp-file + `os.replace` writes):
  `list`/`load`/`save`/`delete`/`copy`/`invert`. Slugs beginning `managed_`
  are reserved for configurator-delivered routes (FP9) and are read-only on
  the device. `invert()` returns the inverted plan without persisting it —
  "the stored plan is unchanged" (GNX guide 3-36); `copy()` is the catalog
  write that duplicates a stored route under a new name. `load(slug, graph)`
  re-expands every airway whose stored cycle differs from the installed
  pack's: a changed fix list is applied and reported in `plan.notices`
  ("V27 changed since this plan was saved (...)"), and an airway the new data
  can no longer expand keeps its stored fixes with a notice. The plan always
  loads (route segments brief guardrail 3); the FPL page shows the notices.
- **`fixbridge.py`** (FP4, RS2) — `FixBridge(fix_module)` wraps
  `pyavtools.fix`: `publish(plan)` writes every slot field (`ID`/`LAT`/`LON`/
  `TYPE`/`PT`/`CRS`/`DST`/`ALT`/`SPD`/`SGI`/`FLAGS`/`CTRLAT`/`CTRLON`/`TURN`)
  and the RS1 segment table (`FPLS<k>KIND`/`ID`/`ENT`/`EXT`/`FIRST`/`LAST`),
  blanking whatever a shorter previous plan left behind, then
  `FPLSEGCNT`/`FPLCOUNT`/`FPLNAME`/`FPLDBCYC`, then `FPLSEQ` last.
  `FPLfCRS` is magnetic: a leg with no coded course gets the great-circle
  course into its fix plus the current `MAGVAR` (MAG = TRUE + VAR, the
  engine's own conversion). A coded course keeps the charted number, and
  `FPLfCRSVAR` carries the variation it was charted in (CRSVAR3): the
  loader takes it from the pack, the leg's recommended navaid's
  declination or else the airport's, and writes `""` on a pilot leg or
  from an older pack. It is probed: a gateway without it is neither written
  nor read, and the engine uses the live `MAGVAR` as before. `FPLDBCYC` carries the airways' AIRAC cycle so a
  reader gets it back. `read_plan()` rebuilds a `FlightPlan`, segments and
  all, from the bus alone; a table that does not describe the slots (which
  the engine would reject anyway) reads as plain waypoints with a log line.
  Also `stage_direct_to(wp)`, `command(verb, arg, on_ack)` (writes `FPLCMD`,
  delivers the `FPLCMDACK`/`FPLMSG` answer to a plain callback), and
  `read_route()`/`read_engine()` plus `add_listener()` for the bus-driven
  read-back (fires on `FPLSEQ` or any engine-output change). `available` is
  False — every method a no-op — if the gateway does not define the route
  block, including the RS1 segment table (fix-gateway#40).
  `route_key_specs()` lists every key it writes, for test doubles.

## FIX keys

See the *Flight plan* section of
[FIX-Database-Keys](wiki/FIX-Database-Keys.md) for the key table; the
authoritative registry (types, ranges, CAN-FIX IDs) lives in fix-gateway.

## The `flight_plan` instrument (FP5a/b)

`type: flight_plan`, category `navigation`. An app-like instrument (the
`checklist` precedent, [checklist_widget.md](checklist_widget.md)): a working
copy of a `flightplan.model.FlightPlan` that commits through
`flightplan.fixbridge.FixBridge.publish` after every edit, then re-reads the
bus (`FixBridge.read_plan()`/`read_engine()`) so a second display agrees —
the bus is the truth, segments included (RS2).
When `FixBridge.available` is False (the gateway does not define the FP1
keys), the instrument annunciates `FPL: GATEWAY KEYS MISSING` and the pages
render read-only — it never raises.

**A route the engine refused is never listed as the plan** (G61, pyEfis #380).
The engine can refuse a commit (an unsupported leg, incomplete Tier-2 data, a
bad segment table). When it does, the refused route stays in the slots, the
engine keeps flying the route it had, `FPLLDSEQ` keeps that route's `FPLSEQ`,
and the reason goes to `FPLMSG`. The page takes the slots as the plan only
when `FPLLDSEQ` equals `FPLSEQ`. While a commit is still unanswered, the page
stays as it is, so the pilot's own edit does not flicker on every keystroke. An
`FPLMSG` write, or `commit_answer_ms` (2 s) with no answer at all, marks the
commit refused. The page then shows the last plan it saw loaded (an empty list
if it has seen none this session) and a red strip above the soft keys:
`EDIT REFUSED: <reason>`, or `NO ENGINE ANSWER` if nothing came back.
The reason is the engine's `FPLMSG` code in plain words, naming the waypoint
the code names (G61a, `pyefis/flightplan/refusal.py`): `BADTURN RF RFFIX` reads
`ARC AT RFFIX: NO TURN DIRECTION`, `UNSUPP FC GVO` reads
`CAN'T FLY FC LEG AT GVO`, and a segment-table code reads
`ROUTE TABLE ERROR AT V27 (ENTRY FIX)`. A code the display has no words for
(an engine newer than the display) shows as it came. The moving map's
`REJECTED:` toast for a refused command uses the same words.
`tests/flightplan/test_refusal.py` reads the engine's source (CI checks out
fix-gateway `dev`) and fails when the engine can publish a code with no words.
**Edit draft** puts the refused route back on the page as a draft
(`DRAFT - NOT LOADED: <reason>`, no active-leg colour). Its edits commit as
usual, a refusal of one keeps the pilot in the draft, and **Flown plan** goes
back to the flown plan. The first commit the engine loads clears the strip and
the draft. A gateway without `FPLLDSEQ` keeps the behaviour from before the key.
An `FPLMSG` that answers a command (a refused DTO) can land while a commit is
pending, and it then flags that commit until `FPLLDSEQ` arrives.

**A plan from an EFB is offered, never taken by itself** (EFB4b, AER-6706).
fix-gateway's `fpl_exchange` plugin writes a `.fpl` uploaded from ForeFlight to
the pending-import block, `FPLIMP*` (fix-gateway `doc/flightplan_keys.md`,
"Pending import"); it never touches the route block. While a plan is pending
(`FPLIMPSEQ > 0` and `FPLIMPDONE` differs from it) a cyan strip above the soft
keys reads `PLAN FROM EFB: <name>` and the waypoint count, with **Review**.
Review opens a sheet listing every fix (type icon, ident, leg distance into it,
running total) under the note `ALTITUDES AND SPEEDS DID NOT COME ACROSS`, with
**Accept**, **Reject** and **Later**. Accept makes it the route the way a
catalog Activate does: a plan of TF legs, one waypoint segment per fix, source
`efb`, committed through `FixBridge.publish`, so the engine can refuse it like
any edit (the refused route then becomes the draft, as above). Reject leaves
the route alone. Either way the page then writes `FPLIMPDONE = FPLIMPSEQ`,
which clears the offer on every display. Later, or a tap off the sheet, closes
it and keeps the offer. A newer upload replaces the offer and closes an open
sheet. Accept re-reads the import first and refuses with `PLAN CHANGED -
REVIEW AGAIN` if any point differs from what the sheet showed: the plugin
overwrites the points before it bumps `FPLIMPSEQ`. A Garmin identifier can run
to 12 characters and a route slot holds 6 (`FPLfID`). Only a user waypoint is
that long, and it is placed by its position, so it loads cut to 6 with the
whole identifier kept as the waypoint's name; the sheet shows both
(`BIGBEA (BIGBEAR12)`). A gateway without the import block offers nothing
(`FixBridge.staging`). On a read-only page (a demo kiosk) the strip shows but
cannot be answered.

**Accept is source-neutral** (PROV0, AER-6749). `FPLIMP*` is one *staging
block*: points `<prefix>1..100 ID/LAT/LON/TYPE`, then `COUNT` and `NAME`, then
`SEQ` last, with `DONE` the editor's answer. `fixbridge.StagingBlock` names
one, `fixbridge.STAGING_BLOCKS` lists those the bridge reads, and
`read_staged`, `answer_staged` and `staged_to_plan` work on any of them. A
further block of the same shape (FPLX6 plans `XFPL*` for X-Plane's plan) is
one more `StagingBlock`, one more name on the `# writes:` comment in
`answer_staged`, and a register line in fix-gateway. Only the prompt text
says where a plan came from (`STAGING_PROMPTS` in the page; `FPLIMP` reads
"PLAN FROM EFB", since the block carries no origin key). A block with no
entry there reads "PLAN RECEIVED". The page's offer is a plan, a title, a
note, a `valid` check and an `answer` callback, so a pasted route (RTE2) can
use the same sheet with no bus block. A staged plan never displaces an
offer the pilot made on the page; it waits, and is offered once that one is
answered.

**A route string is offered the same way** (RTE1b, AER-6785). Menu **Route**
opens the text modal (`ENTER ROUTE`, keypad plus SPACE and `.`; a USB
keyboard types spaces and pastes with Ctrl+V, a paste joining what is typed
as more tokens). **ENT** runs `route_string.expand` with the page's own
WaypointIndex, AirwayGraph and ProcedureIndex, `MAGVAR` from the bus and
`_resolve_navaid`, as `_proc_assemble` passes them. A `RunwayNeededError`
opens a chooser of its `choices` (`<airport> <procedure> RUNWAY`) and expands
again with the pick. Each ident in `RouteStringError.ambiguous` opens the
existing DUPLICATE FOUND chooser over the FPL page, one at a time; the pick
is held for that ident (`_PickedIndex`) and the route expands again. A pick
that does not settle an ident (one that is also an airway) is not asked
again. Any other refusal, or a cancel from either chooser, reopens the modal
with the text kept and the reason under it. The expanded plan is offered as
a page offer (not staged): the sheet opens on it at once, titled
`ROUTE: <name>` with the note `ALTITUDES AND SPEEDS ARE NOT IN A ROUTE`.
Accept commits it through `FixBridge.publish` with its airway and procedure
segments; Reject drops it. No FIX key is added.

### Pages

- **FPL** (default) — header: route name, `FPLREMDIS`/`FPLREMETE`, a state
  badge (LEG/DIRECT/SUSP from `FPLSTATE`; MAP for the SUSP while
  `FPLSUSPMAP` is 1, GOMISS2), approach state
  (APR ARM/LNAV/MISSED from `FPLAPR`) and `LOI` (`FPLINTEG` false). List: type
  a column-header strip (WPT / SEGMENT and the column names), then per row a
  type icon, ident (+ role abbreviation IAF/FAF/MAP/MAHP when set) and the
  `columns` option's data columns. DTK and DIS are the leg **into** the row's
  fix -- the leg you fly to reach it -- and DTK is **magnetic** (great-circle
  course + `MAGVAR`, or the coded course), the same number the bridge
  publishes as that slot's `FPLfCRS` and the engine flies as `FPLCRS`
  (on a coded course charted in another variation, `FPLCRS` reads that
  course plus the live-minus-charted difference, fix-gateway CRSVAR2); the
  first fix has none. CUM is the distance from the first fix (all from
  `flightplan.geo`; ETE from `WPETE` on the active row only; ETA not yet
  computed). RS3 changed DTK/DIS from the leg leaving the fix, in true. The TO row
  (`FPLACTLEG`) is `active_color`, earlier rows `past_color`, later rows
  `future_color`. Tapping a row opens a menu: Insert Before, Insert After,
  **Load Airway** (PA6, AER-1605 — see below), Activate Leg (`ACT k`;
  when the leg's from-fix is more than `ACT_CONFIRM_NM`, 500 nm, from a
  valid `LAT`/`LONG` it first asks `FROM <fix> <n> NM / ACTIVATE LEG?`,
  and No or a tap off the box sends nothing -- FPACT1, AER-5801; the same
  applies to Show Fixes and a segment's Activate (to entry); a refused
  `ACT` from any of them toasts the engine's reason in plain words, e.g.
  `ACT N/A TURNED` reads `ALREADY TURNED TOWARD FIX: USE DIRECT-TO`, else
  `LEG NOT ACTIVATED` -- G97, AER-6536),
  Direct To (stages + `DTO k`), **Hold...** (HOLDFIX1, AER-6210: a hold
  editor in clearance form -- side of the fix, radial or inbound course
  defaulting to the course of the leg into the fix, turns R by default, leg
  in minutes (1.0 at or below 14,000 ft `ALT`, 1.5 above, AIM 5-3-8) or nm.
  Minutes become `FPLfDST` at `hold_speed_kt` with `hold.minutes_to_nm`,
  the conversion `proc_load` uses for `T010`. Insert puts an `HM` slot at
  the same fix right after it, magnetic `FPLfCRS`, in the fix's own segment
  (`FlightPlan.insert_hold`); a plain fix gets a waypoint row of its own.
  Offered only where `hold.can_hold_at` says so. **As published** (HOLDFIX3,
  AER-6328): when `navaid_db_path`'s `holds` table has holds at the fix (same
  ident, within 0.5 nm), a PUBLISHED row under the title fills side, inbound
  course, turns and leg from one; with several it lists them, enroute and
  arrival first, eight to a page. NASR publishes no leg time, so a timed hold
  gets the AIM time for `ALT` and the leg is marked STD TIME in amber until
  the pilot types a time. The fields go through the same checks as a typed
  clearance, so a published hold whose side contradicts its inbound course is
  refused. **EFC** (BRF22, pyEfis #803): an optional expect-further-clearance
  time, UTC `HHMM` (`hold.parse_efc`), put on the day nearest now
  (`hold.efc_datetime`) and kept with the inserted slot in page state
  (`_hold_efcs`); the engine is not told and no FIX key carries it. While
  `FPLPHASE` is HOLD on that `HM` slot a neutral strip above the soft keys
  shows `EFC 1530Z` and `12:34 LEFT` / `PASSED 2:10`
  (`hold.efc_remaining_text`), repainted each second; no alert at the EFC.
  Remove Hold, or a new hold at the fix without an EFC, drops it), WPT Info (full detail, see below), Set Role
  (None/IAF/FAF/MAP/MAHP — refused with a message on a second FAF/MAP or a
  MAP before the FAF), Remove. Footer: Add Waypoint (Entry page, append),
  Direct To (the DTO page), PROC (the PROC page, PA7), Catalog (the Catalog
  page), Menu (Route (RTE1b, above), Invert, Store,
  Clear, Hold at PPOS (HOLDFIX2, AER-6322: the Hold... editor on a user
  waypoint `PPOS` at the aircraft, inbound on the present track, `TRACKM`
  or else `TRACK` + `MAGVAR`; no valid LAT/LONG is refused with NO GPS
  POSITION. The fix is taken where the aircraft is when Insert is pressed.
  `PPOS` and its `HM` go in front of the active leg's TO fix
  (`hold.ppos_insert_index`: after the slot when a hold is being flown, at
  the start with nothing active), and `ACT` for the hold slot is sent only
  once `FPLLDSEQ` shows the engine loaded that route with the pair in
  place, so a refused commit activates nothing. `PPOS` lives in the plan
  only; the user waypoint file is not written), Suspend/Resume ("Exit hold", sending RESUME, while `FPLPHASE` is
  HOLD on an `HM` slot), CDI Scale 0.3/1.0/2.0/AUTO, Delete — Clear and
  Delete both confirm and both reset the working plan; a distinct "Delete"
  semantic can be added if the guide's usage turns out to need one).
  An accepted commit that drops the active leg (fix-gateway HOLDFIX0
  writes `ACTIVE LEG REMOVED`, `CHANGED` or `AMBIGUOUS` on `FPLMSG` after
  `FPLLDSEQ`) is toasted in plain words, e.g. `ACTIVE WAYPOINT REMOVED: NO
  LEG ACTIVE`, once `FPLLDSEQ` equals `FPLSEQ` (G97, AER-6536).
  Result and error messages (STORED, NO AIRWAYS AT x, ROUTE FULL, ...) show
  as a toast that clears itself after `TOAST_MS` (4 s; each new message
  restarts it) or on the next tap anywhere on the page (pyEfis #323). On the
  FPL page the toast is a yellow strip directly above the soft keys, and
  above the MAP and EDIT REFUSED strips when they are up. It covers
  the bottom of the list while it shows and never touches the header. A tap
  on the strip only dismisses it, so the row under it is not selected. Text
  too long for two lines steps down in size to fit (AER-6156).
  Suspended at the MAP (`FPLSTATE` SUSP and `FPLSUSPMAP` 1, G49), an amber
  strip above the soft keys carries the Fly the missed button. Its words
  (GOMISS2, `docs/going_missed_spike.md` section 5) say what the airplane
  does, `MAP: STRAIGHT AHEAD <FPLCRS>` (no course while `FPLCRS` is not
  current), over what the button does first, `Fly the missed: right turn
  to / left turn to / straight to <fix>`: the first missed leg that ends at
  a named fix, and the first turn coded up to it, read from the flown plan's
  slots (the `missed` segment, or the slots after the MAP on a gateway
  without segments). Each line steps down in size to fit its half of the
  strip.
  Fly the missed also sets ALT SEL (GOMISS5, option 2 of the study;
  `pyefis.flightplan.missed_altsel`). The page writes `ALTSEL` to the
  highest altitude coded in the missed approach (4600 at KTRI RNAV 09, not
  the 2000 that ends the climb leg) once the engine takes the RESUME, and
  says so with its source: `ALT SEL 4600: the missed approach altitude at
  BOYVA`. While the press would set it, the strip's second line reads
  `Fly the missed: right turn, ALT SEL 4600` (`left turn`, `straight
  ahead`). It sets nothing, and says why, when:
  - the vertical mode is a descent (GM-11): `APVERT` VS with `VSSEL` below
    0, or GS, GP or VNAV; IAS, PIT or an unreadable mode unless `VS` is a
    climb of 100 fpm or more; no mode at all (hand-flown) below -100 fpm.
    ALT and LVL never are. `Descending: ALT SEL left at 2120`, or `Not
    climbing: ...`;
  - ALT SEL is more than 50 ft above `ALT` (GM-4): the pilot has set the
    climb. `ALT SEL left at 5000: above the airplane`;
  - `ALT`, or for a mode judged by the airplane `VS`, cannot be read.
  Never before the MAP: the pilot's own SUSP offers Resume, which sets
  nothing. A refused RESUME sets nothing. With no `ALTSEL` on the bus the
  strip and the press are as before. The FPL page is an `ALTSEL` writer in
  fix-gateway's `writers.yaml`, with the altimeter. Hazard rows: FHA NAV-12,
  NAV-13.
- **Scrolling the list** (PA15, AER-2087) — rows keep their physical height
  (`row_height_mm`) however long the route; a route taller than the pane
  scrolls under a finger instead of shrinking every row. A press on the list
  is not a tap until the finger lifts: if it moves 3 mm (`DRAG_THRESHOLD_MM`,
  sideways included) it becomes a drag and the row it started on is NOT
  selected. Lifting while still moving flings the list (speed from the last
  0.1 s, exponential decay, capped), clamped at both ends; a press during a
  fling only stops it. A mouse wheel scrolls one row per notch. A thin bar
  down the right edge shows where the visible rows sit, only when the list
  overflows. When the active leg changes the list scrolls to show it with its
  FROM row above, unless the pilot scrolled in the last 20 s
  (`SCROLL_HOLD_S`), in which case it waits for the hold to run out. Soft
  keys, menus and every other tap target still fire on press. Rows scrolled
  out of view keep their place in the encoder ring, and turning the knob onto
  one scrolls it into view.
- **Load Airway** (PA6, AER-1605, brief section 3.5) — offers every airway
  through the tapped fix (`AirwayGraph.airways_through_fix`, PA2), then an
  exit fix from that airway's ordered points, each annotated with its
  published MEA/ceiling when the pack carries one; `FlightPlan.insert_airway`
  makes the tapped fix and the expansion one `airway` segment (RS2). An
  `AirwayError` (unknown airway, a fix not on
  it, a one-way violation) or a route already too close to `MAX_WAYPOINTS`
  for the whole segment leaves the plan untouched and shows the reason —
  never a partial airway. The airway is on the bus as a segment-table row, so
  it survives a pyEfis restart, shows on a second display, inverts (Menu >
  Invert re-runs the one-way check, and refuses with the reason) and
  stores/loads. Before RS2 it was a display-only tag re-attached after every
  read-back by guessing, which lost it in all four cases. A fix that ends a
  departure or an airway has no plain row, so their segment menus offer
  **Load Airway at <exit>** instead (G87, pyEfis #474): the new airway
  starts at the fix after it, and the exit fix keeps its one slot. Entering
  that fix again as a waypoint, the only way before, put it in two slots.
  Any waypoint that is the fix already on either side of where it would go
  (same ident, within `model.SAME_FIX_NM`) is now refused with "x IS
  ALREADY THE PREVIOUS FIX" or "... NEXT FIX".
- **Airway segment rows** (RS3, AER-3792, `route_segments_plan.md` section 6)
  -- the entry fix stays its own row; every leg inside the airway is ONE
  two-line segment row: a route glyph, the ident in bold with
  "entry → exit", and beneath it "N fixes  MEA m" (N counts the entry; m is
  the highest leg minimum). DTK is blank (an airway changes course), DIS is
  the airway's own length and CUM runs to its exit. While the active leg is
  inside the airway, its working rows nest under it, indented one icon
  column on a grey tree line: the FROM fix (`past_color`, "(from)"; none
  when the active fix is the plan's first slot, which is flown from the
  aircraft), the active TO fix and the next fix; the fixes still ahead fold into
  "+ N more ▸", which opens Show Fixes. Fixes already passed before FROM are
  not repeated. Tapping the segment row opens the **segment menu**: Change
  Exit / Change Entry (the airway's other fixes through the same picker as
  Load Airway; `FlightPlan.change_exit`/`change_entry` re-expand the same
  segment), Show Fixes, Load Airway at <exit> (chains the next airway),
  Activate to <entry> (`ACT` on the entry slot) and
  Remove Airway (`remove_segment`, which leaves the entry fix). **Show
  Fixes** is a read-only sheet of every fix with the magnetic course,
  distance and MEA of the leg into it; tapping a fix (there, or a nested
  working row) offers Direct To, Activate Leg, Hold... and WPT Info for that one fix, and
  Remove Hold on a hold the pilot built (`FlightPlan.remove_hold`, which
  leaves the segment whole). Every hold slot inside a segment reads
  `<fix> HOLD` in these rows, the sheet, the menu title and the Direct-To
  page's FPL tab (`_fix_label`), a coded `HF`/`HM`/`HA` included: a course
  reversal merged into an approach's first fix is otherwise a plain fix
  that the engine will not sequence past.
  **Course reversal** (NOPT1, pyEfis #1055): while the active slot is a
  procedure's `HF` or `PI` (`FLAG_FROM_PROCEDURE`), flown in LEG or DIRECT
  and before its circuit begins (`FPLPHASE` `HOLD` / `PTURN`), a banner in
  the MAP banner's strip and colours reads `COURSE REVERSAL AT <fix>` with
  **Fly the Course Reversal** and **Cleared Straight In** (both reached by
  the encoder). No answer flies it, so nothing is suspended. Fly is
  remembered on the page for that slot (`_reversal_flown`) and touches no
  key. Straight in (`hold.straight_in`) re-codes the slot as the plain fix
  (`TF`; course, leg length and turn cleared; role and flags kept) and
  commits; the engine keeps the leg or direct-to into the fix across that
  commit while the circuit has not begun (fix-gateway, NOPT1). The
  segment-fix menu offers Cleared Straight In on such a slot that is not
  behind the aircraft, until its circuit begins. The missed approach `HM`
  and a pilot hold are not asked about.
  Renders: `docs/images/rs3_fpl_segments/` (`tools/render_fpl_segments.py`).
- **Procedure segment rows** (PA7) -- a loaded departure, arrival, approach
  and missed approach are each one segment row, the same two-line row as an
  airway, except that the block's first fix is inside it (there is no plain
  entry row: the leg into that fix is the procedure's). Line 1 is the name
  (`ILS07.VECTORS`, `FLOUT5.RW07.VTU`), line 2 the kind and
  "first → last", across the row. A leg with no fix is named by what ends
  it (`075° TO +700`, `HDG 255°`). The active leg opens the block into
  working rows exactly as in an airway. The segment menu offers Show Fixes
  (course, distance and the coded altitude constraint into each leg),
  Load Airway at <last fix> (a departure only), Activate to the first fix,
  Select <kind> (the PROC page for that kind) and
  Remove <kind>; the approach and its missed approach go together. A leg with
  no fix offers only Activate Leg in its one-fix menu.
- **PROC** (PA7, billmallard/pyEfis#238; guide pp. 3-64 to 3-75) -- tabs
  Departure / Arrival / Approach, then one key per field showing the choice,
  or underscores until it is made: Airport (opens the Entry page filtered to
  airports, Nearest tab; picking one comes back here), the procedure, and
  Runway and Transition in the order the issue gives: departure -> runway ->
  transition, arrival -> transition -> runway, approach -> transition
  (including `VECTORS`, the final alone). A single choice is taken without
  asking. With a procedure of the tab's kind loaded, the page opens on it
  (PROCSEL1, billmallard/pyEfis#1160; `_loaded_selection`): the row is the
  segment's coded `pid` wherever the pack codes it
  (`ProcedureIndex.fixes_by_ident`), or by display name at the plan's
  airports when `pid` is empty; several matches go to the row whose legs name
  most of the segment's fixes, and a row naming none is not taken. The
  transition and runway are the segment's `trn`/`rwy`, else read from its
  name (`ILS07.VECTORS`, `FLOUT5.RW25` -> `NONE`); anything the pack cannot
  match is left blank. `_loaded_approach` (Charts) uses the same match.
  Otherwise the airport offered is the plan's first waypoint for a departure
  and its last airport for an arrival or approach, else the nearest airport.
  Below the keys: what is loaded of this kind, a refusal or the page's
  message, and a preview of every leg the selection loads (ident, role, path
  terminator, constraint; the missed approach in cyan). Footer: **Load**
  (replaces a loaded procedure of the kind, then opens the FPL page, as the
  guide does) and **Remove** (the whole block). The page refuses what it
  cannot assemble with the reason (`SELECT RUNWAY`, `CLEAR THE FAF/MAP ON
  RZS BEFORE LOADING AN APPROACH`, `ROUTE FULL`); a procedure the engine
  refuses is reported from `FPLMSG` by the FPL page's refusal strip (G61),
  and the PROC page shows the same line. Expired data is never refused here
  (guardrail 3); annunciating it is PA9's.
- **Entry** (Add/Insert) — an ident field with FastFind: typed characters
  white, the predicted suffix (nearest match by distance from a mode-dependent
  reference point — the aircraft when appending to an empty plan, the last
  waypoint when appending, the midpoint of the neighbours when inserting)
  cyan; "NO MATCHES"/"DUPLICATE FOUND" annunciations; a top-5 suggestion
  strip; tabs Recent/Nearest/FPL/User with a type filter
  (All/Apt/VOR/NDB/Fix/User) — the User tab has a "+ CREATE USER WAYPOINT"
  row (below) above its list; an on-screen keypad (A-Z, 0-9, Backspace,
  Clear, Enter — the `keypad` option, default true).
- **Direct To (DTO)** (FP5b, brief 3.5 item 3) — tabs **Waypoint** (the same
  ident field/suggestion-strip/keypad as Entry, bound in direct-to mode),
  **FPL** (the active plan's waypoints), **NRST APT** (`WaypointIndex.nearest`
  filtered to airports — nearest first within 200 nm, up to 25, with bearing,
  distance and longest runway). Tapping a row in FPL/NRST APT selects it as
  the pending target (highlighted cyan); typing an ident on the Waypoint tab
  and pressing Enter activates immediately. The footer button reads
  **Activate** (stages `DTO*` then issues `DTO <k>` for an FPL-tab target,
  plain `DTO` otherwise) or **Remove** (issues `DTOX`) whenever a direct-to is
  already active (`FPLSTATE` = DIRECT) — this takes priority over whatever
  tab/target is showing. Either action returns to the FPL page.
- **Catalog** (FP5b, brief 3.5 item 4) — `Catalog.list()`, nearest-modified
  first, each row showing name, distance to the route's first waypoint from
  present position (cached per slug/mtime), waypoint count and comment; a
  lock glyph marks `managed_` (configurator-owned) routes. Tapping a row opens
  Activate / Invert & Activate / Edit / Copy / Delete (Edit and Delete are
  omitted for `managed_` rows — refused per `catalog.py`); Activate and Invert
  & Activate confirm first when the working plan has unsaved edits
  (`_plan_dirty` and non-empty). Edit loads the stored route into the working
  copy **without** publishing it to the bus — Store (FPL page Menu) writes it
  back; nothing else touches the live route until the next edit commits.
  Copy prompts for a new name via the generic modal keypad and writes a new
  slug, leaving the original untouched — including for `managed_` sources,
  since only the write side is refused. Footer: New (clears the working plan,
  same unsaved-edit confirm) and Delete All (confirms once, skips and reports
  any `managed_` entries).
- **WPT Info** (FP5b, brief 3.5 item 5) — resolves the tapped waypoint through
  `WaypointIndex.lookup` for the richer record (elevation, frequency) when one
  exists; shows ident/type, name, lat/lon as DD MM.MM, elevation/frequency
  where known, and bearing/distance from present position, refreshed at 1 Hz
  by a `QTimer` while the page is open. User waypoints (`type == "user"`) get
  Edit (comment, lat, lon via the generic modal — ident rename is not
  supported, `UserWaypointStore.edit` has no id parameter) and Delete, refused
  with the guide's message while the ident is in the active plan
  (`WaypointInUseError`).

### Charts page (PA12)

A d-TPP chart drawn from the `plates` pack (billmallard/pyEfis#241). The
FPL page grows a **CHARTS** soft key when `plates_path` is set; one tap
opens the loaded approach's plate. With no approach loaded, or when no
single chart is that approach's, it opens the chart list of the airport
the approach serves (or the destination), and says `NO SINGLE PLATE FOR
<name>` in the second case. The list puts the airport diagram first
(CAP-207), then the approaches, departures, arrivals and the rest; AIRPORT
picks another airport through the Entry page (Nearest/Apt, as on the PROC
page).

- **The page** is drawn by Qt PDF (`PyQt6.QtPdf`, in the PyQt6 wheel;
  Debian packages it as `python3-pyqt6.qtpdf`) on white paper -- a d-TPP
  PDF paints no background. It fits the pane with its aspect kept. ZOOM -
  and ZOOM + walk 1x, 1.5x, 2x and 3x; a drag on a zoomed chart pans it,
  stopping at the page's edges; FIT goes back to 1x. Without Qt PDF the
  pane says what to install; a PDF that cannot be read says so. Neither
  raises.
- **The line under the title** shows the airport and amendment, and on the
  right the chart's cycle -- amber `AIRAC 2601 EXPIRED` once it has
  expired. An expired chart is still drawn (guardrail 3).
- **No ownship**, on any chart (guardrail 5). PA11 publishes a fitted
  transform and a measured residual per plate, but no plate has cleared the
  method's bar yet, and no error budget has been set. A test pins that a
  georef row, even `ok` with a 0.01 nm residual, changes nothing on the
  glass.
- **Back** (the X, or the encoder's long push) goes chart, list, FPL page.

### The generic modal (Catalog Copy, user waypoints)

A small reusable keypad overlay (`_modal_open`/`_modal_key`/`_modal_enter`/
`_modal_do_cancel`) drives every free-text or lat/lon prompt that isn't the
Entry/DTO ident field: Catalog Copy's new-name prompt, and the user-waypoint
create/edit wizard (ident -> comment -> lat -> lon, chained via each step's
`on_enter` callback). Numeric mode swaps the A-Z keypad rows for digits,
`.`/`-` and N/S/E/W; lat/lon parsing/formatting is decimal degrees with a
hemisphere suffix (e.g. `34.4262N`), not the WPT Info display's DD MM.MM —
entry and display are deliberately different representations of the same
value.

Create also takes a position from VORs (BRF21, AER-7926;
`flightplan/radial_fix.py`). After the comment comes **REF VOR
(BLANK=LAT/LON)**: blank goes on to lat/lon as before; an ident asks for
**RADIAL** (magnetic, 0-360) and then **DIST NM (BLANK=CROSS RADIAL)**. A
distance (up to 999 NM) makes the point on that radial; a blank distance asks
for **2ND VOR** and **2ND RADIAL** and makes the crossing of the two radials.
A radial is turned into a true bearing with the station declination the
navaids pack carries (`navaids.declination`, from NASR `MAG_VARN`), never
with `MAGVAR`: a VOR stays aligned to the variation of its epoch (LAX 15E,
1965, against 11.3E today). A reference that is not a VOR, a VOR in a pack
built before the column, an ident naming two VORs, radials that do not cross
ahead of both stations or only beyond 999 NM, radials on one line, and two
radials of one station are refused; the field reopens with the reason and the
typed value, on a line those fields keep free above the keypad (as the route
modal does), so the keypad never moves when a refusal appears. A blank comment becomes the definition (`VTU090/25`,
`VTU090/RZS180`). The moving map's Create WPT already knows the position, so
it skips the reference step.

### Physical keyboard (FP5b)

While the `keyboard` option is true and an ident-entry surface is open (the
Entry page, the DTO page's Waypoint tab, or the generic modal), the widget
takes Qt focus (`setFocusPolicy(StrongFocus)` always; `setFocus()`/
`clearFocus()` each paint, tracked by `_keyboard_active()`) and its
`keyPressEvent` consumes A-Z/0-9 (uppercased), Backspace, Enter/Return,
Escape (cancel), Up/Down (moves a selection cursor over the suggestion strip
or duplicate chooser; Enter then picks it), Tab (cycles the current page's
sub-tabs), and `.`/`-`. Every other key — and every key while no entry
surface is open — is left un-accepted (`event.ignore()` +
`super().keyPressEvent(event)`) so Qt's normal propagation carries it to
`gui.py`'s `keyPress` signal and `hmi/keys.py` bindings exactly as before this
instrument existed. **A bound HMI key that collides with A-Z while an entry
surface is open is shadowed by the field** — e.g. a keybinding on plain `D`
will not fire while the Entry/DTO ident field has focus; rebind such keys
with a modifier, or accept the shadowing while that page is open.

### Encoder (FP5c)

The instrument takes the screen encoder through the standard `enc_*`
protocol (`screens/screenbuilder_encoder.py`): give it an `encoder_order`
option on a screen that names `encoder` / `encoder_button` FIX keys (inside a
`tab_section` tab it inherits the screen's keys -- docs/screenbuilder.md). Turning
the knob moves the screen-level highlight onto it (an orange outline round
the whole instrument); a push takes control; it keeps control until a long
push backs out of the FPL page or the screen's `encoder_timeout` (default
10 s of no knob activity) expires.

**What the knob walks.** Inside the instrument the knob moves a focus box
(orange) over a ring built from the same per-frame tap targets touch uses —
everything tappable on the topmost layer, in paint order. So the ring on the
FPL page is the waypoint rows then the soft keys; on an open menu or confirm
box it is only that box (never the dimmed page behind it); and a control
added for touch later is reachable by knob with no extra code. The ring wraps.
Scrollable menus keep their ▲/▼ rows as ring entries — push one to page the
list. The FPL list's rows are all in the ring, scrolled out of view or not; the
list scrolls to keep the focused row on screen (PA15).

| Where | Turn | Push | Long push (>= 600 ms) |
|-------|------|------|------------------------|
| FPL page, nothing focused (on entry) | focus the first row / last soft key | open Direct To with the active waypoint pre-selected and **Activate** focused, so a second push activates it (guide 3-45) | release the knob to the screen |
| FPL page, a row or soft key focused | next/previous element (the ring includes "nothing focused") | open the row menu / press the soft key | release the knob to the screen |
| Any menu, picker, confirm box, WPT Info | next/previous item | choose it | close it (one level) |
| Ident field (Entry page, DTO Waypoint tab) | scroll the character under the cursor through `A`-`Z`, `0`-`9`, space | **with an outer ring:** Enter, taking the FastFind prediction. **One knob only:** a character under the cursor means keep it and advance; a blank under the cursor means accept, taking the prediction. Either way, with nothing typed yet the push leaves the field and walks the page (suggestions, tabs, rows, X) | cancel the page (as Escape) |
| Entry / DTO / Catalog page, field not being edited | next/previous element | choose it (push the field to edit it again) | leave the page |

Focus defaults when a surface opens: the FPL page starts with nothing
focused; the Entry page and the DTO Waypoint tab start editing the field;
the DTO page starts on **Activate** when it already has a target, else on the
first row; a confirm box starts on **No**; every other menu starts on its
first item. The on-screen keypad is left out of the ring while the field has
the knob — the knob replaces it. Turning onto space and pushing is the same
as pushing on a blank: the ident set has no spaces, so a space means "nothing
here".

**Long push.** `abstract.py` has no long-press convention to inherit, so the
threshold is the instrument's `enc_long_press_ms` (600 ms,
`ENC_LONG_PRESS_MS`). Long push is opt-in at the controller: an instrument
in control that defines `enc_long_clicked()` and a positive
`enc_long_press_ms` gets its pushes on *release* (`enc_clicked()`) or when
the hold reaches the threshold (`enc_long_clicked()`, from a timer, without
waiting for release). Every other instrument keeps the original act-on-press
behaviour.

**Outer ring.** The guide's knob table (1-11..1-13) is a dual concentric:
outer = field/cursor, inner = character/list. When the screen names
`encoder_outer` (the stock `hmi/encoder_input.yaml` sets `ENC4`, the
Knobster's outer ring), the outer ring moves the cursor along the ident
field: left to fix an earlier character, right as far as the blank after
the last one. A push on the field is then always Enter. Off the field, the
outer ring walks the focus ring like the inner one. Only the last character
can be turned to blank (which deletes it); any character with others after
it skips the blank, so a full spin never cuts off the rest of the ident.
Without `encoder_outer`, the one-knob fallback in the table applies: push
advances the cursor. That fallback is what produced KDFW when Bill meant
KDAL on the 2026-10-10 bench run: a push on the blank after `KD` accepted
the prediction.

### HMI verbs

Registered in `hmi/actionclass.py` and `editor/schema.py` `_ACTIONS`. The
argument is `"<payload> [group]"`: an optional trailing word names the target
instrument's `hmi_group` (blank = every `flight_plan` instrument on the
screen, the `checklist` broadcast precedent).

| Verb | Payload |
|------|---------|
| `flightplan page` | `fpl` returns to the FPL page (closing any open menu/entry); `entry` opens the Entry page to append, as the footer's ADD; `menu` opens the FPL page's menu (a repeat keeps it open); `dto`/`catalog`/`proc`/`charts` open those pages. Only a flight plan on the showing screen answers; it brings its `tab_section` tab forward, then takes the screen's knob, as a touch on it would |
| `flightplan direct to` | blank opens the DTO page; an ident stages and activates direct-to that waypoint immediately (the guide's knob shortcut); an ident that names more than one place opens the DTO page on the duplicate chooser (FPA5) |

### From the moving map (FP10)

The moving map's tap banner (`docs/moving_map_spec.md` section 7.1) edits
the plan two ways:

- **Direct To and Insert go over the bus**, not through this widget. The
  map holds its own `FixBridge`: Direct To stages `DTO*` and issues `DTO`;
  Insert reads the plan, inserts, and publishes. This widget re-reads the
  plan on the `FPLSEQ` change like any second display. Both bridges write
  `FPLCMD`, so `FixBridge.command` takes the next seq from the highest one
  on the bus (the last `FPLCMD` and `FPLCMDACK`), not from a private
  counter: Appendix C's "strictly increasing per session" holds with two
  writers, and neither answers the other's ack.
- **Create WPT and Info open pages here**, through two in-process HMI
  signals, `flightplanCreateWaypoint` (payload `(lat, lon)`) and
  `flightplanWptInfo` (payload a `flightplan.waypoints.Waypoint`). Every
  `flight_plan` instrument on the screen receives them (no `hmi_group`
  filter). Each closes whatever menu or page is open, then opens the page:
  - Create WPT: the Entry page on the User tab with the user-waypoint form
    up, LAT and LON prefilled from the map pointer instead of the aircraft
    position. Once saved, the waypoint is in the User list to add.
  - Info: WPT Info over the FPL page.

  Then `tab_section.reveal()` switches any enclosing tab section to the
  tab holding this widget, so a Flight Plan tab behind the Map tab comes
  forward. A `flight_plan` instrument on a different *screen* is not
  shown; that would need a `tap_screen`-style option, which FP10 does not
  add.

  These are not screen-YAML verbs (not in `signalMap` or `_ACTIONS`):
  their payload is a waypoint or a position, which a button cannot express.

### Options (`InstrumentSpec` Props)

| Option | Default | Meaning |
|--------|---------|---------|
| `flightplan_dir` | `""` | directory for stored routes/user waypoints/recent list; blank disables catalog Store and the Recent/User tabs |
| `nasr_db_path` | `""` | `airports.sqlite` for FastFind/nearest (same name as `moving_map`'s) |
| `navaid_db_path` | `""` | `navaids.sqlite` for FastFind/nearest (same name as `moving_map`'s) |
| `procedures_db_path` | `""` | the `procedures` pack: airways (PA2) and the PROC page (PA5/PA7) |
| `plates_path` | `""` | a `plates` pack, or a directory of them: the pack files in it plus each regional pack's `<pack id>/current/plates.sqlite`, so a staged or old cycle never supplies a chart (BRF2); for the Charts page (PA12); blank hides the CHARTS key |
| `hold_speed_kt` | `90` | speed a time-coded hold's leg is converted to a distance at (one minute at 90 kt = 1.5 nm), since the bus carries no leg time |
| `xplane_import` | `false` | this display takes an edit made in X-Plane's flight plan into the route (fix-gateway crossfill with `XFILL` 2, FPLX6): the XFPL block is rebuilt from this page's packs by `flightplan/xp_import.py` and committed as any edit, or refused whole by name on `XFAMSG`; an edit on the glass since X-Plane's wins (`XP EDIT LOST`). One display only: two would both commit it |
| `columns` | `"DTK,DIS,CUM"` | comma-separated FPL page columns; choices DTK, DIS, CUM, ETE, ETA |
| `keypad` | `true` | show the on-screen keypad on the Entry/DTO Waypoint pages and the generic modal |
| `keyboard` | `false` | let a physical keyboard drive an open ident-entry surface (see above) |
| `default_page` | `"fpl"` | page shown when the instrument first paints (`fpl`\|`entry`) |
| `hmi_group` | `""` | HMI verb targeting (see above) |
| `active_color` | `#ff00ff` | active (TO) leg row colour |
| `future_color` | `#ffffff` | upcoming leg row colour |
| `past_color` | `#808080` | already-flown leg row colour |

**Text size.** The common `font_percent` option (schema `common_options`, not
redeclared as a Prop — [instrument_spec.md](instrument_spec.md)) is honoured,
but for this widget it scales the built-in text sizes (`0.8` or `80` = 80%,
unset = 100%) rather than being a fraction of the widget's height: every font
here is already sized from its own header/row/footer/box. Independently, in a
pane taller than it is wide every font is also scaled by width/height
(`_FONT_FIT_ASPECT = 1.0`), because the text rects are width fractions and Qt
does not clip overflowing text — a ~657x1003 tab otherwise overlaps its
header and footer labels. Square and landscape panes are unaffected. Only
fonts scale; layout and tap targets never do. Evidence:
[images/fp_font_scale](images/fp_font_scale/README.md).

### Stock screen

`config/screens/flightplan.yaml` (`SCREEN_FLIGHTPLAN`): `moving_map` on the
left, `flight_plan` on the right, at the shipped 110x200 grid. A corner button
(`buttons/screen-flightplan-pfd.yaml`) on both PFD and FLIGHTPLAN toggles
between them (the `screen-map-pfd.yaml` `SCREEN`-toggle pattern), so the bench
boots into something testable.

### Configurator twin

The widget is app-like; per the brief, a static palette SVG twin (the
`checklist` precedent — no dedicated `build*` render in `editor.html`) plus
curated schema metadata is acceptable. `tools/build_editor_assets.py` picks
`flight_plan` up automatically once registered; the R2 upload and any
configurator-side twin work live in `makerplane-data` and are out of this PR's
repo boundary (see the PR description).

## Encoder catalogue (#97)

pyEfis#97 (exporting per-instrument encoder options and a capability
catalogue to the schema) has not landed. When it does, `flight_plan` gets its
catalogue row and an `encoder_order` Prop in whichever of the two PRs merges
second; until then `encoder_order` is honoured from screen YAML exactly as
for every other encoder instrument (`screenbuilder_options.apply_options`).
