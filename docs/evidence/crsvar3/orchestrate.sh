#!/bin/sh
# CRSVAR3 (AER-9721), PTURN2's orchestrate.sh (AER-9686, itself MISSHDG1's):
# one X-Plane flight of the KHKY ILS RWY 24 final on the GPS course, coupled,
# NAV1 on the localizer, as an xplane-bench external-controller session flown
# by the Beelink's own gateway in the attitude position. Runs in the agent
# container (it holds XPBENCH_TOKEN). Not under the any-time pass: it flies in
# the 23:00-06:00 Central window (sim_bench.md).
#   KEY=<beelink key> PACK=<procedures.sqlite> DEPLOY=<bench-deploy.sh> sh orchestrate.sh RUN
#   (BRANCH= ... once the PR has merged: a plain deploy of dev instead)
# 0. This PR's branch is staged on the bench (bench-deploy.sh --ref), and
#    push.sh pins it, the kits and PACK. At the end, --restore puts dev back.
# 1. The session is submitted with data_out to the bench gateway's udp_in
#    (49001) and listed in ~/sitlbench/flythrough, so the standing service
#    stays in attitude and restarts nothing.
# 2. Once it holds, hold.sh takes the bench lock, keeps the bench's plan aside,
#    shoots the kiosk's Map and Flight Plan tabs through the flight, and puts
#    everything back at the end.
# 3. The flight script starts; on READY the session is released and GO
#    written. On DONE the session is cancelled.
set -u
RUN=${1:?run name, e.g. f1}
D=$(cd "$(dirname "$0")" && pwd)
B=http://10.110.10.167:8770
H="Authorization: Bearer ${XPBENCH_TOKEN:?}"
K=${KEY:?ssh key path}
BL="ssh -o BatchMode=yes -i $K pyefis@10.110.10.241"
R=bench-scratch/AER-9721
BRANCH=${BRANCH-aer-9721/crsvar3}   # BRANCH="" once the PR has merged
S=${DEPLOY:?bench-deploy.sh path}
OUTD=${OUTD:-$D/$RUN}
mkdir -p "$OUTD"
LOG=$OUTD/orch.log
say() { echo "$(date -u +%FT%TZ) $*" | tee -a "$LOG"; }
get() { curl -s -m 20 -H "$H" "$B/sessions/$SID"; }
field() { python3 -c "import json,sys; d=json.loads(sys.stdin.read().replace(chr(92), '/'), strict=False); print(d.get('$1'))"; }
cancel() { say "cancel: $(curl -s -m 20 -X POST -H "$H" "$B/sessions/$SID/cancel")"; }

restore() {
  [ -n "${STAGED:-}" ] || return 0
  $BL 'sh -s' < "$S" -- --restore --owner AVIONICS --issue AER-9721 > "$OUTD/restore.txt" 2>&1
  say "restore: exit $? $(tail -1 "$OUTD/restore.txt")"
}
trap restore EXIT

# 0. a pilot on the bench: stop here. Else stage the branch and pin it.
HELD=$($BL "cat ~/.bench-session 2>/dev/null")
[ -z "$HELD" ] || { say "a bench session is live, not flying: $HELD"; exit 1; }
if [ -n "$BRANCH" ]; then
  $BL 'sh -s' < "$S" -- --ref "$BRANCH" --owner AVIONICS --issue AER-9721 > "$OUTD/stage.txt" 2>&1
  RC=$?
  STAGED=1   # a failed --ref may have switched the checkout: restore either way
else
  # BRANCH="": the PR has merged, so dev carries it. A plain deploy, no claim.
  $BL 'sh -s' < "$S" -- --owner AVIONICS --issue AER-9721 > "$OUTD/stage.txt" 2>&1
  RC=$?
fi
tail -5 "$OUTD/stage.txt" | tee -a "$LOG"
[ $RC -eq 0 ] || { say "deploying ${BRANCH:-dev} failed: exit $RC"; [ $RC -eq 8 ] || [ $RC -eq 13 ] || [ $RC -eq 7 ] && STAGED=""; exit 1; }
KEY=$K PACK=${PACK:?procedures pack} sh "$D/push.sh" 2>&1 | tee -a "$LOG"
$BL "cat $R/pyefis/HEAD_SHA $R/fgw/HEAD_SHA; git -C ~/src/pyEfis rev-parse HEAD; git -C ~/src/fix-gateway rev-parse HEAD; cat ~/.bench-claim" | tee -a "$LOG"
$BL "test \"\$(git -C ~/src/pyEfis rev-parse HEAD)\" = \"\$(cat $R/pyefis/HEAD_SHA)\"" \
  || { say "the bench's pyEfis moved since push.sh"; exit 1; }
T0=$(date -u +%s)
n=0
until $BL "grep -q '\"position\": \"attitude\"' ~/sitlbench/status.json && grep -q 'XPLANE_INNER: true' ~/makerplane/fixgw/config/preferences.yaml.custom"; do
  n=$((n+1))
  [ $n -gt 60 ] && { say "the standing service is not in attitude after 600 s"; exit 1; }
  sleep 10
done
say "sitlbench in attitude"

