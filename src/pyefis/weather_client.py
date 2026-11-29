#  Copyright (c) 2026 MakerPlane
#
#  This program is free software; you can redistribute it and/or modify
#  it under the terms of the GNU General Public License as published by
#  the Free Software Foundation; either version 2 of the License, or
#  (at your option) any later version.
#
#  This program is distributed in the hope that it will be useful,
#  but WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#  GNU General Public License for more details.

# FIS-B weather request client (WXD1, CAP-402, AER-6934).
#
# The gateway answers one station's text weather on the netfix request
# path, not as a FIX key (GDL2):
#
#   request   @xweather;<STATION>\n
#   answer    @xweather;<STATION>;<json>\n
#   errors    @xweather;<STATION>!003\n   the gateway refused the station
#             @xweather;<STATION>!005\n   no weather store is running
#             @xweather;<STATION>!001     an older gateway: unknown command
#
# Every weather instrument asks through ``request`` here, so there is one
# reading of that protocol in pyEfis.  The client holds its own netfix
# connection, separate from pyavtools' FIX client, which is not changed
# for this.  It subscribes to nothing, so the only lines it ever receives
# are answers to its own requests.
#
# The JSON is handed back as the gateway sent it.  Each product's ``state``
# is the gateway's, computed on the gateway's clock (``now`` in the reply);
# this client never computes a product's age.
#
# ``request`` blocks for up to ``timeout`` seconds, so call it off the GUI
# thread.  Calls from several threads are serialised on one connection.

import json
import logging
import socket
import threading
from dataclasses import dataclass
from typing import Optional

log = logging.getLogger(__name__)

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 3490
DEFAULT_TIMEOUT = 5.0

# Result statuses.  NO_STORE and UNKNOWN_COMMAND are distinct on purpose:
# the first is a current gateway with no FIS-B source running, the second
# a gateway too old to have the request at all.
OK = "ok"
NO_STORE = "no_store"                # !005
UNKNOWN_COMMAND = "unknown_command"  # !001
BAD_STATION = "bad_station"          # !003, or a station that would break the line
NO_GATEWAY = "no_gateway"            # connect failed, closed, or timed out
PROTOCOL_ERROR = "protocol_error"    # an answer this client cannot read

_ERRORS = {"001": UNKNOWN_COMMAND, "003": BAD_STATION, "005": NO_STORE}


@dataclass(frozen=True)
class WeatherResult:
    status: str
    station: str
    # The parsed JSON reply, unchanged, when status is OK; otherwise None.
    reply: Optional[dict] = None
    # Why, for anything but OK: for the log, not for the glass.
    detail: str = ""

    @property
    def ok(self):
        return self.status == OK


class WeatherClient:
    def __init__(self, host=DEFAULT_HOST, port=DEFAULT_PORT,
                 timeout=DEFAULT_TIMEOUT):
        self.host = host
        self.port = int(port)
        self.timeout = float(timeout)
        self._sock = None
        self._buf = b""
        self._lock = threading.Lock()

    def request(self, station):
        station = str(station).strip().upper()
        # A separator or line break in the station would split the request
        # into two netfix sentences; never send one.
        if not station or any(c in station for c in ";!@\r\n"):
            return WeatherResult(BAD_STATION, station, detail="not sent")
        with self._lock:
            try:
                return self._ask(station)
            except (OSError, socket.timeout) as e:
                # Close, so an answer that arrives late can never be read
                # as the answer to the next request.
                self._close()
                return WeatherResult(NO_GATEWAY, station, detail=str(e) or type(e).__name__)

    def close(self):
        with self._lock:
            self._close()

    def _close(self):
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
        self._sock = None
        self._buf = b""

    def _ask(self, station):
        if self._sock is None:
            self._sock = socket.create_connection((self.host, self.port), self.timeout)
            self._sock.settimeout(self.timeout)
        self._sock.sendall("@xweather;{}\n".format(station).encode())
        prefix = "@xweather;{}".format(station).encode()
        # An older gateway sends its unknown-command error with no line
        # break (fix-gateway before AER-5936), so look for it in the unended
        # buffer too, or a line reader would wait out the timeout.
        old_unknown = prefix + b"!001"
        while True:
            line = self._next_line()
            if line is None:
                if self._buf == old_unknown:
                    self._close()  # its framing is gone for the next request
                    return WeatherResult(UNKNOWN_COMMAND, station,
                                         detail="older gateway, no line end")
                chunk = self._sock.recv(65536)
                if not chunk:
                    raise ConnectionError("gateway closed the connection")
                self._buf += chunk
                continue
            rest = line[len(prefix):]
            # KSB's answer must not be read from KSBA's.
            if not line.startswith(prefix) or rest[:1] not in (b";", b"!"):
                log.debug("weather client skipped %r", line[:80])
                continue
            return self._parse(station, rest)

    def _next_line(self):
        i = self._buf.find(b"\n")
        if i < 0:
            return None
        line, self._buf = self._buf[:i], self._buf[i + 1:]
        return line.rstrip(b"\r")

    def _parse(self, station, rest):
        if rest.startswith(b"!"):
            code = rest[1:].decode(errors="replace")
            status = _ERRORS.get(code)
            if status is None:
                return WeatherResult(PROTOCOL_ERROR, station, detail="error !" + code)
            return WeatherResult(status, station, detail="!" + code)
        try:
            reply = json.loads(rest[1:].decode())
        except (UnicodeDecodeError, ValueError) as e:
            return WeatherResult(PROTOCOL_ERROR, station, detail="bad JSON: %s" % e)
        if not isinstance(reply, dict):
            return WeatherResult(PROTOCOL_ERROR, station, detail="JSON is not an object")
        return WeatherResult(OK, station, reply=reply)


_client = None
_client_lock = threading.Lock()


def configure(main_config):
    """Point the shared client at the gateway named in the ``main`` config
    section (``FixServer``/``FixPort``, the same gateway as the FIX client).
    ``WeatherTimeout`` is optional, in seconds."""
    global _client
    main_config = main_config or {}
    new = WeatherClient(
        main_config.get("FixServer", DEFAULT_HOST),
        main_config.get("FixPort", DEFAULT_PORT),
        main_config.get("WeatherTimeout", DEFAULT_TIMEOUT),
    )
    with _client_lock:
        old, _client = _client, new
    if old is not None:
        old.close()


def request(station):
    """Ask the gateway for one station's FIS-B text weather.  Returns a
    WeatherResult.  Never raises; blocks up to the timeout."""
    global _client
    with _client_lock:
        if _client is None:
            _client = WeatherClient()
        client = _client
    return client.request(station)
