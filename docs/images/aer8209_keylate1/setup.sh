#!/bin/sh
# KEYLATE1 (AER-8209): scratch configs for run.sh, copied from the Beelink's
# live trees and changed only as listed. Expects $D/dev/src and $D/branch/src.
set -eu
D=$HOME/bench-scratch/aer8209
G=$D/fgw-cfg; P=$D/pyefis-cfg
rm -rf $G $P
cp -r $HOME/makerplane/fixgw/config $G
cp -r $HOME/makerplane/pyefis/config $P

# Gateway: its own port, no hardware or sim plugins, no persisted state.
sed -i 's/^    port: 3490/    port: 3591/' $G/connections/netfix.yaml
cat > $G/preferences.yaml.custom <<'EOF'
enabled:
  NETFIX: true
  SYSTEM: true
  COMPUTE: true
  ANNUNCIATE: true
  DATA_RECORDER: false
  DEMO: false
  FLIGHTPLAN: false
  STATE_PERSIST: false
  CAS: false
  XPLANE: false
  KNOBSTER: false
  TESSERA: false
  AUDIO: false
  WX_ONLINE: false
  QUORUM: false
variables:
  c: 4
EOF

# pyEfis: that port, 1920x1080 offscreen, no aural alerts.
sed -i 's/^  FixPort: 3490/  FixPort: 3591/; s/^  #screenWidth: 1920/  screenWidth: 1920/; s/^  #screenHeight: 1080/  screenHeight: 1080/; s/^  screenFullSize: True/  screenFullSize: False/; s/^  #AuralEnabled: true/  AuralEnabled: false/' $P/main/default.yaml
grep -q "^  AuralEnabled:" $P/main/default.yaml || \
  sed -i 's/^  FixPort: 3591/  FixPort: 3591\n  AuralEnabled: false/' $P/main/default.yaml
grep -n "FixPort\|screenFullSize\|AuralEnabled\|defaultScreen\|^  screenWidth\|^  screenHeight" $P/main/default.yaml
grep -n "port" $G/connections/netfix.yaml

# The panel's right-hand tabs: open on Engine (Map 0, Flight Plan 1, Engine 2),
# where the cylinder bars are.
sed -i 's/^      default_tab: 0$/      default_tab: 2/' $P/screens/managed.yaml
grep -n "default_tab" $P/screens/managed.yaml
