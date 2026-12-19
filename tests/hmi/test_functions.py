import pytest
from unittest.mock import MagicMock, patch
import pyefis.hmi.functions


# Mock the fix module
@pytest.fixture
def fix_mock():
    with patch("pyefis.hmi.functions.fix") as fix_mock:
        yield fix_mock


# Test for setValue function
def test_setValue(fix_mock):
    # Mocking the arg for setValue
    arg = "key,value"
    # Setting up the mock for the item
    item_mock = MagicMock()
    item_mock.value = None
    fix_mock.db.get_item.return_value = item_mock

    # Calling the function
    pyefis.hmi.functions.setValue(arg)

    # Assertions
    fix_mock.db.get_item.assert_called_once_with("key")
    assert item_mock.value == "value"
    assert item_mock.output_value.called


# Test for changeValue function
def test_changeValue(fix_mock):
    # Mocking the arg for changeValue
    arg = "key,1"
    # Setting up the mock for the item
    item_mock = MagicMock()
    item_mock.value = 1
    item_mock.dtype.return_value = 1
    fix_mock.db.get_item.return_value = item_mock

    # Calling the function
    pyefis.hmi.functions.changeValue(arg)

    # Assertions
    fix_mock.db.get_item.assert_called_once_with("key")
    assert item_mock.value == 2
    assert item_mock.dtype.called
    assert item_mock.output_value.called


class _Item:
    """A minimal numeric FIX item for the wrap/sync math (MagicMock can't do
    real arithmetic on .min / .max / .value)."""
    def __init__(self, value=0.0, mn=0.0, mx=359.9):
        self.value = value
        self.min = mn
        self.max = mx
        self.dtype = float
        self.output_called = False

    def output_value(self):
        self.output_called = True


# changeValueWrap wraps within [min, max] instead of clamping. Without a
# period the span is max - min + 1, every value of an index key, whose max is
# its highest value (fix-gateway BRF38): MAPSTYLE 0..1 steps 0, 1, 0, and
# MAPNDMODE 0..2 steps 0, 1, 2, 0 either way round.
def test_changeValueWrap_without_period_steps_every_index_value(fix_mock):
    item = _Item(0, 0, 1)
    item.dtype = int
    fix_mock.db.get_item.return_value = item
    seen = []
    for _ in range(3):
        pyefis.hmi.functions.changeValueWrap("MAPSTYLE, 1")
        seen.append(item.value)
    assert seen == [1, 0, 1]
    assert item.output_called
    item = _Item(0, 0, 2)
    item.dtype = int
    fix_mock.db.get_item.return_value = item
    seen = []
    for _ in range(4):
        pyefis.hmi.functions.changeValueWrap("MAPNDMODE, -1")
        seen.append(item.value)
    assert seen == [2, 1, 0, 2]


# DSP2b (AER-6707): a declared 360 period makes HEADBUG a real circle.
def test_changeValueWrap_period_360_down_across_zero(fix_mock):
    item = _Item(0.0, 0.0, 359.9)
    fix_mock.db.get_item.return_value = item
    pyefis.hmi.functions.changeValueWrap("HEADBUG, -1, 360")
    assert item.value == 359.0
    assert item.output_called


def test_changeValueWrap_period_360_up_across_max(fix_mock):
    item = _Item(359.0, 0.0, 359.9)
    fix_mock.db.get_item.return_value = item
    pyefis.hmi.functions.changeValueWrap("HEADBUG, 1, 360")
    assert item.value == 0.0
    item.value = 357.0
    pyefis.hmi.functions.changeValueWrap("HEADBUG, 5, 360")
    assert item.value == 2.0


def test_changeValueWrap_period_360_stays_on_whole_degrees(fix_mock):
    # Ten presses down from 005 never leave a whole degree (the 359.9 span
    # left every press after the wrap 0.1 off).
    item = _Item(5.0, 0.0, 359.9)
    fix_mock.db.get_item.return_value = item
    seen = []
    for _ in range(10):
        pyefis.hmi.functions.changeValueWrap("HEADBUG, -1, 360")
        seen.append(item.value)
    assert seen == [4.0, 3.0, 2.0, 1.0, 0.0, 359.0, 358.0, 357.0, 356.0, 355.0]


def test_changeValueWrap_within_range_is_plain_add(fix_mock):
    item = _Item(100.0, 0.0, 359.9)
    fix_mock.db.get_item.return_value = item
    pyefis.hmi.functions.changeValueWrap("HEADBUG, 20, 360")
    assert round(item.value, 1) == 120.0


# NAVSRC is 0..3 on the bus, 3 being GPS2. The shipped CDI SRC action declares
# the span 3, so it cycles 0, 1, 2 and never reaches 3; without the span it
# would now step to GPS2 (BRF38).
def test_changeValueWrap_navsrc_cycles_0_1_2(fix_mock):
    item = _Item(0, 0, 3)
    item.dtype = int
    fix_mock.db.get_item.return_value = item
    seen = []
    for _ in range(4):
        pyefis.hmi.functions.changeValueWrap("NAVSRC, 1, 3")
        seen.append(item.value)
    assert seen == [1, 2, 0, 1]
    item.value = 0
    seen = []
    for _ in range(4):
        pyefis.hmi.functions.changeValueWrap("NAVSRC, 1")
        seen.append(item.value)
    assert seen == [1, 2, 3, 0]


