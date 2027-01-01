export DISPLAY=:0
grab() { ffmpeg -loglevel error -y -f x11grab -video_size 1920x1080 -i :0 -frames:v 1 "$1"; }
menu() { python3 - <<'P'
import socket,time
s=socket.create_connection(("127.0.0.1",3490))
for v in (0,1,0):
    s.sendall(f"@wSYSMENU;{v}\n".encode()); time.sleep(0.4)
s.close()
P
}
