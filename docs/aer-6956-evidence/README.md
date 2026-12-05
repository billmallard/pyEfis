# RTE2 bench evidence (AER-6956)

Live captures from the Beelink bench (X11 kiosk, 1920x1080), 2026-11-29.
pyEfis was at `aer-6956/route-text-watch` (5e2374ef) and fix-gateway at
`aer-6956/route-text-key` (72696f8), both staged with `bench-deploy.sh --ref`.
Each PNG is the right-hand Flight Plan pane (x 1248-1920), cropped from a
whole-display x11grab (`shot.sh` below). No scaling.

Each route was posted to fpl_exchange over the bench network from another
machine, as the tablet would post it: `curl` to `http://10.110.10.241:8080/route`.
`page.html` is the page the gateway served (`GET /`), with the route box.

| File | What it shows |
|---|---|
| `1_before.png` | The bench's standing route (KSBA-KSMO, FPLSEQ 70) |
| `2_pasted_banner.png` | After the paste: `ROUTE FROM EFB` and the text on the banner. The route is unchanged |
| `3_review_sheet.png` | Review: expanded on the page, `ROUTE FROM EFB: KSBA-KPMD`, 13 fixes, the same as RTE1b's typed route |
| `4_accepted.png` | Accept: KSBA-KPMD is the plan, with V485 and V459 kept as airway segments |
| `5_runway_prompt.png` | A second paste, `KSBA FLOUT5 VTU V27 GVO KSMX`, then Review: FLOUT5 needs a runway, and the chooser asks |
| `6_sid_sheet.png` | RW25: the plan on the sheet, `ROUTE FROM EFB: KSBA-KSMX` |
| `7_after_reject.png` | Reject: byte-identical to `4_accepted.png` (md5 933f9d17 on the full frame) |

The first paste was form-encoded, as Safari sends it, in lower case with a
line break: `ksba flout vtu v485 ohigh tte\r\nV459 LOPES PAIDD JEFFY V459 LHS KPMD`.
The second was a raw `text/plain` body, as an Apple Shortcut would send it.

Bus readings (`bus.py`, fixgw netfix), after each step:

    before:           FPLRTE='' FPLRTESEQ=0 FPLRTEDONE=0 | KSBA-KSMO FPLSEQ 70 FPLLDSEQ 70 FPLCOUNT 24 FPLSEGCNT 7
    pasted:           FPLRTE='KSBA FLOUT VTU V485 OHIGH TTE V459 LOPES PAIDD JEFFY V459 LHS KPMD'
                      FPLRTESEQ=1 FPLRTEDONE=0 | KSBA-KSMO FPLSEQ 70 FPLLDSEQ 70 FPLCOUNT 24 FPLSEGCNT 7
    review open:      (unchanged)
    accepted:         FPLRTESEQ=1 FPLRTEDONE=1 | KSBA-KPMD FPLSEQ 71 FPLLDSEQ 71 FPLCOUNT 13 FPLSEGCNT 7
                      ids KSBA FLOUT VTU HENER OHIGH TTE WRING AMONT LOPES PAIDD JEFFY LHS KPMD
    second pasted:    FPLRTE='KSBA FLOUT5 VTU V27 GVO KSMX' FPLRTESEQ=2 FPLRTEDONE=1 | KSBA-KPMD FPLSEQ 71
    rejected:         FPLRTESEQ=2 FPLRTEDONE=2 | KSBA-KPMD FPLSEQ 71 FPLLDSEQ 71 FPLCOUNT 13
    "KSBA;FPLCMD KSMX" posted: HTTP 400 "Not accepted: BAD CHARACTER ';'.", bus unchanged

## How it was made

1. Backups under `~/bench-scratch/aer6956/`: `flightplan_state.json`
   (Accept commits) and `preferences.yaml.custom`.
2. `bench-deploy.sh --ref fix-gateway=aer-6956/route-text-key --owner AVIONICS --issue AER-6956`,
   then `bench-deploy.sh --ref aer-6956/route-text-watch --owner AVIONICS --issue AER-6956`.
   The first run refreshed the bench's `database/flightplan.yaml` and
   `connections/fpl_exchange.yaml` to the branch copies, backing both up as
   `*.bak-benchdeploy-20261129T220001Z`.
3. Under the bench lock: `FPL_EXCHANGE_CONFIG: connections/fpl_exchange.yaml`
   under `includes:` and `FPL_EXCHANGE: true` under `enabled:` in
   `preferences.yaml.custom`, then restart fixgw and pyEfis. `ss -ltn` showed
   port 8080.
4. Taps (`xdotool mousemove X Y click 1`): Flight Plan tab (1326, 10), Review
   (1795, 932), Accept (1385, 972), RW25 (1584, 293), Reject (1584, 972).
   Each step ran `shot.sh` and `bus.py`.
5. Posts, from off the box:

       curl --data-urlencode $'route=ksba flout vtu v485 ohigh tte\r\nV459 LOPES PAIDD JEFFY V459 LHS KPMD' \
         http://10.110.10.241:8080/route
       curl -H "Content-Type: text/plain" --data-binary "KSBA FLOUT5 VTU V27 GVO KSMX" \
         http://10.110.10.241:8080/route
       curl --data-urlencode "route=KSBA;FPLCMD KSMX" http://10.110.10.241:8080/route

6. Restore, under the bench lock: `preferences.yaml.custom`, `flightplan.yaml`
   and `fpl_exchange.yaml` copied back from their backups (`cmp` identical),
   fixgw stopped, the state file copied back (`cmp` identical). Then
   `bench-deploy.sh --restore=fix-gateway` and `--restore=pyEfis`, both to
   `dev`. The bus read back KSBA-KSMO FPLSEQ 70 FPLLDSEQ 70 FPLCOUNT 24, port
   8080 was closed, and no claim was left.

`shot.sh`:

    DISPLAY=:0 ffmpeg -hide_banner -loglevel error -y -f x11grab -draw_mouse 0 \
      -video_size 1920x1080 -i :0 -frames:v 1 ~/bench-scratch/aer6956/$1.png

`bus.py`:

    import sys
    sys.path.insert(0, "/home/pyefis/src/fix-gateway/src")
    from fixgw import netfix
    c = netfix.Client("127.0.0.1", 3490); c.connect()
    r = lambda k: c.read(k)[1]
    n = int(r("FPLCOUNT"))
    print("FPLRTE=%r FPLRTESEQ=%s FPLRTEDONE=%s | %s FPLSEQ %s FPLLDSEQ %s FPLCOUNT %d FPLSEGCNT %s | %s" % (
        r("FPLRTE"), r("FPLRTESEQ"), r("FPLRTEDONE"), r("FPLNAME"), r("FPLSEQ"), r("FPLLDSEQ"), n,
        r("FPLSEGCNT"), " ".join(r("FPL%dID" % i) for i in range(1, n + 1))))
