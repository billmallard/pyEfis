#!/bin/sh
# AER-7614 bench setup: an edited databindings file without the MAPCTL2 lines,
# and the Tessera MAP page first, so a synthetic AD_PRESS 7 is the APT key.
set -e
TS=$(date -u +%Y%m%dT%H%M%SZ)
B=~/makerplane/pyefis/config/databindings/default.yaml
T=~/makerplane/fixgw/config/connections/tessera.yaml
[ -f ~/bench-scratch/aer7614/bindings.orig ] || cp -p $B ~/bench-scratch/aer7614/bindings.orig
[ -f ~/bench-scratch/aer7614/tessera.orig ] || cp -p $T ~/bench-scratch/aer7614/tessera.orig
cp -p $B $B.bak-aer7614-$TS
cp -p $T $T.bak-aer7614-$TS
python3 - "$B" "$T" <<'PY'
import re, sys
b, t = sys.argv[1], sys.argv[2]
out, drop = [], False
for line in open(b).read().splitlines(True):
    if re.match(r"  - key:", line):
        drop = bool(re.match(r"  - key: TSBTN\{id\}(5[3-9]|6[0-2])\b", line))
    elif not line.startswith("    "):
        drop = False
    if not drop:
        out.append(line)
open(b, "w").write("".join(out))
s = open(t).read()
old = ('    - file: tessera/page.yaml\n'
       '    - file: tessera/map.yaml\n'
       '      icon: "lc:e110"  # map\n')
new = ('    - file: tessera/map.yaml  # AER-7614 bench run: MAP first, TEMPORARY\n'
       '    - file: tessera/page.yaml\n'
       '      icon: "lc:e110"\n')
assert old in s, "tessera pages block not found"
open(t, "w").write(s.replace(old, new))
PY
echo "bindings keys left: $(grep -c '  - key:' $B); MAPCTL2 lines: $(grep -c 'TSBTN{id}5[3-9]\|TSBTN{id}6[0-2]' $B)"
echo "bindings mtime: $(stat -c %y $B)"
sudo systemctl restart fixgw.service
sleep 5
T0=$(date '+%Y-%m-%d %H:%M:%S')
systemctl --user restart pyefis.service
echo "pyefis restarted at $T0"
for i in $(seq 1 60); do
  journalctl --user -u pyefis --since "$T0" --no-pager | grep -q "Initializing Actions" && break
  sleep 2
done
sleep 40
echo "--- pyefis journal since restart (bindings):"
journalctl --user -u pyefis --since "$T0" --no-pager | grep -i "Data binding\|Initializing Actions\|Traceback" | head -40
