#!/bin/sh
# MESATILE1 (AER-9470, pyEfis#1136): put the fa7779c9 libgallium on the Pi 5
# BENCH, or take it off again. Bench only; never an aircraft display.
#
#   sh pin.sh on     divert the packaged libgallium aside, install out/tile in
#                    its place, hold the Mesa packages, restart pyefis
#   sh pin.sh off    the one-command undo: remove ours, restore the packaged
#                    file, release the hold, check it against the package,
#                    restart pyefis
#   sh pin.sh status what is installed now
#
# dpkg-divert keeps the packaged file (renamed .mesa-dist) and tells dpkg the
# path is ours, so no package operation overwrites it behind our back. The
# hold keeps apt from moving to a Mesa that lacks the commit (26.2.2 is the
# repo's candidate today); a deliberate upgrade starts with "pin.sh off".
set -eu
B=${B:-/data/bench-scratch/aer9470}
L=/usr/lib/aarch64-linux-gnu/libgallium-25.0.7-2+rpt4.so
NEW=$B/src/out/tile/libgallium-25.0.7-2+rpt4.so
PKGS="mesa-libgallium libgl1-mesa-dri libegl-mesa0 libglx-mesa0 libgbm1 mesa-vulkan-drivers"

status() {
  dpkg-query -W -f '${Package} ${Version}\n' mesa-libgallium
  dpkg-divert --list "$L" || true
  apt-mark showhold | grep -E "mesa|libgbm" || echo "no Mesa hold"
  sha256sum "$L"
  if dpkg-divert --list "$L" | grep -q mesatile1; then echo "MESATILE1: fa7779c9 build installed"; else echo "MESATILE1: packaged file"; fi
}

restart() {
  systemctl --user restart pyefis.service; sleep 40
  systemctl --user is-active pyefis.service
  for p in $(systemctl --user show -p MainPID --value pyefis.service); do
    grep -o '/[^ ]*libgallium[^ ]*' /proc/$p/maps | sort -u
  done
}

case ${1:-status} in on|off)
  exec 9>/tmp/pyefis-bench.lock
  flock -w 900 9 || { echo "bench lock busy"; exit 7; } ;;
esac
case ${1:-status} in
on)
  [ -f "$NEW" ] || { echo "no $NEW: run build.sh first"; exit 1; }
  dpkg-divert --list "$L" | grep -q mesatile1 || \
    sudo dpkg-divert --package mesatile1 --add --rename --divert "$L.mesa-dist" "$L"
  sudo install -m 644 "$NEW" "$L"
  # shellcheck disable=SC2086
  sudo apt-mark hold $PKGS
  status; restart ;;
off)
  if dpkg-divert --list "$L" | grep -q mesatile1; then
    sudo rm -f "$L"
    sudo dpkg-divert --package mesatile1 --remove --rename --divert "$L.mesa-dist" "$L"
  fi
  # shellcheck disable=SC2086
  sudo apt-mark unhold $PKGS
  dpkg --verify mesa-libgallium && echo "mesa-libgallium matches its package"
  status; restart ;;
status) status ;;
*) echo "usage: pin.sh on|off|status"; exit 2 ;;
esac
