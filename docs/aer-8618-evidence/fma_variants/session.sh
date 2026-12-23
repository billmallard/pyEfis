#!/bin/sh
# sim_follow hooks (RND1a): start waits for the driver to couple the
# autopilot, then captures variants C and D live; stop kills leftovers.
D=$HOME/bench-scratch/aer8618; V=$D/repo_proto/docs/aer-8618-evidence/fma_variants
case "$1" in
  start) setsid sh -c "
    for i in \$(seq 1 40); do
      python3 -c 'import socket,time,sys
s=socket.create_connection((\"127.0.0.1\",3490),5); s.settimeout(2)
s.sendall(b\"@rAPENG\n\"); time.sleep(0.3); sys.exit(0 if \"True;00000\" in s.recv(200).decode() else 1)' && break
      sleep 15
    done
    sleep 30
    VARIANTS='C D' flock -w 300 /tmp/pyefis-bench.lock sh $V/capture.sh
    touch $D/live_fma/CAPTURE_DONE" > $D/fma_hook.out 2>&1 < /dev/null & ;;
  stop) pkill -f "fma_variants/capture.sh" 2>/dev/null; pkill -f "round_att_[A-D].yaml" 2>/dev/null; true ;;
esac
