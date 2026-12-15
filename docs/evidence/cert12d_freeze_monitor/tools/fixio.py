"""Read or write one FIX key on the local gateway (netfix 3490).
  fixio.py r KEY        -> prints the gateway's reply line
  fixio.py w KEY VALUE  -> writes it"""
import socket, sys
s = socket.create_connection(("127.0.0.1", 3490), timeout=3)
if sys.argv[1] == "r":
    s.sendall(("@r%s\n" % sys.argv[2]).encode())
else:
    s.sendall(("%s;%s\n" % (sys.argv[2], sys.argv[3])).encode())
    s.sendall(("@r%s\n" % sys.argv[2]).encode())
buf = b""
while b"\n" not in buf:
    d = s.recv(4096)
    if not d:
        break
    buf += d
print(buf.split(b"\n")[0].decode(errors="replace"))
