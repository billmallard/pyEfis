#!/bin/sh
# FRAME1 (AER-9297): the Beelink back to its normal kiosk (SVSGL2's bl-down.sh).
systemctl --user stop ddb-x; sleep 3
systemctl --user reset-failed ddb-x 2>/dev/null
echo detect | sudo -n tee /sys/class/drm/card1-HDMI-A-2/status >/dev/null
cat /sys/class/drm/card1-HDMI-A-2/status
systemctl --user start pyefis.service; sleep 25
systemctl --user is-active pyefis.service; systemctl --user show -p NRestarts --value pyefis.service
DISPLAY=:0 xrandr | grep -E " connected| disconnected|\*"
rm -f $HOME/.bench-session
systemctl --user list-units --no-legend 'ddb-*' | head
