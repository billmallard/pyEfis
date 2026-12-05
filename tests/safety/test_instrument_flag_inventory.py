"""IFLAG1 (AER-6952): the instrument flag inventory stays true.

``docs/instrument_flag_inventory.md`` lists what every registry instrument draws
for each FIX quality state. This holds it to the registry (a new type needs a
row and a render) and to the committed renders' pixel counts
(``docs/images/aer6952_iflag/summary.json``, made by
``tools/render_flag_states.py``): a cell may say ``none`` (no cue) only where
the render is identical to its baseline, and must say something else where it
is not. The renders are not regenerated here; a widget change that alters a
state's look is caught when its author re-runs the tool, as the README says.
"""
import json
import re
from pathlib import Path

import pytest

from pyefis.screens.screenbuilder_factory import REGISTRY

REPO = Path(__file__).resolve().parents[2]
DOC = REPO / "docs" / "instrument_flag_inventory.md"
EVIDENCE = REPO / "docs" / "images" / "aer6952_iflag"
SUMMARY = json.loads((EVIDENCE / "summary.json").read_text())

# Table columns, and the summary state each state column is checked against.
COLUMNS = ("type", "keys", "never", "old", "bad", "fail", "missing", "gap",
           "sheet")
CHECKED = {"never": "diff_vs_zero", "old": "diff_vs_normal",
           "bad": "diff_vs_normal", "fail": "diff_vs_normal"}


def _table(marker):
    text = DOC.read_text()
    body = text.split(f"<!-- {marker}:start -->")[1].split(
        f"<!-- {marker}:end -->")[0]
    rows = [line for line in body.strip().splitlines()[2:]]
    return [[c.strip() for c in row.strip().strip("|").split("|")]
            for row in rows]


ROWS = {r[0].strip("`"): dict(zip(COLUMNS, r)) for r in _table("iflag-table")}


def test_every_row_has_every_column():
    for row in _table("iflag-table"):
        assert len(row) == len(COLUMNS), row[0]


def test_one_row_per_registry_type():
    assert set(ROWS) == set(REGISTRY)


def test_every_registry_type_was_rendered():
    assert set(SUMMARY) == set(REGISTRY)


@pytest.mark.parametrize("type_", sorted(REGISTRY))
def test_sheet_link_exists_with_its_sidecar(type_):
    link = re.search(r"\]\((images/aer6952_iflag/[^)]+\.png)\)",
                     ROWS[type_]["sheet"])
    assert link, type_
    sheet = DOC.parent / link.group(1)
    assert sheet.name == f"{type_}.png"
    assert sheet.exists() and Path(str(sheet) + ".json").exists()


@pytest.mark.parametrize("type_", sorted(REGISTRY))
def test_gap_is_yes_with_an_item_or_no(type_):
    gap = ROWS[type_]["gap"]
    assert re.match(r"^(yes|no)\b", gap), gap
    if gap.startswith("yes"):
        assert re.search(r"IFLAG\d+", gap), gap
        for item in re.findall(r"IFLAG\d+", gap):
            assert f"| {item} |" in DOC.read_text(), f"{item} has no gap row"


@pytest.mark.parametrize("type_", sorted(REGISTRY))
@pytest.mark.parametrize("column", sorted(CHECKED))
def test_a_no_cue_cell_matches_an_identical_render(type_, column):
    """``none``/``n/a`` exactly where the render did not change."""
    state = SUMMARY[type_]["states"][column]
    cell = ROWS[type_][column]
    if state["kind"] != "render":
        assert cell.startswith("n/a"), (type_, column, state["kind"])
        return
    unchanged = state[CHECKED[column]] == 0
    says_nothing = cell.startswith(("none", "n/a", "nothing drawn"))
    if unchanged:
        # A widget that draws nothing in the baseline (a blank strip) can
        # only say so; it may not claim a cue the render does not show.
        assert says_nothing or cell.startswith("as "), (type_, column, cell)
    else:
        assert not cell.startswith("none"), (type_, column, cell)


@pytest.mark.parametrize("type_", sorted(REGISTRY))
def test_screen_lost_exactly_where_the_constructor_raised(type_):
    kind = SUMMARY[type_]["states"]["missing"]["kind"]
    cell = ROWS[type_]["missing"]
    if kind.startswith("raises"):
        assert cell.startswith("screen lost"), (type_, cell)
    elif kind == "render":
        assert "screen lost" not in cell, (type_, cell)


def test_boot_table_lists_exactly_the_boot_differences():
    differs = {}
    for type_, row in SUMMARY.items():
        states = row["states"]
        for flag in ("old", "bad", "fail"):
            live = states[flag].get("diff_vs_normal")
            boot = states[flag + "_boot"].get("diff_vs_normal")
            if live != boot:
                differs.setdefault(type_, set()).add(flag)
    listed = {r[0].strip("`"): {s.strip() for s in r[1].split(",")}
              for r in _table("iflag-boot")}
    assert listed == differs


def test_every_render_is_deterministic():
    """A pair of identical renders is what makes "none" mean no cue."""
    for type_, row in SUMMARY.items():
        normal2 = row["states"]["normal2"]
        if normal2["kind"] == "render":
            assert normal2["diff_vs_normal"] == 0, type_
