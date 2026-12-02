#  SPDX-License-Identifier: GPL-2.0-or-later
"""RTE2 (AER-6956): a route string pasted on fix-gateway fpl_exchange's page
lands on the FPL page's offer, and Review expands it exactly as a route
typed on the menu (RTE1b); only Accept makes it the route.

fpl_exchange writes the text to ``FPLRTE``, then bumps ``FPLRTESEQ``. A
route is pending while ``FPLRTESEQ > 0`` and ``FPLRTEDONE`` differs from it;
the editor writes ``FPLRTEDONE = FPLRTESEQ`` once the pilot accepts or
rejects it (fix-gateway ``doc/flightplan_keys.md``, "Pending route text").
The plugin is played by hand here.
"""

import pytest

from pyefis.flightplan import fixbridge
from pyefis.instruments import flight_plan
from tests.flightplan import test_route_string as rs_tests
from tests.instruments.flight_plan import test_efb_import as efb
from tests.instruments.flight_plan import test_flight_plan as base
from tests.instruments.flight_plan import test_refused_commit as refused
from tests.instruments.flight_plan import test_route_entry as entry


@pytest.fixture(scope="module")
def packs(tmp_path_factory):
    return rs_tests._build_all(tmp_path_factory.mktemp("rte2_packs"))


def _define_route_keys(fix):
    for key, dtype, blank in fixbridge.route_text_key_specs():
        base._define(fix, key, dtype, blank)


def _paste(fix, text):
    """What fpl_exchange writes for one pasted route, in its order."""
    fix.db.set_value("FPLRTE", text)
    seq = max(int(fix.db.get_item("FPLRTESEQ").value), int(fix.db.get_item("FPLRTEDONE").value)) + 1
    fix.db.set_value("FPLRTESEQ", seq)
    return seq


def _value(fix, key):
    return fix.db.get_item(key).value


@pytest.fixture
def page(fix, qtbot, packs, tmp_path):
    """A page flying refused._flown(), on a gateway with the route keys and
    the .fpl import block, with the route-string packs."""
    refused._bus(fix)
    _define_route_keys(fix)
    efb._define_import_keys(fix)
    refused._other_display(fix).publish(refused._flown())
    refused._accept(fix)
    w = entry._with_packs(refused._widget(qtbot), packs, tmp_path)
    w.resize(480, 800)
    yield w
    w._ensure_airway_graph().close()


# ---------------------------------------------------------------------------
# the bridge
# ---------------------------------------------------------------------------
def test_bridge_without_the_route_keys_stays_available(fix):
    """A gateway from before RTE2: nothing is pending, answering writes
    nothing, and the route bridge works."""
    base._define_all_fp1_keys(fix)
    bridge = fixbridge.FixBridge(fix)
    assert bridge.available is True and bridge.route_text is False
    assert bridge.staged_route() is None
    bridge.answer_staged_route(3)  # must not raise


def test_bridge_reads_the_pending_route_and_answers_it(fix):
    base._define_all_fp1_keys(fix)
    _define_route_keys(fix)
    bridge = fixbridge.FixBridge(fix)
    assert bridge.staged_route() is None  # FPLRTESEQ 0: nothing received
    seq = _paste(fix, rs_tests.KSBA_KPMD)
    assert bridge.staged_route() == (seq, rs_tests.KSBA_KPMD)
    bridge.answer_staged_route(seq)
    assert _value(fix, "FPLRTEDONE") == seq
    assert bridge.staged_route() is None


# ---------------------------------------------------------------------------
# the page
# ---------------------------------------------------------------------------
def test_pasted_route_is_offered_with_its_text_and_replaces_nothing(page, fix, monkeypatch):
    seq_before = int(_value(fix, "FPLSEQ"))
    _paste(fix, "KSBA VTU KPMD")
    assert page._offer is not None and page._offer["plan"] is None
    assert not page._offer_open
    texts = entry._texts(page, monkeypatch)
    assert any(t == f"{flight_plan.ROUTE_FROM_EFB_TITLE}\nKSBA VTU KPMD" for t in texts), texts
    assert "Review" in texts
    assert _value(fix, "FPLSEQ") == seq_before
    assert entry._ids(page._plan) == ["ALPHA", "BRAVO", "CHARL"]


@pytest.mark.parametrize("text, fpl", [(rs_tests.KSBA_KPMD, rs_tests.KSBA_KPMD_FPL),
                                       (rs_tests.KSBA_KPHX, rs_tests.KSBA_KPHX_FPL)],
                         ids=["KSBA-KPMD", "KSBA-KPHX"])
def test_review_expands_it_as_a_typed_route(page, fix, monkeypatch, text, fpl):
    """The same plan the menu's entry gives for the same text, on the same
    sheet."""
    _paste(fix, text)
    entry._press(page, "Review", monkeypatch)
    assert page._offer_open and page._offer["plan"] is not None
    assert entry._ids(page._offer["plan"]) == [i for i, _t, _la, _lo in fpl]
    texts = entry._texts(page, monkeypatch)
    assert f"{flight_plan.ROUTE_FROM_EFB_TITLE}: {fpl[0][0]}-{fpl[-1][0]}" in texts
    assert flight_plan.ROUTE_NOTE in texts
    for label in ("Accept", "Reject", "Later"):
        assert label in texts


