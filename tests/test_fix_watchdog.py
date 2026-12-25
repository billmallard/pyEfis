# CERT1 (AER-5031): a hung or reset FIX gateway must not leave the last
# attitude and air data on the glass as good.
#
# These tests run the REAL pyavtools Database and ClientThread against a
# fake gateway on a loopback socket.  The fake answers the client's
# start-up handshake (@l, @q, @s, @r) so every item has had one good frame,
# then either goes silent with the socket open (a deadlocked or SIGSTOPped
# fix-gateway) or resets the connection.

import importlib.util
import os
import socket
import threading
import time

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QWidget

import pyavtools.fix
from pyavtools.fix import Database

from pyefis import fix_watchdog


def load_real_client():
    # conftest.py replaces pyavtools.fix.client with tests/mock_db/client
    # for every other test; these need the real socket client.
    path = os.path.join(os.path.dirname(pyavtools.fix.__file__), "client.py")
    spec = importlib.util.spec_from_file_location("_real_fix_client", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


REAL_CLIENT = load_real_client()

PRIMARY_FLIGHT_KEYS = ["PITCH", "ROLL", "ALT", "IAS", "HEAD", "VS", "ALAT"]
# MAPRANGE stands for the keys only pyEfis writes (FAILSTICK1, AER-8142).
OTHER_KEYS = ["OAT", "FUELQ1", "MAPRANGE"]
ALL_KEYS = PRIMARY_FLIGHT_KEYS + OTHER_KEYS

TIMEOUT_S = 1.0
INTERVAL_S = 0.25
# The real-socket tests below run on Qt timers, which a loaded CI runner
# can delay by a second or more (pyEfis#411: a 1.5 s deadline missed with
# the trip landing at 1.3 s of silence).  They prove the behaviour -- it
# trips, never early, and recovers -- under a generous ceiling.  The exact
# timing (trip on the first tick at or after the timeout, once per outage)
# is pinned on an injected clock in test_liveness_ignores_wall_clock_steps.
WAIT_MS = 15000
# How long the no-watchdog test watches a hung gateway for a flag.
NO_WATCHDOG_WATCH_MS = int((TIMEOUT_S + 2 * INTERVAL_S) * 1000) + 500


class FakeGateway:
    """A Net-FIX server holding a fixed value for each key."""

    def __init__(self, keys):
        self.keys = keys
        self.values = {k: 12.5 for k in keys}
        # Each key's flags as a value frame carries them: annunciate, old,
        # bad, fail, secondary fail.  A client write sets them.
        self.flags = {k: "00000" for k in keys}
        self.listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.listener.bind(("127.0.0.1", 0))
        self.listener.listen(1)
        self.port = self.listener.getsockname()[1]
        self.conn = None
        self.running = threading.Event()  # cleared = hung: no reads, no writes
        self.running.set()
        # Set once the client's Database has finished constructing; nothing
        # is answered before then (see gateway_and_db).
        self.released = threading.Event()
        self.closed = False
        self.reads = 0
        self.thread = threading.Thread(target=self._serve, daemon=True)
        self.thread.start()

    def _reply(self, line):
        if line.startswith("@l"):
            return "@l{0};0;{1}\n".format(len(self.keys), ",".join(self.keys))
        key = line[2:].strip()
        if line.startswith("@q"):
            return "@q{0};{0} desc;float;-100000;100000;x;1000;\n".format(key)
        if line.startswith("@s"):
            return "@s{0}\n".format(key)
        if line.startswith("@r"):
            self.reads += 1
            return "@r{0};{1};{2}\n".format(key, self.values[key],
                                             self.flags[key])
        if not line.startswith("@") and line.count(";") == 2:
            # A client write, ID;value;abfs (netfixascii.rst).
            key, value, abfs = line.split(";")
            self.values[key] = value
            self.flags[key] = abfs[0] + "0" + abfs[1:]
        return ""

    def _serve(self):
        try:
            self.conn, _ = self.listener.accept()
        except OSError:
            return
        self.released.wait()
        buff = ""
        while not self.closed:
            self.running.wait()
            if self.closed:
                break
            self.conn.settimeout(0.05)
            try:
                data = self.conn.recv(4096)
            except socket.timeout:
                continue
            except OSError:
                break
            if not data:
                break
            buff += data.decode()
            while "\n" in buff:
                line, buff = buff.split("\n", 1)
                if not self.running.is_set():
                    # Hung mid-buffer: keep the rest for the resume.
                    buff = line + "\n" + buff
                    break
                out = self._reply(line)
                if out:
                    try:
                        self.conn.sendall(out.encode())
                    except OSError:
                        return

    def release(self):
        self.released.set()

    def hang(self):
        self.running.clear()

    def resume(self):
        self.running.set()

    def reset(self):
        """Close the connection with an RST and stop listening."""
        self.closed = True
        self.running.set()
        self.released.set()
        self.listener.close()
        if self.conn is not None:
            self.conn.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER,
                                 b"\x01\x00\x00\x00\x00\x00\x00\x00")
            self.conn.close()

    def close(self):
        if not self.closed:
            self.reset()


