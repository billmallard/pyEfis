#  SPDX-License-Identifier: GPL-2.0-or-later
"""Every autopilot mode and request name fix-gateway declares has a place on
the control head (ENUM1, AER-6953).

fix-gateway declares the names the autopilot keys carry once, as tuples in
``src/fixgw/autopilot_names.py``: ``LATERAL_MODES`` for ``APLAT`` and
``APLATARM``, ``VERTICAL_MODES`` for ``APVERT`` and ``APVERTARM``,
``REQUESTS`` for ``APCMD`` and ``APCAPS``. The control head lights a key
from a mode name (:func:`reported_state`), and a name it does not know
lights nothing while the FMA shows it raw. It greys a key from ``APCAPS``,
and ignores a name there that is no key.

So each declared mode, reported active, must light a key, or be in the
head's ``NO_KEY_LATERAL`` / ``NO_KEY_VERTICAL`` (``ROL``, ``PIT``); each
declared request must be a key or in ``NO_KEY_REQUESTS`` (``DISC``).

Both sides are read as source with ``ast``, and the head's own
``reported_state`` is compiled from it and run, so fix-gateway's CI runs
this file from a sparse pyEfis checkout with no Qt, as it runs
``tests/flightplan/test_engine_enums.py``: a name added in the gateway goes
red there until the head has a key for it. ``FIXGW_AUTOPILOT_NAMES`` points
at the file in CI; with it set, a missing file is a failure, not a skip.
"""

import ast
import os
import pathlib
from types import SimpleNamespace

import pytest

_HEAD = (pathlib.Path(__file__).resolve().parents[3] / "src" / "pyefis"
         / "instruments" / "autopilot" / "__init__.py")


def _names_path():
    """The declaration: ``FIXGW_AUTOPILOT_NAMES`` (CI; required), else the
    file in the ``FIX_GATEWAY_SRC`` checkout the conformance tests use."""
    env = os.environ.get("FIXGW_AUTOPILOT_NAMES")
    if env:
        return pathlib.Path(env), True
    root = pathlib.Path(os.environ.get("FIX_GATEWAY_SRC") or "/nonexistent")
    return root / "src" / "fixgw" / "autopilot_names.py", False


def string_tuples(source):
    """Module-level ``NAME = ("A", "B")`` of string literals, as {name: tuple}."""
    out = {}
    for node in ast.parse(source).body:
        if (isinstance(node, ast.Assign) and len(node.targets) == 1
                and isinstance(node.targets[0], ast.Name)
                and isinstance(node.value, ast.Tuple)
                and all(isinstance(e, ast.Constant) and isinstance(e.value, str)
                        for e in node.value.elts)):
            out[node.targets[0].id] = tuple(e.value for e in node.value.elts)
    return out


def head(source):
    """The head's module constants and its ``reported_state``, from source.

    Each module-level assignment is evaluated in turn where it can be from
    the ones before it (``ALL_BUTTONS = LATERAL + CENTRE + VERTICAL``);
    anything needing an import is skipped. ``reported_state`` and ``_axis``
    are compiled into that namespace: a global they gain that is not there
    fails here, by name."""
    tree = ast.parse(source)
    ns = {}
    for node in tree.body:
        if (isinstance(node, ast.Assign) and len(node.targets) == 1
                and isinstance(node.targets[0], ast.Name)):
            try:
                ns[node.targets[0].id] = eval(
                    compile(ast.Expression(node.value), "<head>", "eval"), dict(ns))
            except Exception:
                continue
    funcs = [n for n in tree.body if isinstance(n, ast.FunctionDef)
             and n.name in ("reported_state", "_axis")]
    assert len(funcs) == 2, "the head has no reported_state / _axis"
    exec(compile(ast.Module(body=funcs, type_ignores=[]), "<head>", "exec"), ns)
    return SimpleNamespace(**ns)


