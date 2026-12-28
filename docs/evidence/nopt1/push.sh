#!/bin/sh
# Put this pyEfis tree (src and this kit) on the Beelink at
# ~/bench-scratch/AER-9190/pyefis, beside nothing that runs.
#   KEY=<beelink key> sh push.sh
set -eu
K=${KEY:?ssh key path}
T=$(git rev-parse --show-toplevel)
SHA=$(git -C "$T" rev-parse HEAD)
tar -C "$T" -cf - src docs/evidence/nopt1 | ssh -o BatchMode=yes -i "$K" pyefis@10.110.10.241 \
  "rm -rf ~/bench-scratch/AER-9190/pyefis; mkdir -p ~/bench-scratch/AER-9190/pyefis; tar -x -C ~/bench-scratch/AER-9190/pyefis; echo $SHA > ~/bench-scratch/AER-9190/pyefis/HEAD_SHA; cat ~/bench-scratch/AER-9190/pyefis/HEAD_SHA"
