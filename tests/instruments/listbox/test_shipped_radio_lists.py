"""Every shipped radio list tunes what its labels say (BRF5, pyEfis#786).

A list entry's ``set:`` block is written to the FIX database as-is when the
pilot selects the row.  ``COMACTFREQSETd`` and ``COMSTDFREQSETd`` are ints in
kHz (fix-gateway ``database/com_radio.yaml``: 122800 is 122.800 MHz), so an
entry of ``122.900`` is stored as 122 and ``12050`` asks for 12.050 MHz.  This
test reads every list file the way ``ListBox`` does and checks each COM tune
is an int kHz in the VHF COM band and equals the frequency its row shows.
"""

import pathlib
import re

import pytest
import yaml

LISTS_DIR = (
    pathlib.Path(__file__).resolve().parents[3] / "src" / "pyefis" / "config" / "lists"
)

# The COM keys a list may tune, both int kHz.
COM_SET_KEY = re.compile(r"^COM(ACT|STD)FREQSET")

# VHF aeronautical COM band: 118.000 to 136.990 MHz (the last 8.33 kHz
# channel name), in kHz.
COM_BAND_KHZ = (118000, 136990)

LABEL_MHZ = re.compile(r"^\s*(\d{3}\.\d{1,3})\s*mhz\s*$", re.IGNORECASE)


def _shipped_lists():
    files = sorted(LISTS_DIR.rglob("*.yaml"))
    out = []
    for path in files:
        with open(path) as f:
            doc = yaml.load(f, Loader=yaml.SafeLoader)
        # listbox.yaml is a screen include, not a list: it has no `list` key.
        if isinstance(doc, dict) and "list" in doc:
            out.append((path, doc))
    return out


def _com_tunes():
    for path, doc in _shipped_lists():
        rel = path.relative_to(LISTS_DIR)
        for entry in doc["list"]:
            for key, val in (entry.get("set") or {}).items():
                if COM_SET_KEY.match(key):
                    yield pytest.param(
                        entry, key, val, id=f"{rel}:{entry.get('Name')}:{key}"
                    )


TUNES = list(_com_tunes())


def test_the_shipped_lists_are_found():
    names = {p.name for p, _ in _shipped_lists()}
    assert {"favorites.yaml", "ohio.yaml"} <= names
    assert len(TUNES) >= 13


@pytest.mark.parametrize("entry,key,val", TUNES)
def test_com_tune_is_int_khz_in_band(entry, key, val):
    # bool is an int subclass; a `true` here is still a broken entry.
    assert type(val) is int, f"{key}: {val!r} is not an int kHz"
    lo, hi = COM_BAND_KHZ
    assert lo <= val <= hi, f"{key}: {val} kHz is outside the VHF COM band"


@pytest.mark.parametrize("entry,key,val", TUNES)
def test_com_tune_matches_its_label(entry, key, val):
    label = entry.get("Frequency")
    m = LABEL_MHZ.match(str(label))
    assert m, f"Frequency label {label!r} is not '<MHz> Mhz'"
    assert val == round(float(m.group(1)) * 1000), (
        f"{entry.get('Name')}: label {label!r} but tunes {val!r}"
    )
