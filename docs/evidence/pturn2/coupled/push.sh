#!/bin/sh
# PTURN2 (AER-9686): this kit, the bench's pyEfis (bench/dev-plus-pturn2) and
# the fix-gateway attx1/attexit1 kits, pinned as archives at
# ~/bench-scratch/AER-9686 on the Beelink, beside nothing that runs. The
# gateway flown is the bench's own (fix-gateway dev, as staged).
#   KEY=<beelink key> sh push.sh
set -eu
K=${KEY:?ssh key path}
D=$(cd "$(dirname "$0")" && pwd)
BL="ssh -o BatchMode=yes -i $K pyefis@10.110.10.241"
R=bench-scratch/AER-9686
$BL "set -e; rm -rf ~/$R/pyefis ~/$R/fgw ~/$R/kit; mkdir -p ~/$R/pyefis ~/$R/fgw ~/$R/kit
  cd ~/src/pyEfis; git archive HEAD src | tar -x -C ~/$R/pyefis; git rev-parse HEAD > ~/$R/pyefis/HEAD_SHA
  cd ~/src/fix-gateway; git archive HEAD src doc/evidence/attx1 doc/evidence/attexit1 | tar -x -C ~/$R/fgw; git rev-parse HEAD > ~/$R/fgw/HEAD_SHA"
tar -C "$D" -cf - --exclude='f1*' --exclude='dry*' --exclude=__pycache__ --exclude='*.png' . | $BL "tar -x -C ~/$R/kit"
$BL "cat ~/$R/pyefis/HEAD_SHA ~/$R/fgw/HEAD_SHA; ls ~/$R/kit"
