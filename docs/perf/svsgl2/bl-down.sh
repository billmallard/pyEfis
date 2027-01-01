#!/bin/sh
# SVSGL2 (AER-8983): Beelink back to its normal kiosk (DSP3j bl_down.sh, without the screenshot).
systemctl --user stop ddb-x; sleep 3
systemctl --user reset-failed ddb-x 2>/dev/null
echo detect | sudo -n tee /sys/class/drm/card1-HDMI-A-2/status >/dev/null
cat /sys/class/drm/card1-HDMI-A-2/status
systemctl --user start pyefis.service; sleep 25
systemctl --user is-active pyefis.service; systemctl --user show -p NRestarts --value pyefis.service
DISPLAY=:0 xrandr | grep -E " connected| disconnected|\*"
rm -f $HOME/.bench-session
systemctl --user list-units --no-legend 'ddb-*' | head
