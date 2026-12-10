"""
The FIS-B weather request client (WXD1, AER-6934).

Every test goes over a real TCP socket to a fake gateway that speaks the
netfix @xweather reply forms fix-gateway sends (AER-5936), including the
unended unknown-command error of a gateway from before it.
"""
import gzip
import json
import os
import socket
import threading
import time
import types

import pytest

from pyefis import weather_client as wc


class FakeGateway:
    """A netfix server on 127.0.0.1.  ``answer(line)`` returns the bytes to
    send for one request line, None to stay silent, or "close"."""

    def __init__(self, answer):
        self.answer = answer
        self.lines = []
        self.connections = 0
        self.srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.srv.bind(("127.0.0.1", 0))
        self.srv.listen(4)
        self.port = self.srv.getsockname()[1]
        self._conns = []
        self.clients = []
        self._stop = False
        threading.Thread(target=self._accept, daemon=True).start()

    def _accept(self):
        while not self._stop:
            try:
                conn, _ = self.srv.accept()
            except OSError:
                return
            self.connections += 1
            self._conns.append(conn)
            threading.Thread(target=self._serve, args=(conn,), daemon=True).start()

    def _serve(self, conn):
        buf = b""
        while True:
            try:
                chunk = conn.recv(4096)
            except OSError:
                return
            if not chunk:
                return
            buf += chunk
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                line = line.decode()
                self.lines.append(line)
                out = self.answer(line)
                if out == "close":
                    conn.close()
                    return
                if out is not None:
                    conn.sendall(out)

    def stop(self):
        self._stop = True
        for c in self.clients:
            c.close()
        self.srv.close()
        for c in self._conns:
            try:
                c.close()
            except OSError:
                pass


@pytest.fixture
def gateway():
    made = []

    def make(answer):
        g = FakeGateway(answer)
        made.append(g)
        return g

    yield make
    for g in made:
        g.stop()


def _client(g, timeout=1.0):
    c = wc.WeatherClient("127.0.0.1", g.port, timeout)
    g.clients.append(c)
    return c


# A reply shaped like fix-gateway's station_reply: a TAF's line breaks and a
# ';' inside the text, both carried inside the JSON.
REPLY = {
    "station": "KSBA",
    "now": "2026-11-29T18:00:00Z",
    "products": [
        {
            "kind": "TAF",
            "station": "KSBA",
            "text": "TAF KSBA 291720Z 2918/3018 27008KT P6SM;\n     FM292200 SKC",
            "issued": "2026-11-29T17:20:00Z",
            "valid_from": "2026-11-29T18:00:00Z",
            "old_at": "2026-11-30T18:00:00Z",
            "first_received": "2026-11-29T17:21:04Z",
            "last_received": "2026-11-29T17:51:04Z",
            "state": "stale",
        }
    ],
}


def _current(line):
    """A current gateway's answers, keyed on the station requested."""
    station = line[len("@xweather;"):]
    if station == "KSBA":
        return ("@xweather;KSBA;%s\n" % json.dumps(REPLY, separators=(",", ":"))).encode()
    if station == "KNONE":
        return b'@xweather;KNONE;{"station":"KNONE","now":"2026-11-29T18:00:00Z","products":[]}\n'
    return ("@xweather;%s!003\n" % station).encode()


def test_reply_is_parsed_and_passed_through_unchanged(gateway):
    g = gateway(_current)
    r = _client(g).request("KSBA")
    assert g.lines == ["@xweather;KSBA"]
    assert r.status == wc.OK and r.ok
    assert r.station == "KSBA"
    # The gateway's state and clock reach the caller as sent: nothing aged.
    assert r.reply == REPLY
    assert r.reply["products"][0]["state"] == "stale"


def test_station_is_normalised_before_sending(gateway):
    g = gateway(_current)
    r = _client(g).request(" ksba ")
    assert g.lines == ["@xweather;KSBA"]
    assert r.ok


def test_empty_product_list_is_ok_not_no_store(gateway):
    g = gateway(_current)
    r = _client(g).request("KNONE")
    assert r.status == wc.OK
    assert r.reply["products"] == []


def test_no_store(gateway):
    g = gateway(lambda line: (line + "!005\n").encode())
    r = _client(g).request("KSBA")
    assert r.status == wc.NO_STORE
    assert r.reply is None


def test_unknown_command_with_line_end(gateway):
    # fix-gateway since AER-5936 ends the unknown-command error's line.
    g = gateway(lambda line: (line + "!001\n").encode())
    r = _client(g).request("KSBA")
    assert r.status == wc.UNKNOWN_COMMAND


