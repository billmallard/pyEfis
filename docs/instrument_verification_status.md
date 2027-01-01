# Instrument Verification — Status

Index + running status for the **standards-grounded instrument verification** workstream.
Each instrument is held to FAA Part 23 / AC / TSO material as an **engineering target**
(certifiable-quality *without* certification — deviations documented), verified against the
FAA corpus, and closed with an executable test catalog. See
[`avionics_reference.md`](avionics_reference.md) for the standards basis and the framing.

Branch: **`dev`** (billmallard/pyEfis fork). Last updated: 2026-11-16.

## The template (repeated per instrument)

FAA standards → per-instrument spec `<name>_widget_spec.md §4` with stable
`<WIDGET>-<CLASS>-NNN` requirement IDs (each cited to doc + PDF page) → test catalog in
`tests/instruments/<w>/` (passing tests verify shipped behaviour; **`xfail(strict)` tests
are the self-closing gap tracker** — each flips the run red when its feature lands) →
implement → visual-verify offscreen → **deploy to the Pi** (scp/patch, LF-normalized;
`diff --strip-trailing-cr` to see the real delta) → mark DONE.

Run one widget's suite:
`cd pyEfis; PYTHONPATH="C:/pylib;src" python -m pytest tests/instruments/<w>/ --no-cov -q -p no:cacheprovider`

## Status by instrument

The first seven areas below are **verified + deployed to the Pi**; the autopilot row is verified offscreen, on a Pi 5 GL capture sheet and live against X-Plane on the Beelink, but not yet deployed to the Pi (AFC4, AER-5808, AER-6288). "Code gaps" counts
*implementable* gaps still open; data-blocked items are tracked separately.

