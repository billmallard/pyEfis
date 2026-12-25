#!/bin/sh
# Emergency restore for ab.sh
R=$HOME/.config/labwc/rc.xml
[ -f $R.pre-aer8983 ] && cp -p $R.pre-aer8983 $R && rm $R.pre-aer8983
kill -HUP $(pgrep -x labwc)
systemctl --user start pyefis.service
rm -f $HOME/.bench-session
