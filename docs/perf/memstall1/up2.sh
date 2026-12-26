#!/bin/sh
# MEMSTALL2 (AER-9081): up.sh with this issue in ~/.bench-session. Run under the bench lock.
U=$(date -u -d "+3 hours" +%Y-%m-%dT%H:%M:%SZ)
printf 'owner=AVIONICS\nissue=AER-9081\nuntil=%s\nnote=MEMSTALL2: pyefis.service stopped; labwc rc.xml has DDB window rules (backup rc.xml.pre-aer8915). Restore: sh ~/bench-scratch/aer8915/down.sh\n' $U > $HOME/.bench-session
R=$HOME/.config/labwc/rc.xml
[ -f $R.pre-aer8915 ] || cp -p $R $R.pre-aer8915
python3 - "$R" <<'PY'
import sys
p = sys.argv[1]; s = open(p).read()
rules = ('    <windowRule title="DDB-MAIN"><action name="MoveToOutput" output="HDMI-A-2"/></windowRule>\n'
         '    <windowRule title="DDB-SECOND"><action name="MoveToOutput" output="HDMI-A-1"/></windowRule>\n')
if "DDB-MAIN" not in s:
    s = s.replace("  </windowRules>", rules + "  </windowRules>") if "</windowRules>" in s else s.replace("</labwc_config>", "  <windowRules>\n" + rules + "  </windowRules>\n</labwc_config>")
open(p, "w").write(s)
PY
diff $R.pre-aer8915 $R
kill -HUP $(pgrep -x labwc)
systemctl --user stop pyefis.service; sleep 3
systemctl --user is-active pyefis.service labwc.service
