"""``main.displays``: a window per output, ``display:`` per screen (DSP3b).

The window tests run tests/displays_probe.py in a subprocess on Qt's
offscreen platform, given two named outputs by a config file: the outputs a
platform offers are fixed when its QApplication starts, so this process's
single offscreen screen cannot stand in for two. A config with no
``displays:`` is covered by the unchanged tests in tests/test_gui.py."""

import json
import logging
import os
import subprocess
import sys

import pytest

import pyefis.gui as gui

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(os.path.dirname(HERE), "src")
PROBE = os.path.join(HERE, "displays_probe.py")

OUTPUTS = {"screens": [
    {"name": "HDMI-A-1", "x": 0, "y": 0, "width": 800, "height": 480,
     "logicalDpi": 96, "logicalBaseDpi": 96, "dpr": 1},
    {"name": "HDMI-A-2", "x": 800, "y": 0, "width": 1024, "height": 600,
     "logicalDpi": 96, "logicalBaseDpi": 96, "dpr": 1},
]}


class FakeQScreen:
    def __init__(self, name):
        self._name = name

    def name(self):
        return self._name


# ---------------------------------------------------------------------------
# output names
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("platform_name", ["HDMI-A-1", "HDMI-1", "HDMI1",
                                           "hdmi-a-1"])
def test_one_connector_matches_its_name_on_every_platform(platform_name):
    # DSP3h saw HDMI-1 under xcb, HDMI-A-1 under Wayland, HDMI1 under eglfs.
    assert gui.connector_key(platform_name) == gui.connector_key("HDMI-A-1")


def test_different_connectors_do_not_match():
    keys = {gui.connector_key(n) for n in
            ("HDMI-A-1", "HDMI-A-2", "DP-1", "eDP-1", "DSI-1")}
    assert len(keys) == 5


def test_resolve_output_by_connector_then_by_place():
    qs = [FakeQScreen("HDMI-1"), FakeQScreen("HDMI-2")]
    assert gui.resolve_output("HDMI-A-2", 0, qs) is qs[1]
    assert gui.resolve_output("HDMI-A-3", 0, qs) is None
    # No output named: the display's own place in the list.
    assert gui.resolve_output(None, 1, qs) is qs[1]
    assert gui.resolve_output(None, 2, qs) is None


def test_no_displays_list_is_no_plan():
    assert gui._display_plan({}) == []
    assert gui._display_plan({"displays": []}) == []


@pytest.mark.parametrize("displays", [
    {"name": "LEFT"},
    ["HDMI-A-1"],
    [{"name": "A"}, {"name": "A"}],
])
def test_a_malformed_displays_list_is_one_display(displays, caplog):
    with caplog.at_level(logging.ERROR, logger=gui.log.name):
        assert gui._display_plan({"displays": displays}) == []
    assert "main.displays" in caplog.text


def test_screen_displays_home_also_and_unknown(caplog):
    plan = [{"name": "LEFT"}, {"name": "RIGHT"}]
    assert gui._screen_displays("PFD", {}, plan) == ("LEFT", [])
    assert gui._screen_displays("MAP", {"display": "RIGHT"}, plan) == (
        "RIGHT", [])
    assert gui._screen_displays(
        "EMS", {"display": "RIGHT", "also": "LEFT"}, plan) == ("RIGHT",
                                                              ["LEFT"])
    # The home is not listed again; an unknown display is skipped.
    assert gui._screen_displays(
        "EMS", {"display": "RIGHT", "also": ["RIGHT", "CENTER", "LEFT"]},
        plan) == ("RIGHT", ["LEFT"])
    with caplog.at_level(logging.WARNING, logger=gui.log.name):
        assert gui._screen_displays("X", {"display": "CENTER"}, plan) == (
            "LEFT", [])
    assert "display CENTER is not built" in caplog.text


# ---------------------------------------------------------------------------
# windows, on two offscreen outputs
# ---------------------------------------------------------------------------

