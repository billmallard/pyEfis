# AER-8477 (XPDR3) sim-bench hooks for sim_follow.py.  sh session.sh start|stop
# start: stage the PR branch (bench-deploy.sh --ref, which takes the bench lock
#        itself), then under the lock:
#        - turn on fix-gateway's X-Plane transponder adapter (XPDR1) for the
#          session: the bench's runtime connections/xplane.yaml has no
#          `xpdr:` block, so add one, enabled, after `nav:`, from a backup,
#          and restart fixgw;
#        - swap screens/radio.yaml for the bench copy with one xpdr
#          instrument, add a bench-only binding TSBTN135 -> show screen RADIO;
#        - restart pyEfis; run xpdr3.py detached.
# stop:  STOP marker, restore xplane.yaml, radio.yaml and the bindings from
#        this run's backups, restart fixgw, then bench-deploy.sh --restore
#        (back to dev, restarts pyEfis).
D=$(cd "$(dirname "$0")" && pwd)
C=$HOME/makerplane/pyefis/config
S=$C/screens/radio.yaml
B=$C/databindings/default.yaml
X=$HOME/makerplane/fixgw/config/connections/xplane.yaml
BR=aer-8477/xpdr3-glass-instrument
say() { echo "$(date -u +%FT%TZ) $*" | tee -a "$D/session.log"; }
case "$1" in
start)
    rm -f "$D/STOP" "$D/SEQ_DONE"
    sh "$D/bench-deploy.sh" --ref "$BR" --owner AVIONICS --issue AER-8477 > "$D/deploy.log" 2>&1
    rc=$?
    say "start: bench-deploy --ref $BR rc=$rc ($(git -C "$HOME/src/pyEfis" rev-parse --short HEAD))"
    if [ $rc -ne 0 ]; then
        say "start: ABORT, the branch is not staged; nothing changed on the bench"
        touch "$D/NO_DEPLOY"
        exit 0
    fi
    flock -w 900 /tmp/pyefis-bench.lock sh -c "
        [ -f '$D/xplane.yaml.orig' ] || cp -p '$X' '$D/xplane.yaml.orig'
        [ -f '$D/radio.yaml.orig' ] || cp -p '$S' '$D/radio.yaml.orig'
        [ -f '$D/default.yaml.bindings' ] || cp -p '$B' '$D/default.yaml.bindings'
        python3 '$D/add_xpdr_block.py' '$D/xplane.yaml.orig' '$X'
        sudo -n systemctl restart fixgw.service
        cp '$D/radio.yaml' '$S'
        grep -q TSBTN{id}35 '$B' || cat >> '$B' <<'EOT'
  # BENCH ONLY (AER-8477 XPDR3 sim session): shows the RADIO screen.
  # session.sh stop removes it.
  - key: TSBTN{id}35
    condition: True
    action: show screen
    args: RADIO
EOT
        sleep 5
        systemctl --user restart pyefis.service
        sleep 25
    "
    say "start: xpdr block in ($(grep -c '^    xpdr:' "$X")), fixgw $(systemctl is-active fixgw.service), RADIO screen swapped, binding in, pyEfis $(systemctl --user is-active pyefis.service)"
    setsid sh -c "echo \$\$ > '$D/seq.pid'; exec python3 '$D/xpdr3.py' '$D'" > "$D/seq.out" 2>&1 < /dev/null &
    sleep 2
    say "start: xpdr3.py pid $(cat "$D/seq.pid")"
    ;;
stop)
    touch "$D/STOP"
    if [ -f "$D/NO_DEPLOY" ]; then say "stop: start aborted, nothing to restore"; exit 0; fi
    i=0
    while [ $i -lt 15 ] && kill -0 "$(cat "$D/seq.pid")" 2>/dev/null; do sleep 1; i=$((i + 1)); done
    kill -0 "$(cat "$D/seq.pid")" 2>/dev/null && kill -TERM "$(cat "$D/seq.pid")" && say "stop: killed"
    flock -w 900 /tmp/pyefis-bench.lock sh -c "
        [ -f '$D/xplane.yaml.orig' ] && cp -p '$D/xplane.yaml.orig' '$X'
        [ -f '$D/radio.yaml.orig' ] && cp -p '$D/radio.yaml.orig' '$S'
        [ -f '$D/default.yaml.bindings' ] && cp -p '$D/default.yaml.bindings' '$B'
        sudo -n systemctl restart fixgw.service
    "
    cmp -s "$D/xplane.yaml.orig" "$X" && cmp -s "$D/radio.yaml.orig" "$S" && cmp -s "$D/default.yaml.bindings" "$B" \
        && say "stop: xplane.yaml, radio.yaml and bindings restored, fixgw $(systemctl is-active fixgw.service)" \
        || say "stop: RESTORE MISMATCH"
    sh "$D/bench-deploy.sh" --restore --owner AVIONICS --issue AER-8477 > "$D/restore.log" 2>&1
    say "stop: bench-deploy --restore rc=$? ($(git -C "$HOME/src/pyEfis" rev-parse --short HEAD)); $(grep -c '"ok": true' "$D/steps.jsonl" 2>/dev/null) PASS, $(grep -c '"ok": false' "$D/steps.jsonl" 2>/dev/null) FAIL"
    ;;
esac
