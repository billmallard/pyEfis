# feed.py SECONDS KEY=value:flags ... -- write each key every 0.2 s (netfix 3493), then exit.
import socket, sys, time
end = time.time() + float(sys.argv[1])
pairs = [a.split("=") for a in sys.argv[2:]]
s = socket.create_connection(("127.0.0.1", 3493), 3)
while time.time() < end:
    for k, vf in pairs:
        v, f = vf.split(":")
        s.sendall(f"{k};{v};{f}\n".encode())
    time.sleep(0.2)
