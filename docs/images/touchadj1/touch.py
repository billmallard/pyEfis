#!/usr/bin/env python3
"""TOUCHADJ1 bench driver (AER-9579): a finger on the Beelink's touchscreen.

Writes multitouch (protocol B) events into the panel's own evdev node, the
Weida CoolTouch at /dev/input/by-id/usb-Weida_Hi-Tech_CoolTouchR_System-event-if00
(group `input`, which the bench user is in). X's libinput reads them as it reads
the glass, so pyEfis receives what a finger delivers. No FIX key is written.

    touch.py tap X Y
    touch.py drag X Y DX DY [MOVES]       # press, MOVES moves 25 ms apart, lift
    touch.py hold X Y SECONDS
    touch.py dragshot X Y DX DY PNG       # as drag, grabbing the glass halfway
    touch.py read KEY [KEY ...]           # netfix read of each key

X Y are screen pixels on the 1920x1080 panel; the node's axes run 0..32767.
"""

import socket
import struct
import sys
import time

DEV = "/dev/input/by-id/usb-Weida_Hi-Tech_CoolTouchR_System-event-if00"
W, H = 1920, 1080
EV_SYN, EV_KEY, EV_ABS = 0, 1, 3
BTN_TOUCH = 0x14A
ABS_X, ABS_Y = 0, 1
MT_SLOT, MT_X, MT_Y, MT_TID = 47, 53, 54, 57
_tid = int(time.time()) % 60000


def _ev(f, t, c, v):
    f.write(struct.pack("llHHi", 0, 0, t, c, v))


def _syn(f):
    _ev(f, EV_SYN, 0, 0)
    f.flush()


def _ax(x, y):
    return (int(round(x * 32767 / (W - 1))), int(round(y * 32767 / (H - 1))))


def down(f, x, y):
    ax, ay = _ax(x, y)
    _ev(f, EV_ABS, MT_SLOT, 0)
    _ev(f, EV_ABS, MT_TID, _tid)
    _ev(f, EV_ABS, MT_X, ax)
    _ev(f, EV_ABS, MT_Y, ay)
    _ev(f, EV_KEY, BTN_TOUCH, 1)
    _ev(f, EV_ABS, ABS_X, ax)
    _ev(f, EV_ABS, ABS_Y, ay)
    _syn(f)


def move(f, x, y):
    ax, ay = _ax(x, y)
    _ev(f, EV_ABS, MT_X, ax)
    _ev(f, EV_ABS, MT_Y, ay)
    _ev(f, EV_ABS, ABS_X, ax)
    _ev(f, EV_ABS, ABS_Y, ay)
    _syn(f)


def up(f):
    _ev(f, EV_ABS, MT_TID, -1)
    _ev(f, EV_KEY, BTN_TOUCH, 0)
    _syn(f)


def read(keys):
    out = []
    with socket.create_connection(("127.0.0.1", 3490), timeout=3) as s:
        f = s.makefile("rw")
        for k in keys:
            f.write("@r%s\n" % k)
            f.flush()
            out.append(f.readline().strip())
    return out


def main(argv):
    cmd = argv[0]
    if cmd == "read":
        print("\n".join(read(argv[1:])))
        return
    x, y = float(argv[1]), float(argv[2])
    with open(DEV, "wb", buffering=0) as f:
        if cmd == "tap":
            down(f, x, y)
            time.sleep(0.08)
            up(f)
        elif cmd == "drag":
            dx, dy = float(argv[3]), float(argv[4])
            n = int(argv[5]) if len(argv) > 5 else 30
            down(f, x, y)
            time.sleep(0.05)
            for i in range(1, n + 1):
                move(f, x + dx * i / n, y + dy * i / n)
                time.sleep(0.025)
            time.sleep(0.05)
            up(f)
        elif cmd == "dragshot":
            import subprocess
            dx, dy, png = float(argv[3]), float(argv[4]), argv[5]
            n = 30
            down(f, x, y)
            time.sleep(0.05)
            for i in range(1, n + 1):
                move(f, x + dx * i / n, y + dy * i / n)
                time.sleep(0.025)
                if i == n // 2:
                    time.sleep(0.3)
                    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f",
                                    "x11grab", "-video_size", "1920x1080",
                                    "-i", ":0", "-frames:v", "1", png],
                                   check=False)
            time.sleep(0.05)
            up(f)
        elif cmd == "hold":
            down(f, x, y)
            time.sleep(float(argv[3]))
            up(f)
    time.sleep(0.3)


if __name__ == "__main__":
    main(sys.argv[1:])
