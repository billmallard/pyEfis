#!/bin/sh
# AER-9391 (TRIMPAL1): a scratch pyEfis on the Beelink (its dev checkout,
# offscreen 1280x800, aural off) whose PFD is exactly the screen the panel
# editor saves from the three trim palette entries (saved.yaml, makerplane-data
# configurator/tools/renders/AER-9377/). Reads the bench's live fix-gateway.
# Nothing of the bench's is written or restarted.
set -eu
D=$HOME/bench-scratch/aer9391
C=$D/cfg
rm -rf $C; cp -r $HOME/src/pyEfis/src/pyefis/config $C
cp $D/pfd.yaml $C/screens/pfd.yaml
sed -i 's/^  #screenWidth: 1280/  screenWidth: 1280/; s/^  screenFullSize: True/  screenFullSize: False\n  AuralEnabled: false/' $C/main/default.yaml
sed -i '0,/^  #screenHeight: 720/s//  screenHeight: 800/' $C/main/default.yaml
grep -n "screenFullSize\|AuralEnabled\|defaultScreen\|^  screenWidth\|^  screenHeight" $C/main/default.yaml
git -C $HOME/src/pyEfis log -1 --format='pyEfis %h %s'
