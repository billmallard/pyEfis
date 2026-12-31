"""QUICK1 (AER-9542, pyEfis#1180): the spike's Qt Quick views follow their
controllers, and the window drains FIX values at the start of its own frame,
one frame request per burst of arrivals."""
import sys
from pathlib import Path

import pytest

pytest.importorskip("PyQt6.QtQuick")

# As the other tool tests: tools/ on the path (tests/tools is a package named
# "tools" too, so "tools.quick1" would resolve to it).
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))

from PyQt6.QtCore import QCoreApplication  # noqa: E402
from PyQt6.QtWidgets import QWidget  # noqa: E402

import pyavtools.fix as fixmod  # noqa: E402
from pyefis import fix_coalesce  # noqa: E402

KEYS = {"HEAD": (0.0, 359.9, 117.0), "COURSE": (0.0, 359.9, 70.0), "CDI": (-1.0, 1.0, -0.3),
        "GSI": (-1.0, 1.0, 0.0), "TRACKM": (0.0, 359.9, 120.0), "GS": (0.0, 999.0, 120.0),
        "NAVSRC": (0.0, 3.0, 2.0), "CDIV": (0.0, 1.0, 1.0), "GSV": (0.0, 1.0, 0.0),
        "TOFROM": (0.0, 2.0, 1.0)}


class _Client:
    def handle_value(self, d):
        pass


@pytest.fixture
def window(qtbot, fix):
    from pyefis.instruments import hsi
    from pyefis.instruments.airspeed import Airspeed
    from quick1 import second
    for key, (lo, hi, val) in KEYS.items():
        fixmod.db.define_item(key, key, "float", lo, hi, "", 50000, "")
        fixmod.db.set_value(key, val)
        it = fixmod.db.get_item(key)
        it.old = it.bad = it.fail = False
    fixmod.db.define_item("IAS", "IAS", "float", 0.0, 500.0, "knots", 50000,
                          "Min,Max,Vs,Vs0,Vno,Vne,Vfe")
    ias = fixmod.db.get_item("IAS")
    fixmod.db.set_value("IAS", 110.0)
    ias.old = ias.bad = ias.fail = False
    host = QWidget()
    qtbot.addWidget(host)
    a = Airspeed(host)
    a.setGeometry(0, 0, 300, 300)
    h = hsi.HSI(host, cdi_enabled=True, gsi_enabled=True)
    h.setGeometry(320, 0, 400, 400)
    qs = second.QuickSecond(host, (760, 420), title="QUICK1-test")
    yield qs, {v.name: v for v in qs.views}, h, a
    qs.view.close()
    fix_coalesce.uninstall()


def test_the_views_follow_the_controllers(window):
    qs, views, h, a = window
    assert sorted(views) == ["Airspeed", "HSI"] and not qs.missing
    fixmod.db.set_value("HEAD", 123.0)
    fixmod.db.set_value("IAS", 100.0)
    qs._frame()
    assert views["HSI"].item.property("heading") == pytest.approx(123.0)
    assert views["Airspeed"].item.property("needle") == pytest.approx((100.0 - 30.0) * 2.5 + 25.0)
    # What to show under a failure is the controller's rule, read, not restated.
    h.setHeadFail(True)
    a.item.fail = True
    qs._frame()
    assert views["HSI"].item.property("hdgFlag") is True
    assert views["HSI"].item.property("headingValid") is False
    assert views["HSI"].item.property("v1") == "XXX"
    assert views["Airspeed"].item.property("failed") is True


def test_one_frame_request_per_burst_and_the_drain_at_the_frame(window):
    qs, views, h, _a = window
    c = fix_coalesce.install(client_class=_Client)
    qs._hook()
    QCoreApplication.processEvents()
    wakes0 = qs.wakes
    head = fixmod.db.get_item("HEAD")
    for v in (130.0, 131.0, 132.0):  # one burst, as the client thread delivers it
        seen = head._value
        head._value = v
        c.mark(head, seen)
    QCoreApplication.processEvents()
    assert qs.wakes == wakes0 + 1
    assert h._heading != pytest.approx(132.0)   # nothing delivered before the frame
    qs._frame()
    assert h._heading == pytest.approx(132.0)
    assert views["HSI"].item.property("heading") == pytest.approx(132.0)
    seen = head._value
    head._value = 140.0
    c.mark(head, seen)
    QCoreApplication.processEvents()
    assert qs.wakes == wakes0 + 2


def test_a_failure_flag_on_a_quiet_bus_asks_for_a_frame(window):
    """Flags reach a controller per message, past the coalescer: with no
    float arriving, a failed HEAD must still bring the window a frame that
    shows the HDG flag."""
    qs, views, h, _a = window
    fix_coalesce.install(client_class=_Client)
    qs._hook()
    QCoreApplication.processEvents()
    wakes0 = qs.wakes
    fixmod.db.get_item("HEAD").fail = True
    QCoreApplication.processEvents()
    assert qs.wakes == wakes0 + 1
    qs._frame()
    assert views["HSI"].item.property("hdgFlag") is True


def test_a_frame_nothing_asked_for_reads_nothing(window):
    qs, views, h, _a = window
    fix_coalesce.install(client_class=_Client)
    qs._hook()
    QCoreApplication.processEvents()
    qs._frame()                       # the hook's own frame
    n = views["HSI"].updates
    h._heading = 200.0                # a change no FIX message announced
    qs._frame()
    assert qs.skipped >= 1 and views["HSI"].updates == n
