"""Exit 0 when the bench gateway reports the autopilot engaged (APENG True, good flags)."""
import socket, sys, time
s = socket.create_connection(("127.0.0.1", 3490), 5)
s.settimeout(2)
s.sendall(b"@rAPENG\n")
time.sleep(0.3)
sys.exit(0 if "APENG;True;00000" in s.recv(200).decode() else 1)
