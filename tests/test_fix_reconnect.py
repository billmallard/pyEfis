# AER-8672: after the gateway drops pyEfis, the reconnected link must carry
# subscriptions again, so values resume without a restart.
#
# These tests run the REAL pyavtools Database and ClientThread against a
# fake gateway on a loopback socket that accepts one connection after
# another.  Values resuming is checked with a PUSHED update, which the fake
# only sends to a connection that subscribed to the key: a one-off read
# would pass without a subscription.

import importlib.util
import os
import socket
import threading
import time

import pytest
from PyQt6.QtCore import Qt

import pyavtools.fix
from pyavtools.fix import Database

from pyefis import fix_reconnect


def load_real_client():
    # conftest.py replaces pyavtools.fix.client with tests/mock_db/client
    # for every other test; these need the real socket client, in a copy of
    # their own so patching it touches nothing else.
    path = os.path.join(os.path.dirname(pyavtools.fix.__file__), "client.py")
    spec = importlib.util.spec_from_file_location("_reconnect_fix_client", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


REAL_CLIENT = load_real_client()
UPSTREAM_INIT = REAL_CLIENT.SendThread.__init__

KEYS = ["PITCH", "ROLL", "ALT"]
WAIT_S = 10.0


def wait_for(cond, timeout=WAIT_S):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.02)
    return cond()


class FakeGateway:
    """A Net-FIX server that accepts one connection after another and
    remembers what each one subscribed to."""

    def __init__(self, keys):
        self.keys = keys
        self.values = {k: 1.0 for k in keys}
        self.listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.listener.bind(("127.0.0.1", 0))
        self.listener.listen(1)
        self.port = self.listener.getsockname()[1]
        self.connections = 0
        self.lines = {}          # connection number -> lines received
        self.subscribed = {}     # connection number -> keys
        self.conn = None
        self.lock = threading.Lock()
        self._drop = None
        self.closed = False
        threading.Thread(target=self._accept, daemon=True).start()

    def _accept(self):
        while not self.closed:
            try:
                conn, _ = self.listener.accept()
            except OSError:
                return
            with self.lock:
                self.connections += 1
                n = self.connections
                self.lines[n] = []
                self.subscribed[n] = set()
                self.conn = conn
            self._serve(conn, n)

    def _reply(self, n, line):
        if line.startswith("@l"):
            return "@l{0};0;{1}\n".format(len(self.keys), ",".join(self.keys))
        key = line[2:].strip()
        if line.startswith("@q"):
            return "@q{0};{0} desc;float;-100000;100000;x;1000;\n".format(key)
        if line.startswith("@s"):
            self.subscribed[n].add(key)
            return "@s{0}\n".format(key)
        if line.startswith("@r"):
            return "@r{0};{1};00000\n".format(key, self.values[key])
        return ""

    def _serve(self, conn, n):
        conn.settimeout(0.05)
        buff = ""
        while not self.closed:
            drop, self._drop = self._drop, None
            if drop is not None:
                drop(conn)
                return
            try:
                data = conn.recv(4096)
            except socket.timeout:
                continue
            except OSError:
                break
            if not data:
                break
            buff += data.decode()
            while "\n" in buff:
                line, buff = buff.split("\n", 1)
                self.lines[n].append(line)
                out = self._reply(n, line)
                if out:
                    try:
                        conn.sendall(out.encode())
                    except OSError:
                        return
        conn.close()

    def _do_drop(self, how):
        done = threading.Event()

        def drop(conn):
            how(conn)
            done.set()
        self._drop = drop
        assert done.wait(5), "gateway never dropped the client"

    def reset(self):
        """Drop the client with an RST."""
        def how(conn):
            conn.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER,
                            b"\x01\x00\x00\x00\x00\x00\x00\x00")
            conn.close()
        self._do_drop(how)

    def drop_stalled_client(self):
        """Drop the client as fix-gateway's netfix does when its send queue
        fills: shutdown(SHUT_RDWR), then the receive thread closes."""
        def how(conn):
            conn.shutdown(socket.SHUT_RDWR)
            time.sleep(0.2)
            conn.close()
        self._do_drop(how)

    def push(self, key, value):
        """Send a value update to the current connection if it subscribed."""
        self.values[key] = value
        with self.lock:
            n, conn = self.connections, self.conn
            if key not in self.subscribed[n]:
                return False
        conn.sendall("{0};{1};00000\n".format(key, value).encode())
        return True

    def close(self):
        self.closed = True
        self.listener.close()


