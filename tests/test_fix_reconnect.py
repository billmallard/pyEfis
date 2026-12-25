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
        # Held by whoever reads a value and sends it -- a reply or a push --
        # until the bytes are on the socket.  Without it a reply formatted
        # with the old value could go out after a push of the new one, and
        # the client would end on the old value (AER-8703).
        self.lock = threading.Lock()
        # Set once the client's Database has finished constructing; nothing
        # is answered before then.  pyavtools' Database starts its client
        # thread before it can take a definition, and a @q answered in that
        # window is dropped for good, so the client never initialises
        # (CIFLAKE1; pinned in test_fix_watchdog).
        self.released = threading.Event()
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
        self.released.wait()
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
                with self.lock:
                    out = self._reply(n, line)
                    if out:
                        try:
                            conn.sendall(out.encode())
                        except OSError:
                            return
        conn.close()

    def release(self):
        self.released.set()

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
        with self.lock:
            self.values[key] = value
            n, conn = self.connections, self.conn
            if key not in self.subscribed[n]:
                return False
            conn.sendall("{0};{1};00000\n".format(key, value).encode())
        return True

    def close(self):
        self.closed = True
        self.released.set()
        self.listener.close()


UPSTREAM_START = REAL_CLIENT.SendThread.start
# Each client's senders in start order, by its send queue.
SENDERS = {}


def held_start(self):
    """Start a connection's sender only once the previous connection's
    sender has stopped.

    After a reset the upstream client leaves the old sender blocked on the
    shared queue and queues @l before it starts the new one.  Which of the
    two takes @l, and which later message the old one takes if the new one
    won, is thread wake order: it differed run to run on CI (AER-8703).
    Holding the start fixes the order to the one where the old sender, the
    queue's only consumer, takes @l and dies sending it.  The pyEfis sender
    has already retired the old one in its constructor, so for it the hold
    returns at once."""
    started = SENDERS.setdefault(id(self.queue), [])
    if started:
        started[-1].join(WAIT_S)
    UPSTREAM_START(self)
    started.append(self)


@pytest.fixture
def make_db(qtbot, monkeypatch):
    """Database factory: ``make_db(patched)`` runs the real client with the
    pyEfis sender (``patched=True``) or the upstream one."""
    monkeypatch.setattr(pyavtools.fix, "client", REAL_CLIENT)
    monkeypatch.setattr(REAL_CLIENT.SendThread, "start", held_start)
    made = []

    def make(patched):
        init = (fix_reconnect.retiring_init(UPSTREAM_INIT) if patched
                else UPSTREAM_INIT)
        monkeypatch.setattr(REAL_CLIENT.SendThread, "__init__", init)
        gw = FakeGateway(KEYS)
        db = Database("127.0.0.1", gw.port)
        db.senders = SENDERS.setdefault(id(db.clientthread.sendqueue), [])
        made.append((gw, db))
        gw.release()
        assert db.wait_for_initialization(WAIT_S), "client never initialised"
        assert wait_for(lambda: gw.push("PITCH", 2.0)), "never subscribed"
        item = db.get_item("PITCH", wait=False)
        assert wait_for(lambda: item.value == 2.0)
        return gw, db

    yield make
    for gw, db in made:
        db.clientthread.getout = True
        gw.close()
        # Release any sender still blocked on the queue (the upstream client
        # leaves one there after a reset) so the non-daemon threads end.
        for _ in db.senders:
            db.clientthread.sendqueue.put("exit")
        db.clientthread.join(WAIT_S)
        for sender in db.senders:
            sender.join(WAIT_S)
        SENDERS.pop(id(db.clientthread.sendqueue), None)
        assert not db.clientthread.is_alive()
        assert not any(s.is_alive() for s in db.senders)


