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
# and the NEXRAD radar blocks in a box the same way (WXD3, fix-gateway
# AER-7012; ``doc/plugins/netfix.rst``, *FIS-B NEXRAD box request*):
#
#   request   @xnexrad;<south>,<west>,<north>,<east>\n
#   answer    @xnexrad;<box>;<json>\n       the box echoed as it was sent
#   errors    !003 a box the gateway refused, !005 no mosaic, !001 an
#             older gateway
#
# and every station with a current METAR, with the flight category the
# gateway computed from it, with no argument at all (WXD5, fix-gateway
# AER-7106; ``doc/plugins/netfix.rst``, *FIS-B station list*):
#
#   request   @xstations\n
#   answer    @xstations;<json>\n
#   errors    !005 no weather store, !001 an older gateway
#
# Every weather instrument asks through ``request`` here, so there is one
# reading of that protocol in pyEfis.  The client holds its own netfix
# connections, separate from pyavtools' FIX client, which is not changed
# for this.  It subscribes to nothing, so the only lines it ever receives
# are answers to its own requests.
#
# The JSON is handed back as the gateway sent it.  Each product's ``state``
# is the gateway's, computed on the gateway's clock (``now`` in the reply);
# this client never computes a product's age.
#
# ``request`` blocks for up to ``timeout`` seconds, so call it off the GUI
# thread.  Calls from several threads run side by side, each on its own
# connection (BRF12), so none waits out another's timeout.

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
    # The request's argument: the station, or the box for a NEXRAD request.
    station: str
    # The parsed JSON reply, unchanged, when status is OK; otherwise None.
    reply: Optional[dict] = None
    # Why, for anything but OK: for the log, not for the glass.
    detail: str = ""

    @property
    def ok(self):
        return self.status == OK

    @property
    def source(self):
        """The weather source the reply names (WXNET1); see reply_source."""
        return reply_source(self.reply)


# The weather source a reply names (WXNET1, fix-gateway #385;
# ``doc/plugins/netfix.rst``): every @xweather, @xstations and @xnexrad reply
# carries ``source``, "fisb" or "internet" (the wx_online plugin).  One source
# runs per installation.  For an internet source ``fisb`` is null and
# ``internet`` (``last_fetch``, ``fetching``) says how its fetches are going.
FISB = "fisb"
INTERNET = "internet"

# What the glass calls a source other than FIS-B (WXNET2, pyEfis #735): the
# short tag on a legend line, e.g. "RADAR (NET)", and the name in its
# reception banner, e.g. "NO NET WX".  A source not listed here is shown as
# the gateway sent it, never hidden.
SOURCE_TAGS = {INTERNET: "NET"}
SOURCE_NAMES = {FISB: "FIS-B", INTERNET: "NET WX"}


def reply_source(reply):
    """The ``source`` a reply names.  Absent, from a gateway before WXNET1,
    means FIS-B, so an older gateway reads as it always did."""
    if not isinstance(reply, dict):
        return FISB
    source = reply.get("source")
    if source is None or source == "":
        return FISB
    return str(source)


def source_tag(source):
    """The tag a legend puts after RADAR or METAR: None for FIS-B, which is
    not labelled, "NET" for the internet source, an unknown one verbatim."""
    if source == FISB:
        return None
    return SOURCE_TAGS.get(source, source)


def source_name(source):
    """The source's name in a status line: "FIS-B", "NET WX", or an
    unknown source verbatim."""
    return SOURCE_NAMES.get(source, source)


def reception(reply):
    """``(reported, lost, last)`` for a reply's source, from the gateway's
    own report: ``fisb`` (``receiving``, ``last_uplink``) for FIS-B,
    ``internet`` (``fetching``, ``last_fetch``) for the internet source.
    *reported* is False when the reply carries no report (an older gateway,
    or a source this client does not know): reception is then not
    available, never "lost".  *last* is the gateway's time, as sent."""
    source = reply_source(reply)
    field, flag, when = {
        FISB: ("fisb", "receiving", "last_uplink"),
        INTERNET: ("internet", "fetching", "last_fetch"),
    }.get(source, (None, None, None))
    report = reply.get(field) if field and isinstance(reply, dict) else None
    if not isinstance(report, dict):
        return False, False, None
    return True, report.get(flag) is False, report.get(when)


def lost_words(source):
    """``(banner, event)`` for a lost source: ("NO FIS-B", "uplink") or
    ("NO NET WX", "fetch"), so a banner reads "NO NET WX: last fetch ..."
    and never "NO FIS-B" for a source that is not FIS-B."""
    if source == FISB:
        return "NO FIS-B", "uplink"
    return "NO " + source_name(source), "fetch"


