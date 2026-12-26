import socket, time, sys
VALS = {"NAV1FREQ": 114.9, "NAV1STDFREQ": 110.3, "NAV1ID": "RZS", "NAV1TYPE": 1,
        "NAV2FREQ": 109.5, "NAV2STDFREQ": 117.95, "NAV2ID": "ISBA", "NAV2TYPE": 2,
        "VOR1BRG": 77.4}
s = socket.create_connection(("127.0.0.1", 3490), 3); f = s.makefile("rw")
end = time.time() + float(sys.argv[1])
while time.time() < end:
    for k, v in VALS.items():
        f.write("@w%s;%s\n" % (k, v)); f.flush(); f.readline()
    time.sleep(0.2)