@pytest.fixture
def gateway_and_db(qtbot, monkeypatch):
    gw = FakeGateway(ALL_KEYS)
    monkeypatch.setattr(pyavtools.fix, "client", REAL_CLIENT)
    db = Database("127.0.0.1", gw.port)
    # pyavtools' Database starts its client thread before it has finished
    # constructing, and a definition answered in that window is dropped for
    # good (test_database_starts_its_client_before_it_can_take_a_definition).
    # A real gateway is never that quick; the fake, on loopback, sometimes
    # was.  Hold every reply until the constructor has returned.
    gw.release()
    assert isinstance(db.clientthread, REAL_CLIENT.ClientThread)
    assert db.wait_for_initialization(WAIT_MS / 1000), "client never initialised"
    items = [db.get_item(k, wait=False) for k in ALL_KEYS]
    # One good frame per key: the @r answers clear the start-up fail flag.
    qtbot.waitUntil(lambda: not any(i.fail for i in items), timeout=3000)
    yield gw, db
    db.clientthread.getout = True
    gw.close()
    db.clientthread.join(5)
    # The client leaves its sender blocked on the queue when recv() errors
    # out (the RST path); release it or the non-daemon thread hangs exit.
    db.clientthread.sendqueue.put("exit")
    sender = getattr(db.clientthread, "sendthread", None)
    if sender is not None:
        sender.join(5)
    assert not db.clientthread.is_alive()


class RecordingClientThread(REAL_CLIENT.ClientThread):
    """Records, at start(), whether the Database could take a definition."""

    def start(self):
        try:
            self.db._Database__configured_outputs
            self.db_ready_at_start = True
        except AttributeError:
            self.db_ready_at_start = False
        # Never connect: getout before the first connect attempt.
        self.getout = True


def test_database_starts_its_client_before_it_can_take_a_definition(
        monkeypatch):
    # CIFLAKE1 (AER-8289): the reason gateway_and_db holds the fake's replies.
    # pyavtools.fix.Database.__init__ starts the client thread, then assigns
    # __configured_outputs.  A @q answer handled in between makes define_item
    # raise AttributeError, the client logs it at debug level and drops it,
    # the key stays pending and wait_for_initialization never returns True.
    # Unheld, that failed about 1 start in 200 on loopback with no load.  If a
    # pyavtools bump fixes the order this fails, and the hold can go.
    module = type(REAL_CLIENT)("_recording_client")
    module.ClientThread = RecordingClientThread
    monkeypatch.setattr(pyavtools.fix, "client", module)
    db = Database("127.0.0.1", 9)
    assert db.clientthread.db_ready_at_start is False


def test_fake_gateway_answers_nothing_until_released():
    gw = FakeGateway(ALL_KEYS)
    s = socket.create_connection(("127.0.0.1", gw.port), timeout=2)
    try:
        s.sendall(b"@l\n")
        s.settimeout(0.3)
        with pytest.raises(socket.timeout):
            s.recv(4096)
        gw.release()
        s.settimeout(2)
        assert s.recv(4096).startswith(b"@l10;0;PITCH,")
    finally:
        s.close()
        gw.close()


def primary_items(db):
    return [db.get_item(k, wait=False) for k in PRIMARY_FLIGHT_KEYS]


def all_items(db):
    return [db.get_item(k, wait=False) for k in ALL_KEYS]


def make_watchdog(db):
    w = fix_watchdog.FixLinkWatchdog(db, "PITCH", timeout=TIMEOUT_S,
                                     interval=INTERVAL_S)
    w.start()
    return w


def test_without_watchdog_hung_gateway_leaves_data_good(gateway_and_db, qtbot):
    # The defect, pinned against the pinned pyavtools: the client alone
    # never notices a gateway that stops talking with the socket open.
    gw, db = gateway_and_db
    gw.hang()
    qtbot.wait(NO_WATCHDOG_WATCH_MS)
    assert not any(i.fail for i in primary_items(db))


def test_hung_gateway_marks_primary_flight_data_failed(gateway_and_db, qtbot):
    """LINK-TRIP-001, LINK-TRIP-002: a live gateway with steady values does not
    trip; once it hangs with the socket open, every key is marked failed."""
    gw, db = gateway_and_db
    w = make_watchdog(db)
    qtbot.wait(int(3 * INTERVAL_S * 1000))
    assert not w.tripped, "a live gateway must not trip the watchdog"
    assert not any(i.fail for i in all_items(db))

    gw.hang()
    hung_at = time.monotonic()
    qtbot.waitUntil(lambda: all(i.fail for i in primary_items(db)),
                    timeout=WAIT_MS)
    assert time.monotonic() - hung_at >= TIMEOUT_S - INTERVAL_S
    assert all(i.fail for i in all_items(db))
    assert w.tripped
    w.stop()


