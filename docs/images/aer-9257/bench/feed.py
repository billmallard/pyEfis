"""Hold a steady pose on the live gateway's netfix (KEY;value lines, 10 Hz).

Level flight at 1500 ft MSL on the KSBA field, heading 020 toward the
Santa Ynez range (peaks near 4000 ft about 6 NM north), so the terrain
has height to judge. Runs for argv[1] seconds.
"""
import socket
import sys
import time

POSE = {
    "PITCH": 0.0, "ROLL": 0.0, "ALAT": 0.0, "TAS": 110, "IAS": 105,
    "ALT": 1500, "TALT": 1500, "LAT": 34.4262, "LONG": -119.8401,
    "HEAD": 20.0, "MAGVAR": -12.0, "GS": 110, "VS": 0, "TRACK": 20.0,
}
s = socket.create_connection(("127.0.0.1", 3490))
end = time.time() + float(sys.argv[1])
while time.time() < end:
    s.sendall("".join(f"{k};{v}\n" for k, v in POSE.items()).encode())
    time.sleep(0.1)
