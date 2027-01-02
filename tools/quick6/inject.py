#!/usr/bin/env python3
"""QUICK6 (AER-9706): real input for `probe.py input` with QUICK6_LIVE_SECS.

Writes kernel input events into the benches' own evdev nodes (group `input`),
so the platform plugin (X11/libinput, labwc, or eglfs's libinput) delivers
them as the devices do. TOUCHADJ1's method (docs/images/touchadj1/touch.py).

    inject.py pinch READY_FILE    # Beelink: two fingers on the Weida panel at
                                  # the map's centre, spread 2x, twist 30 deg,
                                  # move 40 px right, lift
    inject.py park                # Pi 5: the USB mouse to the layout's
                                  # top-left corner (before the window opens)
    inject.py wheel-key           # Pi 5: the mouse about 160 px into the
                                  # window (the knob item), 3 wheel notches,
                                  # then the USB keyboard's A and B keys

READY_FILE is what probe.py writes when its window is up: "cx cy w h" in
screen pixels.
"""

import glob
import math
import os
import struct
import sys
import time

EV_SYN, EV_KEY, EV_REL, EV_ABS = 0, 1, 2, 3
BTN_TOUCH = 0x14A
ABS_X, ABS_Y = 0, 1
MT_SLOT, MT_X, MT_Y, MT_TID = 47, 53, 54, 57
REL_X, REL_Y, REL_WHEEL = 0, 1, 8
KEY_A, KEY_B = 30, 48
FMT = "llHHi" if struct.calcsize("l") == 8 else "qqHHi"


def ev(f, t, c, v):
    f.write(struct.pack(FMT, 0, 0, t, c, v))


def syn(f):
    ev(f, EV_SYN, 0, 0)
    f.flush()


def node(pattern):
    hits = sorted(glob.glob("/dev/input/by-id/" + pattern))
    if not hits:
        sys.exit("no input node matches " + pattern)
    return hits[0]


def pinch(ready):
    end = time.monotonic() + 30
    while not os.path.exists(ready) and time.monotonic() < end:
        time.sleep(0.1)
    cx, cy, _, _ = (int(float(x)) for x in open(ready).read().split())
    W, H = int(os.environ.get("QUICK6_PANEL_W", "1920")), int(os.environ.get("QUICK6_PANEL_H", "1080"))
    ax = lambda x: int(max(0, min(W - 1, x)) * 32767 / (W - 1))  # noqa: E731
    ay = lambda y: int(max(0, min(H - 1, y)) * 32767 / (H - 1))  # noqa: E731
    tid = int(time.time()) % 30000
    steps = 30

    def fingers(f):
        r = 60 * (1 + f)
        a = math.radians(30 * f)
        c = (cx + 40 * f, cy)
        return [(c[0] - r * math.cos(a), c[1] - r * math.sin(a)),
                (c[0] + r * math.cos(a), c[1] + r * math.sin(a))]

    with open(node("*Weida*event-if00"), "wb", buffering=0) as f:
        pts = fingers(0)
        for slot, (x, y) in enumerate(pts):
            ev(f, EV_ABS, MT_SLOT, slot)
            ev(f, EV_ABS, MT_TID, tid + slot)
            ev(f, EV_ABS, MT_X, ax(x))
            ev(f, EV_ABS, MT_Y, ay(y))
        ev(f, EV_KEY, BTN_TOUCH, 1)
        ev(f, EV_ABS, ABS_X, ax(pts[0][0]))
        ev(f, EV_ABS, ABS_Y, ay(pts[0][1]))
        syn(f)
        time.sleep(0.05)
        for i in range(1, steps + 1):
            pts = fingers(i / steps)
            for slot, (x, y) in enumerate(pts):
                ev(f, EV_ABS, MT_SLOT, slot)
                ev(f, EV_ABS, MT_X, ax(x))
                ev(f, EV_ABS, MT_Y, ay(y))
            ev(f, EV_ABS, ABS_X, ax(pts[0][0]))
            ev(f, EV_ABS, ABS_Y, ay(pts[0][1]))
            syn(f)
            time.sleep(0.025)
        time.sleep(0.1)
        for slot in (0, 1):
            ev(f, EV_ABS, MT_SLOT, slot)
            ev(f, EV_ABS, MT_TID, -1)
        ev(f, EV_KEY, BTN_TOUCH, 0)
        syn(f)
    print("pinch sent at", cx, cy)


def park():
    with open(node("*Mouse*event-mouse"), "wb", buffering=0) as m:
        for _ in range(60):
            ev(m, EV_REL, REL_X, -200)
            ev(m, EV_REL, REL_Y, -200)
            syn(m)
            time.sleep(0.005)
    print("pointer parked")


def wheel_key():
    park()
    with open(node("*Mouse*event-mouse"), "wb", buffering=0) as m:
        for _ in range(40):            # into the knob item, about (160,160)
            ev(m, EV_REL, REL_X, 4)
            ev(m, EV_REL, REL_Y, 4)
            syn(m)
            time.sleep(0.03)
        for _ in range(3):
            ev(m, EV_REL, REL_WHEEL, 1)
            syn(m)
            time.sleep(0.1)
    with open(node("*Keyboard*event-kbd"), "wb", buffering=0) as k:
        for key in (KEY_A, KEY_B):
            for val in (1, 0):
                ev(k, EV_KEY, key, val)
                syn(k)
                time.sleep(0.05)
    print("wheel and key sent")


if __name__ == "__main__":
    {"pinch": lambda: pinch(sys.argv[2]), "park": park,
     "wheel-key": wheel_key}[sys.argv[1]]()