def test_reset_connection_marks_primary_flight_data_failed(gateway_and_db, qtbot):
    """LINK-TRIP-001: a link that dies with an error marks every key failed."""
    # A link that dies with an error: the client's recv() raises and it
    # drops into its reconnect loop without marking anything failed.
    gw, db = gateway_and_db
    w = make_watchdog(db)
    gw.reset()
    qtbot.waitUntil(lambda: all(i.fail for i in primary_items(db)),
                    timeout=WAIT_MS)
    assert all(i.fail for i in all_items(db))
    assert w.tripped
    w.stop()


def test_next_good_frame_clears_the_failed_state(gateway_and_db, qtbot):
    """LINK-CLR-001: the next frame clears the trip and re-reads every item."""
    gw, db = gateway_and_db
    w = make_watchdog(db)
    gw.hang()
    qtbot.waitUntil(lambda: w.tripped, timeout=WAIT_MS)
    assert all(i.fail for i in all_items(db))

    # Values that never change are not re-sent by a subscription; the
    # recovery re-read is what brings them back.
    gw.resume()
    qtbot.waitUntil(lambda: not any(i.fail for i in all_items(db)),
                    timeout=WAIT_MS)
    assert not w.tripped
    w.stop()


def test_a_key_pyefis_wrote_during_an_outage_recovers_clean(
        gateway_and_db, qtbot, monkeypatch):
    """LINK-CLR-002: a key pyEfis wrote while the link was down recovers clean."""
    # FAILSTICK1 (AER-8142): the map publishes its range while the link is
    # down and every item is marked failed.  Nothing else writes MAPRANGE,
    # so the recovery re-read returns whatever flags that write left.
    monkeypatch.setattr(pyavtools.fix.DB_Item, "output_value",
                        pyavtools.fix.DB_Item.output_value)
    fix_watchdog.use_spec_flag_order()
    gw, db = gateway_and_db
    monkeypatch.setattr(pyavtools.fix, "db", db, raising=False)
    w = make_watchdog(db)
    gw.hang()
    qtbot.waitUntil(lambda: w.tripped, timeout=WAIT_MS)
    rng = db.get_item("MAPRANGE", wait=False)
    assert rng.fail
    rng.value = 20.0
    rng.output_value()  # as the map's live binding does

    gw.resume()
    qtbot.waitUntil(lambda: not w.tripped, timeout=WAIT_MS)
    qtbot.waitUntil(lambda: not any(i.fail for i in all_items(db)),
                    timeout=WAIT_MS)
    assert gw.values["MAPRANGE"] == "20.0"
    assert gw.flags["MAPRANGE"] == "00000"
    w.stop()


def test_item_keys_reads_the_real_database(gateway_and_db):
    # fix_watchdog.item_keys reads pyavtools' private item dict; this
    # fails if a pyavtools bump renames it.
    _gw, db = gateway_and_db
    assert set(fix_watchdog.item_keys(db)) >= set(ALL_KEYS)


class FakeItem:
    def __init__(self):
        self.timestamp = 0


class FakeDB:
    def __init__(self, keys=("PITCH",)):
        self.items = {k: FakeItem() for k in keys}
        self.sent = []
        self.failed = 0

    def get_item(self, key, wait=True):
        return self.items[key]

    def queue_out(self, data):
        self.sent.append(data)

    def mark_all_fail(self):
        self.failed += 1


def test_liveness_ignores_wall_clock_steps(qtbot):
    """LINK-CLK-001, LINK-TRIP-001, LINK-TRIP-002: a timestamp change is a frame,
    silence is timed on the monotonic clock, one trip per outage, a ping per check."""
    # The item timestamp is wall-clock (a GPS time set can step it back);
    # the watchdog only asks whether it changed, timed on its own clock.
    now = [100.0]
    db = FakeDB()
    w = fix_watchdog.FixLinkWatchdog(db, "PITCH", timeout=2.0, interval=0.5,
                                     clock=lambda: now[0])
    item = db.items["PITCH"]
    for t in (100.5, 101.0, 101.5):
        now[0] = t
        item.timestamp -= 3600  # a frame stamped an hour EARLIER still counts
        w.poll()
    assert db.failed == 0
    now[0] = 103.4
    w.poll()
    assert db.failed == 0
    now[0] = 103.6
    w.poll()
    assert db.failed == 1
    now[0] = 110.0
    w.poll()
    assert db.failed == 1, "mark_all_fail once per outage, not per tick"
    assert db.sent.count(b"@rPITCH\n") == 6