def test_accept_commits_it_and_answers_the_bus(page, fix, monkeypatch):
    seq_before = int(_value(fix, "FPLSEQ"))
    rte_seq = _paste(fix, rs_tests.KSBA_KPMD)
    entry._press(page, "Review", monkeypatch)
    expected = entry._ids(page._offer["plan"])
    entry._press(page, "Accept", monkeypatch)
    assert _value(fix, "FPLSEQ") == seq_before + 1
    assert entry._bus_ids(fix) == expected
    # The airways cross as segments: the gateway never flattened them.
    assert int(_value(fix, "FPLSEGCNT")) > 1
    assert _value(fix, "FPLRTEDONE") == rte_seq
    assert page._offer is None and not page._offer_open
    # The .fpl block is not touched.
    assert _value(fix, "FPLIMPDONE") == 0


def test_reject_answers_the_bus_and_keeps_the_route(page, fix, monkeypatch):
    seq_before = int(_value(fix, "FPLSEQ"))
    rte_seq = _paste(fix, rs_tests.KSBA_KPMD)
    entry._press(page, "Review", monkeypatch)
    entry._press(page, "Reject", monkeypatch)
    assert _value(fix, "FPLRTEDONE") == rte_seq
    assert _value(fix, "FPLSEQ") == seq_before
    assert page._offer is None
    assert entry._ids(page._plan) == ["ALPHA", "BRAVO", "CHARL"]


def test_later_keeps_the_expanded_offer(page, fix, monkeypatch):
    _paste(fix, "KSBA VTU KPMD")
    entry._press(page, "Review", monkeypatch)
    entry._press(page, "Later", monkeypatch)
    assert not page._offer_open and page._offer["plan"] is not None
    assert _value(fix, "FPLRTEDONE") == 0
    # Review again opens the same plan, without expanding it again.
    entry._press(page, "Review", monkeypatch)
    assert page._offer_open and entry._ids(page._offer["plan"]) == ["KSBA", "VTU", "KPMD"]


def test_a_sid_needing_a_runway_asks_and_cancel_leaves_it_offered(page, fix, monkeypatch):
    rte_seq = _paste(fix, "KSBA FLOUT5 VTU V27 GVO KSMX")
    entry._press(page, "Review", monkeypatch)
    assert "KSBA FLOUT5 RUNWAY" in entry._texts(page, monkeypatch)
    entry._press(page, "RW25", monkeypatch)
    plan = page._offer["plan"]
    assert ("departure", "FLOUT5.RW25.VTU") in [(s.kind, s.ident) for s in plan.segments]
    entry._press(page, "Accept", monkeypatch)
    assert _value(fix, "FPLRTEDONE") == rte_seq


def test_a_refusal_reopens_the_entry_and_the_fixed_route_still_answers_the_bus(
        page, fix, monkeypatch):
    rte_seq = _paste(fix, "KSBA XYZZY KPMD")
    entry._press(page, "Review", monkeypatch)
    assert page._modal["value"] == "KSBA XYZZY KPMD"
    assert "NOT FOUND: XYZZY" in entry._texts(page, monkeypatch)
    page._modal["value"] = "KSBA VTU KPMD"
    entry._press(page, "ENT", monkeypatch)
    assert page._offer["staged"] and page._offer["key"] == ("FPLRTE", rte_seq)
    entry._press(page, "Reject", monkeypatch)
    assert _value(fix, "FPLRTEDONE") == rte_seq
    assert page._offer is None


def test_cancelling_the_entry_leaves_it_offered(page, fix, monkeypatch):
    _paste(fix, "KSBA XYZZY KPMD")
    entry._press(page, "Review", monkeypatch)
    page._modal_do_cancel()
    assert page._modal is None
    assert page._offer is not None and page._offer["route_text"] == "KSBA XYZZY KPMD"
    assert _value(fix, "FPLRTEDONE") == 0


def test_a_newer_paste_replaces_it_and_another_display_answering_withdraws_it(page, fix):
    _paste(fix, "KSBA VTU KPMD")
    seq = _paste(fix, "KSBA GVO KSMX")
    assert page._offer["route_text"] == "KSBA GVO KSMX"
    refused._other_display(fix).answer_staged_route(seq)
    assert page._offer is None


def test_offered_at_construction_when_already_pending(fix, qtbot):
    refused._bus(fix)
    _define_route_keys(fix)
    _paste(fix, "KSBA VTU KPMD")
    w = refused._widget(qtbot)
    assert w._offer is not None and w._offer["route_text"] == "KSBA VTU KPMD"


def test_a_typed_route_under_review_is_not_displaced(page, fix, monkeypatch):
    entry._enter_route(page, "KSBA VTU KPMD", monkeypatch)
    _paste(fix, "KSBA GVO KSMX")
    assert page._offer["key"][0] == "route"
    entry._press(page, "Reject", monkeypatch)
    assert page._offer is not None and page._offer["route_text"] == "KSBA GVO KSMX"


def test_review_is_refused_while_kiosk_locked(page, fix, monkeypatch):
    _paste(fix, "KSBA VTU KPMD")
    monkeypatch.setattr(flight_plan.kiosk, "locked", lambda: True)
    page._open_offer()
    assert page._route is None and not page._offer_open and page._modal is None
