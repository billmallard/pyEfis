#!/bin/sh
# CRSVAR3 (AER-9721), PTURN2's push.sh: this kit, the bench's pyEfis as staged
# (this PR's branch, bench-deploy.sh --ref) and the fix-gateway attx1/attexit1
# kits, pinned as archives at ~/bench-scratch/AER-9721 on the Beelink, beside
# nothing that runs, with PACK, a procedures pack built with the charted
# variation (makerplane-data CRSVAR1's builder over FAA CIFP 2613). The
# gateway flown is the bench's own (fix-gateway dev, with CRSVAR2).
#   KEY=<beelink key> PACK=<procedures.sqlite> sh push.sh
set -eu
K=${KEY:?ssh key path}
P=${PACK:?procedures pack}
D=$(cd "$(dirname "$0")" && pwd)
BL="ssh -o BatchMode=yes -i $K pyefis@10.110.10.241"
R=bench-scratch/AER-9721
$BL "set -e; rm -rf ~/$R/pyefis ~/$R/fgw ~/$R/kit; mkdir -p ~/$R/pyefis ~/$R/fgw ~/$R/kit
  cd ~/src/pyEfis; git archive HEAD src | tar -x -C ~/$R/pyefis; git rev-parse HEAD > ~/$R/pyefis/HEAD_SHA
  cd ~/src/fix-gateway; git archive HEAD src doc/evidence/attx1 doc/evidence/attexit1 | tar -x -C ~/$R/fgw; git rev-parse HEAD > ~/$R/fgw/HEAD_SHA"
tar -C "$D" -cf - --exclude='f1*' --exclude='dry*' --exclude=__pycache__ --exclude='*.png' . | $BL "tar -x -C ~/$R/kit"
scp -o BatchMode=yes -i "$K" -q "$P" "pyefis@10.110.10.241:$R/kit/procedures.sqlite"
$BL "cat ~/$R/pyefis/HEAD_SHA ~/$R/fgw/HEAD_SHA; ls ~/$R/kit; sha256sum ~/$R/kit/procedures.sqlite"
