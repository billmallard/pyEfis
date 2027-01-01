# SVSLOWRES1 (AER-9540): bench handling shared by pi.sh and exp.sh. Sourced
# with D, BR, DEV and PY set, inside the bench lock.
R=$HOME/.config/labwc/rc.xml

rules() {  # rules add|remove: only the lines this script added
  $PY - "$R" "$1" "$D/rules-added" <<'PY'
import os, sys
p, how, mark = sys.argv[1:]
want = {"DDB-MAIN": "HDMI-A-2", "DDB-SECOND": "HDMI-A-1"}
s = open(p).read()
line = '    <windowRule title="%s"><action name="MoveToOutput" output="%s"/></windowRule>\n'
if how == "add":
    added = [t for t in want if 'title="%s"' % t not in s]
    s = s.replace("  </windowRules>", "".join(line % (t, want[t]) for t in added) + "  </windowRules>")
    open(mark, "w").write("\n".join(added))
else:
    added = open(mark).read().split() if os.path.exists(mark) else []
    for t in added:
        s = s.replace(line % (t, want[t]), "")
    if os.path.exists(mark):
        os.remove(mark)
open(p, "w").write(s)
print("rules %s: %s" % (how, added))
PY
  kill -HUP $(pgrep -x labwc)
}

down() {
  rules remove
  systemctl --user start pyefis.service; sleep 40
  systemctl --user is-active pyefis.service labwc.service
  systemctl --user show -p NRestarts --value pyefis.service
  journalctl --user-unit pyefis.service --since "-1 min" --no-pager -o cat | grep -E "Traceback" | head -4
  sudo -n ls /sys/kernel/tracing/instances/
  rm -f $HOME/.bench-session
}

bench_up() {
  printf 'AER-9540 SVSLOWRES1 (AVIONICS): pyefis.service stopped for the SVSLOWRES1 runs; labwc window rules DDB-* in ~/.config/labwc/rc.xml. Restore: sh %s/pyEfis/docs/perf/svslowres1/pi.sh down\n' "$D" > $HOME/.bench-session
  rules add
  systemctl --user stop pyefis.service; sleep 3
  systemctl --user is-active pyefis.service labwc.service
  echo "branch $(git -C $BR rev-parse --short HEAD) $(git -C $BR log -1 --format=%s | head -c 70)"
  echo "dev    $(git -C $DEV rev-parse --short HEAD) $(git -C $DEV log -1 --format=%s | head -c 70)"
  export PY SERVER=labwc
  export WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/run/user/$(id -u)
  export DISPLAY_ENV="QT_QPA_PLATFORM=wayland WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/run/user/$(id -u) QT_WAYLAND_DISABLE_WINDOWDECORATION=1"
}

bench_down() { down; }
