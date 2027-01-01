#!/bin/sh
# RENDER1: build libspike_core.so against the Qt that the PyQt in use loads.
#   sh build.sh <dir holding QtCore/ and QtGui/ headers> <dir holding libQt6Gui.so.6>
# The headers need not match the runtime's minor version: Qt 6 keeps binary
# compatibility forward (the Beelink builds on Ubuntu's 6.4 headers and runs
# on the venv's 6.8 libraries).
set -eu
INC=$1 LIB=$2
H=$(dirname "$0")
mkdir -p "$H/build"
g++ -O2 -fPIC -shared -std=c++17 -I"$INC" -I"$INC/QtCore" -I"$INC/QtGui" \
  -o "$H/build/libspike_core.so" "$H/spike_core.cpp" \
  "$LIB/libQt6Gui.so.6" "$LIB/libQt6Core.so.6" -Wl,-rpath,"$LIB"
ls -l "$H/build/libspike_core.so"
