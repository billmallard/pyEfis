#!/bin/sh
# MESATILE1 (AER-9470): a trixie build chroot on /data, so Mesa's build
# dependencies never land on the bench's root filesystem.
set -eux
B=/data/bench-scratch/aer9470
C=$B/chroot
sudo apt-get install -y debootstrap
[ -x $C/usr/bin/apt-get ] || sudo debootstrap --variant=buildd --include=ca-certificates,curl trixie $C http://deb.debian.org/debian/
sudo cp /etc/apt/sources.list.d/*.sources $C/etc/apt/sources.list.d/ || true
sudo cp /usr/share/keyrings/raspberrypi-archive-keyring.pgp $C/usr/share/keyrings/
sudo cp /etc/apt/sources.list.d/raspi.sources $C/etc/apt/sources.list.d/ 2>/dev/null || true
ls $C/etc/apt/sources.list.d/
for m in proc sys dev dev/pts; do mountpoint -q $C/$m || sudo mount --bind /$m $C/$m; done
sudo mkdir -p $C/build
mountpoint -q $C/build || sudo mount --bind $B/src $C/build
sudo chroot $C sh -c 'apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y devscripts equivs fakeroot && cd /build/mesa-25.0.7 && DEBIAN_FRONTEND=noninteractive mk-build-deps -i -r -t "apt-get -y --no-install-recommends" debian/control'
echo SETUP-DONE