def _nd_items(nd, orient):
    """MAPNDMODE (int 0..2, fix-gateway map.yaml) and MAPORIENT, by name."""
    items = {"MAPNDMODE": _Item(nd, 0, 2), "MAPORIENT": _Item(orient, 0, 1)}
    for item in items.values():
        item.dtype = int
    return items


# NDNUP1: "skip V while KEY W" steps over V while KEY holds W.  North up
# skips the arc (1): off, ctr, off.  Track up keeps off, arc, ctr.
@pytest.mark.parametrize("orient, cycle", [(0, [1, 2, 0, 1]), (1, [2, 0, 2, 0])],
                         ids=["track-up", "north-up"])
def test_changeValueWrap_skip_while(fix_mock, orient, cycle):
    items = _nd_items(0, orient)
    fix_mock.db.get_item.side_effect = items.__getitem__
    seen = []
    for _ in range(4):
        pyefis.hmi.functions.changeValueWrap(
            "MAPNDMODE, 1, 3, skip 1 while MAPORIENT 1")
        seen.append(items["MAPNDMODE"].value)
    assert seen == cycle


# NDNUP1: a held arc in north up is not rewritten; the next step leaves it
# for ctr.
def test_changeValueWrap_skip_leaves_a_held_value(fix_mock):
    items = _nd_items(1, 1)
    fix_mock.db.get_item.side_effect = items.__getitem__
    pyefis.hmi.functions.changeValueWrap(
        "MAPNDMODE, 1, 3, skip 1 while MAPORIENT 1")
    assert items["MAPNDMODE"].value == 2


@pytest.mark.parametrize("clause", ["skip 1", "skip 1 while MAPORIENT",
                                    "skip one while MAPORIENT 1",
                                    "1 while MAPORIENT 1"])
def test_changeValueWrap_refuses_a_malformed_skip(fix_mock, clause):
    items = _nd_items(0, 1)
    fix_mock.db.get_item.side_effect = items.__getitem__
    with pytest.raises(ValueError):
        pyefis.hmi.functions.changeValueWrap("MAPNDMODE, 1, 3, " + clause)
    assert items["MAPNDMODE"].value == 0


def _wrap_args_shipped():
    """Every 'change value wrap' arg in the shipped buttons and databindings."""
    import pathlib
    import yaml
    cfg = pathlib.Path(pyefis.hmi.functions.__file__).resolve().parents[1] / "config"
    out = []
    for f in sorted((cfg / "buttons").glob("*.yaml")):
        for cond in (yaml.safe_load(f.read_text()) or {}).get("conditions", []) or []:
            for act in cond.get("actions", []) or []:
                if "change value wrap" in act:
                    out.append((f.name, act["change value wrap"]))
    db = yaml.safe_load((cfg / "databindings" / "stock.yaml").read_text())
    for b in db["items"]:
        if isinstance(b, dict) and b.get("action") == "change value wrap":
            out.append(("databindings/stock.yaml", b["args"]))
    return out


# The shipped heading-bug controls declare the 360 circle (button files and the
# panel databindings alike); CDI SRC declares its three sources, NAV1, NAV2
# and GPS (BRF38).
def test_shipped_wrap_actions_declare_their_circle():
    args = _wrap_args_shipped()
    headbug = [(f, a) for f, a in args if a.split(",")[0].strip() == "HEADBUG"]
    navsrc = [(f, a) for f, a in args if a.split(",")[0].strip() == "NAVSRC"]
    assert len(headbug) >= 4, headbug
    assert navsrc, args
    for f, a in headbug:
        parts = [p.strip() for p in a.split(",")]
        assert len(parts) == 3 and float(parts[2]) == 360.0, (f, a)
    for f, a in navsrc:
        parts = [p.strip() for p in a.split(",")]
        assert len(parts) == 3 and float(parts[2]) == 3.0, (f, a)


# BRF38: no shipped wrap leans on the default span, so a value fix-gateway adds
# to a key's range later never joins a button's cycle.
def test_every_shipped_wrap_action_gives_its_period():
    args = _wrap_args_shipped()
    assert len(args) >= 10, args
    for f, a in args:
        assert len(a.split(",")) >= 3, (f, a)


# syncValue copies the source key's value into the destination key.
def test_syncValue(fix_mock):
    dest = _Item(0.0)
    src = _Item(287.0)
    fix_mock.db.get_item.side_effect = lambda k: {"HEADBUG": dest, "HEAD": src}[k.strip()]
    pyefis.hmi.functions.syncValue("HEADBUG, HEAD")
    assert dest.value == 287.0
    assert dest.output_called


# Test for toggleBool function
def test_toggleBool(fix_mock):
    # Mocking the arg for toggleBool
    arg = "key"
    # Setting up the mock for the item
    item_mock = MagicMock()
    item_mock.value = False
    fix_mock.db.get_item.return_value = item_mock

    # Calling the function
    pyefis.hmi.functions.toggleBool(arg)

    # Assertions
    fix_mock.db.get_item.assert_called_once_with("key")
    assert item_mock.value == True
    assert item_mock.output_value.called
