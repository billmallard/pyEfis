"""About / System screen (BACKLOG L4).

Guards: the notice is Bill's approved text verbatim; each installed pack's
``notice`` (L1) is shown, and a pack without one says so instead of borrowing
the software notice; the L2 acknowledgment history is rendered newest first,
with bench auto-accepts and other notice wordings labelled; a missing/malformed
status file or acknowledgment log never raises; the screen is built in (injected when a config drops it); and the Data Status
screen's About button routes to it."""

import hashlib
import json
import logging
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PyQt6.QtWidgets import QApplication, QLabel

from pyefis import gui
from pyefis.instruments import about, data_status


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def _no_host_ack_log(tmp_path, monkeypatch):
    # Never read the developer's / CI host's real acknowledgment log.
    monkeypatch.setenv("MAKERPLANE_ACK_LOG", str(tmp_path / "no-acks.jsonl"))


# BACKLOG L4 "Notice text (Bill approved it 2026-10-30 ... use it verbatim)".
APPROVED = ("pyEfis is experimental software for Experimental / Amateur-Built "
            "aircraft. It is not certified. It is provided as-is with no "
            "warranty, and any use of it is at your own risk.")

PACK_NOTICE = ("Experimental / Amateur-Built use only. Not certified. This data "
               "is provided as-is with no warranty and any use of the data is "
               "at your own risk.")

STATUS = {
    "ok": True, "generated": "2026-10-30T00:00:00Z", "worst": "none",
    "any_attention": False,
    "packs": [
        {"id": "navaids-conus", "name": "navaids-conus", "kind": "navaids",
         "status": "current", "severity": "none", "cycle": "2612",
         "notice": PACK_NOTICE},
        # Published before the notice field existed: the manifest carries "".
        {"id": "water-na", "name": "water-na", "kind": "water",
         "status": "current", "severity": "none", "cycle": "2026q2r6",
         "notice": ""},
        # Tracked but not installed: no cycle, so not on this device.
        {"id": "terrain-us-west", "name": "terrain-us-west", "kind": "terrain",
         "status": "missing", "severity": "white", "cycle": ""},
    ],
}


def _write(tmp_path, doc):
    p = tmp_path / "status.json"
    p.write_text(doc if isinstance(doc, str) else json.dumps(doc))
    return str(p)


def _texts(w):
    return [lbl.text() for lbl in w.findChildren(QLabel)]


def test_notice_is_the_approved_text_verbatim():
    assert about.NOTICE == APPROVED


def test_pack_notices_reads_installed_packs_only():
    assert about.pack_notices(STATUS) == [
        ("navaids-conus", "2612", PACK_NOTICE),
        ("water-na", "2026q2r6", None),
    ]


def test_pack_label_adds_the_id_when_the_name_repeats():
    status = {"ok": True, "packs": [
        {"id": "terrain-us-west", "name": "Terrain", "cycle": "2024edr1"},
        {"id": "terrain-us-east", "name": "Terrain", "cycle": "2024edr1"},
        {"id": "water-na", "cycle": "2026q2r6"},
    ]}
    assert [r[0] for r in about.pack_notices(status)] == [
        "Terrain (terrain-us-west)", "Terrain (terrain-us-east)", "water-na"]


@pytest.mark.parametrize("status", [None, {}, {"ok": False},
                                    {"ok": True, "packs": None},
                                    {"ok": True, "packs": ["junk", 3]}])
def test_pack_notices_tolerates_bad_status(status):
    assert about.pack_notices(status) == []


def test_screen_shows_notice_version_and_pack_notices(app, tmp_path):
    w = about.AboutSystem(status_path=_write(tmp_path, STATUS))
    w.resize(800, 480)
    texts = _texts(w)
    assert APPROVED in texts
    assert any(t.startswith(f"pyEfis {about.pyefis.__version__}") for t in texts)
    assert "navaids-conus  2612" in texts
    assert PACK_NOTICE in texts
    # The pre-L1 pack says it has no notice; it never borrows the software one.
    i = texts.index("water-na  2026q2r6")
    assert texts[i + 1] == about.NO_PACK_NOTICE
    assert texts.count(APPROVED) == 1
    assert not any("terrain-us-west" in t for t in texts)


