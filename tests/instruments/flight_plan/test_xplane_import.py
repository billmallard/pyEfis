#  SPDX-License-Identifier: GPL-2.0-or-later
"""FPLX6 (AER-8025): an edit made in X-Plane's flight plan, put on the XFPL
block by fix-gateway's crossfill, taken into the route by the one display
configured as the importer.

fix-gateway writes each en-route entry ``XF<n>ID/TYPE/VIA/LAT/LON``, the
procedure names, ``XFCYC``, ``XFCOUNT`` and ``XFBASE`` (the ``FPLSEQ`` the
edit was made against), then ``XFSEQ`` last. The importer commits the plan as
any edit and answers ``XFACK = XFSEQ``, or writes ``XFAMSG`` and answers
``XFACK = -XFSEQ`` (fix-gateway ``doc/flightplan_keys.md``, "X-Plane's plan,
for the importer"). The gateway is played by hand here.
"""

import pytest

from pyefis.flightplan import fixbridge
from pyefis.flightplan import xp_import
from tests.flightplan import test_route_string as rs_tests
from tests.flightplan import test_xp_import as xi_tests
from tests.instruments.flight_plan import test_flight_plan as base
from tests.instruments.flight_plan import test_refused_commit as refused
from tests.instruments.flight_plan import test_route_entry as entry


@pytest.fixture(scope="module")
def packs(tmp_path_factory):
    return rs_tests._build_all(tmp_path_factory.mktemp("fplx6_packs"))


def _define_xfpl_keys(fix):
    for key, dtype, blank in fixbridge.xfpl_key_specs():
        base._define(fix, key, dtype, blank)


def _value(fix, key):
    return fix.db.get_item(key).value


def _offer(fix, entries, header=(), base_seq=None):
    """What fix-gateway's crossfill writes for one edit in X-Plane, in its
    order: the entries, the header, XFCYC, XFCOUNT, XFBASE, then XFSEQ."""
    for n, e in enumerate(entries, start=1):
        fix.db.set_value(f"XF{n}ID", e.id)
        fix.db.set_value(f"XF{n}TYPE", e.type)
        fix.db.set_value(f"XF{n}VIA", e.via)
        fix.db.set_value(f"XF{n}LAT", e.lat)
        fix.db.set_value(f"XF{n}LON", e.lon)
    names = dict(header)
    for name, key in fixbridge.XF_HEADER:
        fix.db.set_value(key, names.get(name, ""))
    fix.db.set_value("XFCYC", "2611")
    fix.db.set_value("XFCOUNT", len(entries))
    fix.db.set_value("XFBASE", int(_value(fix, "FPLSEQ")) if base_seq is None else base_seq)
    seq = max(int(_value(fix, "XFSEQ")), abs(int(_value(fix, "XFACK")))) + 1
    fix.db.set_value("XFSEQ", seq)
    return seq


KPMD = [xi_tests.entry(i, v) for i, v in xi_tests.KPMD_ROUTE]
MISSING = [xi_tests.entry("KSBA"), xi_tests.entry("ZZZZZ", at=(34.5, -120.0)),
           xi_tests.entry("KSMX")]


@pytest.fixture
def page(fix, qtbot, packs, tmp_path):
    """A page flying refused._flown(), on a gateway with the XFPL block,
    with the route-string packs, configured as the importer."""
    refused._bus(fix)
    _define_xfpl_keys(fix)
    refused._other_display(fix).publish(refused._flown())
    refused._accept(fix)
    w = entry._with_packs(refused._widget(qtbot), packs, tmp_path)
    w.xplane_import = True
    yield w
    w._ensure_airway_graph().close()


# ---------------------------------------------------------------------------
# the bridge
# ---------------------------------------------------------------------------
def test_bridge_without_the_block_stays_available(fix):
    """A gateway from before FPLX6: nothing waits, and answering writes nothing."""
    base._define_all_fp1_keys(fix)
    bridge = fixbridge.FixBridge(fix)
    assert bridge.available is True and bridge.xfpl is False
    assert bridge.read_xfpl() is None
    bridge.answer_xfpl(3)  # must not raise


def test_bridge_reads_the_block_and_answers_it(fix):
    base._define_all_fp1_keys(fix)
    _define_xfpl_keys(fix)
    bridge = fixbridge.FixBridge(fix)
    assert bridge.read_xfpl() is None  # XFSEQ 0: nothing since start
    seq = _offer(fix, KPMD[:3], [("SID", "FLOUT5"), ("SIDTRANS", "RZS")])
    got = bridge.read_xfpl()
    assert got.seq == seq and got.base == 0 and got.cycle == "2611"
    assert got.entries == tuple(KPMD[:3])
    assert got.header == (("SID", "FLOUT5"), ("SIDTRANS", "RZS"))
    bridge.answer_xfpl(seq)
    assert (_value(fix, "XFACK"), _value(fix, "XFAMSG")) == (seq, "")
    assert bridge.read_xfpl() is None
    seq = _offer(fix, MISSING)
    bridge.answer_xfpl(seq, "XP FIX ZZZZZ NOT IN 2611")
    assert (_value(fix, "XFACK"), _value(fix, "XFAMSG")) == (-seq, "XP FIX ZZZZZ NOT IN 2611")
    assert bridge.read_xfpl() is None


# ---------------------------------------------------------------------------
# the page
# ---------------------------------------------------------------------------
def test_an_edit_in_x_plane_becomes_the_route(page, fix):
    before = int(_value(fix, "FPLSEQ"))
    seq = _offer(fix, KPMD)
    # Committed as any edit: the whole route block, FPLSEQ moved on, and
    # the answer after it.
    assert int(_value(fix, "FPLSEQ")) == before + 1
    assert _value(fix, "XFACK") == seq
    route = fixbridge.FixBridge(fix).read_plan()
    assert entry._ids(route) == [i for i, _t, _la, _lo in rs_tests.KSBA_KPMD_FPL]
    assert [s.ident for s in route.segments if s.kind == "airway"] == ["V485", "V459", "V459"]
    assert entry._ids(page._plan) == entry._ids(route)


def test_a_fix_our_navdata_lacks_is_refused_and_the_route_stays(page, fix):
    before = int(_value(fix, "FPLSEQ"))
    seq = _offer(fix, MISSING)
    assert _value(fix, "XFACK") == -seq
    assert _value(fix, "XFAMSG") == "XP FIX ZZZZZ NOT IN 2611"
    assert int(_value(fix, "FPLSEQ")) == before
    assert entry._ids(page._plan) == ["ALPHA", "BRAVO", "CHARL"]


def test_an_edit_overtaken_by_the_glass_is_lost(page, fix):
    # X-Plane's edit was made against the route before the glass's last
    # commit: the glass wins.
    before = int(_value(fix, "FPLSEQ"))
    seq = _offer(fix, KPMD, base_seq=before - 1)
    assert _value(fix, "XFACK") == -seq
    assert _value(fix, "XFAMSG") == xp_import.EDIT_LOST
    assert int(_value(fix, "FPLSEQ")) == before
    assert entry._ids(page._plan) == ["ALPHA", "BRAVO", "CHARL"]


def test_a_display_not_configured_as_the_importer_leaves_it(page, fix):
    page.xplane_import = False
    before = int(_value(fix, "FPLSEQ"))
    _offer(fix, KPMD)
    assert _value(fix, "XFACK") == 0
    assert int(_value(fix, "FPLSEQ")) == before