def test_unknown_command_from_an_older_gateway_does_not_wait(gateway):
    # Before AER-5936 the error went out with no line break.
    g = gateway(lambda line: (line + "!001").encode())
    t0 = time.monotonic()
    r = _client(g, timeout=3.0).request("KSBA")
    assert r.status == wc.UNKNOWN_COMMAND
    assert time.monotonic() - t0 < 1.0


def test_no_store_and_unknown_command_are_distinct(gateway):
    store = _client(gateway(lambda line: (line + "!005\n").encode())).request("KSBA")
    old = _client(gateway(lambda line: (line + "!001").encode())).request("KSBA")
    assert store.status != old.status
    assert {store.status, old.status} == {wc.NO_STORE, wc.UNKNOWN_COMMAND}


def test_gateway_refuses_the_station(gateway):
    g = gateway(_current)
    r = _client(g).request("KSBAXX")
    assert r.status == wc.BAD_STATION


@pytest.mark.parametrize("station", ["", "KSBA;KLAX", "KSBA\n@xkill", "@xkill"])
def test_a_station_that_would_break_the_line_is_never_sent(gateway, station):
    g = gateway(_current)
    r = _client(g).request(station)
    assert r.status == wc.BAD_STATION
    time.sleep(0.05)
    assert g.lines == []


def test_unexpected_error_code_is_a_protocol_error(gateway):
    g = gateway(lambda line: (line + "!002\n").encode())
    assert _client(g).request("KSBA").status == wc.PROTOCOL_ERROR


def test_bad_json_is_a_protocol_error(gateway):
    g = gateway(lambda line: (line + ";{not json\n").encode())
    assert _client(g).request("KSBA").status == wc.PROTOCOL_ERROR


def test_no_gateway_listening():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    r = wc.WeatherClient("127.0.0.1", port, 1.0).request("KSBA")
    assert r.status == wc.NO_GATEWAY


def test_silent_gateway_times_out_and_the_late_answer_is_never_read(gateway):
    calls = []

    def answer(line):
        calls.append(line)
        if len(calls) == 1:
            return None  # first request: no answer within the timeout
        return _current(line)

    g = gateway(answer)
    c = _client(g, timeout=0.3)
    assert c.request("KSBA").status == wc.NO_GATEWAY
    # The next request opens a fresh connection, so nothing owed to the
    # first can arrive on it.
    r = c.request("KSBA")
    assert r.ok and r.reply == REPLY
    assert g.connections == 2


def test_reconnects_after_the_gateway_closes(gateway):
    calls = []

    def answer(line):
        calls.append(line)
        return "close" if len(calls) == 1 else _current(line)

    g = gateway(answer)
    c = _client(g)
    assert c.request("KSBA").status == wc.NO_GATEWAY
    assert c.request("KSBA").ok
    assert g.connections == 2


def test_one_connection_serves_many_requests(gateway):
    g = gateway(_current)
    c = _client(g)
    for _ in range(3):
        assert c.request("KSBA").ok
    assert c.request("KNONE").ok
    assert g.connections == 1


def test_concurrent_requests_each_get_their_own_answer(gateway):
    g = gateway(_current)
    c = _client(g)
    results = {}

    def ask(st):
        results[st] = c.request(st)

    ts = [threading.Thread(target=ask, args=(st,)) for st in ("KSBA", "KNONE") * 3]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert results["KSBA"].reply == REPLY
    assert results["KNONE"].reply["station"] == "KNONE"


def test_a_stalled_radar_request_does_not_hold_up_the_text_page(gateway):
    # BRF12 (pyEfis #793): the weather page, radar and flight categories
    # share one client, so a request must never wait out another's timeout.
    stalled = threading.Event()

    def answer(line):
        if line.startswith("@xnexrad;"):
            stalled.set()
            return None  # the radar request is never answered
        return _current(line)

    g = gateway(answer)
    c = _client(g, timeout=2.0)
    radar = {}
    t = threading.Thread(target=lambda: radar.update(
        r=c.request_nexrad(37, -122.5, 38.5, -120)))
    t.start()
    assert stalled.wait(1.0)
    t0 = time.monotonic()
    r = c.request("KSBA")
    took = time.monotonic() - t0
    assert r.ok and r.reply == REPLY
    assert took < 0.5, "the text page waited %.2f s on the radar" % took
    t.join()
    assert radar["r"].status == wc.NO_GATEWAY
    # The text page's connection is kept; the radar's, which timed out, is
    # not, so its late answer can never be read.
    assert c.request("KSBA").ok
    assert g.connections == 2


def test_a_connection_in_use_when_the_client_closes_is_not_kept(gateway):
    release = threading.Event()

    def answer(line):
        release.wait(2.0)
        return _current(line)

    g = gateway(answer)
    c = _client(g, timeout=3.0)
    out = {}
    t = threading.Thread(target=lambda: out.update(r=c.request("KSBA")))
    t.start()
    while not g.lines:
        time.sleep(0.01)
    c.close()
    release.set()
    t.join()
    assert out["r"].ok
    assert c.request("KSBA").ok
    assert g.connections == 2


