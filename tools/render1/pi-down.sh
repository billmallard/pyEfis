#!/bin/sh
# RENDER1 (AER-9467): the Pi back to its normal labwc setup, pyefis.service up.
R=$HOME/.config/labwc/rc.xml
[ -f $R.pre-aer9467 ] && cp -p $R.pre-aer9467 $R && rm $R.pre-aer9467
echo "DDB rules left: $(grep -c DDB $R)"
kill -HUP $(pgrep -x labwc)
systemctl --user start pyefis.service; sleep 40
systemctl --user is-active pyefis.service labwc.service; systemctl --user show -p NRestarts --value pyefis.service
journalctl --user-unit pyefis.service --since "-1 min" --no-pager -o cat | grep -i -E "frame (monitor|supervisor)|Traceback" | head -4
rm -f $HOME/.bench-session
