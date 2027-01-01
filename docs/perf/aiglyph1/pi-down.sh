#!/bin/sh
# AIGLYPH1 (AER-9373): the Pi back to its normal labwc setup, pyefis.service up.
# pi.sh runs this at its end; run it by hand (under the bench lock) if pi.sh dies.
R=$HOME/.config/labwc/rc.xml
[ -f $R.pre-aer9373 ] && cp -p $R.pre-aer9373 $R && rm $R.pre-aer9373
echo "DDB rules left: $(grep -c DDB $R)"
kill -HUP $(pgrep -x labwc)
systemctl --user list-units --no-legend 'ddb-*' | head
systemctl --user start pyefis.service; sleep 40
systemctl --user is-active pyefis.service labwc.service; systemctl --user show -p NRestarts --value pyefis.service
journalctl --user-unit pyefis.service --since "-1 min" --no-pager -o cat | grep -i -E "frame (monitor|supervisor)|Traceback" | head -4
rm -f $HOME/.bench-session
