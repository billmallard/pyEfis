#!/bin/sh
# MESATILE1 (AER-9470, pyEfis#1136): build Mesa's libgallium from the packaged
# 25.0.7-2+rpt4 source, in a trixie chroot on /data so no build dependency
# lands on the bench's root filesystem. One build tree, three libraries:
#   out/ctl   as packaged (the control: our build, no change)
#   out/tile  plus upstream fa7779c9 ("broadcom/common: always inline the
#             tiling helpers"), the one commit this item is about
#   out/mut   plus a deliberate UIF tiling fault, texcheck.py's positive control
# chroot-setup.sh makes the chroot; B/src holds the .dsc, its tarballs and
# fa7779c9.patch.
set -eux
B=${B:-/data/bench-scratch/aer9470}
C=$B/chroot
HERE=$(cd "$(dirname "$0")" && pwd)
cp "$HERE/mutate.py" $B/src/
for m in proc sys dev dev/pts; do mountpoint -q $C/$m || sudo mount --bind /$m $C/$m; done
mountpoint -q $C/build || sudo mount --bind $B/src $C/build
sudo chroot $C sh -eux -c '
cd /build
rm -rf mesa-25.0.7 out
dpkg-source -x mesa_25.0.7-2+rpt4.dsc
cd mesa-25.0.7
export DEB_BUILD_OPTIONS="nocheck parallel=4"
# Run alone, the configure target builds in obj-<triplet>, not the build/ that dh uses.
debian/rules override_dh_auto_configure
ln -s obj-aarch64-linux-gnu build
lib=src/gallium/targets/dri/libgallium-$(cat VERSION).so
echo "target $lib"
mkdir -p /build/out/ctl /build/out/tile /build/out/mut
ninja -C build "$lib"
cp build/$lib /build/out/ctl/
patch -p1 < /build/fa7779c9.patch
ninja -C build "$lib"
cp build/$lib /build/out/tile/
cp src/broadcom/common/v3d_tiling.c /build/v3d_tiling.c.tile
python3 /build/mutate.py src/broadcom/common/v3d_tiling.c
ninja -C build "$lib"
cp build/$lib /build/out/mut/
cp /build/v3d_tiling.c.tile src/broadcom/common/v3d_tiling.c
ninja -C build "$lib"
cmp build/$lib /build/out/tile/$(basename $lib) && echo "tile rebuild reproducible"
'
for m in build dev/pts dev sys proc; do sudo umount $C/$m; done
ls -la $B/src/out/*/
sha256sum $B/src/out/*/*.so
echo BUILD-DONE