@pytest.mark.parametrize("content", [None, "{not json"])
def test_missing_or_malformed_status_never_raises(app, tmp_path, content):
    path = (str(tmp_path / "absent.json") if content is None
            else _write(tmp_path, content))
    w = about.AboutSystem(status_path=path)
    w.resize(800, 480)
    texts = _texts(w)
    assert APPROVED in texts
    assert "Data pack status unavailable on this device." in texts


def test_reload_picks_up_a_new_status_without_rebuilding(app, tmp_path):
    path = _write(tmp_path, {"ok": True, "packs": []})
    w = about.AboutSystem(status_path=path)
    assert "No data packs installed." in _texts(w)
    _write(tmp_path, STATUS)
    w.reload()
    texts = _texts(w)
    assert "No data packs installed." not in texts
    assert PACK_NOTICE in texts


class _Actions:
    def __init__(self):
        self.calls = []

    def trigger(self, action, arg=None):
        self.calls.append((action, arg))


def test_back_and_data_status_about_route_through_show_screen(
        app, tmp_path, monkeypatch):
    from pyefis import hmi
    acts = _Actions()
    monkeypatch.setattr(hmi, "actions", acts, raising=False)
    path = _write(tmp_path, STATUS)

    a = about.AboutSystem(status_path=path, back_screen="DataStatus")
    a.btn_back.click()
    ds = data_status.DataStatus(status_path=path)
    ds.resize(800, 480)
    ds.show()
    assert ds.btn_about.isVisible()
    ds.btn_about.click()
    assert acts.calls == [("show screen", "DataStatus"),
                          ("show screen", "About")]
    ds.hide()


def test_data_status_about_button_hidden_outside_status_mode(app, tmp_path):
    ds = data_status.DataStatus(status_path=_write(tmp_path, STATUS))
    ds.show()
    ds.mode = "busy"
    ds._sync_visibility()
    assert not ds.btn_about.isVisible()
    ds.hide()


class _FakeScreen:
    def __init__(self, name, module, config):
        self.name = name


def test_about_screen_injected_when_config_drops_it(monkeypatch):
    gui.log = logging.getLogger("test_about")
    monkeypatch.setattr(gui, "Screen", _FakeScreen)
    monkeypatch.setattr(gui, "screens", [])
    cfg = {"screens": {"PFD": {"module": "pyefis.screens.screenbuilder"}}}
    assert gui._ensure_about_screen(cfg) is True
    assert cfg["screens"]["About"]["instruments"][0]["type"] == "about"
    assert [s.name for s in gui.screens] == ["About"]
    # Idempotent, and a config that defines its own About is left alone.
    assert gui._ensure_about_screen(cfg) is True
    assert [s.name for s in gui.screens] == ["About"]


def test_about_screen_failure_never_breaks_boot(monkeypatch):
    gui.log = logging.getLogger("test_about")

    def boom(*a, **k):
        raise RuntimeError("bad module")
    monkeypatch.setattr(gui, "Screen", boom)
    monkeypatch.setattr(gui, "screens", [])
    assert gui._ensure_about_screen({"screens": {}}) is False


# --- L2 acknowledgment history -------------------------------------------

def _ack(**kw):
    """A schema-1 accept as makerplane-data docs/install_acknowledgment.md
    defines it."""
    text = kw.pop("notice_text", APPROVED)
    rec = {"schema": 1, "event": "accept", "timestamp": "2026-10-31T14:05:09Z",
           "notice_id": "pyefis-software-2026-10-30",
           "notice_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
           "notice_text": text,
           "software": {"pyefis-data": "0.4.0", "pyefis": "2.2.1"},
           "packs": {"obstacles-conus": "260611", "airports-conus": "2606"},
           "user": "pi", "host": "pyefis", "via": "tty", "trigger": "update"}
    rec.update(kw)
    return rec


def _write_acks(tmp_path, recs, tail=""):
    p = tmp_path / "acknowledgments.jsonl"
    p.write_text("".join(json.dumps(r) + "\n" for r in recs) + tail)
    return str(p)


