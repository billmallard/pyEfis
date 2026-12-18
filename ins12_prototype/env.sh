export LD_LIBRARY_PATH=$AGENT_HOME/qtlibs/root/usr/lib/x86_64-linux-gnu FONTCONFIG_FILE=$AGENT_HOME/qtlibs/fonts/fonts.conf QT_QPA_PLATFORM=offscreen
CHROME=$(ls ~/.cache/ms-playwright/chromium_headless_shell-1234/*/chrome-headless-shell)
shot() { # shot in.svg out.png W H   (background from $BG)
  printf '<html><body style="margin:0;background:%s"><img src="%s" style="display:block;width:%spx;height:%spx;object-fit:contain"></body></html>' "${BG:-#000000}" "file://$(realpath $1)" $3 $4 > $2.html
  timeout 60 $CHROME --no-sandbox --disable-gpu --hide-scrollbars --window-size=$3,$4 --virtual-time-budget=2000 --screenshot=$(realpath -m $2) file://$(realpath $2.html) >/dev/null 2>&1; rm -f $2.html; }
