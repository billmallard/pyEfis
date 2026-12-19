# Transponder (`xpdr`) Widget Specification

XPDR3 (pyEfis #919, CAP-714). The control head of a remote transponder on the
glass, the twin of the Tessera XPDR page (XPDR2). The bus contract and its
reasoning are fix-gateway `doc/transponder_control_spec.md` (XPDR0) and
`doc/transponder_keys.md` (XPDR1, the live key table). This file holds the
head's requirement IDs, which `docs/safety/fha_avionics_stack.md` rows XPDR-1
to XPDR-3 cite. Code: `src/pyefis/instruments/radio/xpdr.py`. Tests:
`tests/instruments/radio/test_xpdr.py`.

**Nothing here is certified or approved.** The transmitter stays a certified
COTS box (spec section 10); this is display software that asks it for things.

## 1. Data contract

| Key | Use |
|---|---|
| `XPDRCODE` | the code shown, four digits 0-7 |
| `XPDRMODE` | the mode shown, and which mode key is lit |
| `XPDRREPLY` | the REPLY lamp |
| `XPDRIDENT` | the IDENT key's light |
| `XPDRALT` | `PA` and the reported pressure altitude; never `PALT` |
| `XPDRADSB` | the ADS-B lamp |
| `XPDRFLTID` | the flight ID |
| `XPDRSPECIAL` | the special-code word and colour (written by fix-gateway's compute) |
| `XPDRCMD` | the one key written: `"<seq> CODE dddd"`, `VFR`, `MODE STBY/ON/ALT/OFF`, `IDENT` |

## 2. Requirements

| ID | Requirement | Source | Test (`test_xpdr.py`) |
|---|---|---|---|
| **XPDR-REQ-1** | Every code, mode, lamp and key light is the transponder's report. A press changes nothing on the glass by itself; a code being entered is drawn in the edit colour and is never a key | spec 4.1, 5.2; roadmap 9 governing rule | `test_the_ident_key_lights_from_xpdrident_not_the_press`, `test_a_mode_key_asks_for_its_mode`, `test_the_pending_code_is_drawn_in_the_edit_colour` |
| **XPDR-REQ-2** | A code is sent whole, once, on the fourth digit (keypad) or on the push (knob); nothing is sent before | AIM 4-1-20.e.1 | `test_entry_sends_one_code_on_the_fourth_digit`, `test_the_knob_edits_the_digits_and_the_push_sends`, `test_one_knob_pushes_step_through_the_digits` |
| **XPDR-REQ-3** | A sent code stays up until the transponder reports it or 2 s pass; then the report shows, so a refused code shows the old one again | spec 5.2, 6 | `test_the_sent_code_yields_to_the_report`, `test_a_refused_code_shows_the_old_report_after_the_settle` |
| **XPDR-REQ-4** | A code not yet sent is dropped after 10 s with no digit, on a touch elsewhere, and on leaving the screen | spec 5.2 | `test_ten_seconds_without_a_digit_drops_the_pending_code`, `test_a_touch_elsewhere_drops_the_pending_code`, `test_leaving_the_page_drops_the_pending_code` |
| **XPDR-REQ-5** | A fresh `XPDRSPECIAL` of 1-3 shows the code in the warning colour with HIJACK, RADIO or EMERG under it; 4 in the caution colour with RESERVED. The head never derives the series from the code | AIM 4-1-20.e.1-2, 6-2-2, 6-3-4, 6-4-2; spec 5.3 | `test_a_special_code_is_annunciated_from_xpdrspecial`, `test_the_head_annunciates_the_key_and_never_reads_the_code` |
| **XPDR-REQ-6** | No code or press is refused or limited: 7500, 7600, 7700 and 7777 are entered like any other, and each IDENT press is one `IDENT` | spec 4.1, 5.4; AIM 4-1-20.d | `test_a_special_code_is_never_refused`, `test_ident_is_one_write_per_press` |
| **XPDR-REQ-7** | A code that is failed, old or missing is a red `XXXX`, the mode a red `XXX`; bad is amber. Lamps and lit keys draw the dashed stale tile when their key is not fresh, never the last state. A stale `XPDRSPECIAL` draws the stale tile, neither an emergency nor none | IFLAG (`docs/instrument_flag_inventory.md`); spec 4.4 | `test_a_failed_or_old_code_is_removed`, `test_a_bad_code_stays_in_amber`, `test_a_failed_or_old_mode_is_removed_and_lights_no_key`, `test_a_lamp_never_shows_its_last_state`, `test_a_stale_special_is_neither_emergency_nor_none` |
| **XPDR-REQ-8** | The altitude shown is only `XPDRALT`, labelled PA, blank unless fresh; `PALT` is never read | 14 CFR 91.217; AIM 4-1-20.c.2; spec 5.1 | `test_no_altitude_writer_shows_nothing`, `test_it_reads_only_the_xpdr1_keys` |
| **XPDR-REQ-9** | VFR sends the `VFR` verb; the head never sends a VFR code of its own | spec 4.1, 5.2 | `test_vfr_asks_for_the_configured_code` |

## 3. Not in this widget

The CAS line for a special code (spec section 12, item 3: Bill's), the
configurator entry (XPDR4), the CAN-FIX bridge (XPDR5, XPDR6), TCAS modes and
the ICAO address (spec 5.5). How the head looks is Bill's (spec 12, item 5).