@pytest.fixture
def make_db(qtbot, monkeypatch):
    """Database factory: ``make_db(patched)`` runs the real client with the
    pyEfis sender (``patched=True``) or the upstream one."""
    monkeypatch.setattr(pyavtools.fix, "client", REAL_CLIENT)
    made = []

    def make(patched):
        init = (fix_reconnect.retiring_init(UPSTREAM_INIT) if patched
                else UPSTREAM_INIT)
        monkeypatch.setattr(REAL_CLIENT.SendThread, "__init__", init)
        gw = FakeGateway(KEYS)
        db = Database("127.0.0.1", gw.port)
        made.append((gw, db))
        assert db.wait_for_initialization(5), "client never initialised"
        assert wait_for(lambda: gw.push("PITCH", 2.0)), "never subscribed"
        item = db.get_item("PITCH", wait=False)
        assert wait_for(lambda: item.value == 2.0)
        return gw, db

    yield make
    for gw, db in made:
        db.clientthread.getout = True
        gw.close()
        db.clientthread.join(5)
        # Release any sender still blocked on the queue (the upstream client
        # leaves one there after a reset) so the non-daemon threads end.
        for _ in range(4):
            db.clientthread.sendqueue.put("exit")
        assert not db.clientthread.is_alive()


def stall_client(db):
    """Make the client stop reading, as it did while SVS loaded on the
    bench: the next value frame blocks inside the client's own thread until
    the returned event is set."""
    gate, blocked = threading.Event(), threading.Event()
    item = db.get_item("ALT", wait=False)

    def stall(_value):
        if threading.current_thread() is db.clientthread:
            item.valueChanged[float].disconnect(stall)
            blocked.set()
            gate.wait(10)
    item.valueChanged[float].connect(stall, Qt.ConnectionType.DirectConnection)
    return gate, blocked


def values_resume(gw, db, value, timeout=WAIT_S):
    """A pushed update reaches the client on a new connection."""
    item = db.get_item("PITCH", wait=False)
    if not wait_for(lambda: gw.connections >= 2 and gw.push("PITCH", value),
                    timeout=timeout):
        return False
    return wait_for(lambda: item.value == value, timeout=2.0)


def drop_stalled_client(gw, db):
    gate, blocked = stall_client(db)
    gw.values["ALT"] = 7.0
    db.queue_out(b"@rALT\n")
    assert blocked.wait(5), "client never stalled"
    gw.drop_stalled_client()
    # The display keeps writing (link pings, outputs) while its reader is
    # stuck: these hit the closed socket and kill the old sender.
    old_sender = db.clientthread.sendthread
    for _ in range(5):
        db.queue_out(b"@rROLL\n")
        time.sleep(0.05)
    assert wait_for(lambda: not old_sender.is_alive(), timeout=5)
    gate.set()


def test_upstream_client_loses_reconnect_after_reset(make_db):
    # The library's defect, pinned: the old sender takes the first message
    # meant for the new connection and dies sending it.  Which one depends
    # on thread wake order: @l (nothing is re-subscribed) or the first @q
    # (PITCH is never re-defined, so never re-subscribed).  Either way the
    # attitude stops.
    gw, db = make_db(patched=False)
    gw.reset()
    assert wait_for(lambda: gw.connections >= 2)
    time.sleep(1.0)
    assert "PITCH" not in gw.subscribed[2]
    assert not values_resume(gw, db, 3.0, timeout=2.0)


def test_values_resume_after_reset(make_db):
    gw, db = make_db(patched=True)
    gw.reset()
    assert values_resume(gw, db, 3.0)
    assert gw.lines[2][0] == "@l"
    assert gw.subscribed[2] == set(KEYS)


def test_values_resume_after_gateway_drops_a_stalled_client(make_db):
    # The bench case (AER-8618): the gateway drops a client that stopped
    # reading, with an orderly close, while the display kept writing.
    gw, db = make_db(patched=True)
    drop_stalled_client(gw, db)
    assert values_resume(gw, db, 4.0)
    assert "@l" in gw.lines[2]
    assert gw.subscribed[2] == set(KEYS)


def test_upstream_client_loses_reconnect_after_stalled_drop(make_db):
    # The same drop on the upstream client: the stop request left for the
    # dead sender stops the new one before @l.
    gw, db = make_db(patched=False)
    drop_stalled_client(gw, db)
    assert wait_for(lambda: gw.connections >= 2)
    time.sleep(1.0)
    assert "@l" not in gw.lines[2]
    assert not values_resume(gw, db, 4.0, timeout=2.0)


def test_install_patches_once_and_skips_the_mock():
    module = load_real_client()
    upstream = module.SendThread.__init__
    fix_reconnect.install(module)
    patched = module.SendThread.__init__
    assert patched is not upstream
    fix_reconnect.install(module)
    assert module.SendThread.__init__ is patched

    class NotAThread:
        pass
    module.SendThread = NotAThread
    fix_reconnect.install(module)
    assert "__init__" not in vars(NotAThread)