def snapshot(lat="", vert=""):
    """The reported state with one mode active, nothing armed or engaged."""
    return SimpleNamespace(ap=False, fd=False, yd=False, lat=lat, latarm=(),
                           vert=vert, vertarm=(), altcap=False, caps=())


def lit(h, s):
    """The keys ``s`` lights active."""
    return {b for b in h.ALL_BUTTONS if h.reported_state(b, s) == h.ACTIVE}


def keyless(h, names, axis):
    """The declared ``axis`` names ("lat" or "vert") that light no key."""
    return {n for n in names if not lit(h, snapshot(**{axis: n}))}


@pytest.fixture(scope="module")
def declared():
    path, required = _names_path()
    if not path.is_file():
        if required:
            pytest.fail(f"FIXGW_AUTOPILOT_NAMES={path} does not exist")
        pytest.skip("set FIX_GATEWAY_SRC to a fix-gateway checkout; CI sets "
                    "FIXGW_AUTOPILOT_NAMES")
    return string_tuples(path.read_text())


@pytest.fixture(scope="module")
def control_head():
    return head(_HEAD.read_text())


@pytest.mark.parametrize("axis,names,no_key,known", [
    ("lat", "LATERAL_MODES", "NO_KEY_LATERAL", {"HDG", "GPS", "ROL"}),
    ("vert", "VERTICAL_MODES", "NO_KEY_VERTICAL", {"ALT", "GS", "PIT"})])
def test_every_declared_mode_lights_a_key_or_is_declared_keyless(
        declared, control_head, axis, names, no_key, known):
    modes = set(declared[names])
    # The reader still finds what it was written against.
    assert known <= modes
    keyless_ok = set(getattr(control_head, no_key))
    assert keyless(control_head, modes, axis) - keyless_ok == set(), (
        f"fix-gateway declares these {names} and the control head lights no "
        "key for them: map them in reported_state (instruments/autopilot), "
        f"or add them to {no_key} if no key should light")
    assert keyless(control_head, keyless_ok, axis) == keyless_ok, (
        f"a mode in {no_key} lights a key: take it out")
    assert keyless_ok <= modes, f"{no_key} holds a mode fix-gateway no longer declares"


def test_every_declared_request_is_a_key_or_declared_keyless(declared, control_head):
    requests = set(declared["REQUESTS"])
    assert {"AP", "HDG", "NAV", "DISC"} <= requests
    keys = set(control_head.ALL_BUTTONS)
    no_key = set(control_head.NO_KEY_REQUESTS)
    assert requests - keys - no_key == set(), (
        "fix-gateway declares these requests and the control head has no key "
        "for them: add the key, or add them to NO_KEY_REQUESTS")
    assert keys & no_key == set()
    assert (keys | no_key) - requests == set(), (
        "the head sends a request fix-gateway does not declare")


def test_the_readers_catch_a_new_name(control_head):
    """The coverage tests fail for the change they exist to catch: a mode or
    request added in fix-gateway with no key, and a head that lost one."""
    gw = string_tuples('LATERAL_MODES = ("HDG", "XYZ")\nREQUESTS = ("AP", "QRS")\n'
                       'OTHER = some_call()\nMIXED = ("A", 1)\n')
    assert gw == {"LATERAL_MODES": ("HDG", "XYZ"), "REQUESTS": ("AP", "QRS")}
    assert keyless(control_head, gw["LATERAL_MODES"], "lat") == {"XYZ"}
    assert set(gw["REQUESTS"]) - set(control_head.ALL_BUTTONS) == {"QRS"}
    source = _HEAD.read_text().replace(
        'NAV_LATERAL = ("GPS", "VOR", "LOC", "BC")', 'NAV_LATERAL = ("GPS", "VOR", "LOC")')
    assert source != _HEAD.read_text()
    assert keyless(head(source), ("GPS", "BC"), "lat") == {"BC"}
    with pytest.raises(AssertionError):
        head("X = 1\n")
