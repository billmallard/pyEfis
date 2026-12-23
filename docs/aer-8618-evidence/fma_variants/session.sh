#!/bin/sh
# sim_follow hooks (RND1a): start runs wait_capture.sh detached; stop kills leftovers.
D=$HOME/bench-scratch/aer8618; V=$D/repo_proto/docs/aer-8618-evidence/fma_variants
case "$1" in
  start) setsid sh $V/wait_capture.sh > $D/fma_hook.out 2>&1 < /dev/null & ;;
  stop) pkill -f "fma_variants/wait_capture.sh" 2>/dev/null; pkill -f "fma_variants/capture.sh" 2>/dev/null
        pkill -f "round_att_[A-D].yaml" 2>/dev/null; true ;;
esac
