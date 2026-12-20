#!/usr/bin/env python3
"""Write MAPRANGE (and read it back): rng.py NM"""
import socket, sys
s = socket.create_connection(("127.0.0.1", 3490), timeout=3); f = s.makefile("rw")
f.write("@wMAPRANGE;%s\n" % sys.argv[1]); f.flush(); print(f.readline().strip())
f.write("@rMAPRANGE\n"); f.flush(); print(f.readline().strip())