def test_shared_module_uses_a_configured_gateway(gateway):
    g = gateway(_current)
    wc.configure("127.0.0.1", g.port, 1.0)
    try:
        r = wc.request("KSBA")
        assert r.ok and r.reply == REPLY
        assert g.lines == ["@xweather;KSBA"]
    finally:
        wc.reset()


def test_shared_module_defaults_to_the_fix_clients_gateway(gateway, monkeypatch):
    # main.py may not import this module (rule R1), so the first request
    # takes the gateway the FIX client was started on.
    import pyavtools.fix

    g = gateway(_current)
    thread = types.SimpleNamespace(host="127.0.0.1", port=g.port)
    monkeypatch.setattr(pyavtools.fix, "db", types.SimpleNamespace(clientthread=thread),
                        raising=False)
    wc.reset()
    try:
        r = wc.request("KSBA")
        assert r.ok and r.reply == REPLY
        assert g.connections == 1
    finally:
        wc.reset()


def test_a_line_that_is_not_this_answer_is_skipped(gateway):
    # A value sentence, or another station's answer, ahead of ours.
    ahead = b"ALT;1000.0;00000\n@xweather;KNONE;{}\n@xweather;KSBAX;{}\n"
    g = gateway(lambda line: ahead + _current(line))
    r = _client(g).request("KSBA")
    assert r.ok and r.reply == REPLY


# --- @xnexrad (WXD3's box request, read by the map's radar layer, WXD4) ---

NEXRAD_GZ = os.path.join(os.path.dirname(__file__), "instruments", "weather",
                         "data", "nexrad_reply_tg30.json.gz")


def _nexrad_reply():
    with gzip.open(NEXRAD_GZ, "rt") as f:
        return json.load(f)


def test_nexrad_box_is_sent_and_a_large_reply_is_parsed(gateway):
    """A real gateway reply (2,274 blocks, about 800 kB on one line) comes
    back whole, the box echoed as sent."""
    reply = _nexrad_reply()
    body = json.dumps(reply, separators=(",", ":"))

    def answer(line):
        box = line[len("@xnexrad;"):]
        return ("@xnexrad;%s;%s\n" % (box, body)).encode()

    g = gateway(answer)
    r = _client(g, timeout=5.0).request_nexrad(37.0, -122.5, 38.5, -120.0)
    assert g.lines == ["@xnexrad;37.0000,-122.5000,38.5000,-120.0000"]
    assert r.status == wc.OK and r.station == "37.0000,-122.5000,38.5000,-120.0000"
    assert r.reply == reply and len(r.reply["blocks"]) == 2274


@pytest.mark.parametrize("answer,status", [
    ("!005\n", wc.NO_STORE),
    ("!003\n", wc.BAD_STATION),
    ("!001\n", wc.UNKNOWN_COMMAND),
    ("!001", wc.UNKNOWN_COMMAND),          # an older gateway, no line end
])
def test_nexrad_errors(gateway, answer, status):
    g = gateway(lambda line: (line + answer).encode())
    r = _client(g, timeout=3.0).request_nexrad(37, -122.5, 38.5, -120)
    assert r.status == status


def test_nexrad_answer_for_another_box_is_not_taken(gateway):
    def answer(line):
        return ('@xnexrad;37.0000,-122.5000,38.5000,-120.00001;{"blocks":[]}\n'
                + line + ';{"blocks":[1]}\n').encode()

    r = _client(gateway(answer)).request_nexrad(37, -122.5, 38.5, -120)
    assert r.reply == {"blocks": [1]}


@pytest.mark.parametrize("box", [(float("nan"), 0, 1, 2), ("a", 0, 1, 2),
                                 (float("inf"), 0, 1, 2)])
def test_a_box_that_is_not_numbers_is_never_sent(gateway, box):
    g = gateway(lambda line: None)
    r = _client(g).request_nexrad(*box)
    assert r.status == wc.BAD_STATION and g.lines == []


def test_weather_and_nexrad_share_one_connection(gateway):
    def answer(line):
        if line.startswith("@xweather;"):
            return _current(line)
        return (line + ';{"blocks":[]}\n').encode()

    g = gateway(answer)
    c = _client(g)
    assert c.request("KSBA").ok
    assert c.request_nexrad(37, -122.5, 38.5, -120).ok
    assert c.request("KSBA").ok
    assert g.connections == 1


# --- @xstations (WXD5's station list, read by WXD6's map marks) -----------
STATIONS_GZ = os.path.join(os.path.dirname(__file__), "instruments", "weather",
                           "data", "stations_reply_tg30.json.gz")


