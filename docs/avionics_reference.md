# Avionics Reference — standards basis for pyEfis instruments

The curated distillation (Tier 2) of the FAA reference corpus: the normative rules
pyEfis instruments are held to, each traceable to its source. Per-instrument specs
(e.g. `hsi_widget_spec.md`) state their requirements and cite *this* document; this
document cites the primary sources.

## Framing: certifiable-quality without certification

MakerPlane is experimental/amateur-built, so none of the Part 23 / TSO material
below legally binds it. We adopt it anyway, deliberately, as the engineering target:
the goal is an EFIS that could be **positioned to certify — or to deliver documented
equivalent-or-better performance — if we ever chose to**, achieved by doing the work
properly now. Standards here are *design targets and a requirements basis*, not a
compliance obligation. Where we deviate, we document *why* (see the ILS-pointer colour
note in §4.3).

## How to use the corpus

- **Curated facts + citations:** this file. Read it first.
- **Full text (retrieval):** `MAOS/reference/faa_text/*.txt` — grep-able mirrors with
  `===== PAGE N =====` markers (N = the PDF page = the Read tool's `pages` number).
  Grep the text to find *where*; read that PDF page in `MAOS/FAA Documents/*.pdf` for
  the actual figure/table (diagrams don't survive text extraction).
- **Citation convention:** `<DOC> <section-or-figure> (p.<PDF-page>)`. Section numbers
  are preferred where the doc has them (stable); page numbers are the PDF/Read page.
- Regenerate the mirrors: `python MAOS/reference/extract_faa_text.py`.

## 1. Sources

| Doc | Corpus file | Role | Covers |
|-----|-------------|------|--------|
| **FAA-H-8083-15B** Instrument Flying Handbook (IFH) | `FAA-H-8083-15B.txt` | Behavioral | How instruments/EFIS behave; what the pilot reads; HSI/CDI/GS figures + flags |
| **FAA-H-8083-16B** Instrument Procedures Handbook | `FAA-H-8083-16B.txt` | Behavioral | Approach/nav procedures, sensitivities |
| **FAA-H-8083-25C** PHAK | `faa-h-8083-25c.txt` | Behavioral | Avionics/EFIS chapter, instrument fundamentals |
| **Chart User's Guide** | `cug-complete_20260122.txt` | Behavioral | Approach-plate + chart symbology |
| **AC 25-11B** Electronic Flight Displays | `AC_25-11B.txt` | **Normative (AMC)** | EFIS symbology, colour standard, failure/alerting, "no misleading info". Transport-category but the field's best-practice reference |
| **AC 23.1311-1C** Electronic Displays, Part 23 | `AC_23_1311-1C.txt` | **Normative (AMC)** | GA analog: §17 Symbology, §18 Annunciation, §22 Colour Standardization |
| **14 CFR Title 14 Vol 1** | `CFR-2025-title14-vol1.txt` | **Normative (rule)** | Part 23 airworthiness incl. §23.2600/.2605/.2615 (flightcrew interface) |
| Airplane Flying Handbook | `00_afh_full.txt` | Behavioral | Maneuvers; secondary for instruments |
| **AC 25.1329-1C** Approval of Flight Guidance Systems | not yet in the corpus (§12 source note) | **Normative (AMC)** | Autopilot / FD engagement, disconnect warning, mode annunciation (§27, §28, §44) |

**Pending (user is sourcing):** TSO-C113b (multipurpose displays), TSO-C6e (HSI/direction),
TSO-C36e (glideslope), TSO-C34e (localizer). These set minimum performance and invoke
paywalled industry standards (SAE **ARP 5289** nav-display symbology, SAE **ARP 4032A**
colour application, RTCA **DO-178C** software) that we treat the ACs as the proxy for.

## 2. Governing principle — do not display misleading information

The single rule everything else serves. A display must **monitor its data and, when a
value is invalid/lost/stale, annunciate that (flag, remove, or comparator-alert) rather
than present it as if valid.**

- **14 CFR §23.2600** — the flightcrew interface must let the crew *monitor and perform*
  their tasks and *minimize errors*. **§23.2605(b)** — a discernible means of providing
  operating parameters *including warnings, cautions, and normal indications*; **(c)** —
  unsafe-condition information must be *timely and clear*. **§23.2615** — present the
  information needed to *monitor parameters and determine trends* each phase of flight.
- **AC 25-11B §4.2 (p.21–22)** classifies display failures as either **detected** ("flagged
  or comparator alert", or easily crew-detectable) or **undetected/assumed-correct** — the
  latter is the hazardous *"misleading display of…"* case. The design intent is to move
  failures out of the misleading category by monitoring + annunciating. AC 25-11B (ch. 4)
  recommends the architecture *monitor primary flight information to reduce the probability
  of displaying misleading information.*
- **AC 23.1311-1C** — "clearly distinguishable indications of malfunction or misleading
  information" are the acceptable warning means; see §18 (Annunciation).

**pyEfis mapping.** Every widget can read three quality flags through the pyavtools
`failChanged` / `oldChanged` / `badChanged` signals, and the default rendering is: `fail` →
remove + red flag (`XXX`); `old` → grey (stale); `bad` → grey/flag (invalid). Some widget
specs override that default on purpose (the tapes, heading and HSI; see
[adding_an_instrument.md](adding_an_instrument.md) Step 1). fix-gateway's database also
carries a `secfail` flag, but the pyavtools client exposes no attribute or signal for it, so
no widget can react to it today. The standards-work is to
(a) wire *every* signal a widget consumes to these, and (b) render an explicit **flag** on
loss — not merely blank the element. (Silently hiding a needle is defensible for a needle
that parks; a *primary* signal loss generally warrants an annunciation, not just absence.)

## 3. Colour standard — AC 25-11B Table 5-1 (p.43)

"Recommended Colors for Certain Functions" — recommended for colour electronic displays:

| Function | Colour |
|----------|--------|
| Warnings | **Red** |
| Flight-envelope / system limits, exceedances | Red **or** Yellow/Amber (as appropriate) |
| Cautions, non-normal sources | **Yellow/Amber** |
| Scales, dials, tapes, associated info | **White** (green acceptable for tapes if it doesn't harm alerting) |
| Earth | Tan/Brown |
| Sky | Blue/Cyan |
| Engaged modes / normal conditions | **Green** |
| **ILS deviation pointer** | **Magenta** |
| Divisor lines, units, inactive soft-button labels | Light gray |

Design rule (**AC 25-11B §5.8**, p.42): where colour codes information, use **at least one
other distinctive parameter** too (size, shape, location) — never colour alone (aging eyes,
colour-vision deficiency). AC 23.1311-1C **§22** is the Part 23 colour-standardization analog.

## 4. HSI — source material

Requirements (with IDs) live in `hsi_widget_spec.md §"Flags, Alerts & Failure Annunciation"`
and cite the items here.

### 4.1 Required flags / annunciations

The IFH HSI figure (**IFH p.118**) labels three warning flags as standard HSI furniture,
plus the component set:

- **Compass (heading) warning flag** — heading/`HEAD` invalid.
- **NAV warning flag** (on the course-select pointer) — selected lateral nav invalid.
- **GS warning flag** — glideslope invalid/unreliable.

Component set from the same figure: compass card, course-select pointer, course-deviation
bar (CDI), TO/FROM indicator, symbolic aircraft, dual glideslope pointers + glideslope
deviation scale, heading bug.

Normative behaviour (**IFH p.283**): *"The localizer and GS warning flags disappear from view
on the indicator when sufficient voltage is received to actuate the needles. The flags show
when an unstable signal or receiver malfunction occurs."* → i.e. **flag = shown whenever the
signal is absent, unstable, or the receiver has failed; removed only when a valid signal
drives the needle.** VOR ambiguity uses an **ON/OFF flag** (**IFH p.259**).

**pyEfis gap (as of 2026-07):** the HSI renders *none* of the three warning flags. The recent
LOC-gated glideslope work (`GSV`) makes the GS diamond *hide* correctly, but hiding ≠ the
FAA-expected **flag**; and there is no compass/heading flag or NAV flag at all. This is the
core of the standards gap that motivated this effort.

### 4.2 Deviation scaling (full-scale)

The needle is normalized (±1.0); the **navigation source owns full-scale**, not the widget
(see `hsi_widget_spec.md §4.2`). Standard full-scale angular values (VOR ±10°; ILS localizer
≈ ±2.5°; glideslope ≈ ±0.7°; GPS by phase) are to be pinned to IFH/IPH pages in the HSI
requirements pass. The widget must not re-scale.

### 4.3 Source annunciation + colour (documented deviation)

**AC 25-11B Table 5-1 allocates Magenta to "ILS deviation pointer."** pyEfis instead colours
by *nav source* — magenta for GPS, green (`vloc_color`) for a VOR/LOC source — following the
modern GPS-navigator convention (Garmin et al.), where magenta = the active GPS/desired-track
and green/white = VLOC. **This is a deliberate, documented deviation from Table 5-1**, chosen
for source-identification clarity in a GPS-primary cockpit. Revisit if TSO/ARP review or user
testing argues for the Table 5-1 allocation. (Exactly the kind of "documented equivalent-or-
better" decision the framing calls for.)

### 4.4 Standalone heading displays (HeadingDisplay / DG_Tape)

Requirements + IDs live in `heading_widget_spec.md §4`. Distinct from the full HSI: the
boxed numeric heading readout (`HeadingDisplay`) and the moving heading tape (`DG_Tape`,
factory type `heading_tape`).

- **§8.2 (p.20)** — heading (direction) is **Primary Flight Information**, part of the
  basic-T; **14 CFR §91.205** requires a magnetic direction indicator (VFR) / gyro-stabilized
  heading (IFR).
- **§8.6 (p.23)** — *clear and unmistakable display of aircraft symbol and heading*; on the
  primary display the heading **scale should have a mode presenting at least 120° of arc**;
  the direction **source should be clearly indicated** (heading vs track, when track is a
  selectable option). *Loss of direction could reduce the pilot's capability* (§8.6.a) — so
  an invalid heading must be annunciated, not shown as live (governing §2).
- **§8.8 (p.24)** — magnetic-heading **accuracy** targets (gyro-stabilized ±4° ground / ±6°
  flight; non-stabilized ±10°). A *data-source* obligation on the AHRS/magnetometer, not a
  display property.

Colour (§22 / Table 5-1): heading scale/text white, cardinal points cyan; failure flag red,
degraded amber. pyEfis status: both standalone heading widgets now annunciate `HEAD`
`fail`/`old`/`bad` — `HeadingDisplay` (red `XXX` on fail or old / blank amber on bad) and
`DG_Tape` (red `XXX` mask on fail or old, grey wash + amber `HDG` on bad; old since IFLAG7),
closing HDG-ANN-001. No open heading
code gaps. The ≥120°-arc scale is provided by the HSI compass rose on shipped screens.

## 5. Attitude indicator (AI) — source material

Requirements (with IDs) live in `ai_widget_spec.md §4 "Flags, Alerts & Recovery
Annunciation"` and cite the items here.

### 5.1 Failure objectives

**AC 25-11B Table 4-1 (p.27)** — *loss of all attitude displays (incl. standby) is
**Catastrophic** / Extremely Improbable*. Attitude-fail annunciation and continued
function are therefore safety-critical: primary attitude must keep working through
unusual attitudes and rapid maneuvers (**§25.1301**; App. A §A.3).

### 5.2 Unusual-attitude recovery + envelope awareness (AC 25-11B App. A, p.70)

The AI must actively *aid recovery*, not merely display attitude:

- **§A.2.2** — quick-glance attitude for *all* unusual attitudes; the pilot must recognize
  and initiate recovery **within one second**. **Chevrons, pointers, and/or a permanent
  ground-sky horizon** are the recommended means.
- **§A.2.4** — a means to determine **margin to stall**; a **pitch-limit** indication is
  acceptable.
- **§A.2.5** — a means to identify an **excessive bank angle** before stall buffet.
- **§A.2.6** — **sideslip** clearly indicated (e.g. split trapezoid), with an **excessive
  sideslip** indication.
- **De-clutter (p.47)** — the AI may auto-de-clutter at an unusual attitude, removing
  non-essential information and retaining what is needed to recover.

### 5.3 pyEfis status

Present: attitude, pitch ladder, bank scale + standard-rate markers, slip/skid ball,
aircraft symbol + FPM, `fail_scene` ("XXX") on failure, `old`/`bad` grey, SVS UNAVAIL.
**Done:** excessive-bank (A.2.5) + excessive-sideslip (A.2.6) amber cautions;
**recovery chevrons (A.2.2)** — amber chevrons to the nearest horizon past the unusual
pitch thresholds, OR'd with the true horizon line scrolling off-scale (AC 23.1311-1C
8.5(b), derived live from `horizon_position`/`pitchDegreesShown`, not a fixed angle);
**de-clutter (p.47)** — removes non-essential overlays at an unusual
attitude, keeps the recovery cues. **Data-blocked (the only remaining gap):**
pitch-limit / stall-margin (A.2.4) needs an `AOA`/stall-margin key fix-gateway does not
publish yet.

## 6. Airspeed & altitude tapes — source material

Requirements (with IDs) live in `airspeed_widget_spec.md §4` (airspeed) and
`altimeter_widget_spec.md §4` (altitude), and cite the items here.
Scope is the **moving-scale (linear tape)** airspeed display and its low/high-speed
awareness cues; V-speed *values* come from the FIX database (IAS aux keys), so the cues
are a display-layer job over data the widget does not own (#64).

### 6.1 Moving-scale tape needs explicit awareness cues (AC 23.1311-1C §17.6–17.7, p.40)

**§17.6 (p.40)** — a moving-scale display with a digital read-out is acceptable, but
*"typically does not provide any inherent visual cue of the relationship of present value
to low or high airspeed limits,"* so **quick-glance awareness cues are needed**. **§17.7
(p.40)** — fixed-pointer/moving-scale airspeed displays *require more cues than
conventional round-dial indicators to compensate for their deficiencies*; green/white
arcs alone are **not** considered equivalent, so **low-speed awareness cues are necessary
for part 23 airplanes**. §17.7.b: incorporate *a red arc starting at VSO extending down
toward zero*, and *a red arc or red barber pole extending from VNE (or VMO) upward to the
end of the tape*. **Note (p.40):** the red arc below stall is **low-speed awareness only,
not a flight limit**.

### 6.2 VNE-airplane cues — the normative list (AC 23.1311-1C §17.7.1, Figure 2, p.40–41)

For a **VNE airplane** (the MakerPlane case), showing compliance with §§23.1311(a)(6) and
23.1545(a)–(d):

- **a. Red band from VSO to 0** (or the minimum displayed number). *During takeoff the
  low-speed red arc should not be displayed* (§17.7.a) — an optional inhibit.
- **b. Red band from VNE to the top of the airspeed tape.**
- **c. Yellow band VSO→VS1 is optional** and *discouraged* (clutter), especially for
  twins that already carry red/blue one-engine-inoperative lines.

Conventional arcs remain (§23.1545 markings): **white** flap-operating arc VS0→VFE,
**green** normal-operating arc VS1→VNO, **yellow** caution arc VNO→VNE, **red** VNE
radial. **§17.7.2 (p.42)** gives the VMO-airplane analog (red band VMO→top) — out of
scope here (no `VMO` key; MakerPlane is a VNE airplane).

### 6.3 Colour (AC 23.1311-1C §22.2 Table 4, p.45)

Red = **warnings + flight-envelope/system limits** (so both the low-speed and high-speed
red bands are correctly red); Amber/Yellow = **cautions** (the VNO→VNE caution arc);
White = **scales/tapes**; Green = **normal/engaged**. Consistent with AC 25-11B Table 5-1
(§3 above). Colour is never the sole cue (§22.6) — band **position** carries the meaning
too.

### 6.5 Altitude tape (AC 23.1311-1C §17.8, p.43)

The linear-tape altimeter is a sibling moving-scale display; requirements + IDs live in
`altimeter_widget_spec.md §4`.

- **§17.8.a (p.43)** — a linear-tape altimeter should include **enhancements denoting
  standard 500- and 1,000-foot increments**, convey **unambiguously, at a glance, the
  present altitude**, and carry enough scale length + markings for (i) the resolution to
  track altitude precisely in level flight and (ii) **look-ahead room to predict and
  accomplish level-off**. An **altitude reference bug is recommended** to provide
  acceptable cues.
- **§17.8.b (p.43)** — **display a trend indicator** *unless a VSI is located adjacent and
  to the right of the altimeter*. A **six-second** altitude-trend indicator is typical
  (other values may suit the airplane's performance / tape scaling).

Colour (§22.2 Table 4): scales/ticks **white**; the trend cue is **cyan** (matching the
airspeed tape). Unlike airspeed, the altitude tape carries **no envelope-limit band** —
there is no red/amber altitude band; altitude limits (if any) are advisory, not a tape
marking. Governing "glance-readable, no misleading info" per §2.

**pyEfis status.** `Altimeter_Tape` ships the moving-scale tape + fixed pointer + quality-
aware digital read-out (the §17.8 format). **Done:** distinct **500/1,000-ft** tick tiers
(AL-MARK-001) and the **6-second altitude trend** (AL-TREND-001, cyan; ALT-default so the
shared VS tape stays quiet), and the **altitude reference bug** (AL-BUG-001) on `ALTSEL`,
with a touch-settable selected-altitude box at the top of the tape (pyEfis #310).

### 6.4 pyEfis status

`instruments/airspeed/__init__.py` — `Airspeed` (round dial), **`Airspeed_Tape`** (the
moving-scale tape; the verification target), `Airspeed_Box`. The tape draws the green /
white / yellow arcs + a thin **red VNE line**, a fixed pointer, a digital IAS readout
(fail/old→`XXX`, bad→value in amber via `NumericalDisplay`, CERT1c), a TAS box, and a trend vector.
**Gaps (§17.7.1):** no **low-speed red band VSO→0** (AS-LSA-001) and no **high-speed red
band VNE→top** — only a hairline VNE radial, not the required band (AS-HSA-001).

## 7. Vertical speed indicator (VSI) — source material

Requirements + IDs live in `vsi_widget_spec.md §4`.

- **AC 23.1311-1C §8.11 (p.24)** — *"If provided, present the vertical speed indicator to
  the right or directly below the altitude indicator with a scale appropriate to the
  performance of the aircraft."* → placement (right of / below the altimeter) + a
  performance-appropriate range.
- **AC 25-11B §A.6 (p.74)** — *the display range of vertical speed (rate of climb) should
  be consistent with the climb/descent performance capabilities of the airplane*; if a TCAS
  RA is integrated, the range must be sufficient to show the red/green RA bands.
- **AC 25-11B §4.2 Table 4-6 (p.32)** — safety objectives for "other parameters":
  **loss of all vertical-speed displays = Major**, and **display of misleading
  vertical-speed information = Major**. So VS-invalid must be annunciated, not shown as a
  live value (governing principle §2). (Major, not Catastrophic like attitude — but still a
  flag/remove, not silent freeze.)
- Placement of the primary VSI *to the right of the primary altitude* is echoed in
  AC 25-11B (barometric setting / primary VSI to the right of the altitude indication).

Colour (§22 / Table 5-1): the failure flag is **red**; a degraded (`old`/`bad`) indication
greys. pyEfis status: all three VSI variants annunciate `fail`/`old`/`bad` — `VSI_Dial`
and `Alt_Trend_Tape` already did, and `VSI_PFD` now flags fail (red X, no dot) + greys
old/bad, closing the Major "misleading VS" gap (VSI-ANN-001).

## 8. Turn coordinator / slip-skid — source material

Requirements + IDs live in `tc_widget_spec.md §4`.

- **14 CFR §91.205(d)** — IFR minimum equipment includes a *gyroscopic rate-of-turn
  indicator combined with an integral slip-skid indicator (turn-and-bank indicator)*;
  **§91.205(d)(4)** makes the **slip-skid** mandatory. So both the rate-of-turn and the
  slip-skid ball are required-instrument functions.
- **AC 23.1311-1C §8.9 (p.26)** — rate-of-turn instrument; place near the heading
  indicator if required (a second independent attitude indicator may substitute).
- **AC 23.1311-1C §8.10 (p.26)** — the slip-skid is required by §91.205(d)(4); locate it
  directly below or near the rate-of-turn, or within the primary attitude display.
- **AC 25-11B §A.2.6 (p.70)** — sideslip should be clearly indicated, **with an excessive
  sideslip indication** (the same cue the AI slip/skid carries — `AI-SLIP-002`). The turn
  coordinator's ball is the dedicated slip-skid instrument, so it should carry the same
  excessive-slip salience.

The rate-of-turn shows the airplane symbol against **standard-rate** marks (3°/s = a
2-minute 360). Both the TC ball and the AI slip/skid consume `ALAT` and must agree. pyEfis
status: `TurnCoordinator` shows rate-of-turn + standard-rate marks + an integral slip-skid
ball and annunciates `ROT`/`ALAT` `fail`/`old`/`bad`; the **excessive-slip amber cue**
(TC-SLIP-002) is now implemented — the ball turns amber past `excessiveSlipFraction` of
full-scale, matching the AI slip/skid. No open TC code gaps.

## 9. Engine / powerplant gauges — source material

Requirements (with IDs) will live in a per-widget spec (`gauge_widget_spec.md`)
covering the quantitative gauge family — `arc_gauge` (`gauges.ArcGauge`),
`horizontal_bar_gauge`, `vertical_bar_gauge`, `numeric_display`, and the
`gauges.abstract.AbstractGauge` base (ranges, `lowWarn`/`highWarn`/`highAlarm`
bands, `fail`/`old`/`bad` annunciation) — and will cite the items here.

**Recodification finding (resolve, do not assume).** The classic granular
Part 23 powerplant-marking rules this section was expected to rest on —
**§23.1305** (required powerplant instruments), **§23.1549** (powerplant
instrument markings), **§23.1541/§23.1543/§23.1553** (markings/placards), and
the electronic-display rule **§23.1311** the guidance AC is named for — are
**absent from the 2025 corpus** (`CFR-2025-title14-vol1.txt`; grep for each
returns no matches). They were swept away by the performance-based rewrite of
Part 23 (**Amdt. 23–64**, cited in the surviving text at
`CFR-2025-title14-vol1.txt` §23.2600 note, p.209) and replaced by the
**§23.2600-series** performance rules, which contain *no* colour/arc detail.
The substantive granular marking language therefore survives in this corpus
only in **Part 25** (transport category — not binding on an amateur-built
airplane, adopted here as the engineering target per the framing above) and in
the guidance ACs, which still restate the old §23.1549 semantics verbatim. Each
subsection below cites what actually exists in the corpus and flags where a
classic rule is recodified/absent.

### 9.1 Required powerplant instruments

The current Part 23 rule is performance-based and non-enumerative:

- **14 CFR §23.2615(a)** *(CFR vol 1, p.209)* — installed systems must give the
  crewmember who sets/monitors flight, navigation, **and powerplant** parameters
  "the information necessary to do so during each phase of flight," presented so
  the crewmember "can **monitor the parameter and determine trends**," and
  including **limitations** unless the limit cannot be exceeded in all intended
  operations. **§23.2615(b)** — integrated flight/powerplant displays must not
  inhibit the primary display of parameters needed by any crewmember, and must
  keep information essential for continued safe flight available after any single
  failure. This is the *only* Part 23 statement of what powerplant instruments
  must do; it names **no specific instruments** (RPM, MAP, oil, CHT, EGT, fuel,
  volts/amps) — that enumeration is **recodified/absent** from Part 23 in the
  2025 corpus.
- **14 CFR §23.2600(b)** *(p.209)* — the applicant must install "flight,
  navigation, surveillance, and **powerplant** controls and displays so
  flightcrew members can monitor and perform defined tasks," and the design must
  minimize flightcrew errors.
- **14 CFR §23.2605(b)** *(p.209)* — "a discernible means of providing system
  operating parameters required to operate the airplane, **including warnings,
  cautions, and normal indications**." **§23.2605(c)** — unsafe-condition
  information must be provided "in a timely manner" and "clear enough to avoid
  likely crewmember errors." (The powerplant analog of the governing §2 rule.)

The **enumerated required-instrument list** (the RPM/MAP/oil-temp/oil-
pressure/CHT/fuel/etc. that pyEfis engine gauges render) survives in the corpus
only as the transport-category rule:

- **14 CFR §25.1305** *(CFR vol 1, p.359)* — "The following are required
  powerplant instruments." **(a) all airplanes:** fuel-pressure warning, a
  **fuel quantity indicator for each tank**, oil quantity, an **oil-pressure
  indicator** and oil-pressure warning per engine, an **oil-temperature
  indicator for each engine**, fire-warning. **(b) reciprocating engines**
  (the MakerPlane case): a **carburetor air-temperature indicator**, a
  **cylinder-head-temperature (CHT) indicator for each air-cooled engine**, a
  **manifold-pressure indicator**, a **fuel-pressure indicator**, a **fuel
  flowmeter or fuel-mixture indicator**, and a **tachometer for each engine**.
  (Turbine/turbojet/turboprop paragraphs (c)–(e) add gas-temperature/EGT,
  torque, thrust, etc. — out of the recip scope but the same instrument family.)
  This is the corpus' authority for *which* engine parameters a panel is
  expected to show; treat it as best-practice reference, not a Part 23
  obligation.

### 9.2 Range / marking system — red-line, caution-yellow, normal-green

The governing rule (granular colour-band semantics) — **recodified out of
Part 23, present in Part 25**:

- **14 CFR §25.1549 Powerplant and auxiliary power unit instruments**
  *(CFR vol 1, p.389)* — for each required powerplant instrument, as
  appropriate to the type:
  - **(a)** "Each **maximum** and, if applicable, **minimum safe operating
    limit** must be marked with a **red radial or a red line**;"
  - **(b)** "Each **normal operating range** must be marked with a **green arc
    or green line**, not extending beyond the maximum and minimum safe limits;"
  - **(c)** "Each **takeoff and precautionary range** must be marked with a
    **yellow arc or a yellow line**;" and
  - **(d)** each speed range restricted by excessive vibration stress marked
    with **red arcs or red lines**.
  This is the canonical red-line / yellow-caution / green-normal mapping the
  pyEfis `AbstractGauge` band system (`highAlarm`=red, `highWarn`/`lowWarn`=
  yellow caution, normal=green) is targeting. **The equivalent Part 23 rule
  (§23.1549) is absent from the 2025 corpus.**
- **14 CFR §25.1553 Fuel quantity indicator** *(CFR vol 1, p.389)* — if
  unusable fuel exceeds 1 gal or 5% of tank capacity, "a **red arc** must be
  marked on its indicator extending from the calibrated zero reading to the
  lowest reading obtainable in level flight." (Specific low-end red band for the
  fuel-quantity gauge.)
- **14 CFR §25.1543(b)** *(CFR vol 1, p.388)* — "Each instrument marking must be
  **clearly visible to the appropriate crewmember**." **§25.1541** *(p.388)* —
  markings must be conspicuous and not easily obscured. (General legibility.)

Electronic-display restatement (guidance) — still worded against the old
Part 23 numbers, but the semantics are what matters:

- **AC 23.1311-1C §9.5 Marking of Powerplant Parameters (p.29)** — "Mark
  powerplant parameters on electronic displays **in accordance with §23.1549**.
  AC 20-88A provides alternate methods of marking electronic powerplant
  displays… Alternate markings that do not comply with the requirements of
  §23.1549 require an ELOS." (Confirms the §23.1549/§25.1549 arc scheme is the
  intended target for a *glass* engine display, not just round dials.)
- **AC 23.1311-1C §9.4.b (p.28)** — invokes the (now-recodified) §23.1311(a)(6)
  requiring "sensory cues that provide a **quick glance sense of rate and…
  trend** information," and §23.1311(a)(7) requiring equivalent visual displays
  of the §§23.1541–1553 instrument markings **or** visual displays that "alert
  the pilot to abnormal operational values or approaches to established
  limitation values." (Both cited rule numbers are absent from the 2025 corpus;
  the guidance intent stands.)

Behavioral corroboration (handbook, describes the same arcs as fielded on GA
engine gauges — useful for widget visual QA, non-normative):

- **FAA-H-8083-25c (PHAK) "Powerplant" limitations (p.233)** — maximum normal
  operating power "is depicted by a **green arc**"; general engine-gauge
  markings use "a **red radial line** and the normal operating range with a
  **green arc**… Some instruments may have a **yellow arc** to indicate a
  caution area."
- **PHAK p.166** — the **manifold-pressure** gauge "contains a **green arc** to
  show the normal operating range and a **red radial line** to indicate the
  upper limit."
- **PHAK p.177** — the **oil-temperature** gauge: "a **green area** shows the
  normal operating range, and the **red line** indicates the maximum allowable
  temperature."
- **PHAK p.178** — **cylinder-head-temperature (CHT)**: "**green arc** to
  indicate the normal operating range. A **red line**… indicates maximum
  allowable cylinder head temperature."
- **PHAK p.171** — **carburetor air-temperature**: optional "**red radial**…
  maximum permissible… inlet air temperature… a **green arc** indicates the
  normal operating range."

### 9.3 Colour mapping to AC 25-11B Table 5-1

The engine gauges inherit the same colour standard curated in §3 above
(AC 25-11B **Table 5-1**, p.43). The engine-relevant rows:

| Gauge state | Function (Table 5-1) | Colour |
|-------------|----------------------|--------|
| Value past red-line / min-max safe limit (`highAlarm`/exceedance) | **Warnings**; **Flight-envelope / system limits, exceedances** | **Red** (amber acceptable for a limit that is caution-not-warning) |
| Caution / takeoff-precautionary band (`highWarn`, `lowWarn`) | **Cautions, non-normal sources** | **Yellow/Amber** |
| Normal operating range | **Engaged modes / normal conditions** | **Green** |
| Dial / scale / numeric furniture | **Scales, dials, tapes, associated info** | **White** |

- **AC 25-11B Table 5-1 (p.43)** explicitly lists "**Flight envelope and system
  limits, exceedances**" as a red-coded function — the row that authorises a red
  engine exceedance band. (Grep line confirms the row text.)
- **AC 23.1311-1C §9.4.c(6) (p.29)** gives the identical three-colour operating-
  state mapping in prose: "The use of **color in accordance with §23.1549**… a
  **green** indication would indicate normal operation, a **yellow** indication
  would indicate operation in a **takeoff or precautionary range**, and a
  **red** indication would indicate operation **outside of the safe operating
  limits**." This is the cleanest single-cite for the pyEfis green/yellow/red
  band semantics.
- **AC 23.1311-1C §22.2 Table 4 (p.45)** — the Part 23 colour-standardization
  analog (Red = warnings + flight-envelope/system limits; Amber/Yellow =
  cautions; Green = normal/engaged; White = scales), consistent with Table 5-1
  (curated in §3 / §6.3 above).
- **Colour is never the sole cue** (AC 25-11B §5.8, p.42; AC 23.1311-1C §22.6):
  band **position/shape** must also carry the meaning — relevant to the bar and
  numeric gauges where a colour change alone signals a limit.

### 9.4 Failure / invalid annunciation for engine params

- **14 CFR §23.2605(b)-(c)** *(p.209)* — the display must provide **warnings,
  cautions, and normal indications**, and unsafe-condition information "in a
  timely manner… clear enough to avoid likely crewmember errors." An engine
  parameter that is lost/stale/invalid must therefore be annunciated, not shown
  as if valid (the powerplant instance of governing §2). This maps to the pyEfis
  `fail`→red `XXX`, `old`/`bad`→grey convention that `AbstractGauge` already
  carries.
- **AC 23.1311-1C §9.2.a Loss of Critical Powerplant Information (p.27)** — "No
  single failure, malfunction, or probable combination of failures, should
  result in either the **loss of critical powerplant information or an erroneous
  display of powerplant parameters** that would jeopardize continued safe flight
  and landing." (The "no misleading engine display" rule.)
- **AC 23.1311-1C §18.3 Alerting Messages (p.45)** — "Alerting messages should
  **differentiate between normal and abnormal** indications. Abnormal
  indications should be **clear and unmistakable**, using techniques such as
  different shapes, sizes, colors, flashing, boxing, outlining… Provide
  **individual alerts for each function** essential for safe operation."
  (Governs how an engine caution/warning is drawn — colour plus a second cue.)
- **AC 25-11B Appendix B.2.1 (p.78)** — "**Safety-related engine limit
  exceedances should be indicated in a clear and unambiguous manner.**
  Flightcrew alerting is addressed in §25.1322." **B.2.2 (p.78)** — a
  significant-thrust-loss indication, if provided, must likewise be clear and
  unambiguous.

### 9.5 Electronic-display-specific guidance (AC 23.1311-1C §9)

Guidance unique to a *glass* engine display, beyond the arc colours:

- **§9.3.b Exceedance auto-present (p.28)** — "**Before and upon reaching or
  exceeding any operating limit, the display should present the required
  powerplant parameters without pilot action.** Timely alerts for each phase of
  flight should be provided when any operating limit is reached or exceeded…"
  The required powerplant information "should be presented continuously during a
  critical takeoff and landing phase." (An **exceedance-driven auto-display /
  pop-up** expectation — richer than a static band.)
- **§9.3.a Continuous presentation (p.28)** — primary powerplant parameters
  presented **continuously** when required, unless a monitor gives an adequate
  alert; provide a manual-select option too.
- **§9.3.c Alert prioritisation (p.28)** — one parameter/display/alert must not
  suppress another that also needs immediate crew awareness; alerts must be
  prioritised (see §18).
- **§9.4 Digital reading alphanumeric displays (p.28)** — directly governs the
  `numeric_display` widget. Digital read-outs "are most valuable when
  **integrated with an analog display**" (proximity pairing). They **"should not
  be used in place of analog formats… where trend or rate-of-change information
  is important for safety, or when the pilot needs to monitor parameters with a
  quick glance,"** because they "limit the pilot's ability to assess trend
  information" and to "easily **compare parameters from multiple engines**" or
  check proximity to limits.
- **§9.4.c (p.29)** — a **digital-only** engine display "**not associated with
  any scale, tape, or pointer**" needs an ELOS; "a scale, dial, or tape will be
  needed" so the pilot can judge margin-to-limit and compare engine-to-engine.
  (Design implication for pyEfis: a bare `numeric_display` for a limit-bearing
  engine parameter should be paired with an `arc_gauge`/bar so the margin-to-
  redline is glanceable — matching §9.4.a's "close proximity" pairing.)
- **§9.1.c / §9.2.b-c multiengine + secondary display (p.27)** — a failure
  affecting one engine's parameter display should not lose the others; a
  secondary powerplant display (or throttle/power-lever position with limit
  protection) may back up a lost primary. (Relevant if engine clusters are ever
  multiplexed.)

### 9.6 Where the corpus is silent

- **No colour/marking detail for electrical gauges (volts / amps).** §25.1305
  lists *powerplant* instruments and does not enumerate a voltmeter/ammeter;
  §25.1549's arc scheme applies to "powerplant and APU instruments." The corpus
  gives **no red/yellow/green band rule specific to a volts or amps gauge** —
  any band choice for those is uncorpused (apply the §25.1549 limit-marking
  logic by analogy, flagged as such).
- **No numeric thresholds.** The corpus never gives quantitative red-line /
  caution values for any engine parameter (RPM, MAP inHg, oil °F/psi, CHT °C,
  EGT °F, fuel psi/gph). Those are engine-/airframe-specific and come from the
  AFM/engine TCDS — in pyEfis they are **FIX-database (fix-gateway) values, not
  layout options** (per `makerplane/CLAUDE.md` #64). The standard fixes only the
  *colour semantics*, never the numbers.
- **No coolant-temperature marking rule.** Liquid-cooled piston engines (e.g.
  Rotax) are not addressed; "coolant" appears in no marking rule in the corpus.
  Treat as an oil-temperature analog under §25.1549, flagged uncorpused.
- **No EGT-specific marking rule for piston engines.** §25.1305(c)(1) covers a
  turbine "gas temperature indicator"; piston **EGT** (as a leaning aid) has no
  dedicated marking rule in the corpus. Its normal/limit banding is uncorpused.
- **No arc-geometry / sweep-angle / tick-density spec.** The corpus mandates
  *what* colours mean and that markings be "clearly visible" (§25.1543b), but
  specifies **no gauge sweep angle, tick spacing, or numeric-font size** for an
  engine gauge — those are pyEfis design choices, not standards requirements.
- **No trend-vector format for engine parameters.** §23.2615(a)(1) and
  §9.4 require *that* trend/rate be assessable, but the corpus gives **no
  engine-specific trend indicator format** (unlike the airspeed/altitude
  6-second trend in §6). Uncorpused as to form.

### 9.7 Citation self-check (Stage 1 Verify)

Three citations re-grepped against the corpus; all reproduce verbatim:

1. **§25.1549(a)** — `CFR-2025-title14-vol1.txt` line 27417: "(a) Each maximum
   and, if applicable, minimum safe operating limit must be marked with a red
   radial or a red line;" — **PASS**.
2. **AC 23.1311-1C §9.4.c(6)** — `AC_23_1311-1C.txt` line 1495: "…a green
   indication would indicate normal operation, a yellow indication would
   indicate operation in a takeoff or precautionary range, and a red indication
   would indicate operation outside of the safe operating limits." — **PASS**.
3. **AC 25-11B App B.2.1** — `AC_25-11B.txt` line 5689: "Safety-related engine
   limit exceedances should be indicated in a clear and unambiguous manner.
   Flightcrew alerting is addressed in §25.1322." — **PASS**.

## 10. Requirement IDs and traceability

The chain, grep-able end-to-end:

```
FAA citation      →  requirement (spec)  →  test case (catalog)  →  pytest         →  gap issue
AC 25-11B p.43       HSI-COLOR-001          HSI-TC-###             test_hsi_...       #NN
```

- **Requirement IDs** live in the per-instrument spec: `HSI-<CLASS>-<NNN>` where CLASS ∈
  {`ANN` annunciation/flags, `COLOR`, `DEV` deviation, `SRC` source, `GEOM` geometry, …}.
- **Test-case IDs** `HSI-TC-<NNN>` live in the test-case catalog and are cited by the pytest
  that executes them; each test case names the requirement it verifies.
- The **repo is the system of record** (requirements + catalog + IDs). Issue trackers hold the
  *work* (implement a gap, write a case), not the requirements.

## 11. Open items / to-mine

- [ ] Deep-read **AC 25-11B** ch. 4–5 and **AC 23.1311-1C §17/§18/§22** for the full alerting +
      symbology + colour requirement set; pin pages.
- [ ] Extract the four **TSOs** into the corpus when available; reconcile with the ACs.
- [ ] Pin IFH/IPH pages for deviation full-scale values (§4.2).
- [ ] Extend this file per instrument as verification rolls out beyond the HSI.

## 12. Autopilot mode annunciation and target cues (AFC4) -- source material

**Source note.** AC 25.1329-1C (Approval of Flight Guidance Systems, 10/27/14) is the
FAA's guidance for mode annunciation and is not yet in the MAOS corpus. AER-5808 read it
from the public copy at `faa.gov/documentLibrary/media/Advisory_Circular/AC_25_1329-1C.pdf`
(119 pages, md5 `b371f02dd6e039b1966996466f033673`), with the same `===== PAGE N =====`
text extraction; page numbers below are PDF pages. Add it to the corpus with the next
regeneration. Like AC 25-11B it is transport-category material used as best practice.

### 12.1 What the strip must say

- **State, not switches.** "Mode annunciation must indicate the state of the system ...
  Mode selector switch position or status is not acceptable as the sole means of mode
  annunciation" (**AC 25.1329-1C §44.c, p.41**). Engagement likewise: "The selector switch
  position is not acceptable as a means of indication" (**§27.a(2), p.30**).
- **Active vs armed, plus targets.** Annunciations "must effectively and unambiguously
  indicate the active and armed modes," conveying "what the FGS is doing (for active
  modes), what it will be doing (for armed modes), and target information (such as
  selected speed, heading, and altitude)" (**§44.c(1), p.41**). "Engaged modes should be
  annunciated at different locations than armed modes" (**§44.c(2), p.41**) "and with
  different colors" (**§44.c(4), p.42**).
- **Where.** In the forward field of view, "a suitable location is on the PFD"
  (**§44.c(2), p.41**). AC 23.1311-1C **Table 3 (p.37)** puts "Autopilot and Flight
  Director Modes" within 15 deg of the pilot's centreline. Annunciations should be
  positioned like their controls (**AC 25.1329-1C §43.b(4), p.41**).

### 12.2 Mode changes and capture

- **Operationally relevant changes** "should be clearly and positively annunciated";
  "Altitude Capture is an example of an operationally relevant mode that should be
  annunciated" (**§44.d(1), p.42**).
- **Attention-getting.** "The transition from an armed mode to an engaged mode should
  provide an additional attention-getting feature, such as boxing and flashing on an
  electronic display ... for a suitable, but brief, period (for example, ten seconds)"
  (**§44.d(2), p.42**). AC 23.1311-1C **§18.3 (p.45)** lists flashing, boxing and outlining
  as ways to make abnormal indications unmistakable.
- **Failure to engage or arm** "should be apparent" (**§44.e, p.42**).

### 12.3 Disconnect

- "Since it is necessary for a pilot to immediately assume manual control following
  disengagement ... a warning (both visual and aural) must be given" (**§27.b(2)(a),
  p.32**). The aural part continues until silenced by the quick-disengage control,
  re-engagement, or "another acceptable means" (**§27.b(2)(b), p.32**). Red is the warning
  colour (**AC 25-11B Table 5-1, p.43**, §3 above).

### 12.4 Invalid data and targets on the tapes

- "The FD guidance cue(s) should be removed when guidance is determined to be invalid"
  (**AC 25.1329-1C §28.a(2)(c), p.35**); the strip applies the same rule to stale mode
  state, with §2's "do not display misleading information" (AC 25-11B §4.2, p.21-22).
- **Airspeed target.** "The design of an airspeed indicator should include the
  capability to incorporate a reference mark that will reflect the current target
  airspeed of the flight guidance system" (**AC 25-11B App. A, A.4.2, p.71**).
- **Corpus silent** on a VS target bug and on a capture look for the selected-altitude
  box; those follow the brief (§5.5 items 3 and 5), not a cited requirement.

### 12.5 Citation self-check (Stage 1 Verify)

Re-grepped against the page-marked extraction (AER-5808); each reproduces on the page
cited: §44.c "Mode selector switch position or status is not" (p.41); §44.d(2) "for a
suitable, but brief, period" (p.42); §27.b(2)(a) "a warning (both visual" (p.32);
AC 25-11B A.4.2 "reference mark that will reflect the current target" (p.71). **PASS.**

Spec: [`ap_annunciator_widget_spec.md`](ap_annunciator_widget_spec.md).

## 13. Configurable annunciator lamps (ANN1) -- source material

**Source note.** The verification contract lists AC 23.1311-1C and AC 25-11B as corpus
documents. AER-6347 read both from the public copies (`faa.gov/documentLibrary/media/Advisory_Circular/AC_23_1311-1C.pdf`,
md5 `d6b980404fc419ea5d8bb93eaf1585ab`; `.../AC_25-11B.pdf`, md5
`2644d861d79284ca1bde79163b9471da`) with the same `===== PAGE N =====` extraction; page
numbers below are PDF pages. The `annunciator` is a builder-configured block of lamps, each
bound to a FIX key, so the guidance that applies is the general annunciation and colour
guidance, not a function-specific one.

### 13.1 What a lamp must be

- **Distinct and in one place.** "The visual annunciators should be distinctive under all
  normal lighting conditions ... Consistently locate annunciations in a specific area of the
  electronic display" (**AC 23.1311-1C §18.1, p.45**). Placement is the builder's; the
  instrument draws each lamp in a fixed grid cell, so a lamp never moves as states change.
- **Never misleading.** "The display is not to provide any misleading information"
  (**§18.1, p.45**). A lamp whose source is old, bad or failed is drawn stale, never as its
  last state; a lamp with no source ever seen draws nothing.
- **Abnormal looks abnormal.** "Alerting messages should differentiate between normal and
  abnormal indications ... using techniques such as different shapes, sizes, colors,
  flashing, boxing, outlining, etc." (**§18.3, p.45**). Warning and caution are reverse video
  (a filled box); a change can be boxed and flashed; stale is a dashed outline.
- **Colour is not the only cue.** Colour "should not be the sole means of discrimination of
  critical information. Use symbols or letters, as well as color" (**§22.6, p.49**). Every
  lamp carries its caption; off is dim, not blank, unless the builder sets `off_text: ""`.

### 13.2 Colour by level

- **Red and amber are for warnings and cautions.** "Use red as the warning annunciation for
  emergency operating conditions ... Use amber for the cautionary annunciation for abnormal
  operating conditions ... Use white or another unique color for advisory annunciations ...
  Use green for indication of safe operating conditions" (**§22.7, p.49-50**). "The use of
  the colors red and yellow for other than warnings and cautions is discouraged" (**§22.1,
  p.47**). AC 25-11B **Table 5-1 (p.43)**: warnings red, "Cautions, non-normal sources
  Yellow/Amber", "Engaged modes/normal conditions Green".
- **Exceedances follow the limits.** Supplementary displays should "clearly annunciate and/or
  display any exceedance to the pilot in the appropriate color" (**§18.6, p.46**). In this
  stack the limit lives once, in fix-gateway, and reaches the display as the key's
  `annunciate` flag; a lamp may light red or amber only from that flag (Bill, 2026-11-22).
- **Cyan** (`info`) is "another unique color" under §22.7; AC 23.1311-1C Table 5 (p.48)
  already uses cyan for armed modes and selected values, so it does not collide with the
  alert colours.

### 13.3 Corpus silent

On a lamp grid's layout, on how long a change should flash for a non-mode annunciation
(AC 25.1329-1C §44.d(2) gives ten seconds as an example for mode changes, §12.2), and on
how a configurable panel should guard its alert colours. The level rule is Bill's ruling,
not a cited requirement.

### 13.4 Citation self-check (Stage 1 Verify)

Re-grepped against the page-marked extraction (AER-6347); each reproduces on the page
cited: §18.1 "visual annunciators should be distinctive under all normal lighting conditions"
(p.45); §18.3 "different shapes, sizes, colors, flashing, boxing, outlining" (p.45); §22.1
"The use of the colors red and yellow for other than warnings and cautions is discouraged"
(p.47); §22.7 "Use white or another unique color for advisory annunciations" (p.50); AC
25-11B Table 5-1 "Engaged modes/normal conditions Green" (p.43). **PASS.**

Spec: [`annunciator_widget_spec.md`](annunciator_widget_spec.md).

## 14. Crew alerting window and marker (CAS3) -- source material

**Source note.** AC 25.1322-1 is not among the verification contract's corpus documents.
AER-5842 (the CAS1 brief) and AER-6346 read it from the public copy
(`faa.gov/documentLibrary/media/Advisory_Circular/AC_25.1322-1.pdf`, md5
`7f5714f71b0ff9199fc8aaf9b354e398`), with AC 23.1311-1C (md5
`7d7f6f430e00857c18cef792d60b018e`), the Garmin G3X Touch Pilot's Guide 190-01754-00 Rev Z and
the Dynon SkyView HDX Pilot's User Guide Rev Q. Page numbers are PDF pages. AC 25.1322-1 is
written for transport airplanes; it is used here as the most complete statement of alerting
practice, not as a requirement on this stack (the brief's section 3 says why). The design it
grounds is the makerplane brief `briefs/crew_alerting.md`.

### 14.1 What an alert list must do

- **Most urgent first.** "When multiple alerts exist in a specific category ... a means for
  the flightcrew to determine the most recent or most urgent alert must be provided ... the
  most recent or highest priority alert may be listed at the top of its own category"
  (**AC 25.1322-1 §8, p.10-11**). AC 23.1311-1C repeats it for Part 23 displays (**§18.4,
  p.46**). The gateway sorts warning, caution, advisory, then unacknowledged, then newest;
  the window keeps that order.
- **Removed when the condition clears.** "The visual alert message must be removed from the
  display when the condition no longer exists" (**§9b, p.12**).
- **Overflow is shown, with its urgency.** "Either through a positive indication on the
  display or through normal flightcrew procedures, a means should be provided to identify if
  alert messages are stored (or otherwise not in view)" (**§9, p.12**); "an overflow
  indication ... Use indications to show the number and urgency levels of the alerts stored"
  (**Appendix 1, p.22**). The window's last row is `+k` in the colour of the most urgent
  hidden line.
- **Acknowledge silences the cue, not the message.** "Reaching forward and pressing a switch
  light is a common, acceptable means of suppressing the attention-getting components of an
  aural alert, a flashing master warning, or a caution light" (**§12c, p.14**). Acknowledge
  stops the flash; the line stays until the condition clears.
- **Flashing is an attention-getting property**, with "outline boxes, brightness, and size"
  (**Appendix 1, p.18**).
- **Consistent location.** "The intent is to provide an intuitive and consistent location for
  the display of information" (**Appendix 1, p.22**). AC 23.1311-1C §18.1 (p.45) asks the same
  of annunciations. Placement is the builder's; the shipped default is the project owner's
  pick (brief 6.6).
- **Loss of the alerting function is assessed.** "Assess the reliability of the alerting
  system by evaluating the reduction in the safety margin if the alerting system fails ...
  (1) Loss of the complete alerting function" (**§7d, p.9**). Hence `CAS FAIL`, `GATEWAY
  LINK LOST` and `CAS NOT SHOWN`.

### 14.2 Colour by level

- "Visual alert indications must conform to the following color convention: (1) Red for
  warning-alert indications. (2) Amber or yellow for caution-alert indications. (3) Any color
  except red or green for advisory alert indications" (**AC 25.1322-1 §11a, p.12**); Appendix 1
  narrows advisories to "Any color except red, amber, yellow, or green" (**p.23**). White
  advisories match G3X (**PG Rev Z p.106**) and SkyView (**PUG Rev Q p.12-1**).
- Colour is not the only cue: the marker names its level in words (AC 23.1311-1C §22.6,
  p.49, cited in §13.1).

### 14.3 Corpus silent, or departed from

- **Two senses.** AC 25.1322-1 §6 asks for warnings and cautions to reach two senses. There
  is no audio output in this stack, so slice 1 is visual only: a recorded deviation
  (CASW-AUR-001, FHA open item O11).
- **Flash rate and style.** Neither AC sets a rate for a flashing message line. The window
  uses the shared tile's 0.5 s half-period and swaps reverse video and outline so the text
  stays legible; the look is the project owner's call.
- **Recall and clear** (§9) are out of slice 1 (CASW-RCL-001).

### 14.4 Citation self-check (Stage 1 Verify)

Re-read against the PDF text (PyMuPDF extraction, AER-6346); each reproduces on the page
cited: §9b "must be removed from the display when the condition no longer exists" (p.12);
§11a "Red for warning-alert indications" (p.12); §12c "suppressing the attention-getting
components of an aural alert, a flashing master warning, or a caution light" (p.14); §7d "(1)
Loss of the complete alerting function" (p.9). **PASS.**

### 14.5 Primary field of view (the installation requirement, CASDOC1)

Basis for the installation requirement in [`cas_widget_spec.md`](cas_widget_spec.md) §7,
[`annunciator_widget_spec.md`](annunciator_widget_spec.md) §8 and the wiki page *Designing Your
Panel*. Both ACs re-read for AER-6416 from the public copies, whose md5s match §14's source
note; page numbers are PDF pages.

- **Definition.** "Primary optimum FOV is based on the vertical and horizontal visual fields
  from the design eye reference point that can be accommodated with eye rotation only. With
  the normal line-of-sight established at 15 degrees below the horizontal plane, the values
  for the vertical and horizontal (relative to normal line-of-sight forward of the aircraft)
  are +/-15 degrees" (**AC 23.1311-1C §15.2, p.35**). AC 25.1322-1 gives the same definition
  (**Appendix 5, p.40**).
- **Warnings and cautions belong there.** "This area is normally reserved for primary flight
  information and high priority alerts ... warning or cautionary information that requires
  immediate pilot action or awareness, should be placed in the primary FOV" (**§15.2, p.35**);
  "Warnings and cautions should also be in the primary FOV" (**§10.1, p.29**). Master warning
  and caution lights "should be located in each pilot's primary field of view" (**AC
  25.1322-1 Appendix 1 §1a, p.20**).
- **The figure a builder can measure.** Table 3 gives "System Warnings and Cautions-
  Including Failure Annunciation" 15 degrees, approximately 8 inches from the reference
  centre line, and "Advisories Annunciations" 35 degrees, 21 inches; Note 1 measures "based on
  a viewing distance of 30 inches from the panel ... from the center of basic T", centre to
  centre, horizontally (**AC 23.1311-1C Table 3, p.37**).
- **Why 15 and not 35 here.** "Some annunciations may be acceptable within 35 degrees if they
  are associated with a unique aural tone or a master warning/caution annunciations that is
  within 15 degrees and with a pilot evaluation" (**Table 3 Note 4, p.37**). This stack has no
  tone and no master light, so 15 degrees applies to the marker and to warning and caution
  lamps.

**Citation self-check.** Each quotation above reproduces on the PDF page cited (PyMuPDF
extraction, AER-6416): AC 23.1311-1C md5 `7d7f6f430e00857c18cef792d60b018e`, AC 25.1322-1 md5
`7f5714f71b0ff9199fc8aaf9b354e398`. **PASS.**

Spec: [`cas_widget_spec.md`](cas_widget_spec.md).

## 15. FIS-B weather text page (WXD2) -- source material

What a page of uplinked text weather must show, from the FAA corpus
(`reference/faa_text/` in the AeroCommons workspace). Page numbers are PDF pages of the
corpus copy.

### 15.1 What the products are for

- **Strategic, not tactical.** "FIS aviation weather products ... are not appropriate for
  tactical (typical timeframe of less than 3 minutes) avoidance of severe weather ... FIS
  supports strategic (typical timeframe of 20 minutes or more) weather decision-making"
  (**AIM 7-1-9 d.4, p.540**).
- **Information only, and possibly old.** "The weather products provided by FIS-B are for
  information only ... some of the data that is rendered can be up to 20 or 30 minutes old
  and not current" (**FAA-H-8083-25C p.13-23, PDF p.333**). So the page shows every
  product's own time (WX-PAGE-002) and never draws an old product as current
  (WX-PAGE-004), and nothing on it claims more than information (WX-PAGE-013).
- **The pilot must be able to see a failure.** "Users of FIS-B should familiarize themselves
  with the operational characteristics and limitations of the system, including: ...
  product lifecycles; modes of operation; and indications of system failure" (**AIM 7-1-9
  e.3, p.541**). Hence the gateway's state on every product (WX-PAGE-003) and `NO FIS-B`
  with its reason (WX-PAGE-009).
- **NOTAM coverage.** "Except for TFRs, NOTAMs older than 30 days are not provided"
  (**AIM 7-1-9 e.3 NOTE, p.541**). The page lists what the uplink carries; it is not a
  complete NOTAM search, and the pilot in command still reviews all necessary information
  (same note).

### 15.2 Misleading information

- "The display is not to provide any misleading information" (**AC 23.1311-1C §18.1,
  p.45**), and adding weather to a display "may affect the hazards associated with the loss
  of, or misleading information from, the display" (**§10.3, p.30**). The hazard rows are
  WX-1 and WX-2 (`docs/safety/fha_avionics_stack.md`).
- A section that cannot be filled must not read as empty: AIRMET, SIGMET, CWA and TFRs
  carry no station in FIS-B. The gateway lists them apart from the station's products,
  unfiltered by location, and the page says so; from a gateway that does not send them,
  the page says they are not available (WX-PAGE-011).
- A lost receiver is an "indication of system failure" (AIM 7-1-9 e.3, above): the page
  shows `NO FIS-B` and the last uplink time when the gateway says FIS-B is not received
  (WX-PAGE-010).

### 15.3 Corpus silent, or outside it

- **No FAA maximum display age** for FIS-B text was found in the AIM 7-1-9 and table 7-1-3,
  AC 23.1311-1C, AC 25-11B, FAA-H-8083-15B, -16B or -25C (the CAP-402 spec's search, read
  again here for the text products). The age limits are the gateway's, ruled by the project
  owner (fix-gateway `doc/plugins/stratux.md`, FIS-B text weather).
- **AC 00-63B** (Use of Cockpit Displays of Digital Weather and Aeronautical Information,
  6/3/24), para 8.2.1, asks for each product's time stamp to be shown. It is not in the
  corpus: it was fetched from faa.gov for the CAP-402 spec, and the quotation is not
  reproduced here. Flagged as uncorpused.
- The colours (white live, grey old, amber annunciation) are not set by any FAA source
  read; they follow the pyEfis old-data convention and are the project owner's to judge.

**Citation self-check.** Each quotation above was found by text search in the corpus
files `AIM_2026-07-09.txt`, `faa-h-8083-25c.txt` and `AC_23_1311-1C.txt` on the PDF page
cited. **PASS.**

Spec: [`weather_page_spec.md`](weather_page_spec.md).