def test_ack_history_renders_one_record_in_full():
    assert about.ack_history([_ack()]) == [(
        "2026-10-31 14:05:09 UTC  accepted by pi@pyefis",
        "Typed \"accept\" at a terminal (trigger: update). "
        "Software: pyefis 2.2.1, pyefis-data 0.4.0. "
        "Packs at the time: airports-conus 2606, obstacles-conus 260611.")]


def test_ack_history_is_newest_first_and_labels_bench_and_old_wording():
    recs = [_ack(timestamp="2026-10-01T00:00:00Z", notice_text="older words"),
            _ack(timestamp="2026-10-02T00:00:00Z", via="bench", packs={}),
            _ack(timestamp="2026-10-03T00:00:00Z", via="caller",
                 trigger="pyefis-install", software={"pyefis-data": "0.4.0"})]
    hist = about.ack_history(recs)
    assert [h[0][:10] for h in hist] == ["2026-10-03", "2026-10-02",
                                        "2026-10-01"]
    assert hist[0][1].startswith("Accepted on screen in the installer or "
                                 "pack picker (trigger: pyefis-install).")
    assert "pyefis 2" not in hist[0][1]
    assert "not a person's accept" in hist[1][1]
    assert "No packs were installed yet." in hist[1][1]
    assert "different wording" in hist[2][1]
    assert not any("different wording" in d for _, d in hist[:2])


def test_ack_history_tolerates_odd_optional_fields():
    rec = _ack(user=None, host=7, via=None, trigger="", packs="junk",
               software={"pyefis-data": "0.4.0", "x": 3})
    assert about.ack_history([rec]) == [(
        "2026-10-31 14:05:09 UTC  accepted",
        "Accepted. Software: pyefis-data 0.4.0.")]


def test_screen_shows_ack_history_and_skips_bad_lines(app, tmp_path):
    bad = dict(_ack(), notice_sha256="0" * 64)        # sha does not cover text
    path = _write_acks(tmp_path, [_ack(), {"schema": 2, "event": "accept"},
                                  bad], tail='{"schema": 1, "ev')  # torn line
    w = about.AboutSystem(status_path=_write(tmp_path, STATUS), ack_path=path)
    w.resize(800, 480)
    texts = _texts(w)
    assert "Notice acknowledgments" in texts
    assert texts.count("2026-10-31 14:05:09 UTC  accepted by pi@pyefis") == 1
    assert about.NO_ACK_RECORD not in texts
    # The notice is still shown once; history never repeats its text.
    assert texts.count(APPROVED) == 1


@pytest.mark.parametrize("content", [None, "", "garbage\n", b"\xff\xfe"])
def test_missing_or_unreadable_ack_log_never_raises(app, tmp_path, content):
    p = tmp_path / "acknowledgments.jsonl"
    if isinstance(content, bytes):
        p.write_bytes(content)
    elif content is not None:
        p.write_text(content)
    w = about.AboutSystem(status_path=_write(tmp_path, STATUS), ack_path=str(p))
    w.resize(800, 480)
    texts = _texts(w)
    assert about.NO_ACK_RECORD in texts
    assert APPROVED in texts


def test_ack_history_defaults_to_the_writers_path(app, tmp_path, monkeypatch):
    path = _write_acks(tmp_path, [_ack()])
    monkeypatch.setenv("MAKERPLANE_ACK_LOG", path)
    w = about.AboutSystem(status_path=_write(tmp_path, STATUS))
    assert "2026-10-31 14:05:09 UTC  accepted by pi@pyefis" in _texts(w)


def test_reload_picks_up_a_new_acceptance(app, tmp_path):
    p = tmp_path / "acknowledgments.jsonl"
    w = about.AboutSystem(status_path=_write(tmp_path, STATUS), ack_path=str(p))
    assert about.NO_ACK_RECORD in _texts(w)
    _write_acks(tmp_path, [_ack()])
    w.reload()
    texts = _texts(w)
    assert about.NO_ACK_RECORD not in texts
    assert "2026-10-31 14:05:09 UTC  accepted by pi@pyefis" in texts


# --- safety advisories (BACKLOG L5, AER-5152) ---

