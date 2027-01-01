#!/bin/sh
# AER-9146 (TRIMIND1): a scratch pyEfis (this branch, offscreen 1920x1080) on a
# copy of the bench's live config with the trim indicator placed on the PFD,
# against the live fix-gateway. Nothing of the bench's is written or restarted.
set -eu
D=$HOME/bench-scratch/aer9146
C=$D/cfg
rm -rf $C; cp -r $HOME/makerplane/pyefis/config $C
sed -i 's/^  #screenWidth: 1920/  screenWidth: 1920/; s/^  #screenHeight: 1080/  screenHeight: 1080/; s/^  screenFullSize: True/  screenFullSize: False/; s/^  #AuralEnabled: true/  AuralEnabled: false/; s/^  AuralEnabled: true/  AuralEnabled: false/' $C/main/default.yaml
# No tones on the bench speaker from this scratch copy.
sed -i 's/^  screenFullSize: False/  screenFullSize: False\n  AuralEnabled: false/' $C/main/default.yaml
grep -n "screenFullSize\|AuralEnabled\|^  screenWidth\|^  screenHeight" $C/main/default.yaml
$HOME/pyefis-venv/bin/python - "$C/screens/managed.yaml" <<'PY'
import sys, yaml
p = sys.argv[1]
doc = yaml.safe_load(open(p))
insts = doc["PFD"]["instruments"]
common = {"show_value": False, "show_units": False, "bar_style": "trim", "decimal_places": 0}
insts += [
    {"type": "vertical_bar_gauge", "row": 70, "column": 1, "span": {"rows": 36, "columns": 10},
     "options": dict(common, name="TRIM", dbkey="TRIMP", high_label="UP", low_label="DN")},
    {"type": "horizontal_bar_gauge", "row": 78, "column": 13, "span": {"rows": 10, "columns": 26},
     "options": dict(common, name="ROLL", dbkey="TRIMR", high_label="R", low_label="L")},
    {"type": "horizontal_bar_gauge", "row": 93, "column": 13, "span": {"rows": 10, "columns": 26},
     "options": dict(common, name="YAW", dbkey="TRIMY", high_label="R", low_label="L")},
]
yaml.safe_dump(doc, open(p, "w"), sort_keys=False)
print("placed", len(insts), "instruments")
PY
