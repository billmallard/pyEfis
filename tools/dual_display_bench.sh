#!/bin/sh
# DSP3j (AER-8845, pyEfis#984): one measured configuration on one bench.
# Run INSIDE the bench lock, with the bench's own pyefis.service stopped and a
# display server already up.
#
#   dual_display_bench.sh <run-dir> <config-label> -- <probe env...> [-- <probe env...>]
#
# Each "--" group starts one pyEfis probe process (two groups = the second
# display as its own process). Environment:
#   REPO        pyEfis checkout to run (default: this script's parent)
#   PY          its Python (default: python3)
#   SERVER      display-server process name for the sampler ('' = none)
#   DISPLAY_ENV space-separated VAR=value passed to every probe (DISPLAY=:0 ...)
#   SECS        measured seconds (default 90); WARM seconds before (default 30)
#   FEED_HZ     feed rate (default 20)
#   FEED_ORIGIN LAT,LON[,ALT] where the feed starts ('' = KSBA at 4500 ft)
#   FEED_KEYS   all (attitude, air data, engine; default), attitude (DSP3h's keys)
#               or parked (all, attitude and position held still)
#   CONTENT     second-display content label (SIXPACK, MOVING_MAP, ENGINE)
#   TOUCH       normalised x,y points to tap mid-run, ';'-separated ('' = none)
#   MEMBW       threads of memory-bandwidth load during the run (0 = none)
#   FLAG_KEY    toggle this key's fail flag every FLAG_EVERY seconds (default
#               2) and time each change to the frame that shows it ('' = none)
#   EXTRA_META  JSON object merged into meta.json
#   GPUTRACE    1: record the V3D's job timeline over the measured window
#               (root; GPUSPLIT1, pyEfis#1161) into gputrace.txt and .json
set -u
run=$1 label=$2; shift 2
[ "${1:-}" = "--" ] && shift
here=$(cd "$(dirname "$0")" && pwd)
REPO=${REPO:-$(dirname "$here")}
PY=${PY:-python3}
SECS=${SECS:-90} WARM=${WARM:-30} FEED_HZ=${FEED_HZ:-20} FEED_KEYS=${FEED_KEYS:-all}
FEED_ORIGIN=${FEED_ORIGIN:-}
SERVER=${SERVER:-} DISPLAY_ENV=${DISPLAY_ENV:-} CONTENT=${CONTENT:-}
TOUCH=${TOUCH:-} MEMBW=${MEMBW:-0} EXTRA_META=${EXTRA_META:-}
FLAG_KEY=${FLAG_KEY:-} FLAG_EVERY=${FLAG_EVERY:-2} GPUTRACE=${GPUTRACE:-0}
EXTRA_META=$(printf '%s' "${EXTRA_META:-{\}}" | sed "s/}\$/, \"feed_keys\": \"$FEED_KEYS\", \"feed_origin\": \"$FEED_ORIGIN\"}/; s/^{, /{/")
T=$REPO/tools/dual_display_bench.py
mkdir -p "$run"
exec > "$run/run.log" 2>&1
# A fresh unit name per run: journalctl --user-unit reads every past
# invocation of a name, so a reused one mixes in an older run's log.
tag=$(basename "$run" | tr -c 'A-Za-z0-9\n' '-')-$(date +%s)
flag=$run/feed.live
rm -f "$flag"

# Split the probe groups.
n=0; groups=""; cur=""
for a in "$@"; do
  if [ "$a" = "--" ]; then n=$((n+1)); eval "g$n=\"\$cur\""; cur=""; else cur="$cur --setenv=$a"; fi
