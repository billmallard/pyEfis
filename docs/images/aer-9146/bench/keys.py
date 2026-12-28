"""Read TRIMP, TRIMR, TRIMY with their flags from the live gateway's netfix."""
import socket
s = socket.create_connection(("127.0.0.1", 3490), timeout=3)
f = s.makefile("rwb")
out = []
for k in ("TRIMP", "TRIMR", "TRIMY"):
    f.write(f"@r{k}\n".encode()); f.flush()
    out.append(f.readline().decode().strip())
print(" ".join(out))
