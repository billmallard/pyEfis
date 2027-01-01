#!/bin/sh
# TOUCHADJ1 bench run, after the Safety ruling (AER-9579): a finger held still
# on a focused value pushes nothing (baro, ALT SEL, HSI HDG).
#   flock -w 900 /tmp/pyefis-bench.lock sh /tmp/touchadj1_run_hold.sh
set -u
export DISPLAY=:0 XAUTHORITY=$HOME/.Xauthority
T="python3 /tmp/touchadj1_touch.py"
O=/tmp/touchadj1_run_hold; mkdir -p $O; LOG=$O/log.txt; : > $LOG
grab() { ffmpeg -loglevel error -y -f x11grab -video_size 1920x1080 -i :0 -frames:v 1 "$O/$1.png"; }
away() { $T tap 850 1050; sleep 0.6; }
echo "== before" >> $LOG; $T read BARO ALTSEL HEADBUG ENC3 ENC4 BTN3 >> $LOG
echo "== BARO: tap, drag up 40 px, hold 1.5 s" >> $LOG
$T tap 1065 630; sleep 0.6
$T drag 1065 630 0 -40; sleep 0.3
$T read BARO >> $LOG
$T hold 1065 630 1.5; sleep 0.4
grab 07_baro_after_hold
$T read BARO >> $LOG; away
echo "== ALTSEL: tap, hold 1.5 s" >> $LOG
$T tap 1065 77; sleep 0.6
$T read ALTSEL >> $LOG
$T hold 1065 77 1.5; sleep 0.4
$T read ALTSEL >> $LOG; away
echo "== HDG: tap, hold 1.5 s" >> $LOG
$T tap 567 677; sleep 0.6
$T read HEADBUG >> $LOG
$T hold 567 677 1.5; sleep 0.4
$T read HEADBUG >> $LOG; away
echo "== after" >> $LOG; $T read BARO ALTSEL HEADBUG ENC3 ENC4 BTN3 >> $LOG
