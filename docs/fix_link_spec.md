# FIX Link Watchdog and Reconnect: Specification

Requirements for how pyEfis watches its link to fix-gateway and how it comes back after the
link is lost. The code is `src/pyefis/fix_watchdog.py` (the watchdog, its start, its config
and the `LINK MON OFF` cue), `src/pyefis/fix_reconnect.py` (one sender per client
connection) and the watchdog start in `src/pyefis/main.py`. The hazard rows are GW-1 and GW-2
in [`safety/fha_avionics_stack.md`](safety/fha_avionics_stack.md) section 3.3, through which
they reach PFD-2, PFD-4, PFD-6 and PFD-8; the fix is H1 in section 3.5.

Each requirement states behaviour the code has today. A test cites a requirement only where it
checks that sentence.

## 1. Purpose

The pinned pyavtools FIX client marks the database failed only when the gateway closes the
socket cleanly (GW-1). A gateway that hangs with its socket open, or a link that dies with an
error, leaves every value on the glass as it was, still flagged good (GW-2). The watchdog turns
that silence into failed data, so each instrument shows its own failure cue (red XXX). The
reconnect fix makes sure a dropped link comes back with its subscriptions, so the glass does
not stay failed until a restart.

## 2. What it does not cover

- **A hung display.** The watchdog runs on the GUI thread, so a hung GUI thread stops it too
  (FHA section 3.1.1, O8). The freeze monitor covers that case (H5).
- **A bad value flagged valid by its source.** The watchdog judges the link, not the data.
- **The crew alert.** While the watchdog has tripped, the CAS widgets show `GATEWAY LINK LOST`;
  that is CASW-LOC-001 in [`cas_widget_spec.md`](cas_widget_spec.md).

## 3. Requirements

The FHA row is the failure the requirement mitigates. The mitigation is the fix in FHA section
3.5, or the pull request that built it where the FHA names none.

### 3.1 Tripping on silence

| ID | Requirement | FHA row | Mitigation |
|---|---|---|---|
| LINK-TRIP-001 | While the watchdog runs, `FixLinkTimeout` seconds with no frame from the gateway marks every FIX key failed, once per outage, for a hang or a link error | GW-2 (PFD-2, 4, 6, 8) | H1 (pyEfis#411) |
| LINK-TRIP-002 | A live gateway does not trip the watchdog when no value changes: each check asks the gateway for the ping key, and its answer counts as a frame | GW-2 | H1 (pyEfis#411) |
| LINK-CLK-001 | A frame is any change of the ping key's timestamp, and silence is timed on a monotonic clock, so a wall-clock step (a GPS time set) does not trip the watchdog | GW-2 | H1 (pyEfis#411) |

### 3.2 Recovery

| ID | Requirement | FHA row | Mitigation |
|---|---|---|---|
| LINK-CLR-001 | After a trip, the next frame clears it and asks for every item again, so each key gets its value and flags back, even one whose value has not changed | GW-2 | H1 (pyEfis#411) |
| LINK-CLR-002 | A key pyEfis wrote while the link was down recovers clean: pyEfis never sends bad or fail, so the gateway's re-read returns it unfailed | GW-2 | pyEfis#885 |
| LINK-RCN-001 | After the link resets, the new connection asks for the item list and re-subscribes every key, and values resume | GW-2 | pyEfis#957 |
| LINK-RCN-002 | After the gateway closes the link of a client that stopped reading while pyEfis kept writing, the new connection re-subscribes every key and values resume | GW-1 | pyEfis#957 |

### 3.3 Start and config

The watchdog reads its config from the `main` section.

| ID | Requirement | FHA row | Mitigation |
|---|---|---|---|
| LINK-STR-001 | pyEfis starts the watchdog at startup from the `main` config; a start that raises does not stop the display, which boots with the watchdog off, reason recorded | GW-2 | H1 (pyEfis#411), pyEfis#516 |
| LINK-CFG-001 | `FixLinkTimeout` is the silence, in seconds, before a trip, 2.0 by default; the watchdog checks every 0.5 s, or every half timeout when that is shorter | GW-2 | H1 (pyEfis#411) |
| LINK-CFG-002 | A `FixLinkTimeout` of 0 or less turns the watchdog off | GW-2 | pyEfis#516 |
| LINK-CFG-003 | The ping key is `FixLinkPingKey` if set, else the first of `PITCH`, `ROLL`, `ALT`, `IAS` in the FIX database; with none, the watchdog is off | GW-2 | H1 (pyEfis#411), pyEfis#516 |

The ping key must be one pyEfis never writes: a local write moves the timestamp too and would
read as a frame from the gateway. The defaults are all gateway inputs.

### 3.4 The cue on the glass

| ID | Requirement | FHA row | Mitigation |
|---|---|---|---|
| LINK-CUE-001 | While the watchdog is off, for any reason, an amber `LINK MON OFF` is drawn on top of the boot screen, below the DEMO strip, refitted and touch-transparent | GW-2 | pyEfis#516 |
| LINK-CUE-002 | While the watchdog runs, no `LINK MON OFF` cue is shown | GW-2 | pyEfis#516 |

## 4. Tests

Each test names the requirement it checks in its docstring; the test evidence page lists
them per requirement.

Tests that pin a library defect (`test_without_watchdog_hung_gateway_leaves_data_good`,
`test_upstream_client_loses_reconnect_after_reset`,
`test_upstream_client_loses_reconnect_after_stalled_drop`) or a workaround's
plumbing (`test_item_keys_reads_the_real_database`, `test_install_patches_once_and_skips_the_mock`)
cite no requirement: they say when a pyavtools bump breaks a workaround or lets it go.

Not tested:

- The order of the start: that `main.py` starts the watchdog after the FIX client and before
  the GUI, and installs the reconnect fix before the FIX client starts.
- That the `LINK MON OFF` cue stays until pyEfis restarts.
- Reconnect after the gateway process itself restarts.