def _stations_reply():
    with gzip.open(STATIONS_GZ, "rt") as f:
        return json.load(f)


def test_stations_is_sent_bare_and_the_real_reply_is_parsed(gateway):
    """The command takes no argument: it goes out as ``@xstations`` with no
    separator (``@xstations;`` would be refused as an argument, !003). The
    tg30 reply comes back whole, all 552 stations."""
    reply = _stations_reply()
    body = json.dumps(reply, separators=(",", ":"))
    g = gateway(lambda line: ("@xstations;%s\n" % body).encode())
    r = _client(g, timeout=5.0).request_stations()
    assert g.lines == ["@xstations"]
    assert r.status == wc.OK and r.station == ""
    assert r.reply == reply and len(r.reply["stations"]) == 552


@pytest.mark.parametrize("answer,status", [
    ("@xstations!005\n", wc.NO_STORE),
    ("@xstations!003\n", wc.BAD_STATION),
    ("@xstations!001\n", wc.UNKNOWN_COMMAND),
    ("@xstations!001", wc.UNKNOWN_COMMAND),   # an older gateway, no line end
])
def test_stations_errors(gateway, answer, status):
    g = gateway(lambda line: answer.encode())
    r = _client(g, timeout=3.0).request_stations()
    assert r.status == status


def test_stations_skips_lines_for_other_commands(gateway):
    """A line for another command, or one that only starts with the same
    letters, is never read as the station list."""
    def answer(line):
        return (b'@xstationsX;{"stations":[0]}\n'
                b'@xweather;KSBA;{"products":[]}\n'
                b'@xstations;{"stations":[]}\n')

    r = _client(gateway(answer)).request_stations()
    assert r.ok and r.reply == {"stations": []}


def test_stations_shares_the_connection(gateway):
    def answer(line):
        if line == "@xstations":
            return b'@xstations;{"stations":[]}\n'
        return (line + ';{"blocks":[]}\n').encode()

    g = gateway(answer)
    c = _client(g)
    assert c.request_stations().ok
    assert c.request_nexrad(37, -122.5, 38.5, -120).ok
    assert c.request_stations().ok
    assert g.connections == 1


def test_module_request_stations_uses_the_shared_client(gateway):
    g = gateway(lambda line: b'@xstations;{"stations":[]}\n')
    wc.configure("127.0.0.1", g.port, 1.0)
    try:
        assert wc.request_stations().ok
    finally:
        wc.reset()


# --- WXNET2 (pyEfis #735): the reply's weather source -----------------------

@pytest.mark.parametrize("reply,source", [
    ({}, "fisb"),                       # a gateway from before WXNET1
    ({"source": None}, "fisb"),
    ({"source": "fisb"}, "fisb"),
    ({"source": "internet"}, "internet"),
    ({"source": "xplane"}, "xplane"),   # unknown: kept as sent
])
def test_reply_source(reply, source):
    assert wc.reply_source(reply) == source
    assert wc.WeatherResult(wc.OK, "KMEM", reply=reply).source == source


def test_a_failed_result_reads_as_fisb():
    assert wc.WeatherResult(wc.NO_GATEWAY, "KMEM").source == "fisb"


@pytest.mark.parametrize("source,tag,name,words", [
    ("fisb", None, "FIS-B", ("NO FIS-B", "uplink")),
    ("internet", "NET", "NET WX", ("NO NET WX", "fetch")),
    ("xplane", "xplane", "xplane", ("NO xplane", "fetch")),
])
def test_what_the_glass_calls_a_source(source, tag, name, words):
    assert wc.source_tag(source) == tag
    assert wc.source_name(source) == name
    assert wc.lost_words(source) == words


@pytest.mark.parametrize("reply,expect", [
    ({}, (False, False, None)),
    ({"fisb": None}, (False, False, None)),
    ({"fisb": {"receiving": True, "last_uplink": "T1"}}, (True, False, "T1")),
    ({"fisb": {"receiving": False, "last_uplink": "T1"}}, (True, True, "T1")),
    ({"source": "fisb", "fisb": {"receiving": False, "last_uplink": None}},
     (True, True, None)),
    # an internet source reads its own report, never ``fisb``
    ({"source": "internet", "fisb": None,
      "internet": {"fetching": True, "last_fetch": "T2"}}, (True, False, "T2")),
    ({"source": "internet", "fisb": {"receiving": False},
      "internet": {"fetching": False, "last_fetch": "T2"}}, (True, True, "T2")),
    ({"source": "internet", "fisb": None}, (False, False, None)),
    # a source this client does not know: reception not available
    ({"source": "xplane", "internet": {"fetching": False}}, (False, False, None)),
])
def test_reception_reads_the_sources_own_report(reply, expect):
    assert wc.reception(reply) == expect
