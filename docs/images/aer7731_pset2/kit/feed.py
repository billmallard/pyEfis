"""AER-7731: air data at 2 Hz on the private gateway, so the PFD is not red.
It writes no attitude key (rpi_bno055 does) and never PITCHSET."""
import os, socket, time
D = os.path.dirname(os.path.abspath(__file__))
bg = {"IAS": 105.0, "TAS": 110.0, "ALT": 5500.0, "TRACK": 88.0, "GS": 108.0,
      "LAT": 34.4275, "LONG": -119.8546, "AGL": 5400.0, "BARO": 29.92,
      "OAT": 10.0, "VS": 0.0}
while not os.path.exists(f"{D}/STOP"):
    try:
        s = socket.create_connection(("127.0.0.1", 3497), timeout=2)
        s.settimeout(0.2)
        while not os.path.exists(f"{D}/STOP"):
            for k, v in bg.items():
                s.sendall(f"{k};{v};0000\n".encode())
            try:
                s.recv(65536)
            except socket.timeout:
                pass
            time.sleep(0.5)
    except OSError:
        time.sleep(1)