done
n=$((n+1)); eval "g$n=\"\$cur\""
"$PY" - "$run/meta.json" "$label" "$n" "$CONTENT" "$FEED_HZ" "$SECS" "$EXTRA_META" "$REPO" <<'EOF'
import json, socket, subprocess, sys, time
out, label, n, content, hz, secs, extra, repo = sys.argv[1:]
rev = subprocess.run(["git", "-C", repo, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
m = {"config": label, "processes": int(n), "second_content": content or None,
     "feed_hz": float(hz), "secs": float(secs), "host": socket.gethostname(),
     "rev": rev, "started": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
sys.path.insert(0, repo + "/tools")
try:
    from evidence_sidecar import describe_platform
    m["platform"] = describe_platform()
except Exception as e:  # the stamp is evidence, never a reason to skip the run
    m["platform_error"] = repr(e)
m.update(json.loads(extra or "{}"))
json.dump(m, open(out, "w"), indent=1)
EOF
echo "== $label ($n process(es)) $(date -Is) rev $(git -C "$REPO" rev-parse --short HEAD)"

denv=""; for a in $DISPLAY_ENV; do denv="$denv --setenv=$a"; done
i=0
while [ $i -lt $n ]; do
  i=$((i+1)); eval "ge=\$g$i"
  mkdir -p "$run/state$i"
  # shellcheck disable=SC2086
  systemd-run --user --quiet --unit="ddb-$tag-$i" -p WorkingDirectory="$REPO" \
    --setenv=DDB_OUT="$run/probe$i.jsonl" --setenv=DDB_FEED_FLAG="$flag" \
    --setenv=XDG_STATE_HOME="$run/state$i" --setenv=PYTHONPATH="$REPO/src" \
    --setenv=DDB_FLAG_KEY="$FLAG_KEY" $denv $ge \
    "$PY" "$T" probe
  echo "probe $i: unit ddb-$tag-$i env:$ge"
done

total=$((WARM + SECS + 15))
timeout $((total + 20)) "$PY" "$T" feed "$total" --hz "$FEED_HZ" --keys "$FEED_KEYS" \
  ${FEED_ORIGIN:+--origin "$FEED_ORIGIN"} ${FLAG_KEY:+--flag-key "$FLAG_KEY" --flag-every "$FLAG_EVERY"} > "$run/feed.log" 2>&1 &
fpid=$!
sudo -n timeout $((total + 20)) "$PY" "$T" sample "$run/sample.jsonl" "$total" \
  --procs "${SERVER:+$SERVER,}fixgw" ${SERVER:+--server "$SERVER"} --flag "$flag" > "$run/sample.log" 2>&1 &
spid=$!
gpid=""
if [ "$GPUTRACE" = 1 ]; then
  sudo -n timeout $((total + 20)) "$PY" "$T" gputrace "$run/gputrace.txt" "$total" --flag "$flag" \
    > "$run/gputrace.log" 2>&1 &
  gpid=$!
fi
sleep "$WARM"
alive=1; i=0
while [ $i -lt $n ]; do
  i=$((i+1)); pid=$(systemctl --user show -p MainPID --value "ddb-$tag-$i")
  [ "${pid:-0}" -gt 0 ] 2>/dev/null || { echo "PROBE $i DIED before the run"; alive=0; }
done
touch "$flag"; echo "measuring from $(date -Is)"
if [ "$MEMBW" -gt 0 ]; then
  timeout $((SECS + 10)) "$PY" "$T" membw "$SECS" --threads "$MEMBW" > "$run/membw.log" 2>&1 &
fi
if [ -n "$TOUCH" ]; then
  # shellcheck disable=SC2086
  ( sleep $((SECS / 3)); sudo -n timeout 60 "$PY" "$T" touch --wait 4 --gap 2 $(echo "$TOUCH" | tr ';' ' ') \
      > "$run/touch.jsonl" 2>&1 ) &
fi
sleep "$SECS"
rm -f "$flag"; echo "measured to $(date -Is)"
wait $fpid; wait $spid; [ -n "$gpid" ] && wait $gpid
i=0
while [ $i -lt $n ]; do
  i=$((i+1)); u="ddb-$tag-$i"
  st=$(systemctl --user is-active "$u")
  echo "probe $i: $st NRestarts=$(systemctl --user show -p NRestarts --value "$u")"
  journalctl --user-unit "$u" --no-pager -o cat > "$run/journal$i.txt" 2>/dev/null
  # The records are already on disk; a SIGTERM can take the SVS up to 90 s.
  systemctl --user kill --signal=SIGKILL "$u" 2>/dev/null; sleep 1
  systemctl --user stop "$u" 2>/dev/null; systemctl --user reset-failed "$u" 2>/dev/null
done
grep -h -o -E "frame (monitor|supervisor)[^\"]{0,70}" "$run"/journal*.txt | sort -u | head -4
[ $alive = 1 ] && echo "RESULT ok" || echo "RESULT probe-died"
