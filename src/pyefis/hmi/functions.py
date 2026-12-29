#  Copyright (c) 2018 Phil Birkelbach
#
#  This program is free software; you can redistribute it and/or modify
#  it under the terms of the GNU General Public License as published by
#  the Free Software Foundation; either version 2 of the License, or
#  (at your option) any later version.
#
#  This program is distributed in the hope that it will be useful,
#  but WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#  GNU General Public License for more details.
#
#  You should have received a copy of the GNU General Public License
#  along with this program; if not, write to the Free Software
#  Foundation, Inc., 59 Temple Place - Suite 330, Boston, MA 02111-1307, USA.

import re

import pyavtools.fix as fix


# Set a value in the FIX database.  arg should be "key,value"
def setValue(arg):
    args = arg.split(",")
    i = fix.db.get_item(args[0].strip())
    i.value = args[1].strip()
    # Always output values we set
    # In most cases we are setting a value to trigger some
    # action and most actions take place outside of pyEFIS
    i.output_value()


# Change a value in the FIX database by a certain value.  arg should be "key,value"
def changeValue(arg):
    args = arg.split(",")
    i = fix.db.get_item(args[0])
    i.value += i.dtype(args[1])
    i.output_value()


# Change a value but wrap within the key's [min, max] range instead of clamping.
# arg should be "key,delta" or "key,delta,period".  Without a period the span is
# max - min + 1, every value of an index key, whose max is its highest value,
# inclusive (fix-gateway BRF38): MAPORIENT 0..1 steps 0, 1, 0.  A shipped binding
# still passes its period, so a value added to a key later (NAVSRC 3, GPS2) does
# not join the cycle: "NAVSRC, 1, 3" steps 0, 1, 2.  A circular key declares its
# circle as the period: HEADBUG is 0.0..359.9 on the bus, so "HEADBUG, -1, 360"
# lands 0 on 359.
# A fourth part, "skip V while OTHER W", steps over V while the key OTHER holds
# W: "MAPNDMODE, 1, 3, skip 1 while MAPORIENT 1" steps the ND off, ctr, off in
# north up, where a map draws the arc as the ctr rose (NDNUP1), and off, arc,
# ctr in track up.  A held V is not rewritten; the next step leaves it.
_SKIP = re.compile(r"^skip\s+(-?\d+)\s+while\s+(\S+)\s+(-?\d+)$")


def changeValueWrap(arg):
    args = arg.split(",")
    i = fix.db.get_item(args[0].strip())
    skip = None
    if len(args) > 3:
        m = _SKIP.match(args[3].strip())
        if m is None:
            raise ValueError("change value wrap: {!r} is not "
                             "'skip V while KEY W'".format(args[3].strip()))
        skip = (int(m.group(1)), fix.db.get_item(m.group(2)), int(m.group(3)))
    if len(args) > 2:
        span = float(args[2])
    else:
        span = i.max - i.min + 1
    if span <= 0:
        i.value += i.dtype(args[1])
    else:
        value = _wrapped(float(i.value), float(args[1]), i.min, span)
        if skip and value == skip[0] and _holds(skip[1], skip[2]):
            value = _wrapped(value, float(args[1]), i.min, span)
        i.value = i.dtype(value)
    i.output_value()


def _wrapped(value, delta, low, span):
    return low + (value + delta - low) % span


def _holds(item, value):
    try:
        return int(round(float(item.value))) == value
    except (TypeError, ValueError, OverflowError):
        return False


# Copy one key's value into another.  arg should be "dest,source"; used for a
# "sync" control (e.g. set the heading bug to the current heading).
def syncValue(arg):
    args = arg.split(",")
    dest = fix.db.get_item(args[0].strip())
    src = fix.db.get_item(args[1].strip())
    dest.value = dest.dtype(src.value)
    dest.output_value()


def toggleBool(arg):
    bit = fix.db.get_item(arg)
    bit.value = not bit.value
    bit.output_value()
