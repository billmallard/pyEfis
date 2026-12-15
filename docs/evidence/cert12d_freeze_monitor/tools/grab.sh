#!/bin/sh
# one kmsgrab frame of the live eglfs scanout -> $1 (read-only DRM handle; no GL)
# The scanout format can change across a pyEfis restart, so try each likely one.
out=$1
: > /tmp/kmsgrab.err
for fmt in bgr0 rgb0 0rgb 0bgr x2rgb10le x2bgr10le rgb565le bgra rgba; do
  sudo -n ffmpeg -hide_banner -loglevel error -y -device /dev/dri/card1 -f kmsgrab -i - \
    -frames:v 1 -vf "hwdownload,format=$fmt" "$out" 2>>/tmp/kmsgrab.err && { echo "ok $fmt"; exit 0; }
  grep -q "plane resources\|No usable planes\|framebuffer" /tmp/kmsgrab.err && break
done
exit 1
