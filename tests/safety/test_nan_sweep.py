"""NANDISP1 (FHA GW-7, O16): every instrument type survives NaN and +inf in
every float key, built on the value (a restart) and handed it live.

Architecture's ruling on the item (AER-8586) adds this sweep to the
per-widget tests in ``test_nan_display.py``: it covers instruments the
survey did not list, and any type added later. ``tools/nan_sweep.py`` runs
each type in its own process with no exception hook, so a raise is an
abort, as on the glass.
"""
import os
import re
from pathlib import Path

import pytest

from tools import nan_sweep

REPO = Path(__file__).resolve().parents[2]


def _database_dir():
    """fix-gateway's database files: required in CI (FIXGW_DATABASE_DIR),
    else from a local FIX_GATEWAY_SRC checkout."""
    path = nan_sweep.gateway_database_dir()
    if path and os.path.isdir(path):
        return path
    if os.environ.get("FIXGW_DATABASE_DIR"):
        pytest.fail(f"FIXGW_DATABASE_DIR={path} does not exist")
    pytest.skip("set FIX_GATEWAY_SRC to a fix-gateway checkout; CI sets "
                "FIXGW_DATABASE_DIR")


@pytest.mark.parametrize("value", nan_sweep.VALUES)
@pytest.mark.parametrize("instrument_type", nan_sweep.sweep_types())
def test_every_type_survives_a_non_finite_value(instrument_type, value):
    _database_dir()
    survived, line = nan_sweep.run(instrument_type, value)
    assert survived, line


def test_the_sweep_reaches_every_instrument_class():
    """Each class in instrument_table.INSTRUMENTS is built by a registry
    type the sweep builds, or is named in NOT_SWEPT_CLASSES with a reason."""
    from pyefis.screens.instrument_table import INSTRUMENTS
    factory = (REPO / "src" / "pyefis" / "screens"
               / "screenbuilder_factory.py").read_text()
    built = set(re.findall(r'instrument\("([A-Za-z_]+)"\)', factory))
    assert set(INSTRUMENTS) <= built | set(nan_sweep.NOT_SWEPT_CLASSES)
    assert not set(nan_sweep.NOT_SWEPT_CLASSES) - set(INSTRUMENTS)


def test_a_key_the_gateway_types_as_str_is_not_swept_as_a_float():
    """The sweep's dtypes come from fix-gateway, not render_instrument's
    float-for-everything auto-define."""
    types = nan_sweep.gateway_types(_database_dir())

    def real(key):
        return next(t for regex, t, _lo, _hi in types if regex.match(key))
    assert real("APMSG") == "str"
    assert real("FPLCOUNT") == "int"
    assert real("FPL7SPD") == "int"
    assert real("IAS") == "float"
