#!/bin/sh
# CHARTSMOOTH1 (AER-9366): wait for an idle bench, then run.sh under the bench
# lock. Detached: setsid nohup sh go.sh <dir> <python> <charts> <lat> <lon> <trk> <idle-url|-> &
D=$1; shift 0
idle() { [ "$7" = "-" ] && return 0; curl -s -m 10 "$7" | python3 -c "import json,sys;j=json.load(sys.stdin);sys.exit(0 if j.get('flying') is None and not j.get('xplane_running') and not [q for q in j.get('queue') or [] if not q.get('blocked')] else 1)"; }
echo "$(date -Is) waiting"
i=0
while ! idle "$@"; do i=$((i+1)); [ $i -gt 720 ] && { echo "$(date -Is) GAVE UP (sim bench busy)"; exit 9; }; sleep 60; done
exec 9>/tmp/pyefis-bench.lock
flock -w 36000 9 || { echo "$(date -Is) LOCK TIMEOUT"; exit 7; }
echo "$(date -Is) lock held; session: $(cat ~/.bench-session 2>/dev/null)"
idle "$@" || echo "WARNING: sim bench not idle at start"
sh $D/run2.sh "$1" "$2" "$3" "$4" "$5" "$6"
echo "$(date -Is) ALLDONE"
