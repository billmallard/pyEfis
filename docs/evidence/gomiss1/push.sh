#!/bin/sh
# Put this pyEfis tree (src and this kit) on the Beelink at
# ~/bench-scratch/AER-9376/pyefis, beside nothing that runs.
#   KEY=<beelink key> sh push.sh
set -eu
K=${KEY:?ssh key path}
T=$(git rev-parse --show-toplevel)
SHA=$(git -C "$T" rev-parse HEAD)
tar -C "$T" -cf - src docs/evidence/gomiss1 | ssh -o BatchMode=yes -i "$K" pyefis@10.110.10.241 \
  "rm -rf ~/bench-scratch/AER-9376/pyefis; mkdir -p ~/bench-scratch/AER-9376/pyefis; tar -x -C ~/bench-scratch/AER-9376/pyefis; echo $SHA > ~/bench-scratch/AER-9376/pyefis/HEAD_SHA; cat ~/bench-scratch/AER-9376/pyefis/HEAD_SHA"
