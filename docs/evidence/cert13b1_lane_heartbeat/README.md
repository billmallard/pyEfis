# CERT13b1: lane heartbeat -- design record, sample frames and timeout readings

Prepared 2026-12-23 for pyEfis#645 (CERT13b, brief L2), before any code. Three things go to
Bill together: the proposed roadmap 9.1 block for `LANEHB<n>`, three candidate looks for the
"PFD n LOST" advisory, and readings of how long the GUI thread normally stalls on both
benches, with a suggested timeout. Nothing here changes pyEfis or fix-gateway behaviour.
Bill answered on 2026-12-23: a 3 s timeout, and the alert goes through CAS (section 2). The
block in section 2 is the text to land in MAOS-DESIGN.

Read against: pyEfis `dev` at `775b7e84`, fix-gateway `dev` at `dc4f52d`, canfix-spec
(fork) at `ca9611c`, maos-workspace `makerplane/briefs/redundant_lanes.md` (edition 2).

## 1. What CERT12d shipped, and what that changes in the brief's proposal

The brief (section 9) proposed: "a counter its pyEfis increments from the paint loop",
`tol` 1000 ms, "carried on CAN-FIX as lane n's NodeStatus". Read against the shipped code,
four things change.

1. **It is a timer tick, not a paint.** CERT12d (pyEfis #765) kicks its supervisor from a
   250 ms `QTimer` on the GUI thread (`frame_monitor.FrameMonitor.tick`), not from
   `paintEvent`. That was deliberate, and the heartbeat should follow it. Qt paints only
   when something changes: on a quiet bus a healthy lane can paint nothing for as long as
   the bus stays quiet (AER-6639 found the AI unrepainted on a static bus). A paint counter
   would report a healthy lane as lost. The cost is CERT12d's own wording in the FHA: a tick
   proves the GUI thread's event loop runs, not that a frame reached the glass.
2. **The timeout cannot be 1000 ms.** Section 3 below: on these benches a 1 s timeout would
   have raised the advisory in at least 19 runs over about 750 armed hours, all on healthy
   lanes. The suggestion is 3000 ms.
3. **The gateway's expiry sweep runs once a second** (`fixgw/database.py`,
   `UpdateThread(update, 1.0)`). A key with `tol` T goes old between T and T + 1 s after
   its last write, so the advisory appears in that window, not at T.
4. **NodeStatus needs a type code, and the receiver must key on the sender.** The quorum
   vote rides NodeStatus type 9 (`statusparameters.csv`, already in our canfix-spec fork).
   Types 10 to 255 are reserved, so the heartbeat needs type 10 added to the spec. The
   canfix plugin names `QVOTE<n>` from the frame's *value* (the vote equals the node id).
   A counter cannot do that, so the inbound side must name `LANEHB<n>` from the frame's
   *sending node id*, which is the filter the brief's Q3 finding asks for anyway.

## 2. The 9.1 block, as ruled

Bill answered the card on 2026-12-23: **3 s** for the timeout, and on the look: "why isn't
that CAS message instead of a custom error? If I have to choose one, look A works. But I
would be happier with CAS being the notification channel." So the advisory is a CAS caution,
raised by the gateway's `cas` plugin from its existing `invalid:` condition. That is look A
drawn by the real CAS window, with no new pyEfis widget. It also puts the "is lane n
running?" decision in the gateway, which owns the key, as roadmap section 9 asks.

Two corrections to the draft that went on the card, found while writing this: the
two-lane configs use CAN-FIX node ids 145 and 146 (`two_lane_1.yaml`, `two_lane_2.yaml`), so
`n` is the lane number, mapped from the sending node in config, not the node id itself. And
the draft's "a value that has not changed for `tol`" check is dropped: the CAS `invalid:`
condition reads the key's flags, and the gateway only relays frames lane n actually sent.

