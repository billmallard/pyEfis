"""The pitch span default is per type (SVSFOV2, AER-9257).

Both ``virtual_vfr`` and ``atitude_indicator`` build the same AI widget. Bill
ruled on 2026-12-27 that the synthetic-vision view defaults to a 30 deg
``pitchDegreesShown``, the span the terrain's horizontal scale is pinned to,
so terrain is drawn at its true shape. That reverses AER-1973's 50 for
``virtual_vfr`` only; the plain Attitude Indicator keeps 50 and 25.

Each case runs the builder and then ``apply_options``, the order a screen
uses, so an explicit option is shown to win over the type default.
"""
from types import SimpleNamespace

import pytest

import pyefis.hmi as hmi
from pyefis.screens import screenbuilder_factory as factory
from pyefis.screens.screenbuilder_options import apply_options


@pytest.fixture(autouse=True)
def hmi_actions():
    hmi.initialize({})
    yield


def _build(qtbot, inst_type, options):
    config = {"type": inst_type, "options": dict(options)}
    widget = factory.REGISTRY[inst_type].builder(
        None, config, font_percent=0.05, font_family="DejaVu Sans Condensed",
        replace=None)
    qtbot.addWidget(widget)
    screen = SimpleNamespace(instruments=[widget], encoder_list=[])
    apply_options(screen, 0, config)
    return widget


@pytest.mark.parametrize("inst_type, options, span, labels", [
    # No pitch option set: each type's own default.
    ("virtual_vfr", {"svs_enabled": False}, 30, 15),
    ("atitude_indicator", {}, 50, 25),
    # An explicit span wins on both, and the label range follows it at half
    # on the synthetic-vision view, so a panel that sets only 50 keeps +-25.
    ("virtual_vfr", {"svs_enabled": False, "pitchDegreesShown": 50}, 50, 25),
    ("virtual_vfr", {"svs_enabled": False, "pitchDegreesShown": "40"}, 40, 20),
    ("atitude_indicator", {"pitchDegreesShown": 30}, 30, 25),
    # An explicit label range wins over the derived one.
    ("virtual_vfr", {"svs_enabled": False, "pitchDegreesShown": 50,
                     "visiblePitchAngle": 8}, 50, 8),
    ("atitude_indicator", {"visiblePitchAngle": 8}, 50, 8),
])
def test_pitch_span_default_per_type(fix, qtbot, inst_type, options, span,
                                     labels):
    widget = _build(qtbot, inst_type, options)
    assert widget.pitchDegreesShown == span
    assert widget.visiblePitchAngle == labels


def test_registry_defaults_differ_per_type():
    """The editor seeds what each widget uses: 30/15 on the synthetic-vision
    view, 50/25 on the Attitude Indicator."""
    def defaults(t):
        props = {p.name: p.default for p in factory.REGISTRY[t].properties}
        return props["pitchDegreesShown"], props["visiblePitchAngle"]
    assert defaults("virtual_vfr") == (30, 15)
    assert defaults("atitude_indicator") == (50, 25)


def test_svs_span_is_the_terrain_pin():
    """True shape needs the default span to be the span the terrain's
    horizontal scale is pinned to. screens/ is core and does not import the
    projection module at run time, so the two literals are held equal here."""
    from pyefis.instruments.ai import projection
    assert factory.SVS_PITCH_DEGREES_SHOWN == projection.TERRAIN_HFOV_PITCH_DEG