ADVISORY = {
    "id": "MPA-2026-001", "issued": "2026-12-01", "severity": "warning",
    "title": "Altitude tape can freeze after a fix-gateway restart",
    "description": "The tape keeps the last value with no failure flag.",
    "action": "Update pyEfis to 2.2.2 before the next flight.",
    "applies": "unknown",
    "affects": [{"software": "pyefis", "introduced": "2.2.0", "fixed": "2.2.2",
                 "result": "unknown"}],
}

ADV_ON = {"enabled": True, "sequence": 3, "generated": "2026-12-01T00:00:00Z",
          "checked": "2099-01-01T00:00:00Z", "error": None}


def _with_adv(block):
    return dict(STATUS, advisories=block)


def _adv_texts(w):
    return [lbl.text() for lbl in w._adv_labels]


def test_applicable_advisory_shows_severity_title_and_action(app, tmp_path, monkeypatch):
    monkeypatch.setattr(about.pyefis, "__version__", "2.2.1")
    w = about.AboutSystem(status_path=_write(
        tmp_path, _with_adv(dict(ADV_ON, active=[ADVISORY]))))
    assert _adv_texts(w) == [
        "Safety advisories",
        "WARNING  Altitude tape can freeze after a fix-gateway restart",
        "MPA-2026-001, 2026-12-01",
        "The tape keeps the last value with no failure flag.",
        "Required action: Update pyEfis to 2.2.2 before the next flight.",
    ]
    assert not w._adv_box.isHidden()
    # Under the version and build lines, above the notice: on screen without
    # scrolling.
    col = w.title.parentWidget().layout()
    assert col.indexOf(w._adv_box) == col.indexOf(w.magmodel) + 1
    assert col.indexOf(w.magmodel) == col.indexOf(w.builds[-1]) + 1
    assert col.indexOf(w.version) == col.indexOf(w.title) + 1


def test_pyefis_target_is_settled_against_the_running_version(app, tmp_path, monkeypatch):
    path = _write(tmp_path, _with_adv(dict(ADV_ON, active=[ADVISORY])))
    monkeypatch.setattr(about.pyefis, "__version__", "2.2.2")      # the fixed release
    w = about.AboutSystem(status_path=path)
    assert _adv_texts(w) == [] and w._adv_box.isHidden()
    monkeypatch.setattr(about.pyefis, "__version__", "2.2.0")
    w.reload()
    assert "WARNING  Altitude tape can freeze after a fix-gateway restart" in _adv_texts(w)


def test_empty_active_list_is_silence(app, tmp_path):
    w = about.AboutSystem(status_path=_write(tmp_path, _with_adv(dict(ADV_ON, active=[]))))
    assert _adv_texts(w) == []
    assert w._adv_box.isHidden()
    assert not any("advisor" in t.lower() for t in _texts(w))


@pytest.mark.parametrize("status", [STATUS, None, {"advisories": "x"}])
def test_no_advisory_block_shows_nothing(app, tmp_path, status):
    path = _write(tmp_path, status) if status is not None else str(tmp_path / "none.json")
    w = about.AboutSystem(status_path=path)
    assert _adv_texts(w) == [] and w._adv_box.isHidden()


def test_channel_off_is_one_quiet_line(app, tmp_path):
    w = about.AboutSystem(status_path=_write(tmp_path, _with_adv({"enabled": False})))
    assert _adv_texts(w) == [about.ADVISORIES_OFF]


def test_unsettled_target_says_it_may_apply(app, tmp_path):
    a = dict(ADVISORY, severity="caution", affects=[
        {"software": "pyefis-gauges", "fixed": "1.0", "result": "unknown"}])
    w = about.AboutSystem(status_path=_write(tmp_path, _with_adv(dict(ADV_ON, active=[a]))))
    texts = _adv_texts(w)
    assert texts[1].startswith("CAUTION  ")
    assert texts[2] == ("MPA-2026-001, 2026-12-01. May apply to this device: could not "
                        "tell the installed version of pyefis-gauges.")