> **Lane heartbeat (`LANEHB1`, `LANEHB2`)** -- timeout and alert channel ruled by Bill
> 2026-12-23 (card on AER-8752: "3 Seconds works"; the alert goes through CAS); design in
> maos-workspace `makerplane/briefs/redundant_lanes.md` section 9, L2, checked against the
> frame-liveness monitor as shipped in pyEfis #765; record and readings in pyEfis
> `docs/evidence/cert13b1_lane_heartbeat/`. Each display lane tells the other, over CAN-FIX,
> that its GUI thread is still running. When it stops, the other lane's CAS shows PFD n LOST.
>
> | Key | Meaning | Writer / derivation |
> |---|---|---|
> | `LANEHB<n>` | `int` 0-65535, wrapping; `tol` 3000; not persisted. n is the lane number (1 is the PFD) | On lane n's own gateway: lane n's pyEfis, over netfix -- **one writer**. On every other lane's gateway: the `canfix` plugin, from a Node Status frame whose sending node its config maps to lane n -- **one writer** |
>
> **Frozen decisions:** (a) The counter advances on the GUI-thread timer tick that kicks the
> freeze monitor's supervisor (`frame_monitor.FrameMonitor.tick`, 250 ms) and nowhere else,
> and is published every second tick (2 Hz). Not from `paintEvent`: Qt paints only on
> change, so a paint counter reads a healthy lane on a quiet bus as lost. A tick proves the
> event loop runs, not that a frame reached the glass; a loop that runs while one widget's
> paint path is dead is caught by neither check (brief section 4, residual). (b) Never
> written from another thread. The FIX client's threads keep running when the GUI thread
> hangs (the gdb hang in pyEfis #765's evidence), so a heartbeat from one of them would say
> "alive" over a frozen display. (c) Publishing starts at the first paint of a widget in the
> main window, the latch the freeze monitor's grace already uses, and does not depend on the
> freeze monitor being armed. A lane showing FREEZE MONITOR OFF still publishes; the
> heartbeat is then the only cover for its freeze. (d) Transport: CAN-FIX Node Status
> Information, parameter type 10, "Display heartbeat", UINT, added to billmallard/canfix-spec
> `statusparameters.csv` (9 is Quorum; 10-255 reserved). The receiver names the key from the
> frame's **sending node**, through a node-to-lane map in its own `canfix` config, never from
> the value, and drops and logs a frame from a node mapped to its own lane. One lane's value
> can never land in the other lane's own key (the GW-3 mechanism, brief Q3). (e) `tol` 3000
> (Bill). The gateway's expiry sweep runs once a second, so the key goes old 3 to 4 s after
> the last heartbeat. The longest normal running stall on the benches was 2.31 s. (f) The
> alert is a CAS caution, raised by the gateway's `cas` plugin: one catalogue entry per peer
> lane, in that gateway's own connection config, `when: {invalid: LANEHB<n>, grace: <s>}`,
> text `PFD <n> LOST` (Bill: CAS is the notification channel). Only a gateway configured with
> a peer carries the entry, so a single-lane panel never shows it. `grace` holds it off while
> the peer boots; once the peer's key has been valid, a loss alerts at once, and a peer that
> never boots is reported when the grace runs out. No pyEfis widget is added; every display
> draws it in its CAS window as it draws any caution. The grace value is the build slice's
> (CERT13b) to propose from a power-up reading. (g) Not a primary key under CERT12 R5: the
> display reads it and nothing is commanded from it. Reversion on it is CERT13e's, not this
> record's. Its type and `tol` stay in fix-gateway `config/database/system.yaml`.

**What a pilot sees, as ruled** (timings from pyEfis #765's bench run): lane 1's GUI thread
hangs at t = 0. At 3.0 s the freeze monitor kills lane 1 and its screen goes dark. At 3 to 4
s, lane 2's CAS window shows a PFD 1 LOST caution. Lane 1's PFD is back about 9.5 s after the
kill, its first paint restarts the heartbeat, and the line clears. With the freeze monitor
off, lane 1 stays frozen with valid-looking values, and PFD 1 LOST stays up on lane 2 for as
long as lane 1 stays frozen. That is the case only the heartbeat covers.

## 3. Readings: the longest normal gaps between GUI-thread ticks

**Source.** The freeze monitor already measures exactly the interval the heartbeat would
ride on: the gap between two GUI-thread ticks. Each run logs a line whenever a gap over
0.5 s sets a new maximum for that run ("GUI thread stalled X s (longest so far)"). Every
such line in both bench journals from 2026-12-07 (the day #765 merged) to 2026-12-23 was
extracted, `raw/beelink_journal.txt` and `raw/pi5_journal.txt`, and classified with
`tools/gaps2.py` and `tools/gaps3.py`:

- **startup**: before the monitor armed (first paint plus 30 s of steady ticks);
- **shutdown**: within 15 s of the next pyEfis start, so the process was being stopped;
- **running**: everything else, the case a heartbeat timeout has to survive.

| | Beelink (X11, Intel N-series) | Pi 5 (eglfs, V3D) |
|---|---|---|
| Runs / armed hours | 264 / 368 h | 44 / 385 h |
| Longest **running** stall | **2.02 s** (2026-12-14 21:54Z, 97 min into a run) | **2.31 s** (2026-12-15 07:25Z); also 2.29 and 2.28 s in the same 8 min |
| Longest shutdown stall | 1.67 s | 2.76 s (the daily 10:18 restart) |
| Longest startup stall | 1.86 s, plus two of 23.3 and 24.3 s right after the restart below | 0.54 s |
| Runs whose running stall reached 1.0 / 1.5 / 2.0 / 2.5 / 3.0 s | 14 / 4 / 1 / 0 / 0 | 5 / 2 / 2 / 0 / 0 |

**What each timeout would have done on a healthy lane** (both benches, about 750 armed
hours; counts are lower bounds, because a run logs only a new maximum):

| `tol` | False "PFD n LOST" in the record | Advisory after a real freeze |
|---|---|---|
| 1000 ms (the brief's proposal) | at least 19 runs | 1-2 s |
| 2000 ms | at least 3 runs | 2-3 s |
| **3000 ms (suggested)** | **none**; 0.69 s above the longest running stall | 3-4 s; the freeze monitor has already killed the lane at 3.0 s |

**One real trip in the record.** On 2026-12-14 at 22:57:56Z the Beelink's freeze monitor
killed pyEfis: "no frame for 3.01 s". The journal shows the SVS building a new 2x2
heightmap patch at 22:57:53 during a simulator flight, then the kill three seconds later.
That is the freeze monitor's own false-trip row (FMON-1) happening on the bench, and a
3000 ms heartbeat would have shown PFD 1 LOST for it as well; the lane did go dark, so the
advisory would have been true. The 23.3 s startup stall was the restart that followed it
(22:58:04 start, stall ending 22:58:37); the 24.3 s one came on a start the next morning
(2026-12-15 07:19Z), cause not read. Both were before the monitor armed. The trip belongs
with the first-build work (FMON1b) and is reported there; it does not move the suggestion
here.

**Not measured.** Transport delay from pyEfis through netfix, CAN-FIX and the peer gateway
was not measured: there is no two-lane bench yet (L1). It adds to the 0-1 s expiry window
above, by milliseconds on a healthy bus. Paint-to-paint gaps were not measured either; the
argument against paint counting in section 1 is from the code and AER-6639, not from a
reading.

## 4. Sample frames: three looks for "PFD 1 LOST" (Bill chose A, through the real CAS)

The backdrop is a live scanout grab (`kmsgrab`) of the Pi 5's right-hand display,
1920x1200, `raw/pi_right.png`. It was taken read-only while a parallel bench session held
the Pi for a two-display X11 test, which is why the startup notice is still across the
bottom. The advisory is composited onto that still by `tools/make_frames.py`, a throwaway
script, not pyEfis code. Look B is pyEfis's own `LinkMonitorOffCue` widget (the FREEZE
MONITOR OFF cue) with the text changed; A and C are drawn by the script in pyEfis's CAS
caution colour `#ffaa00`.

![Looks A, B and C side by side, each at half scale](looks_side_by_side.png)

Left to right, half scale:

- **A, a CAS line.** One caution line, amber on black, where a CAS list sits on the MFD
  pane. Quietest, and it reads as one alert among others. `lookA_cas_line.png`,
  `lookA_cas_line_zoom2x.png`.
- **B, the FREEZE MONITOR OFF banner.** The same widget, top centre, steady. The pilot
  learns one shape for both "a monitor is off" and "the other PFD is gone". At this
  layout it covers the selected-altitude box on the altitude tape, as FREEZE MONITOR OFF
  does today. `lookB_banner.png`, `lookB_banner_zoom2x.png`.
- **C, an inverse amber flag.** Amber filled, black text, 1.5 times B's height, over the
  top of the attitude. The hardest to miss; it covers the upper pitch ladder.
  `lookC_inverse_flag.png`, `lookC_inverse_flag_zoom2x.png`.

`raw/pi_right.png` is the backdrop with nothing added. The `_zoom2x` crops are 2x
nearest-neighbour.

## Regenerate

```sh
# readings: journals from each bench, then classify
ssh pyefis@10.110.10.241 'journalctl --since 2026-12-07 -o short-iso --no-pager \
  -g "frame (monitor|supervisor)|Starting pyEFIS"' > raw/beelink_journal.txt
ssh wpballard@10.110.10.199 'journalctl --since 2026-12-07 -o short-iso --no-pager \
  -g "frame (monitor|supervisor)|Starting pyEFIS"' > raw/pi5_journal.txt
python3 tools/gaps.py  raw/beelink_journal.txt raw/pi5_journal.txt   # per run
python3 tools/gaps2.py raw/beelink_journal.txt raw/pi5_journal.txt   # by phase
python3 tools/gaps3.py raw/beelink_journal.txt raw/pi5_journal.txt   # threshold counts

# backdrop (Pi 5; the right-hand 1920x1200 of the scanout)
ssh wpballard@10.110.10.199 'sudo ffmpeg -y -device /dev/dri/card1 -f kmsgrab -i - \
  -frames:v 1 -vf hwdownload,format=bgr0 /tmp/grab.png'

# frames (offscreen Qt, pyEfis src on PYTHONPATH, a fonts.conf so text renders)
QT_QPA_PLATFORM=offscreen PYTHONPATH=src python3 \
  docs/evidence/cert13b1_lane_heartbeat/tools/make_frames.py raw/pi_right.png <outdir>
```
