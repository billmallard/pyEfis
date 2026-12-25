#!/bin/sh
# SVSGL1 (AER-8918): Pi back to its normal labwc setup. Run under the bench lock.
R=$HOME/.config/labwc/rc.xml
cp -p $R.pre-aer8918 $R && rm $R.pre-aer8918
grep -c DDB $R
kill -HUP $(pgrep -x labwc)
systemctl --user list-units --no-legend 'ddb-*' | head
systemctl --user start pyefis.service; sleep 40
systemctl --user is-active pyefis.service labwc.service; systemctl --user show -p NRestarts --value pyefis.service
journalctl --user-unit pyefis.service --since "-1 min" --no-pager -o cat | grep -i -E "frame (monitor|supervisor)|Traceback" | head -4
rm -f $HOME/.bench-session
