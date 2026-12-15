"""Drive the Pi bench's real USB keyboard and mouse through their evdev nodes
(group input; no root). Steps, run in order:
  key:S  wheel:-3  move:DX,DY  slam:tr  click  drag:DX,DY  sleep:SEC"""
import struct, sys, time
KBD = "/dev/input/by-id/usb-SIGMACHIP_USB_Keyboard-event-kbd"
MOUSE = "/dev/input/by-id/usb-30fa_USB_Optical_Mouse-event-mouse"
EV_SYN, EV_KEY, EV_REL = 0, 1, 2
REL_X, REL_Y, REL_WHEEL = 0, 1, 8
BTN_LEFT = 0x110
KEYS = {"S": 31, "P": 25, "M": 50, "ESC": 1}

def ev(f, t, c, v):
    f.write(struct.pack("qqHHi", 0, 0, t, c, v))

def syn(f):
    ev(f, EV_SYN, 0, 0); f.flush()

def move(m, dx, dy, step=4):
    n = max(abs(dx), abs(dy)) // step or 1
    for i in range(n):
        ev(m, EV_REL, REL_X, int(round(dx * (i + 1) / n)) - int(round(dx * i / n)))
        ev(m, EV_REL, REL_Y, int(round(dy * (i + 1) / n)) - int(round(dy * i / n)))
        syn(m); time.sleep(0.01)

with open(KBD, "wb", buffering=0) as k, open(MOUSE, "wb", buffering=0) as m:
    for step in sys.argv[1:]:
        op, _, arg = step.partition(":")
        if op == "key":
            ev(k, EV_KEY, KEYS[arg], 1); syn(k); time.sleep(0.05)
            ev(k, EV_KEY, KEYS[arg], 0); syn(k)
        elif op == "wheel":
            for _ in range(abs(int(arg))):
                ev(m, EV_REL, REL_WHEEL, 1 if int(arg) > 0 else -1); syn(m); time.sleep(0.12)
        elif op == "slam":
            for _ in range(60):
                ev(m, EV_REL, REL_X, 200 if "r" in arg else -200)
                ev(m, EV_REL, REL_Y, -200 if "t" in arg else 200); syn(m); time.sleep(0.005)
        elif op == "move":
            dx, dy = map(int, arg.split(",")); move(m, dx, dy)
        elif op == "click":
            ev(m, EV_KEY, BTN_LEFT, 1); syn(m); time.sleep(0.08)
            ev(m, EV_KEY, BTN_LEFT, 0); syn(m)
        elif op == "drag":
            dx, dy = map(int, arg.split(","))
            ev(m, EV_KEY, BTN_LEFT, 1); syn(m); time.sleep(0.1)
            move(m, dx, dy, step=3)
            time.sleep(0.1); ev(m, EV_KEY, BTN_LEFT, 0); syn(m)
        elif op == "sleep":
            time.sleep(float(arg))
        time.sleep(0.05)