| Instrument | Spec | Suite | Open code gaps | Data-blocked (tracked) |
|------------|------|-------|----------------|------------------------|
| **HSI** | [hsi_widget_spec.md](hsi_widget_spec.md) | 25 pass | none (3 warning flags done) | — |
| **Attitude (AI)** | [ai_widget_spec.md](ai_widget_spec.md) | all pass, no xfail (AI-LIM-001 closed, AER-5086) | none | — |
| **Airspeed tape** | [airspeed_widget_spec.md](airspeed_widget_spec.md) | 12 pass | none | — |
| **Altimeter tape** | [altimeter_widget_spec.md](altimeter_widget_spec.md) | 14 pass (+ `test_altsel.py`) | none | — (AL-BUG-001 shipped on `ALTSEL`, pyEfis #310) |
| **VSI** | [vsi_widget_spec.md](vsi_widget_spec.md) | 11 pass | none | — |
| **Turn coordinator / slip-skid** | [tc_widget_spec.md](tc_widget_spec.md) | 9 pass | none | — |
| **Heading / compass** | [heading_widget_spec.md](heading_widget_spec.md) | (in HSI suite) 29 pass | none | — |
| **Autopilot annunciation + target cues** (AFC4) | [ap_annunciator_widget_spec.md](ap_annunciator_widget_spec.md) | 96 pass, no xfail (`tests/instruments/autopilot/`; AP-ANN-002 gap closed by `APALTREF`, AER-5808) | none | Pi 5 GL sheet with AFC5, accepted by Bill (`docs/aer-5808-evidence/joint/`); a real AFC2 X-Plane session replayed through the adapter (`replay.png`). Live X-Plane session 16dfbb9a74a7 on pyEfis `dev` (AER-6288, `docs/aer-6288-evidence/bench/`): all 376 frames show the modes the bus reported, through HDG, NAV, VS to ALT, an IAS climb, DISC and NO AP DATA. Not seen live: `ALT CAP` and the ALTSEL capture look (X-Plane never set `APALTCAP`), and an armed lateral mode |
| **Annunciator lamps** (ANN1) | [annunciator_widget_spec.md](annunciator_widget_spec.md) | 76 pass, no xfail (`tests/instruments/annunciator/`; 13/13 guards mutation-killed, AER-6347) | none | Verified offscreen; Beelink bench captures of a 2x3 block on the ANN1 card (AER-6347). Not deployed to the Pi |
| **Crew alerting window and marker** (CAS3) | [cas_widget_spec.md](cas_widget_spec.md) | 94 pass, no xfail (`tests/instruments/cas/`; 13 of 14 guard mutants killed, the survivor equivalent); CASW-AUR-001 deviation (no audio), CASW-RCL-001 gap (recall, a later slice) | none | Private gateway plus Xvfb run of the CAS1 brief's bench steps (`docs/aer-6346-evidence/`); live on the Beelink and the Pi 5 as a CAS tab next to Radio with markers elsewhere (Beelink frames in the evidence; the Pi has no screenshot path). No window ships: placement is the builder's (Bill, 2026-11-23) |
| **FIS-B weather text page** (WXD2) | [weather_page_spec.md](weather_page_spec.md) | 76 pass, no xfail (`tests/instruments/weather/`; goldens from a real FIS-B capture through fix-gateway's own weather store, with its `fisb` and `area` fields; guard mutants all killed) | none | Offscreen renders on the Pi 5 (`docs/aer-6957-evidence/`); no glass screenshot exists on the Pi |

**Net: no implementable code gap is open.** EFIS-ALTSEL-006 is implemented (below). The last
data-blocked item, AI-LIM-001, closed with AER-5086 (further below).

## What shipped (highlights)

- **HSI** — three warning flags (HDG/NAV/GS) + LOC-gated glideslope.
- **AI** — excessive-bank + excessive-sideslip amber cautions; unusual-attitude **recovery
  chevrons** (A.2.2); **de-clutter** at unusual attitude (p.47).
- **Airspeed** — low-speed **red band VSO→0** + high-speed **red band VNE→top** (§17.7.1).
- **Altimeter** — 500/1,000-ft **tick tiers** (§17.8.a) + 6-second **altitude trend**
  (§17.8.b, ALT-default so the shared VS tape stays quiet).
- **VSI** — `VSI_PFD` invalid-VS annunciation (Table 4-6 Major "misleading VS").
- **Turn coordinator** — excessive-slip **amber ball** (A.2.6), matching the AI slip/skid.
- **Heading** — `DG_Tape` invalid-heading annunciation (§8.6.a; resolved the in-code TODO).

**Fleet consistency thread:** every moving/scrolling display (VSI_PFD, DG_Tape) and every
slip-skid (AI, TC) now annunciates invalid data (red `XXX`/flag on fail or old, grey on bad; old since IFLAG7)
and excessive-slip the same way, off the same FIX keys.

## Selected altitude: gateway and display both done

fix-gateway #90 (merged to its `dev` 2026-10-31) did the gateway side of the selected-altitude
requirements in [requirements.md](requirements.md):

| Requirement | Status | Where |
|-------------|--------|-------|
| EFIS-ALTSEL-005 deviation alert | met | fix-gateway annunciate plugin sets the `ALTSEL` annunciate flag past 200 ft, armed on capture |
| EFIS-ALTSEL-006 bug recolours on the flag | met | pyEfis #362: `BugBinding` reads the `ALTSEL` annunciate flag; box and bug turn `alt_bug_alert_color` (amber `#ffb000` by default) and clear with the flag |
| EFIS-ALTSEL-008 any client may set it | met for FIX clients | fix-gateway sends CAN-FIX 461 but does not read it |
| EFIS-ALTSEL-009 threshold in config | met | `connections/annunciate.yaml` |
| EFIS-ALTSEL-010 computed in the gateway | met | the flag rides on `ALTSEL` to every client and on CAN-FIX 461 |

The same PR moved `ALTSEL` and `GCUSEL` from the user's `custom.yaml` into the shipped
`database/gcu.yaml`, so a gateway update delivers them with no hand edit. That holds only when
fixgw starts without `--config-file`. An install started with it, including fix-gateway's own
systemd unit and the Pi 5 bench, skips the config update (fix-gateway #92).

None of these had an `xfail(strict)` tracker, so nothing flipped. The 005/009/010 behaviour is
covered by fix-gateway's own annunciate tests. EFIS-ALTSEL-006 got an `xfail(strict)` tracker
before its implementation (pyEfis #362, `tests/instruments/altimeter/test_altsel.py`), and it
passed a live check against the Pi 5 gateway: the flag set past 200 ft after capture, and the bug
turned amber and cleared. pyEfis computes no deviation; the flag is its only input. Bill chose
the colour on 2026-11-01: amber on both the box and the bug.

## Data-blocked gaps (need a fix-gateway key)

None open. AL-BUG-001 closed with pyEfis #310. AI-LIM-001 (pitch-limit / stall margin on the
AI, A.2.4) closed with AER-5086, on `AOA` + `AOA.Warn` from fix-gateway's `onspeed` plugin
(fix-gateway#121, which answered [billmallard/fix-gateway#13](https://github.com/billmallard/fix-gateway/issues/13),
EFIS-AOA-001). Its marker's look is Bill's call on that PR's bench renders.

## Open enhancements (non-blocking, tracked in the specs)

- **Airspeed:** takeoff inhibit of the low-speed red band (§17.7.a — needs a WoW/phase
  signal). The green-arc bottom (VS0 where §23.1545 wants VS1) is fixed by
  [#396](https://github.com/billmallard/pyEfis/issues/396): green now starts at `Vs`, falling
  back to `Vs0` when `Vs` is unset.
- **Altimeter:** configurable range; the `screenbuilder_factory.py` `show_trend`/
  `trend_lookahead` forwarding is committed locally but **not yet deployed to the Pi** (the
  Pi's factory is a few commits behind — the trend still works via the dbkey default).
- **VSI:** configurable range per §A.6.
- **TC:** `TurnCoordinator_Tape` is unregistered/unwired legacy — would need TC-ANN-001 if
  ever wired.
- **Heading:** heading-vs-track **source indication** (§8.6.b) — no track selection in the
  stack yet.
- **HSI (deferred follow-ups):** `_showCDI`-on-fail, TO/FROM styling, NAVSRC persistence
  ([#84](https://github.com/billmallard/pyEfis/issues/84)).

## Corpus + reference

- Curated, page-cited standards basis: [`avionics_reference.md`](avionics_reference.md)
  (§2 no-misleading, §3 colour, §4 HSI + §4.4 heading, §5 AI, §6 airspeed/altitude tapes,
  §7 VSI, §8 turn coordinator).
- Full FAA text (grep-able, `===== PAGE N =====` markers): `MAOS/reference/faa_text/*.txt`
  (not committed). Key docs: **AC 25-11B**, **AC 23.1311-1C**, **14 CFR part 23**.
- This corpus + the per-instrument catalogs are also the grounding substrate for the
  Auspex test-oracle effort.
