# Put MAPAIRPORTS and MAPFIXES back to the values given, over netfix.
import socket, sys, time
s = socket.create_connection(("127.0.0.1", 3490), 5)
for kv in sys.argv[1:]:
    k, v = kv.split("=")
    s.sendall(("@w%s;%s\n" % (k, v)).encode()); time.sleep(0.3)
    s.sendall(("@r%s\n" % k).encode()); time.sleep(0.3)
print(s.recv(4096).decode())
