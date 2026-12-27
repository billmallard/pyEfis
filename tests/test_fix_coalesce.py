"""FIXCOAL1 (pyEfis#995): float values from the FIX client reach the widgets
once per frame, the latest one; flags, events and pyEfis's own writes do not
wait."""
import importlib.util
import os
import threading
import time
from unittest import mock

import pytest
from PyQt6.QtCore import QCoreApplication

import pyavtools.fix
from pyavtools.fix import DB_Item

from pyefis import fix_coalesce


def _load_real_client():
    # conftest.py replaces pyavtools.fix.client with tests/mock_db/client;
    # these tests need the real client's handle_value, in a copy of their own
    # so patching it touches nothing else.
    path = os.path.join(os.path.dirname(pyavtools.fix.__file__), "client.py")
    spec = importlib.util.spec_from_file_location("_coalesce_fix_client", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


REAL_CLIENT = _load_real_client()
ClientThread = REAL_CLIENT.ClientThread
UPSTREAM_HANDLE_VALUE = ClientThread.handle_value


@pytest.fixture(autouse=True)
def _library_log():
    """pyavtools sets its module logs only when a Database is built."""
    with mock.patch.object(pyavtools.fix, "log", create=True), \
            mock.patch.object(REAL_CLIENT, "log", create=True):
        yield


@pytest.fixture
def coal(qapp):
    c = fix_coalesce.install(client_class=ClientThread)
    yield c
    fix_coalesce.uninstall()


def _item(key="IAS", dtype="float", lo=0.0, hi=500.0):
    item = DB_Item(key, dtype)
    item.min = lo
    item.max = hi
    item.output = False
    item.block_output = False
    return item


class _Client:
    """The FIX client thread's message handler over a set of items."""

    def __init__(self, *items):
        self.client = ClientThread.__new__(ClientThread)
        self.items = {i.key: i for i in items}
        self.client.db = mock.Mock()
        self.client.db.get_item.side_effect = (
            lambda key, wait=True: self.items[key])

    def feed(self, *sentences):
        """Hand *sentences* to the client on a thread of its own."""
        raised = []

        def run():
            try:
                for s in sentences:
                    self.client.handle_value(s)
            except Exception as e:
                raised.append(e)
        t = threading.Thread(target=run)
        t.start()
        t.join()
        if raised:
            raise raised[0]


def _settle():
    for _ in range(5):
        QCoreApplication.processEvents()


class _Slot:
    def __init__(self, signal):
        self.got = []
        signal.connect(self.got.append)


def test_float_change_waits_for_the_drain_and_arrives_once(coal, monkeypatch):
    monkeypatch.setattr(fix_coalesce, "FALLBACK_MS", 60000)
    coal.drain()  # a frame has just drained: the next one is a frame away
    item = _item()
    slot = _Slot(item.valueChanged[float])
    _Client(item).feed("IAS;100.0;0000", "IAS;101.0;0000", "IAS;102.0;0000")
    _settle()
    assert slot.got == []
    # The value itself is there at once, for readers of item.value.
    assert item.value == 102.0
    fix_coalesce.drain()
    assert slot.got == [102.0]
    fix_coalesce.drain()
    assert slot.got == [102.0]


def test_change_and_change_back_in_one_frame_emits_nothing(coal):
    item = _item()
    item.value = 50.0
    slot = _Slot(item.valueChanged[float])
    _Client(item).feed("IAS;60.0;0000", "IAS;50.0;0000")
    fix_coalesce.drain()
    assert slot.got == []


def test_every_message_still_reaches_valuewrite(coal):
    item = _item()
    writes = _Slot(item.valueWrite[float])
    _Client(item).feed("IAS;1.0;0000", "IAS;2.0;0000", "IAS;2.0;0000")
    _settle()
    assert writes.got == [1.0, 2.0, 2.0]


@pytest.mark.parametrize("dtype,sentences,values", [
    ("bool", ("BTN;True;0000", "BTN;False;0000"), [True, False]),
    ("int", ("BTN;1;0000", "BTN;2;0000"), [1, 2]),
    ("str", ("BTN;A;0000", "BTN;B;0000"), ["A", "B"]),
])
def test_events_are_not_coalesced(coal, dtype, sentences, values):
    """A press and a release in one frame must both arrive."""
    item = _item("BTN", dtype)
    slot = _Slot(item.valueChanged[item.dtype])
    _Client(item).feed(*sentences)
    _settle()
    assert slot.got == values


def test_flags_are_not_held(coal):
    item = _item()
    fails = _Slot(item.failChanged)
    olds = _Slot(item.oldChanged)
    _Client(item).feed("IAS;10.0;0100")
    _settle()
    assert fails.got == [False]
    assert olds.got == [True]


def test_pyefis_writes_are_untouched(coal):
    """A knob or a menu writes through DB_Item.value, which stays the
    library's (and the write audit's), and its slots run at once."""
    assert DB_Item.value is pyavtools.fix.DB_Item.value
    item = _item()
    slot = _Slot(item.valueChanged[float])
    item.value = 7.0
    assert slot.got == [7.0]


def test_aux_data_goes_straight_through(coal):
    item = _item()
    item.init_aux("Min,Max")
    aux = _Slot(item.auxChanged)
    _Client(item).feed("IAS.Min;40.0")
    _settle()
    assert len(aux.got) == 1


def test_fallback_drains_with_no_clock(coal, qtbot):
    item = _item()
    slot = _Slot(item.valueChanged[float])
    t0 = time.monotonic()
    _Client(item).feed("IAS;3.0;0000")
    qtbot.waitUntil(lambda: slot.got == [3.0], timeout=1000)
    # One frame, plus the scheduler's slack.
    assert time.monotonic() - t0 < 0.25


def test_fallback_keeps_one_frame_from_the_last_drain(coal):
    """A steady feed drains every FALLBACK_MS, not FALLBACK_MS after the
    first value following a drain; after a quiet spell, at once."""
    coal._fallback()
    assert 0 < coal._until_due() <= fix_coalesce.FALLBACK_MS
    time.sleep(fix_coalesce.FALLBACK_MS * 1.5 / 1000.0)
    assert coal._until_due() == 0
    item = _item()
    slot = _Slot(item.valueChanged[float])
    _Client(item).feed("IAS;8.0;0000")
    _settle()
    assert slot.got == [8.0]


def test_fallback_leaves_a_ticking_clock_to_drain(coal, qtbot):
    item = _item()
    slot = _Slot(item.valueChanged[float])
    fix_coalesce.drain()  # a clock just ticked
    _Client(item).feed("IAS;4.0;0000")
    qtbot.wait(fix_coalesce.FALLBACK_MS * 2)
    assert slot.got == []
    # The clock stops: the fallback takes over.
    qtbot.waitUntil(lambda: slot.got == [4.0], timeout=1000)


def test_off_until_installed(qapp):
    assert fix_coalesce.coalescer is None
    item = _item()
    slot = _Slot(item.valueChanged[float])
    _Client(item).feed("IAS;5.0;0000")
    _settle()
    assert slot.got == [5.0]


def test_uninstall_restores_the_library_and_drains(qapp):
    cls = ClientThread
    fix_coalesce.install(client_class=cls)
    assert cls.handle_value is not UPSTREAM_HANDLE_VALUE
    item = _item()
    slot = _Slot(item.valueChanged[float])
    _Client(item).feed("IAS;6.0;0000")
    fix_coalesce.uninstall()
    assert cls.handle_value is UPSTREAM_HANDLE_VALUE
    assert slot.got == [6.0]


def test_install_never_raises(qapp, caplog):
    with mock.patch.object(fix_coalesce, "Coalescer",
                           side_effect=RuntimeError("no")):
        assert fix_coalesce.install(client_class=ClientThread) is None
    assert fix_coalesce.coalescer is None
    assert ClientThread.handle_value is UPSTREAM_HANDLE_VALUE
    assert "failed to start" in caplog.text


SENTENCES = [
    "IAS;12.5;0000", "IAS;3;0000", "IAS;-4;0000", "IAS;9999.0;0000",
    "IAS;-9999;0000", "IAS;nonsense;0000", "IAS;inf;0000", "IAS;nan;0000",
    "IAS;1.0;0000", "IAS;55.0;1111", "IAS;55.0;0010", "IAS;56.0;01",
    "IAS;57.0", "IAS;58.0;", "IAS;1.0;0001",
]


@pytest.mark.parametrize("sentence", SENTENCES)
@pytest.mark.parametrize("output", [False, True])
def test_handle_value_matches_upstream(qapp, sentence, output):
    """Coalesced, a float item ends every message as the library leaves it,
    and its slots see the same last value; only when differs."""
    def run(coalesce):
        item = _item(lo=-100.0, hi=1000.0)
        item._value = 1.0
        item.fail = True
        item.output = output
        item.output_value = mock.Mock()
        changed = _Slot(item.valueChanged[float])
        writes = _Slot(item.valueWrite[float])
        flags = [_Slot(getattr(item, n + "Changed"))
                 for n in ("annunciate", "old", "bad", "fail")]
        before = item.timestamp
        time.sleep(0.001)
        if coalesce:
            fix_coalesce.install(client_class=ClientThread)
        try:
            _Client(item).feed(sentence)
            _settle()
            fix_coalesce.drain()
        finally:
            fix_coalesce.uninstall()
        _settle()
        return (str(item._value), item.timestamp > before,
                item.annunciate, item.old, item.bad, item.fail,
                item.block_output, item.output_value.call_count,
                [str(v) for v in writes.got], [str(v) for v in changed.got],
                [f.got for f in flags])

    assert run(True) == run(False)


def test_a_drained_slot_can_ask_when_its_value_arrived(coal, monkeypatch):
    """pyEfis #1049: the position slots date a fix by its arrival, not by
    the drain that delivers it up to a frame later."""
    monkeypatch.setattr(fix_coalesce, "FALLBACK_MS", 60000)
    coal.drain()
    lat, lon = _item("LAT", lo=-90.0, hi=90.0), _item("LONG", lo=-180.0, hi=180.0)
    seen = {}
    lat.valueChanged[float].connect(
        lambda v: seen.setdefault("LAT", fix_coalesce.value_time()))
    lon.valueChanged[float].connect(
        lambda v: seen.setdefault("LONG", fix_coalesce.value_time()))
    assert fix_coalesce.value_time() is None
    t0 = time.monotonic()
    _Client(lat, lon).feed("LAT;34.4;0000", "LONG;-119.8;0000")
    t1 = time.monotonic()
    time.sleep(0.02)
    fix_coalesce.drain()
    assert t0 <= seen["LAT"] <= seen["LONG"] <= t1
    # Only inside the slot the drain is calling.
    assert fix_coalesce.value_time() is None


def test_value_time_is_the_latest_arrival(coal, monkeypatch):
    monkeypatch.setattr(fix_coalesce, "FALLBACK_MS", 60000)
    coal.drain()
    item = _item("LAT", lo=-90.0, hi=90.0)
    seen = []
    item.valueChanged[float].connect(
        lambda v: seen.append(fix_coalesce.value_time()))
    _Client(item).feed("LAT;34.4;0000")
    time.sleep(0.02)
    t_mid = time.monotonic()
    _Client(item).feed("LAT;34.5;0000")
    fix_coalesce.drain()
    assert len(seen) == 1 and seen[0] >= t_mid


def test_value_time_is_none_with_coalescing_off(qapp):
    assert fix_coalesce.coalescer is None
    assert fix_coalesce.value_time() is None


def test_frame_tick_drains_before_it_samples(qapp):
    from pyefis.instruments.ai import ai_widget
    order = []
    ai = mock.Mock()
    ai.isVisible.return_value = True
    ai._frame_step.side_effect = lambda: order.append("step")
    with mock.patch.object(fix_coalesce, "drain",
                           side_effect=lambda: order.append("drain")), \
            mock.patch.object(ai_widget.flush_pacer, "for_widget",
                              return_value=None):
        ai_widget.AI._frame_tick(ai)
    assert order == ["drain", "step"]
