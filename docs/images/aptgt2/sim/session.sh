#!/bin/sh
# AER-8362 (APTGT2) hooks for sim_follow.py.  sh session.sh start|stop
# start: stage pyEfis aer-8362/vsi-vssel-box (bench-deploy --ref, which
#        restarts pyEfis), then run vsfollow.py against the live gateway and
#        that pyEfis.
# stop:  stop the logger, then put pyEfis back on dev (bench-deploy --restore).
D=$(cd "$(dirname "$0")" && pwd)
case "$1" in
start)
  rm -f "$D/out/STOP"; mkdir -p "$D/out"
  sh "$D/bench-deploy.sh" --ref aer-8362/vsi-vssel-box --owner AVIONICS --issue AER-8362 > "$D/stage.log" 2>&1
  echo "$(date -u +%FT%TZ) stage exit $? pyEfis $(git -C ~/src/pyEfis rev-parse --abbrev-ref HEAD) $(git -C ~/src/pyEfis rev-parse --short HEAD) fix-gateway $(git -C ~/src/fix-gateway rev-parse --short HEAD)" >> "$D/session.log"
  python3 "$D/vsfollow.py" "$D/out" > "$D/out/vsfollow.out" 2>&1
  ;;
stop)
  touch "$D/out/STOP"; sleep 2
  sh "$D/bench-deploy.sh" --restore=pyEfis --owner AVIONICS --issue AER-8362 > "$D/restore.log" 2>&1
  echo "$(date -u +%FT%TZ) stop: restore exit $?" >> "$D/session.log"
  ;;
esac
