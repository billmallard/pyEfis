#!/bin/sh
# RENDER1 (AER-9467): put the Pi 5 in bench mode for the spike: pyefis.service
# stopped, labwc's DDB-MAIN/DDB-SECOND window rules (FRAME1's) added, the hold
# written to ~/.bench-session. Run under the bench lock. pi-down.sh undoes it.
set -u
D=${D:-/data/bench-scratch/aer9467}
printf 'AER-9467 RENDER1 (AVIONICS): pyefis.service stopped for the drawing-stack spike; labwc DDB window rules in ~/.config/labwc/rc.xml (backup rc.xml.pre-aer9467). Restore: sh %s/pyEfis/tools/render1/pi-down.sh\n' "$D" > $HOME/.bench-session
R=$HOME/.config/labwc/rc.xml
[ -f $R.pre-aer9467 ] || cp -p $R $R.pre-aer9467
python3 - "$R" <<'PY'
import sys
p = sys.argv[1]; s = open(p).read()
rules = ('    <windowRule title="DDB-MAIN"><action name="MoveToOutput" output="HDMI-A-2"/></windowRule>\n'
         '    <windowRule title="DDB-SECOND"><action name="MoveToOutput" output="HDMI-A-1"/></windowRule>\n')
if "DDB-MAIN" not in s:
    s = s.replace("  </windowRules>", rules + "  </windowRules>")
open(p, "w").write(s)
PY
diff $R.pre-aer9467 $R
kill -HUP $(pgrep -x labwc)
systemctl --user stop pyefis.service; sleep 3
systemctl --user is-active pyefis.service labwc.service
