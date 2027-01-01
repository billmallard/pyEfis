#!/bin/sh
# cap.sh OUT.png -- one frame of the live eglfs scanout (kmsgrab)
sudo -n ffmpeg -loglevel error -y -device /dev/dri/card1 -f kmsgrab -i - -frames:v 1 -vf hwdownload,format=bgr0 "$1"
