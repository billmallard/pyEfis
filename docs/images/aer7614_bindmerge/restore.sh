#!/bin/sh
set -e
B=~/makerplane/pyefis/config/databindings/default.yaml
T=~/makerplane/fixgw/config/connections/tessera.yaml
cp -p ~/bench-scratch/aer7614/bindings.orig $B
cp -p ~/bench-scratch/aer7614/tessera.orig $T
cmp $B ~/bench-scratch/aer7614/bindings.orig && cmp $T ~/bench-scratch/aer7614/tessera.orig && echo restored-both
grep -c TEMPORARY $T || true
sudo systemctl restart fixgw.service
sleep 5
systemctl --user restart pyefis.service
sleep 30
systemctl --user is-active pyefis.service; systemctl is-active fixgw.service