def test_stale_feed_shows_its_age_and_last_failure_alone(app, tmp_path):
    block = dict(ADV_ON, active=[], checked="2020-01-01T00:00:00Z",
                 error="signature did not verify")
    w = about.AboutSystem(status_path=_write(tmp_path, _with_adv(block)))
    texts = _adv_texts(w)
    assert texts[0] == "Safety advisories"
    assert texts[1].startswith("Safety advisories last verified 2020-01-01 (")
    assert texts[1].endswith("Last check: signature did not verify.")


# --- BRF15: which build this device runs ---

class _GatewayDB:
    def __init__(self, **values):
        self.values = values

    def get_item(self, key, wait=True):
        assert wait is False, "the About screen must never block on the bus"
        if key not in self.values:
            raise KeyError(key)
        return type("Item", (), {"value": self.values[key]})()


def test_build_lines_name_all_three_packages(app, tmp_path, monkeypatch):
    import pyavtools.fix as fix
    from pyefis import build_identity
    monkeypatch.setattr(build_identity, "pyefis_build", lambda: "baseline-2026-12-03")
    monkeypatch.setattr(fix, "db", _GatewayDB(GATEWAY_VERSION="2.3.0",
                                              GATEWAY_BUILD="commit 0123456789ab"),
                        raising=False)
    status = dict(STATUS, updater={"version": "0.9.0", "build": "v0.9.0"})
    w = about.AboutSystem(status_path=_write(tmp_path, status))
    assert [lbl.text() for lbl in w.builds] == [
        f"pyEfis {about.pyefis.__version__}, baseline-2026-12-03",
        "fix-gateway 2.3.0, commit 0123456789ab",
        "pyefis-data 0.9.0, v0.9.0",
    ]
    # One block under the title, the pyEfis line being the version line.
    assert w.builds[0] is w.version
    col = w.title.parentWidget().layout()
    assert ([col.indexOf(lbl) for lbl in w.builds]
            == [col.indexOf(w.title) + i for i in (1, 2, 3)])


def test_build_lines_say_unknown_with_no_gateway_and_no_status(app, tmp_path, monkeypatch):
    import pyavtools.fix as fix
    from pyefis import build_identity
    monkeypatch.setattr(build_identity, "pyefis_build", lambda: None)
    monkeypatch.setattr(fix, "db", None, raising=False)
    w = about.AboutSystem(status_path=str(tmp_path / "missing.json"))
    assert [lbl.text() for lbl in w.builds] == [
        f"pyEfis {about.pyefis.__version__}, build unknown",
        "fix-gateway unknown",
        "pyefis-data unknown",
    ]


# --- MAGVAR2: which magnetic model the gateway uses ---

@pytest.mark.parametrize("value, text", [
    ("WMM2025 BUILTIN", "Magnetic model: WMM2025 (built in)"),
    ("WMM2025v2 PACK", "Magnetic model: WMM2025v2 (data pack)"),
])
def test_magnetic_model_line_under_the_build_lines(app, tmp_path, monkeypatch, value, text):
    import pyavtools.fix as fix
    monkeypatch.setattr(fix, "db", _GatewayDB(MAGMODEL=value), raising=False)
    w = about.AboutSystem(status_path=_write(tmp_path, STATUS))
    assert w.magmodel.text() == text
    assert not w.magmodel.isHidden()
    col = w.title.parentWidget().layout()
    assert col.indexOf(w.magmodel) == col.indexOf(w.builds[-1]) + 1


@pytest.mark.parametrize("db", [
    None,                                   # no gateway yet
    _GatewayDB(),                           # an older gateway: no MAGMODEL key
    _GatewayDB(MAGMODEL=""),                # a simulator supplies MAGVAR
    _GatewayDB(MAGMODEL="WMM2025"),         # not the published form
    _GatewayDB(MAGMODEL="WMM2025 SOMEWHERE"),
])
def test_no_magnetic_model_line_without_a_published_model(app, tmp_path, monkeypatch, db):
    import pyavtools.fix as fix
    monkeypatch.setattr(fix, "db", db, raising=False)
    w = about.AboutSystem(status_path=_write(tmp_path, STATUS))
    assert w.magmodel.isHidden()
    assert about.magnetic_model_line(db) is None