teardown() {
  $BL "touch $R/$RUN/STOP" 2>/dev/null
  if [ -n "${SID:-}" ]; then
    m=0
    while [ "$(get | field state)" = flying ] && [ $m -lt 30 ]; do m=$((m+1)); sleep 5; done
    $BL "sed -i '/^$SID\$/d' ~/sitlbench/flythrough; echo flythrough: \$(cat ~/sitlbench/flythrough)" | tee -a "$LOG"
  fi
  m=0
  until $BL "test -f $R/$RUN/RESTORED" || [ $m -gt 30 ]; do m=$((m+1)); sleep 6; done
  $BL "cat $R/$RUN/hold.log" | tee -a "$LOG"
  T1=$(date -u +%s)
  $BL "journalctl -u fixgw --since @$T0 --until @$T1 --no-pager -o short-iso" > "$OUTD/journal.txt" 2>&1
  scp -o BatchMode=yes -i "$K" -q -r "pyefis@10.110.10.241:$R/$RUN/*" "$OUTD/" 2>&1 | tee -a "$LOG"
  if [ -n "${SID:-}" ]; then
    curl -s -m 30 -H "$H" "$B/sessions/$SID/timeline" > "$OUTD/timeline.jsonl"
    curl -s -m 60 -H "$H" "$B/sessions/$SID/truth" > "$OUTD/xpbench_truth.jsonl"
    get > "$OUTD/session.json"
  fi
  say "collected into $OUTD"
  restore
}
trap teardown EXIT

# 1. the session
if [ -z "${SID:-}" ]; then
  REQ=$(python3 -c "import json; print(json.dumps({'profile_yaml': open('$D/profile.yaml').read(), 'issue': 'AER-9721', 'aircraft': 'sr22', 'controller': {'kind': 'external', 'data_out': '10.110.10.241:49001', 'hold_s': 600}}))")
  OUT=$(curl -s -m 20 -X POST -H "$H" -H 'Content-Type: application/json' "$B/sessions" -d "$REQ")
  say "submit: $OUT"
  SID=$(echo "$OUT" | field id)
  [ "$SID" != None ] || { SID=""; exit 1; }
fi
say "session $SID"
echo "$SID" > "$OUTD/sid"
$BL "echo $SID >> ~/sitlbench/flythrough; cat ~/sitlbench/flythrough" | tee -a "$LOG"

while :; do
  S=$(get); ST=$(echo "$S" | field state); PH=$(echo "$S" | field phase)
  case "$ST" in queued|flying) ;; *) say "session ended before the hold: $S"; exit 1;; esac
  [ "$PH" = holding ] && break
  sleep 10
done
say "holding"
HELD=$($BL "cat ~/.bench-session 2>/dev/null")
[ -z "$HELD" ] || { say "a bench session went live while queued, not flying: $HELD"; cancel; exit 1; }

# 2. the bench lock, taken only once the session holds
$BL "cd $R; rm -rf $RUN; mkdir -p $RUN; setsid nohup flock -w 420 /tmp/pyefis-bench.lock sh kit/hold.sh $RUN > $RUN/hold.out 2>&1 < /dev/null & echo hold asked" | tee -a "$LOG"
n=0
until $BL "test -f $R/$RUN/LOCKED"; do
  n=$((n+1))
  [ $n -gt 45 ] && { say "no bench lock in 450 s, inside the session's 600 s hold"; $BL "touch $R/$RUN/STOP"; cancel; exit 1; }
  sleep 10
done
say "bench lock held: $($BL "cat $R/$RUN/hold.log")"

# 3. the flight
$BL "cd $R; setsid nohup ~/pyefis-venv/bin/python kit/crsvar3_flight.py --out $RUN --pyefis pyefis --fgw fgw --procedures kit/procedures.sqlite > $RUN/flight.out 2>&1 < /dev/null & echo started" | tee -a "$LOG"
n=0
until $BL "test -f $R/$RUN/READY"; do
  n=$((n+1))
  if $BL "test -f $R/$RUN/FAILED"; then
    say "flight FAILED: $($BL "cat $R/$RUN/FAILED")"; cancel
    $BL "tail -20 $R/$RUN/flight.out" | tee -a "$LOG"
    exit 1
  fi
  if [ $n -gt 50 ]; then
    say "no READY in 500 s"; cancel
    $BL "tail -20 $R/$RUN/flight.out" | tee -a "$LOG"
    exit 1
  fi
  sleep 10
done
$BL "cat $R/$RUN/READY" | tee -a "$LOG"
say "release: $(curl -s -m 20 -X POST -H "$H" "$B/sessions/$SID/release")"
$BL "touch $R/$RUN/GO"
say "GO written"

while :; do
  S=$(get); ST=$(echo "$S" | field state)
  say "state=$ST phase=$(echo "$S" | field phase) | $($BL "tail -1 $R/$RUN/flight.log" 2>/dev/null | cut -c1-220)"
  [ "$ST" = flying ] || break
  if $BL "test -f $R/$RUN/DONE"; then
    say "flight done: ending the session"; cancel
    break
  fi
  sleep 15
done
say "final: $(get | cut -c1-600)"
