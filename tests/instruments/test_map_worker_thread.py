"""MAPWORK1 (billmallard/pyEfis#728): the map's async layer workers.

``QWidget.update()`` is GUI-thread only, and ``MovingMap.update`` also bumps
the layer-image generation. A worker publishes through ``request_frame``
instead, which only sets flags the frame clock reads. Between jobs a worker
blocks on an Event -- no 50 ms polling -- and it ends with the widget.

The workers are driven directly, with the real render/collect/query bodies
swapped for stubs, so no GIS data is needed."""

import threading
import time

import pytest
from PyQt6 import sip
from PyQt6.QtWidgets import QWidget

from pyefis.instruments import map as moving_map
from pyefis.instruments.map.layers.airports import AirportsLayer
from pyefis.instruments.map.layers.flight_category import FlightCategoryLayer
from pyefis.instruments.map.layers.navaids import NavaidsLayer
from pyefis.instruments.map.layers.nexrad import NexradLayer
from pyefis.instruments.map.layers.roads import RoadsLayer
from pyefis.instruments.map.layers.terrain import TerrainLayer

WINDOW_JOB = ("A", 1.0, 2.0, 10.0, 400, 400, 200.0)
SNAP_JOB = ("A", 1.0, 2.0, 10.0)


class _Owner(QWidget):
    """Records every repaint request and the thread it came from."""

    def __init__(self):
        super().__init__()
        self.frames = []
        self.updates = []

    def request_frame(self):
        self.frames.append(threading.current_thread())

    def update(self, *args):
        self.updates.append(threading.current_thread())


def _image(job):
    return ("img-" + job[0], (job[0], "meta"))


def _terrain():
    layer = TerrainLayer()
    layer._render = _image
    layer._job = WINDOW_JOB
    return layer


def _roads():
    layer = RoadsLayer()
    layer._render = _image
    layer._job = WINDOW_JOB
    return layer


def _airports():
    layer = AirportsLayer()
    layer._collect = lambda job: ["airport-" + job[0]]
    layer._job = SNAP_JOB
    return layer


def _navaids():
    layer = NavaidsLayer()
    layer._path = ":memory:"
    layer._query = lambda con, lat0, lon0, range_nm: ["navaid"]
    layer._job = SNAP_JOB
    return layer


def _changed_once():
    calls = []

    def step(state):
        calls.append(1)
        return len(calls) == 1
    return step


def _nexrad():
    layer = NexradLayer()
    layer._step = _changed_once()
    return layer


def _flight_category():
    layer = FlightCategoryLayer()
    layer._step = _changed_once()
    return layer


JOB_LAYERS = [_terrain, _roads, _airports, _navaids]
ALL_LAYERS = JOB_LAYERS + [_nexrad, _flight_category]


def _wait_for(predicate, timeout=2.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return False


def _run(layer, owner):
    layer._owner = owner
    t = threading.Thread(target=layer._worker_loop, name="test-worker",
                         daemon=True)
    layer._worker = t               # so a _post does not start a second
    t.start()
    return t


def _stop(layer, thread):
    stop = getattr(layer, "stop", None)
    if stop is not None:
        stop()
        thread.join(1.0)


@pytest.mark.parametrize("make", ALL_LAYERS, ids=lambda f: f.__name__[1:])
def test_a_worker_never_calls_update_off_the_main_thread(qtbot, make):
    owner = _Owner()
    qtbot.addWidget(owner)
    layer = make()
    t = _run(layer, owner)
    try:
        assert _wait_for(lambda: owner.frames or owner.updates), (
            "the worker never asked for a repaint")
        time.sleep(0.05)
        off_main = [th.name for th in owner.updates
                    if th is not threading.main_thread()]
        assert not off_main, (
            "update() called from worker thread(s) %s" % off_main)
        assert owner.frames and all(
            th is not threading.main_thread() for th in owner.frames)
    finally:
        _stop(layer, t)


class _CountingEvent(threading.Event):
    def __init__(self):
        super().__init__()
        self.timeouts = []

    def wait(self, timeout=None):
        self.timeouts.append(timeout)
        return super().wait(timeout)


@pytest.mark.parametrize("make", JOB_LAYERS, ids=lambda f: f.__name__[1:])
def test_an_idle_job_worker_blocks_on_its_event(qtbot, make):
    owner = _Owner()
    qtbot.addWidget(owner)
    layer = make()
    layer._wake = _CountingEvent()
    t = _run(layer, owner)
    try:
        assert _wait_for(lambda: owner.frames)
        time.sleep(0.3)                 # six polls' worth in the old loop
        assert layer._wake.timeouts == [None], layer._wake.timeouts
        # and a new job wakes it at once
        job = ("B",) + layer._job[1:]
        layer._post(job)
        assert _wait_for(lambda: len(owner.frames) == 2, timeout=0.5)
    finally:
        _stop(layer, t)


@pytest.mark.parametrize("make", ALL_LAYERS, ids=lambda f: f.__name__[1:])
def test_stop_ends_the_worker(qtbot, make):
    owner = _Owner()
    qtbot.addWidget(owner)
    layer = make()
    t = _run(layer, owner)
    assert _wait_for(lambda: owner.frames)
    layer.stop()
    t.join(1.0)
    assert not t.is_alive()


def test_destroying_the_map_ends_its_workers(fix, qtbot):
    m = moving_map.MovingMap(None)
    m.resize(320, 240)
    m.layer_nexrad = True
    m.layer_flight_category = True
    m._build_layers()
    started = []
    for layer in m._layers:
        if layer.id in ("terrain", "roads"):
            layer._render = _image
            layer._post(WINDOW_JOB)
        elif layer.id == "airports":
            layer._collect = lambda job: []
            layer._post(SNAP_JOB)
        elif layer.id == "navaids":
            layer._path = ":memory:"
            layer._query = lambda con, *a: []
            layer._post(SNAP_JOB)
        elif layer.id in ("nexrad", "flight_category"):
            layer._step = lambda state: False
            layer._start_worker()
        else:
            continue
        started.append(layer)
    assert len(started) == 6
    assert _wait_for(lambda: all(lay._worker.is_alive() for lay in started))
    assert _wait_for(lambda: m._frame_dirty)
    sip.delete(m)
    for layer in started:
        layer._worker.join(1.0)
        assert not layer._worker.is_alive(), layer.id


def test_request_frame_invalidates_the_layer_image(fix, qtbot):
    """A worker's publish reaches a paint that is not the frame clock's (a
    grab of a hidden map) as update() from the worker used to."""
    m = moving_map.MovingMap(None)
    qtbot.addWidget(m)
    m.resize(320, 240)
    before = m._layer_image_key()
    threading.Thread(target=m.request_frame).start()
    assert _wait_for(lambda: m._layer_image_key() != before)
    assert m._layer_gen == 0            # update() was never called
