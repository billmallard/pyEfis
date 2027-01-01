"""xp.py dref <name> <value> | cmnd <name> [hold_s]: send to X-Plane over UDP.
cmnd with hold_s sends CMND repeatedly (X-Plane runs a command per packet)."""
import socket, struct, sys, time
XP = ("10.110.10.167", 49000)
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
if sys.argv[1] == "dref":
    name = sys.argv[2].encode()
    s.sendto(b"DREF\0" + struct.pack("<f", float(sys.argv[3])) + name + b"\0" * (500 - len(name)), XP)
else:
    name = b"CMND\0" + sys.argv[2].encode()
    end = time.time() + (float(sys.argv[3]) if len(sys.argv) > 3 else 0)
    s.sendto(name, XP)
    while time.time() < end:
        time.sleep(0.05); s.sendto(name, XP)
