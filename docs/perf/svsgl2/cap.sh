# SVSGL2 (AER-8983): svs_capture at KSBA RWY 7, dev vs fix, base repeated. Run under the bench lock.
# variants: plain (no traffic); tfc-on / tfc-off: --traffic svs with the alert
# blink pinned (svs_traffic.flash_on is wall-clock, unpinned by the tool).
D=/data/bench-scratch/aer8983
M=/data/makerplane-data
PY=$HOME/pyEfis/.venv/bin/python
export QT_QPA_PLATFORM=wayland WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/run/user/$(id -u) QT_WAYLAND_DISABLE_WINDOWDECORATION=1
rm -rf $D/cap; mkdir -p $D/cap
cat > $D/capwrap.py <<'PY'
import os, runpy, sys
pin = os.environ.get("PIN_FLASH")
if pin:
    from pyefis.instruments.ai import svs_traffic
    svs_traffic.flash_on = (lambda now: True) if pin == "on" else (lambda now: False)
sys.argv = ["tools/svs_capture.py"] + sys.argv[1:]
runpy.run_path("tools/svs_capture.py", run_name="__main__")
PY
for var in plain tfc-on tfc-off; do
  case $var in plain) extra=""; pin="";; tfc-on) extra="--traffic svs"; pin=on;; tfc-off) extra="--traffic svs"; pin=off;; esac
  for run in dev-a fix-a dev-b fix-b; do
    tree=${run%-*}
    cd $D/$tree
    PIN_FLASH=$pin PYTHONPATH=$D/$tree/src $PY $D/capwrap.py --offscreen \
      --lat 34.4275 --lon -119.8546 --alt 500 --heading 87 --range 8 \
      --tiles $M/terrain/tiles --water $M/water/current/water.sqlite \
      --nasr $M/navdata/current/airports.sqlite --dof $M/obstacles/current/obstacles.sqlite \
      --highways $M/highways/current/highways.sqlite $extra \
      --out $D/cap/$var-$run.png > $D/cap/$var-$run.log 2>&1
    echo "$var $run rc=$? $(sha256sum $D/cap/$var-$run.png | cut -c1-16)"
  done
done
