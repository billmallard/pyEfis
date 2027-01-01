#!/bin/sh
# SVSGL1 (AER-8918): Pi into bench mode under labwc. Run under the bench lock.
printf 'AER-8918 SVSGL1 (AVIONICS): pyefis.service stopped; labwc up with a DDB-MAIN window rule in ~/.config/labwc/rc.xml (backup rc.xml.pre-aer8918), until 2026-12-25T14:00Z. Restore: sh ~/bench-scratch/aer8918/down.sh\n' > $HOME/.bench-session
R=$HOME/.config/labwc/rc.xml
[ -f $R.pre-aer8918 ] || cp -p $R $R.pre-aer8918
python3 - "$R" <<'PY'
import sys
p = sys.argv[1]; s = open(p).read()
rules = '    <windowRule title="DDB-MAIN"><action name="MoveToOutput" output="HDMI-A-2"/></windowRule>\n'
if "DDB-MAIN" not in s:
    s = s.replace("  </windowRules>", rules + "  </windowRules>")
open(p, "w").write(s)
PY
diff $R.pre-aer8918 $R
kill -HUP $(pgrep -x labwc)
systemctl --user stop pyefis.service; sleep 3
systemctl --user is-active pyefis.service labwc.service
