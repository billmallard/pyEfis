#!/bin/sh
# FONT1 capture on the Beelink: a scratch pyEfis clone at <ref>, offscreen at
# 1920x1080, on the FONTTEST screen; SIGUSR1 grab. No B612 is installed on
# the box (fc-list finds none), so B612 can only come from the package.
# Usage: cap.sh <ref> <out.png>
set -u
REF=$1; OUT=$2
TAG=$(echo $REF | tr / _)
D=$HOME/bench-scratch/aer9303
K=$D/kit
W=$D/pyEfis-$TAG
mkdir -p $D
[ -d $W ] || git clone -q --branch $REF https://github.com/billmallard/pyEfis.git $W
git -C $W log -1 --format='%H %s'
C=$D/cfg-$TAG
rm -rf $C; cp -r $W/src/pyefis/config $C
sed -i 's/^  defaultScreen: PFD/  defaultScreen: FONTTEST/; s/^  #screenWidth: 1920/  screenWidth: 1920/; s/^  #screenHeight: 1080/  screenHeight: 1080/; s/^  screenFullSize: True/  screenFullSize: False/' $C/main/default.yaml
# No AuralEnabled line to uncomment in every copy: insert one.
sed -i '/^  screenFullSize: False/a\  AuralEnabled: false' $C/main/default.yaml
grep -n "screenFullSize\|AuralEnabled\|defaultScreen\|^  screenWidth\|^  screenHeight" $C/main/default.yaml
cp $K/fonttest.yaml $C/screens/fonttest.yaml
printf 'includes:\n  SCREEN_FONTTEST: screens/fonttest.yaml\n' > $C/preferences.yaml.custom
printf '  - SCREEN_FONTTEST\n' >> $C/screens/default_list.yaml
rm -f /tmp/pyefis_screenshot.png
cd $D
QT_QPA_PLATFORM=offscreen PYTHONPATH=$W/src $HOME/pyefis-venv/bin/python -m pyefis.main --config-file $C/default.yaml > $D/run-$TAG.log 2>&1 &
P=$!
sleep 30
kill -USR1 $P; sleep 4
cp /tmp/pyefis_screenshot.png $D/$OUT && echo "saved $OUT"
kill $P; wait $P 2>/dev/null
grep -n -i "aural\|Bundled fonts\|Traceback\|Error" $D/run-$TAG.log | head -20
