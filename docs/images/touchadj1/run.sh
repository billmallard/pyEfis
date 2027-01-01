#!/bin/sh
# TOUCHADJ1 bench run (AER-9579): every value on the PFD and its right-pane
# tabs set by a finger on the Beelink touchscreen, encoder keys never written.
# Run on the Beelink inside the bench lock:
#   flock -w 900 /tmp/pyefis-bench.lock sh /tmp/touchadj1_run.sh OUTDIR
set -u
export DISPLAY=:0 XAUTHORITY=$HOME/.Xauthority
T="python3 /tmp/touchadj1_touch.py"
O=${1:-/tmp/touchadj1_run}
mkdir -p "$O"
LOG=$O/log.txt
: > "$LOG"
grab() { ffmpeg -loglevel error -y -f x11grab -video_size 1920x1080 -i :0 -frames:v 1 "$O/$1.png"; }
note() { echo "== $*" >> "$LOG"; }
keys="HEADBUG ALTSEL BARO VSSEL IASSEL NAV1CRS BANKBUG COMSTDFREQ1 NAV1STDFREQ MAPRANGE ENC3 ENC4 BTN3"
note "before"; $T read $keys >> "$LOG"
away() { $T tap 850 1050; sleep 0.6; }

note "HDG: tap to focus, drag up 100 px, drag down 50 px"
$T tap 567 677; sleep 0.6
$T dragshot 567 677 0 -100 "$O/01_hdg_drag.png"; sleep 0.3
$T drag 567 677 0 50; sleep 0.3
$T read HEADBUG >> "$LOG"; away

note "ALTSEL: tap, drag right 70 px (outer), drag up 40 px (inner)"
$T tap 1065 77; sleep 0.6
$T dragshot 1065 77 70 0 "$O/02_altsel_outer.png"; sleep 0.3
$T drag 1065 77 0 -40; sleep 0.3
$T read ALTSEL >> "$LOG"; away

note "VSSEL: tap, drag up 50 px"
$T tap 1153 153; sleep 0.6
$T dragshot 1153 153 0 -50 "$O/03_vssel_drag.png"; sleep 0.3
$T read VSSEL >> "$LOG"; away

note "IASSEL: tap, drag up 50 px"
$T tap 202 82; sleep 0.6
$T dragshot 202 82 0 -50 "$O/04_iassel_drag.png"; sleep 0.3
$T read IASSEL >> "$LOG"; away

note "BARO: tap, drag up 40 px, then hold 1 s (set standard before the Safety ruling; run_hold.sh shows it does not now)"
$T tap 1065 630; sleep 0.6
$T dragshot 1065 630 0 -40 "$O/05_baro_drag.png"; sleep 0.3
$T read BARO >> "$LOG"
$T hold 1065 630 1.0; sleep 0.4
grab 06_baro_after_hold
$T read BARO >> "$LOG"; away

note "unfocused swipe on ALTSEL changes nothing"
$T read ALTSEL >> "$LOG"
$T drag 1065 77 0 -80; sleep 0.4
$T read ALTSEL >> "$LOG"; away

note "after"; $T read $keys >> "$LOG"
