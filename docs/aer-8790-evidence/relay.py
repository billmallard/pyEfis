#!/usr/bin/env python3
# TFCNET3 bench relay (AER-8790): tfcnet's custom url points here, and each
# request is passed to adsb.fi's open-data point query unchanged.  While the
# file "down" sits beside this script every request gets a 503, so the plugin
# sees its link fail with ownship's position still live, the way a lost data
# link looks.  Traffic data: adsb.fi, https://adsb.fi
import http.server, os, sys, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__))
UPSTREAM = "https://opendata.adsb.fi"
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if os.path.exists(os.path.join(HERE, "down")):
            self.send_response(503); self.end_headers(); return
        req = urllib.request.Request(UPSTREAM + self.path,
                                     headers={"User-Agent": "fix-gateway-tfcnet (AER-8790 bench relay)"})
        try:
            body = urllib.request.urlopen(req, timeout=5).read()
        except Exception:
            self.send_response(502); self.end_headers(); return
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers(); self.wfile.write(body)
    def log_message(self, *a):
        pass
http.server.HTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
