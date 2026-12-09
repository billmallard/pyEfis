#!/bin/sh
# AER-7614 bench: stage one builder bindings file and (re)start pyEfis.
#   stage.sh backup        - tar the config files this run touches (once), swap
#                            the Tessera MAP page first, restart fixgw
#   stage.sh old|lit       - install the builder file (old: the bench's real
#                            12-04 edited file, no MAPCTL2; lit: old plus a
#                            literal TSBTN153 override), drop the migration
#                            marker, restart pyefis, print the journal and file
#   stage.sh restart       - restart pyefis only, print the same
#   stage.sh restore       - put everything back, restart fixgw and pyefis
set -e
W=~/bench-scratch/aer7614b
P=~/makerplane/pyefis/config
B=$P/databindings
T=~/makerplane/fixgw/config/connections/tessera.yaml
mkdir -p $W
report() {
  for i in $(seq 1 60); do
    journalctl --user -u pyefis --since "$T0" --no-pager | grep -q "Initializing Actions" && break
    sleep 2
  done
  sleep 35
  echo "--- journal since $T0 (bindings):"
  journalctl --user -u pyefis --since "$T0" --no-pager | grep -i "stock bindings\|stock binding\|Stock data binding\|Data binding\|Initializing Actions\|Traceback\|Bindings not" | head -40
  echo "--- databindings/ now:"; ls -la --time-style=+%T $B
  echo "--- builder file sha/mtime: $(sha256sum $B/default.yaml | cut -c1-16) $(stat -c %y $B/default.yaml)"
  echo "--- builder file items:"; python3 -c "import yaml;d=yaml.safe_load(open('$B/default.yaml'))['items'] or [];print(len(d),'entries');[print('  ',x) for x in d if str(x.get('key')).endswith('53') or 'BARO' in str(x.get('args'))]"
}
case "$1" in
backup)
  [ -f $W/config.tar ] || tar -C $P -cpf $W/config.tar default.yaml preferences.yaml databindings
  [ -f $W/tessera.orig ] || cp -p $T $W/tessera.orig
  python3 - "$T" <<'PY'
import sys
t = sys.argv[1]; s = open(t).read()
old = ('    - file: tessera/page.yaml\n'
       '    - file: tessera/map.yaml\n'
       '      icon: "lc:e110"  # map\n')
new = ('    - file: tessera/map.yaml  # AER-7614 bench run: MAP first, TEMPORARY\n'
       '    - file: tessera/page.yaml\n'
       '      icon: "lc:e110"\n')
if new not in s:
    assert old in s, "tessera pages block not found"
    open(t, "w").write(s.replace(old, new))
PY
  sudo systemctl restart fixgw.service; sleep 5; echo "fixgw restarted, MAP page first"
  ;;
old|lit)
  rm -rf $B; tar -C $P -xpf $W/config.tar databindings
  cp $B/default.yaml.bak-tess9-20261208T194852Z $B/default.yaml
  if [ "$1" = lit ]; then
    printf '  - key: TSBTN153    # the builder moved APT to the waypoints layer\n    condition: True\n    action: set value\n    args: MAPFIXES,true\n' >> $B/default.yaml
  fi
  rm -f $B/.stock-layer-migrated $B/stock.yaml $B/stock.yaml.bak $B/default.yaml.bak
  touch $B/default.yaml
  echo "installed '$1': $(grep -c '  - key:' $B/default.yaml) entries, MAPCTL2 lines $(grep -c 'TSBTN{id}5[3-9]' $B/default.yaml), sha $(sha256sum $B/default.yaml | cut -c1-16)"
  cp -p $B/default.yaml $W/installed-$1.yaml
  T0=$(date '+%Y-%m-%d %H:%M:%S'); systemctl --user restart pyefis.service; report
  ;;
restart)
  T0=$(date '+%Y-%m-%d %H:%M:%S'); systemctl --user restart pyefis.service; report
  ;;
restore)
  rm -rf $B; tar -C $P -xpf $W/config.tar
  cp -p $W/tessera.orig $T
  cmp $T $W/tessera.orig && echo tessera-restored
  sudo systemctl restart fixgw.service; sleep 5
  systemctl --user restart pyefis.service; sleep 30
  systemctl --user is-active pyefis.service; systemctl is-active fixgw.service
  ;;
esac
