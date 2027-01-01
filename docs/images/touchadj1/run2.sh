#!/bin/sh
# TOUCHADJ1 bench run, part 2 (AER-9579): the right-pane values (Map, Autopilot,
# Radio tabs), by a finger on the Beelink touchscreen. Same rules as run.sh.
#   flock -w 900 /tmp/pyefis-bench.lock sh /tmp/touchadj1_run2.sh OUTDIR
set -u
export DISPLAY=:0 XAUTHORITY=$HOME/.Xauthority
T="python3 /tmp/touchadj1_touch.py"
O=${1:-/tmp/touchadj1_run2}
mkdir -p "$O"
LOG=$O/log.txt
: > "$LOG"
grab() { ffmpeg -loglevel error -y -f x11grab -video_size 1920x1080 -i :0 -frames:v 1 "$O/$1.png"; }
note() { echo "== $*" >> "$LOG"; }
away() { $T tap 850 1050; sleep 0.6; }
keys="MAPRANGE HEADBUG VSSEL IASSEL ALTSEL NAV1CRS COMSTDFREQSET1 NAV1STDFREQSET XPDRCMD ENC3 ENC4 BTN3"
note "before"; $T read $keys >> "$LOG"

note "Map range: Map tab, tap the range text, drag up 50 px (zoom), then down 50"
$T tap 1282 14; sleep 1.2
$T tap 1300 42; sleep 0.6
$T dragshot 1300 42 0 50 "$O/11_maprange_drag.png"; sleep 0.4
$T read MAPRANGE >> "$LOG"
$T drag 1300 42 0 -50; sleep 0.4
$T read MAPRANGE >> "$LOG"; away

note "Autopilot tab: HDG, VS, ALT SEL boxes, drag up 50 px each"
$T tap 1552 14; sleep 1.2
for xy in "1363 92 HEADBUG 12_ap_hdg" "1543 92 VSSEL 13_ap_vs" "1833 92 ALTSEL 14_ap_altsel"; do
    set -- $xy
    $T tap $1 $2; sleep 0.6
    $T dragshot $1 $2 0 -50 "$O/$4.png"; sleep 0.4
    $T read $3 >> "$LOG"; away
done

note "Radio tab: NAV1 CRS drag up 50 px"
$T tap 1485 14; sleep 1.2
$T tap 1438 575; sleep 0.6
$T dragshot 1438 575 0 -50 "$O/15_nav1crs_drag.png"; sleep 0.4
$T read NAV1CRS >> "$LOG"; away

note "Radio tab: COM1 STBY drag up 50 px (writes COMSTDFREQSET1)"
$T tap 1374 229; sleep 0.6
$T dragshot 1374 229 0 -50 "$O/16_com1stby_drag.png"; sleep 0.4
$T read COMSTDFREQSET1 >> "$LOG"; away

note "Radio tab: NAV1 STBY drag up 50 px (writes NAV1STDFREQSET)"
$T tap 1329 575; sleep 0.6
$T dragshot 1329 575 0 -50 "$O/17_nav1stby_drag.png"; sleep 0.4
$T read NAV1STDFREQSET >> "$LOG"; away

note "Radio tab: XPDR code: tap, drag up 30 px, drag right 40 px, hold 1 s (push sends XPDRCMD)"
$T tap 1453 785; sleep 0.6
$T dragshot 1453 785 0 -30 "$O/18_xpdr_drag.png"; sleep 0.3
$T drag 1453 785 40 0; sleep 0.3
grab 19_xpdr_before_push
$T hold 1453 785 1.0; sleep 0.5
grab 20_xpdr_after_push
$T read XPDRCMD >> "$LOG"; away

note "IAS box parity: Autopilot tab IAS box, touch drag then mouse wheel"
$T tap 1552 14; sleep 1.2
$T tap 1688 92; sleep 0.6
$T drag 1688 92 0 -50; sleep 0.4
$T read IASSEL >> "$LOG"
xdotool mousemove 1688 92 click 4 click 4; sleep 0.4
$T read IASSEL >> "$LOG"
grab 21_ias_box
away
$T tap 1282 14; sleep 0.8

note "after"; $T read $keys >> "$LOG"
