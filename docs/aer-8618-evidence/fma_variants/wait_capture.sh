#!/bin/sh
# Wait (up to 10 min) for the driver to couple the autopilot, then capture
# variants C and D live (RND1a). Started detached by session.sh start.
D=$HOME/bench-scratch/aer8618; V=$D/repo_proto/docs/aer-8618-evidence/fma_variants
for i in $(seq 1 40); do
  python3 $V/ap_engaged.py && break
  sleep 15
done
sleep 30
VARIANTS="C D" flock -w 300 /tmp/pyefis-bench.lock sh $V/capture.sh
touch $D/live_fma/CAPTURE_DONE
