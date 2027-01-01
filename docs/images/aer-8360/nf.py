import socket, sys, time
s = socket.create_connection(("127.0.0.1", 3490), 3); s.settimeout(1.5)
for c in sys.argv[1:]:
    s.sendall((c + "\n").encode()); time.sleep(0.15)
buf = b""
try:
    while True:
        d = s.recv(4096)
        if not d: break
        buf += d
except socket.timeout:
    pass
print(buf.decode(errors="replace"))