def test_start_picks_first_present_key_and_honours_config(qtbot):
    """LINK-CFG-001, LINK-CFG-002, LINK-CFG-003: FixLinkTimeout and FixLinkPingKey."""
    db = FakeDB(keys=("ALT",))
    w = fix_watchdog.start(db, {"FixLinkTimeout": 3})
    assert w.ping_key == "ALT" and w.timeout == 3.0
    w.stop()
    assert fix_watchdog.start(db, {"FixLinkTimeout": 0}) is None
    assert fix_watchdog.start(FakeDB(keys=("OAT",)), {}) is None
    w = fix_watchdog.start(FakeDB(keys=("OAT",)), {"FixLinkPingKey": "OAT"})
    assert w.ping_key == "OAT" and w.timeout == fix_watchdog.DEFAULT_TIMEOUT_S
    w.stop()


def test_default_timeout_and_check_interval(qtbot):
    """LINK-CFG-001, LINK-CFG-003: 2.0 s by default, checked every 0.5 s or
    every half timeout; the first default ping key present is used."""
    w = fix_watchdog.start(FakeDB(keys=("IAS", "ROLL")), {})
    assert w.ping_key == "ROLL"
    assert w.timeout == 2.0 and w.interval == 0.5
    assert w._timer.interval() == 500
    w.stop()
    w = fix_watchdog.start(FakeDB(), {"FixLinkTimeout": 0.6})
    assert w.interval == pytest.approx(0.3)
    w.stop()


# AER-5983: when the watchdog is not running, a hung gateway would leave
# the last values on the glass as good.  The display keeps running, but
# each of the three ways the watchdog can be off puts a cue on the glass.

OFF_PATHS = [
    pytest.param(FakeDB(), {"FixLinkTimeout": "2s"},
                 fix_watchdog.OFF_START_FAILED, id="start-raises"),
    pytest.param(FakeDB(), {"FixLinkTimeout": 0},
                 fix_watchdog.OFF_DISABLED, id="timeout-zero"),
    pytest.param(FakeDB(keys=("OAT",)), {},
                 fix_watchdog.OFF_NO_PING_KEY, id="no-ping-key"),
]


@pytest.fixture
def window(qtbot, monkeypatch):
    monkeypatch.setattr(fix_watchdog, "off_reason", None)
    w = QWidget()
    w.setStyleSheet("background: black")
    w.resize(800, 480)
    qtbot.addWidget(w)
    w.show()
    return w


def amber_pixels(window, rect):
    img = window.grab(rect).toImage()
    amber = fix_watchdog.OFF_CUE_COLOR
    n = 0
    for y in range(img.height()):
        for x in range(img.width()):
            c = img.pixelColor(x, y)
            if (abs(c.red() - amber.red()) < 40 and abs(c.green() - amber.green()) < 40
                    and c.blue() < 60):
                n += 1
    return n


@pytest.mark.parametrize("db,config,reason", OFF_PATHS)
def test_watchdog_off_is_shown_on_the_glass(window, db, config, reason):
    """LINK-CUE-001: each way the watchdog can be off records why and puts
    the cue on the glass."""
    assert fix_watchdog.start(db, config) is None
    assert fix_watchdog.off_reason == reason
    cue = fix_watchdog.show_off_cue(window, fix_watchdog.off_reason)
    assert cue is not None and cue.isVisible()
    assert window.rect().contains(cue.geometry())
    # Painted, not merely shown: the amber text reaches the window.  Inset
    # past the border, so a cue drawn as an empty box fails.
    assert amber_pixels(window, cue.geometry().adjusted(5, 5, -5, -5)) > 100


def test_running_watchdog_shows_no_cue(window):
    """LINK-CUE-002: a running watchdog shows no cue."""
    w = fix_watchdog.start(FakeDB(), {})
    assert w is not None and fix_watchdog.off_reason is None
    assert fix_watchdog.show_off_cue(window, fix_watchdog.off_reason) is None
    assert window.findChildren(fix_watchdog.LinkMonitorOffCue) == []
    w.stop()


def test_off_cue_clears_the_demo_strip_and_follows_resize(window):
    """LINK-CUE-001: the cue sits below the DEMO strip, refits and passes touch."""
    cue = fix_watchdog.show_off_cue(window, fix_watchdog.OFF_DISABLED)
    demo_h = max(18, int(window.height() * 0.035))
    assert cue.geometry().top() > demo_h
    window.resize(1024, 600)
    assert cue.geometry().center().x() in (511, 512)
    assert cue.geometry().top() > max(18, int(600 * 0.035))
    # Touch goes through to the instrument underneath.
    assert cue.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
