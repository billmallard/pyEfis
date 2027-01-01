#!/bin/sh
# MESATILE1: the second positive control (mutate.py utile -> out/mut2), and
# texcheck against it. build.sh's first mutant faults only the per-pixel path
# for ragged edges; this one faults the aligned per-utile path, the code
# fa7779c9 changes. Runs inside pi.sh's lock window: started when the grab
# runs begin (their rates are not compared), done before pi.sh ends.
set -eux
D=${D:-/data/bench-scratch/aer9470}
C=$D/chroot
while ! grep -q "start grab-1win-stock" $D/pi.log; do sleep 2; done
cp $D/m/mutate.py $D/src/
for m in proc sys dev dev/pts; do mountpoint -q $C/$m || sudo mount --bind /$m $C/$m; done
mountpoint -q $C/build || sudo mount --bind $D/src $C/build
sudo chroot $C sh -eux -c '
cd /build/mesa-25.0.7
lib=src/gallium/targets/dri/libgallium-$(cat VERSION).so
cmp src/broadcom/common/v3d_tiling.c /build/v3d_tiling.c.tile
python3 /build/mutate.py src/broadcom/common/v3d_tiling.c utile
ninja -C build "$lib"
mkdir -p /build/out/mut2
cp build/$lib /build/out/mut2/
cp /build/v3d_tiling.c.tile src/broadcom/common/v3d_tiling.c
'
for m in build dev/pts dev sys proc; do sudo umount $C/$m; done
grep -q ALLDONE $D/pi.log && echo "LATE: pi.sh already released the lock"
export QT_QPA_PLATFORM=wayland WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/run/user/$(id -u)
LD_LIBRARY_PATH=$D/src/out/mut2 $HOME/pyEfis/.venv/bin/python $D/m/texcheck.py > $D/tex/mut2.txt 2>&1 || true
tail -1 $D/tex/mut2.txt
grep mapped $D/tex/mut2.txt
echo "$(date -Is) MUT2-DONE"