def stall_client(db):
    """Make the client stop reading, as it did while SVS loaded on the
    bench: the next ALT read answer blocks inside the client's own thread
    until the returned event is set.

    The stall wraps the client's frame handler rather than connecting to
    the item's Qt signal: the item lives on the client thread, and
    connecting to it from the test thread failed now and then in PyQt
    ("connect() failed ... unislot()", AER-8703)."""
    gate, blocked = threading.Event(), threading.Event()
    client = db.clientthread
    handle = client.handle_request

    def stall(frame):
        if frame.startswith("@rALT;"):
            client.handle_request = handle
            blocked.set()
            gate.wait(WAIT_S)
        handle(frame)
    client.handle_request = stall
    return gate, blocked


def values_resume(gw, db, value, timeout=WAIT_S):
    """A pushed update reaches the client on a new connection."""
    item = db.get_item("PITCH", wait=False)
    if not wait_for(lambda: gw.connections >= 2 and gw.push("PITCH", value),
                    timeout=timeout):
        return False
    return wait_for(lambda: item.value == value)


def drop_stalled_client(gw, db):
    gate, blocked = stall_client(db)
    db.queue_out(b"@rALT\n")
    assert blocked.wait(5), "client never stalled"
    gw.drop_stalled_client()
    # The display keeps writing (link pings, outputs) while its reader is
    # stuck: these hit the closed socket and kill the old sender.
    # Write until one does: the first write to the closed socket can still
    # succeed (it draws the RST), a later one fails.
    old_sender = db.clientthread.sendthread

    def write():
        db.queue_out(b"@rROLL\n")
        return not old_sender.is_alive()
    assert wait_for(write), "the old sender never died"
    gate.set()


def test_upstream_client_loses_reconnect_after_reset(make_db):
    # The library's defect, pinned: the old sender outlives the reset and
    # takes a message meant for the new connection, dying as it sends it.
    # With the new sender held until the old one is gone (held_start) that
    # message is @l, so nothing is re-defined or re-subscribed and the
    # attitude stops.
    gw, db = make_db(patched=False)
    gw.reset()
    assert wait_for(lambda: gw.connections >= 2 and len(db.senders) >= 2)
    # The new sender started on an empty queue: nothing more will reach
    # the new connection unless the client is answered, so what it has
    # now is final.
    assert db.clientthread.sendqueue.empty()
    assert "@l" not in gw.lines[2]
    assert "PITCH" not in gw.subscribed[2]
    assert not values_resume(gw, db, 3.0, timeout=2.0)


def test_values_resume_after_reset(make_db):
    """LINK-RCN-001: after a reset the new connection re-subscribes every key."""
    gw, db = make_db(patched=True)
    gw.reset()
    assert values_resume(gw, db, 3.0)
    assert gw.lines[2][0] == "@l"
    # PITCH's push only proves PITCH subscribed; the others follow it.
    assert wait_for(lambda: gw.subscribed[2] == set(KEYS)), gw.subscribed[2]


def test_values_resume_after_gateway_drops_a_stalled_client(make_db):
    """LINK-RCN-002: after the gateway drops a stalled client, values resume."""
    # The bench case (AER-8618): the gateway drops a client that stopped
    # reading, with an orderly close, while the display kept writing.
    gw, db = make_db(patched=True)
    drop_stalled_client(gw, db)
    assert values_resume(gw, db, 4.0)
    assert "@l" in gw.lines[2]
    assert wait_for(lambda: gw.subscribed[2] == set(KEYS)), gw.subscribed[2]


def test_upstream_client_loses_reconnect_after_stalled_drop(make_db):
    # The same drop on the upstream client: the stop request left for the
    # dead sender stops the new one before @l.
    gw, db = make_db(patched=False)
    drop_stalled_client(gw, db)
    assert wait_for(lambda: gw.connections >= 2 and len(db.senders) >= 2
                    and not db.senders[-1].is_alive())
    # The new sender has quit with @l still queued behind the stop
    # request, so @l can never reach the new connection.
    assert b"@l\n" in list(db.clientthread.sendqueue.queue)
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
