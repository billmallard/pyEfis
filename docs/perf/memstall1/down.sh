#!/bin/sh
# MEMSTALL1 (AER-8915): Pi back to normal. Run under the bench lock.
R=$HOME/.config/labwc/rc.xml
cp -p $R.pre-aer8915 $R && rm $R.pre-aer8915
grep -c DDB $R
kill -HUP $(pgrep -x labwc)
systemctl --user list-units --no-legend 'memstall-*'
systemctl --user start pyefis.service; sleep 45
systemctl --user is-active pyefis.service labwc.service; systemctl --user show -p NRestarts --value pyefis.service
cat $HOME/.local/state/pyefis/frame_monitor.json; echo
rm -f $HOME/.bench-session