def probe(scenario, tmp_path):
    outputs = tmp_path / "outputs.json"
    outputs.write_text(json.dumps(OUTPUTS))
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(
        [SRC] + [p for p in env.get("PYTHONPATH", "").split(os.pathsep) if p])
    env["QT_QPA_PLATFORM"] = "offscreen:configfile=%s" % outputs
    env["MAKERPLANE_ACK_LOG"] = str(tmp_path / "acknowledgments.jsonl")
    out = subprocess.run([sys.executable, PROBE, scenario], env=env,
                         capture_output=True, text=True, timeout=120)
    for line in out.stdout.splitlines():
        if line.startswith("REPORT "):
            return json.loads(line[len("REPORT "):])
    raise AssertionError("probe printed no report (rc %s):\n%s" % (
        out.returncode, out.stderr[-3000:]))


@pytest.fixture(scope="module")
def two(tmp_path_factory):
    return probe("two", tmp_path_factory.mktemp("two"))


def test_each_display_gets_a_window_on_its_own_output(two):
    assert two["outputs"] == ["HDMI-A-1", "HDMI-A-2"]
    left, right = two["windows"]
    assert two["main_is_first"]
    assert (left["display"], left["output"]) == ("LEFT", "HDMI-A-1")
    # RIGHT names its output the xcb way (HDMI-2); it resolves all the same.
    assert (right["display"], right["output"]) == ("RIGHT", "HDMI-A-2")
    assert left["geometry"] == [0, 0, 800, 480]
    assert right["geometry"] == [800, 0, 1024, 600]
    assert left["fullscreen"] and right["fullscreen"]


def test_each_window_is_put_on_its_output_before_it_is_shown(two):
    # Qt does not move a shown window to another screen, and a Wayland
    # client cannot place itself: setScreen, then the output's geometry,
    # then full screen (DSP3h).
    left, right = two["windows"]
    assert left["placement"] == ["setScreen(HDMI-A-1)", "setGeometry",
                                 "showFullScreen"]
    assert right["placement"] == ["setScreen(HDMI-A-2)", "setGeometry",
                                  "showFullScreen"]


def test_each_window_is_sized_from_its_own_output(two):
    left, right = two["windows"]
    assert left["size"] == [800, 480]
    assert right["size"] == [1024, 600]
    assert left["inches"] == 7.0


def test_each_window_holds_only_its_own_screens(two):
    left, right = two["windows"]
    # PFD has no display: the first. The built-in screens stay there too.
    assert left["screens"] == ["PFD", "SYN", "DataStatus", "About", "EMS"]
    assert right["screens"] == ["MAP", "EMS", "FPL"]
    assert left["parents_ok"] and right["parents_ok"]
    assert (left["running"], right["running"]) == ("PFD", "MAP")


def test_an_also_screen_is_built_once_per_display(two):
    left, right = two["windows"]
    assert left["copies"] == ["EMS"]
    assert right["copies"] == []


def test_an_also_copy_of_a_synthetic_vision_screen_is_refused(two):
    left, right = two["windows"]
    assert "SYN" in left["screens"] and "SYN" not in right["screens"]
    assert any("screen SYN: also on RIGHT refused" in line
               for line in two["log"])


def test_a_named_jump_goes_to_the_screens_home_display(two):
    assert two["after_show_ems"] == ["PFD", "EMS"]


@pytest.mark.parametrize("scenario,reason", [
    ("eglfs", "eglfs gives a QWidget app one output (DSP3a)"),
    ("missing", "display RIGHT: output HDMI-A-3 not found"),
])
def test_one_window_holds_every_screen_when_the_second_is_not_built(
        scenario, reason, tmp_path):
    report = probe(scenario, tmp_path)
    assert [w["display"] for w in report["windows"]] == ["LEFT"]
    assert report["windows"][0]["screens"] == [
        "PFD", "MAP", "EMS", "FPL", "SYN", "DataStatus", "About"]
    assert any(reason in line for line in report["log"])


def test_no_displays_list_builds_the_one_window_as_before(tmp_path):
    report = probe("none", tmp_path)
    (window,) = report["windows"]
    assert window["display"] is None
    assert window["screens"] == [
        "PFD", "MAP", "EMS", "FPL", "SYN", "DataStatus", "About"]
