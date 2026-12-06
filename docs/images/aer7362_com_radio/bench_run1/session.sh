# AER-7362 (TESS6c) sim-bench hooks for sim_follow.py.  sh session.sh start|stop
# start: stage the PR branch (bench-deploy.sh --ref, which takes the bench lock
#        itself), then under the lock swap screens/radio.yaml for the bench
#        copy with two com_radio instruments, add a bench-only binding
#        TSBTN135 -> show screen RADIO, restart pyEfis, run tess6c.py detached.
# stop:  STOP marker, restore radio.yaml and the bindings from this run's
#        backups, then bench-deploy.sh --restore (back to dev, restarts pyEfis).
D=$(cd "$(dirname "$0")" && pwd)
C=$HOME/makerplane/pyefis/config
S=$C/screens/radio.yaml
B=$C/databindings/default.yaml
BR=aer-7362/com-radio-instrument
say() { echo "$(date -u +%FT%TZ) $*" | tee -a "$D/session.log"; }
case "$1" in
start)
    rm -f "$D/STOP" "$D/SEQ_DONE"
    sh "$D/bench-deploy.sh" --ref "$BR" --owner AVIONICS --issue AER-7362 > "$D/deploy.log" 2>&1
    rc=$?
    say "start: bench-deploy --ref $BR rc=$rc ($(git -C "$HOME/src/pyEfis" rev-parse --short HEAD))"
    if [ $rc -ne 0 ]; then
        say "start: ABORT, the branch is not staged; nothing changed on the bench"
        touch "$D/NO_DEPLOY"
        exit 0
    fi
    flock -w 900 /tmp/pyefis-bench.lock sh -c "
        [ -f '$D/radio.yaml.orig' ] || cp -p '$S' '$D/radio.yaml.orig'
        [ -f '$D/default.yaml.bindings' ] || cp -p '$B' '$D/default.yaml.bindings'
        cp '$D/radio.yaml' '$S'
        grep -q TSBTN{id}35 '$B' || cat >> '$B' <<'EOT'
  # BENCH ONLY (AER-7362 TESS6c sim session): shows the RADIO screen.
  # session.sh stop removes it.
  - key: TSBTN{id}35
    condition: True
    action: show screen
    args: RADIO
EOT
        systemctl --user restart pyefis.service
        sleep 25
    "
    say "start: RADIO screen swapped, binding in, pyEfis restarted ($(systemctl --user is-active pyefis.service))"
    setsid sh -c "echo \$\$ > '$D/seq.pid'; exec python3 '$D/tess6c.py' '$D'" > "$D/seq.out" 2>&1 < /dev/null &
    sleep 2
    say "start: tess6c.py pid $(cat "$D/seq.pid")"
    ;;
stop)
    touch "$D/STOP"
    if [ -f "$D/NO_DEPLOY" ]; then say "stop: start aborted, nothing to restore"; exit 0; fi
    i=0
    while [ $i -lt 15 ] && kill -0 "$(cat "$D/seq.pid")" 2>/dev/null; do sleep 1; i=$((i + 1)); done
    kill -0 "$(cat "$D/seq.pid")" 2>/dev/null && kill -TERM "$(cat "$D/seq.pid")" && say "stop: killed"
    flock -w 900 /tmp/pyefis-bench.lock sh -c "
        [ -f '$D/radio.yaml.orig' ] && cp -p '$D/radio.yaml.orig' '$S'
        [ -f '$D/default.yaml.bindings' ] && cp -p '$D/default.yaml.bindings' '$B'
    "
    cmp -s "$D/radio.yaml.orig" "$S" && cmp -s "$D/default.yaml.bindings" "$B" && say "stop: radio.yaml and bindings restored" || say "stop: RESTORE MISMATCH"
    sh "$D/bench-deploy.sh" --restore --owner AVIONICS --issue AER-7362 > "$D/restore.log" 2>&1
    say "stop: bench-deploy --restore rc=$? ($(git -C "$HOME/src/pyEfis" rev-parse --short HEAD)); $(grep -c PASS "$D/steps.jsonl" 2>/dev/null) PASS, $(grep -c FAIL "$D/steps.jsonl" 2>/dev/null) FAIL"
    ;;
esac
