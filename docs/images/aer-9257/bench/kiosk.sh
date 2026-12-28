#!/bin/sh
# The bench kiosk's own launch, minus the configurator pull, on a scratch
# config tree ($1) and the staged checkout.
. $HOME/pyefis-venv/bin/activate
export QT_QPA_PLATFORM=xcb
xset s off -dpms s noblank 2>/dev/null || true
cd $(dirname $0)
PYTHONPATH=$HOME/src/pyEfis/src exec python -m pyefis.main --config-file $1/default.yaml