class _Connection:
    """One netfix connection and its unread bytes.  Only one request uses
    a connection at a time; the client hands them out."""

    def __init__(self, host, port, timeout):
        self.sock = socket.create_connection((host, port), timeout)
        self.sock.settimeout(timeout)
        self.buf = b""
        # False once the connection's framing can no longer be trusted:
        # it is closed, never handed to another request.
        self.reusable = True

    def close(self):
        self.reusable = False
        try:
            self.sock.close()
        except OSError:
            pass

    def ask(self, command, station):
        # A command with no argument is sent bare: "@xstations", not
        # "@xstations;", which the gateway would refuse as an argument.
        head = "@x{};{}".format(command, station) if station \
            else "@x" + command
        self.sock.sendall((head + "\n").encode())
        prefix = head.encode()
        # An older gateway sends its unknown-command error with no line
        # break (fix-gateway before AER-5936), so look for it in the unended
        # buffer too, or a line reader would wait out the timeout.
        old_unknown = prefix + b"!001"
        while True:
            line = self._next_line()
            if line is None:
                if self.buf == old_unknown:
                    self.close()  # its framing is gone for the next request
                    return WeatherResult(UNKNOWN_COMMAND, station,
                                         detail="older gateway, no line end")
                chunk = self.sock.recv(262144)
                if not chunk:
                    raise ConnectionError("gateway closed the connection")
                self.buf += chunk
                continue
            rest = line[len(prefix):]
            # KSB's answer must not be read from KSBA's.
            if not line.startswith(prefix) or rest[:1] not in (b";", b"!"):
                log.debug("weather client skipped %r", line[:80])
                continue
            return _parse(station, rest)

    def _next_line(self):
        i = self.buf.find(b"\n")
        if i < 0:
            return None
        line, self.buf = self.buf[:i], self.buf[i + 1:]
        return line.rstrip(b"\r")


def _parse(station, rest):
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


class WeatherClient:
    def __init__(self, host=DEFAULT_HOST, port=DEFAULT_PORT,
                 timeout=DEFAULT_TIMEOUT):
        self.host = host
        self.port = int(port)
        self.timeout = float(timeout)
        # Connections no request is using.  A request takes one, or opens
        # its own when none is free, so a request never waits on another
        # (BRF12, pyEfis #793): the weather page, the radar and the flight
        # categories share this client, and a stalled radar request used to
        # hold the text page for the radar's whole timeout.  The pool grows
        # to the most requests ever in flight at once, one per caller thread.
        self._idle = []
        self._lock = threading.Lock()
        # Bumped by close(), so a connection in use when the client was
        # closed is closed when its request ends, not kept.
        self._generation = 0

    def request(self, station):
        station = str(station).strip().upper()
        # A separator or line break in the station would split the request
        # into two netfix sentences; never send one.
        if not station or any(c in station for c in ";!@\r\n"):
            return WeatherResult(BAD_STATION, station, detail="not sent")
        return self._request("weather", station)

    def request_nexrad(self, south, west, north, east):
        """The NEXRAD blocks in a box, in decimal degrees.  The box is
        sent to four decimal places (about 11 m); the gateway checks it."""
        try:
            box = ",".join("%.4f" % float(v) for v in (south, west, north, east))
        except (TypeError, ValueError):
            return WeatherResult(BAD_STATION, "", detail="not sent")
        if any(c in box for c in ";!@\r\n") or "nan" in box or "inf" in box:
            return WeatherResult(BAD_STATION, box, detail="not sent")
        return self._request("nexrad", box)

    def request_stations(self):
        """Every station with a current METAR and its flight category.
        The command takes no argument, so the result's ``station`` is ""."""
        return self._request("stations", "")

    def _request(self, command, arg):
        with self._lock:
            conn = self._idle.pop() if self._idle else None
            generation = self._generation
        try:
            if conn is None:
                conn = _Connection(self.host, self.port, self.timeout)
            result = conn.ask(command, arg)
        except (OSError, socket.timeout) as e:
            # Close, so an answer that arrives late can never be read
            # as the answer to the next request.
            if conn is not None:
                conn.close()
            return WeatherResult(NO_GATEWAY, arg, detail=str(e) or type(e).__name__)
        with self._lock:
            if conn.reusable and generation == self._generation:
                self._idle.append(conn)
                conn = None
        if conn is not None:
            conn.close()
        return result

    def close(self):
        with self._lock:
            idle, self._idle = self._idle, []
            self._generation += 1
        for conn in idle:
            conn.close()


_client = None
_client_lock = threading.Lock()


def _fix_gateway():
    """(host, port) of the gateway the FIX client was started on.

    main.py is primary-flight core and may not import this module (rule R1),
    so nothing hands it the config.  fix.initialize built its client from
    the same main.FixServer/FixPort; read them back from there, or use the
    shipped defaults if the FIX client is not up.
    """
    try:
        import pyavtools.fix
        thread = pyavtools.fix.db.clientthread
        return thread.host, int(thread.port)
    except Exception as e:
        log.warning("weather client: no FIX client to take the gateway from (%s), "
                    "using %s:%d", e, DEFAULT_HOST, DEFAULT_PORT)
        return DEFAULT_HOST, DEFAULT_PORT


def configure(host, port, timeout=DEFAULT_TIMEOUT):
    """Point the shared client at a gateway.  Without a call, the first
    request uses the FIX client's gateway."""
    global _client
    new = WeatherClient(host, port, timeout)
    with _client_lock:
        old, _client = _client, new
    if old is not None:
        old.close()


def reset():
    """Forget the shared client, closing its connection."""
    global _client
    with _client_lock:
        old, _client = _client, None
    if old is not None:
        old.close()


def request(station):
    """Ask the gateway for one station's FIS-B text weather.  Returns a
    WeatherResult.  Never raises; blocks up to the timeout."""
    return _shared().request(station)


def _shared():
    global _client
    with _client_lock:
        if _client is None:
            _client = WeatherClient(*_fix_gateway())
        return _client


def request_stations():
    """Ask the gateway for every station with a current METAR and its
    flight category (WXD5).  Returns a WeatherResult.  Never raises; blocks
    up to the timeout."""
    return _shared().request_stations()


def request_nexrad(south, west, north, east):
    """Ask the gateway for the FIS-B NEXRAD blocks in a box (degrees).
    Returns a WeatherResult whose ``station`` is the box as sent.  Never
    raises; blocks up to the timeout."""
    return _shared().request_nexrad(south, west, north, east)
