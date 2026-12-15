"""
Headless unit tests for pyefis.screens.screenbuilder.Screen.

Tests verify that init_screen() correctly:
  - Populates the instruments dict from a YAML layout
  - Handles disabled instruments
  - Handles static_text, heading_display, and value_text instrument types

All tests run in the offscreen Qt platform (no physical display required).
The pyavtools.fix mock from conftest.py is used so no FIX server is needed.
"""
import pytest
import re
import time
from pathlib import Path
from PyQt6.QtGui import QColor, QPalette, QPixmap
from PyQt6.QtWidgets import QApplication, QTabBar, QWidget

import pyefis.hmi as hmi
from pyefis.screens import screenbuilder
from pyefis.screens import screenbuilder_factory
from pyefis.screens.screenbuilder import Screen
from pyefis.instruments.ai import svs as svs_module
from pyefis.instruments import weston as weston_module


# ── Minimal QWidget parent ────────────────────────────────────────────────────

class _TestParent(QWidget):
    """A real QWidget with the interface that screenbuilder.Screen needs."""

    def __init__(self, screen_config: dict, config_path: str = "", preferences=None):
        super().__init__()
        self._screen_config = screen_config
        self.config_path = config_path
        self.nodeID = 1
        self.preferences = {
            "style": {"basic": True, "dseg": False, "segmented": False, "ghost": False},
            "styles": {},
            "gauges": {},
            "enabled": {},
            "includes": {},
            "buttons": {},
        }
        if preferences:
            for key, value in preferences.items():
                if isinstance(value, dict) and isinstance(self.preferences.get(key), dict):
                    self.preferences[key].update(value)
                else:
                    self.preferences[key] = value

    def get_config_item(self, child, key):
        return self._screen_config.get(key)

    def getRunningScreen(self):
        return "TEST"

    def palette(self):
        return super().palette()


# ── Minimal config helpers ────────────────────────────────────────────────────

_MINIMAL_LAYOUT = {
    "rows": 10,
    "columns": 10,
}


def _config_with_instruments(instruments: list) -> dict:
    return {
        "layout": _MINIMAL_LAYOUT,
        "instruments": instruments,
        "encoder": None,
        "encoder_button": None,
        "encoder_timeout": None,
    }


@pytest.fixture(autouse=True)
def hmi_actions():
    """Real HMI signal object used by widgets that subscribe during construction."""
    hmi.initialize({})
    yield


class _SelectableWidget(QWidget):
    """Small real QWidget used to exercise Screen's encoder routing."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.highlight_calls = []
        self.changed_calls = []
        self.clicked_calls = 0
        self.select_calls = 0
        self.changed_return = False
        self.clicked_return = False
        self.select_return = False

    def enc_selectable(self):
        return True

    def enc_highlight(self, onoff):
        self.highlight_calls.append(onoff)

    def enc_changed(self, value):
        self.changed_calls.append(value)
        return self.changed_return

    def enc_clicked(self):
        self.clicked_calls += 1
        return self.clicked_return

    def enc_select(self):
        self.select_calls += 1
        return self.select_return


class _RatioWidget(QWidget):
    """Small real QWidget used to verify layout math without a gauge dependency."""

    def __init__(self, parent=None, ratio=1):
        super().__init__(parent)
        self.ratio = ratio
        self.setup_gauge_calls = 0

    def getRatio(self):
        return self.ratio

    def setupGauge(self):
        self.setup_gauge_calls += 1


class _FakeTimer:
    def __init__(self, interval):
        self.interval = interval
        self.callbacks = []
        self.started = False

    def add_callback(self, callback):
        self.callbacks.append(callback)

    def start(self):
        self.started = True


class _FakeSchedulerState:
    def __init__(self):
        self.timers = []

    def getTimer(self, interval):
        for timer in self.timers:
            if timer.interval == interval:
                return timer
        return None


class _FakeSchedulerModule:
    IntervalTimer = _FakeTimer

    def __init__(self):
        self.scheduler = _FakeSchedulerState()
        self.initialized = False

    def initialize(self):
        self.initialized = True


class _FakeWeston(QWidget):
    """Captures Weston construction arguments without starting an external compositor."""

    calls = []

    def __init__(self, parent=None, **kwargs):
        super().__init__(parent)
        self.kwargs = kwargs
        self.calls.append(kwargs)


# ── Tests ─────────────────────────────────────────────────────────────────────

class TestScreenBuilderInit:

    def test_empty_screen_no_instruments(self, fix, qtbot):
        """A screen with an empty instrument list initialises without error."""
        config = _config_with_instruments([])
        parent = _TestParent(config)

        screen = Screen(parent)
        qtbot.addWidget(screen)
        screen.resize(800, 480)
        screen.init_screen()

        assert screen.init is True
        assert len(screen.instruments) == 0

    def test_static_text_instrument_loaded(self, fix, qtbot):
        """A static_text instrument populates instruments dict at index 0."""
        config = _config_with_instruments([
            {
                "type": "static_text",
                "row": 0,
                "column": 0,
                "options": {"text": "MAOS"},
            }
        ])
        parent = _TestParent(config)

        screen = Screen(parent)
        qtbot.addWidget(screen)
        screen.resize(800, 480)
        screen.init_screen()

        assert screen.init is True
        assert 0 in screen.instruments

    def test_instrument_count_matches_config(self, fix, qtbot):
        """Three instruments → instruments dict has three entries."""
        config = _config_with_instruments([
            {"type": "static_text", "row": 0, "column": 0,
             "options": {"text": "A"}},
            {"type": "static_text", "row": 0, "column": 5,
             "options": {"text": "B"}},
            {"type": "static_text", "row": 5, "column": 0,
             "options": {"text": "C"}},
        ])
        parent = _TestParent(config)
        screen = Screen(parent)
        qtbot.addWidget(screen)
        screen.resize(800, 480)
        screen.init_screen()

        assert len(screen.instruments) == 3

    def test_disabled_bool_true_instrument_skipped(self, fix, qtbot):
        """An instrument with disabled: true is not added to instruments."""
        config = _config_with_instruments([
            {"type": "static_text", "row": 0, "column": 0,
             "options": {"text": "Visible"}},
            {"type": "static_text", "row": 0, "column": 5,
             "disabled": True,
             "options": {"text": "Hidden"}},
        ])
        parent = _TestParent(config)
        screen = Screen(parent)
        qtbot.addWidget(screen)
        screen.resize(800, 480)
        screen.init_screen()

        assert len(screen.instruments) == 1

    def test_disabled_bool_false_instrument_included(self, fix, qtbot):
        """An instrument with disabled: false is included."""
        config = _config_with_instruments([
            {"type": "static_text", "row": 0, "column": 0,
             "disabled": False,
             "options": {"text": "Visible"}},
        ])
        parent = _TestParent(config)
        screen = Screen(parent)
        qtbot.addWidget(screen)
        screen.resize(800, 480)
        screen.init_screen()

        assert len(screen.instruments) == 1

    def test_heading_display_instrument_loaded(self, fix, qtbot):
        """A heading_display instrument is created and added to instruments."""
        config = _config_with_instruments([
            {"type": "heading_display", "row": 0, "column": 0},
        ])
        parent = _TestParent(config)
        screen = Screen(parent)
        qtbot.addWidget(screen)
        screen.resize(800, 480)
        screen.init_screen()

        assert 0 in screen.instruments
        # Verify it's not None — was instantiated
        assert screen.instruments[0] is not None

    def test_value_text_instrument_loaded(self, fix, qtbot):
        """A value_text instrument is created and added to instruments."""
        config = _config_with_instruments([
            {"type": "value_text", "row": 0, "column": 0},
        ])
        parent = _TestParent(config)
        screen = Screen(parent)
        qtbot.addWidget(screen)
        screen.resize(800, 480)
        screen.init_screen()

        assert 0 in screen.instruments
        assert screen.instruments[0] is not None

    def test_init_flag_is_false_before_init_screen(self, fix, qtbot):
        """init attribute starts False and is set True by init_screen()."""
        config = _config_with_instruments([])
        parent = _TestParent(config)
        screen = Screen(parent)
        qtbot.addWidget(screen)
        screen.resize(800, 480)

        assert screen.init is False
        screen.init_screen()
        assert screen.init is True

    def test_wind_display_instrument_loaded(self, fix, qtbot):
        """A wind_display instrument is created and added to instruments."""
        config = _config_with_instruments([
            {"type": "wind_display", "row": 0, "column": 0},
        ])
        parent = _TestParent(config)
        screen = Screen(parent)
        qtbot.addWidget(screen)
        screen.resize(800, 480)
        screen.init_screen()

        assert 0 in screen.instruments
        assert screen.instruments[0] is not None

    def test_wind_display_skipped_when_pref_false(self, fix, qtbot):
        """`disabled: WIND_DISPLAY` skips the widget when enabled.WIND_DISPLAY is False.

        Regression: end users must be able to turn wind off in preferences without
        any error from screenbuilder, and without the widget being instantiated.
        """
        config = _config_with_instruments([
            {"type": "wind_display", "row": 0, "column": 0,
             "disabled": "WIND_DISPLAY"},
        ])
        parent = _TestParent(config)
        parent.preferences["enabled"]["WIND_DISPLAY"] = False
        screen = Screen(parent)
        qtbot.addWidget(screen)
        screen.resize(800, 480)
        screen.init_screen()

        assert screen.init is True
        assert len(screen.instruments) == 0

    def test_wind_display_included_when_pref_true(self, fix, qtbot):
        """`disabled: WIND_DISPLAY` keeps the widget when enabled.WIND_DISPLAY is True."""
        config = _config_with_instruments([
            {"type": "wind_display", "row": 0, "column": 0,
             "disabled": "WIND_DISPLAY"},
        ])
        parent = _TestParent(config)
        parent.preferences["enabled"]["WIND_DISPLAY"] = True
        screen = Screen(parent)
        qtbot.addWidget(screen)
        screen.resize(800, 480)
        screen.init_screen()

        assert 0 in screen.instruments
        assert screen.instruments[0] is not None

    def test_wind_display_built_when_fix_keys_missing(self, fix, qtbot, monkeypatch):
        """End-to-end: wind enabled in prefs, but gateway never published HWIND/XWIND.

        screenbuilder must build the widget without raising; the widget itself
        catches the KeyError and renders fail-state dashes. Combined regression
        for the disabled-pref path + the missing-keys widget path.
        """
        real_get_item = fix.db.get_item

        def get_item_no_wind(key, *args, **kwargs):
            if key in ("HWIND", "XWIND"):
                raise KeyError(key)
            return real_get_item(key, *args, **kwargs)

        monkeypatch.setattr(fix.db, "get_item", get_item_no_wind)

        config = _config_with_instruments([
            {"type": "wind_display", "row": 0, "column": 0,
             "disabled": "WIND_DISPLAY"},
        ])
        parent = _TestParent(config)
        parent.preferences["enabled"]["WIND_DISPLAY"] = True
        screen = Screen(parent)
        qtbot.addWidget(screen)
        screen.resize(800, 480)
        screen.init_screen()

        widget = screen.instruments[0]
        assert widget is not None
        assert widget._hwind_fail is True
        assert widget._xwind_fail is True

    def test_initscreen_idempotent_via_resize(self, fix, qtbot):
        """Calling initScreen() twice (via resize) does not raise an exception."""
        config = _config_with_instruments([
            {"type": "static_text", "row": 0, "column": 0,
             "options": {"text": "MAOS"}},
        ])
        parent = _TestParent(config)
        screen = Screen(parent)
        qtbot.addWidget(screen)
        screen.resize(800, 480)
        screen.init_screen()
        # A second call to init_screen when already init should be safe
        screen.initScreen()  # This is the public alias that guards with `if not self.init`
        assert screen.init is True

    @pytest.mark.parametrize(
        "instrument",
        [
            {"type": "airspeed_dial", "row": 0, "column": 0},
            {"type": "airspeed_box", "row": 0, "column": 0},
            {"type": "airspeed_tape", "row": 0, "column": 0},
            {"type": "airspeed_trend_tape", "row": 0, "column": 0},
            {"type": "altimeter_dial", "row": 0, "column": 0},
            {"type": "altimeter_tape", "row": 0, "column": 0},
            {"type": "altimeter_trend_tape", "row": 0, "column": 0},
            {"type": "atitude_indicator", "row": 0, "column": 0},
            {"type": "heading_tape", "row": 0, "column": 0},
            {"type": "horizontal_situation_indicator", "row": 0, "column": 0},
            {"type": "numeric_display", "row": 0, "column": 0},
            {"type": "turn_coordinator", "row": 0, "column": 0},
            {"type": "vsi_dial", "row": 0, "column": 0},
            {"type": "vsi_pfd", "row": 0, "column": 0},
            {"type": "arc_gauge", "row": 0, "column": 0},
            {"type": "horizontal_bar_gauge", "row": 0, "column": 0},
            {"type": "vertical_bar_gauge", "row": 0, "column": 0},
            {
                "type": "button",
                "row": 0,
                "column": 0,
                "options": {"config": "simple.yaml"},
            },
        ],
    )
    def test_common_real_instrument_types_are_constructed(self, fix, qtbot, instrument):
        """Screenbuilder can instantiate the core flight/gauge widgets from config."""
        config = _config_with_instruments([instrument])
        config_path = "tests/data/buttons" if instrument["type"] == "button" else ""
        parent = _TestParent(config, config_path=config_path)
        screen = Screen(parent)
        if instrument["type"] == "button":
            screen.screenName = "TEST"
        qtbot.addWidget(screen)
        screen.resize(800, 480)

        screen.init_screen()

        assert 0 in screen.instruments
        parent_ref = screen.instruments[0].parent
        if callable(parent_ref):
            parent_ref = parent_ref()
        assert parent_ref is screen

    def test_real_listbox_instrument_is_constructed_from_configured_list(self, fix, qtbot):
        config = _config_with_instruments([
            {
                "type": "listbox",
                "row": 0,
                "column": 0,
                "options": {
                    "lists": [
                        {"name": "Radio", "file": "tests/data/listbox/list1.yaml"},
                    ]
                },
            }
        ])
        screen = Screen(_TestParent(config, config_path="."))
        qtbot.addWidget(screen)
        screen.resize(800, 480)

        screen.init_screen()

        assert screen.instruments[0].active_list == "Radio"
        assert screen.instruments[0].rows > 0


class TestScreenColorPalette:
    """pyEfis#139 root cause (AER-664): Screen.__init__ hardcoded a black
    screenColor and never set a foreground role, so any stock Qt control
    relying on the inherited palette (rather than its own stylesheet) drew
    invisible text. The fix reads screenColor from config and derives
    WindowText/ButtonText/Button from it centrally."""

    def test_default_screen_color_is_unchanged_black(self, fix, qtbot):
        """No screenColor on the parent -> the historical (0, 0, 0) default,
        so an existing panel with no configured screenColor is unchanged."""
        screen = Screen(_TestParent(_config_with_instruments([])))
        qtbot.addWidget(screen)

        assert screen.screenColor == (0, 0, 0)
        assert screen.palette().color(QPalette.ColorRole.Window) == QColor(0, 0, 0)

    def test_default_black_background_gets_white_foreground(self, fix, qtbot):
        """The legibility floor: black (or any dark) screenColor must not
        leave WindowText/ButtonText at the invisible default."""
        screen = Screen(_TestParent(_config_with_instruments([])))
        qtbot.addWidget(screen)

        palette = screen.palette()
        assert palette.color(QPalette.ColorRole.WindowText) == QColor(255, 255, 255)
        assert palette.color(QPalette.ColorRole.ButtonText) == QColor(255, 255, 255)

    def test_screen_color_read_from_parent_config_string_form(self, fix, qtbot):
        """main.screenColor is stored as the literal string "(r,g,b)" (see
        config/main/default.yaml) -- Screen must parse that form, not just a
        real tuple."""
        parent = _TestParent(_config_with_instruments([]))
        parent.screenColor = "(240, 240, 240)"
        screen = Screen(parent)
        qtbot.addWidget(screen)

        assert screen.screenColor == (240, 240, 240)
        palette = screen.palette()
        assert palette.color(QPalette.ColorRole.Window) == QColor(240, 240, 240)
        assert palette.color(QPalette.ColorRole.Button) == QColor(240, 240, 240)
        # Light background -> black text/buttons, the other side of the
        # legibility floor.
        assert palette.color(QPalette.ColorRole.WindowText) == QColor(0, 0, 0)
        assert palette.color(QPalette.ColorRole.ButtonText) == QColor(0, 0, 0)

    def test_malformed_screen_color_falls_back_to_black(self, fix, qtbot):
        parent = _TestParent(_config_with_instruments([]))
        parent.screenColor = "not-a-color"
        screen = Screen(parent)
        qtbot.addWidget(screen)

        assert screen.screenColor == (0, 0, 0)

    def test_nested_tab_page_screen_inherits_the_same_screen_color(self, fix, qtbot):
        """tab_section builds each tab's page as its own Screen, sharing the
        SAME parent as the enclosing screen (config_parent = screen.parent)
        -- the resolved screenColor must match, not silently fall back to
        black for the nested case."""
        parent = _TestParent(_config_with_instruments([
            {
                "type": "tab_section",
                "row": 0, "column": 0,
                "span": {"rows": 10, "columns": 10},
                "options": {"default_tab": 0},
                "tabs": [
                    {"label": "A", "layout": {"rows": 1, "columns": 1},
                     "instruments": []},
                ],
            },
        ]))
        parent.screenColor = "(240, 240, 240)"
        screen = Screen(parent)
        qtbot.addWidget(screen)
        screen.resize(800, 480)
        screen.init_screen()

        tab_section = screen.instruments[0]
        page = tab_section._pages[0]
        assert page.screenColor == (240, 240, 240)


class TestScreenBuilderIncludes:

    def test_include_file_applies_replacements_and_relative_grid(self, fix, qtbot, tmp_path):
        include_file = tmp_path / "include.yaml"
        include_file.write_text(
            """
instruments:
  - type: static_text
    row: 1
    column: 2
    span:
      rows: 2
      columns: 3
    options:
      text: "{label}-{id}"
""",
            encoding="utf-8",
        )
        config = _config_with_instruments([
            {
                "type": "include,include.yaml",
                "row": 3,
                "column": 4,
                "span": {"rows": 4, "columns": 6},
                "replace": {"label": "ALT"},
            }
        ])
        parent = _TestParent(
            config,
            config_path=str(tmp_path),
            preferences={"includes": {"missing.yaml": None}},
        )
        screen = Screen(parent)
        qtbot.addWidget(screen)
        screen.resize(800, 480)

        screen.init_screen()

        assert screen.instruments[0].text == "ALT-1"
        assert screen.instrument_config[0]["row"] == pytest.approx(3 + (1 * 4 / 3))
        assert screen.instrument_config[0]["column"] == pytest.approx(4 + (2 * 6 / 5))
        assert screen.instrument_config[0]["span"]["rows"] == pytest.approx(2 * 4 / 3)
        assert screen.instrument_config[0]["span"]["columns"] == pytest.approx(3 * 6 / 5)

    def test_include_can_be_resolved_from_preferences(self, fix, qtbot, tmp_path):
        include_file = tmp_path / "aliased.yaml"
        include_file.write_text(
            """
instruments:
  - type: static_text
    row: 0
    column: 0
    options:
      text: Included
""",
            encoding="utf-8",
        )
        config = _config_with_instruments([
            {"type": "include,shared-panel", "row": 0, "column": 0}
        ])
        parent = _TestParent(
            config,
            config_path=str(tmp_path),
            preferences={"includes": {"shared-panel": "aliased.yaml"}},
        )
        screen = Screen(parent)
        qtbot.addWidget(screen)
        screen.resize(800, 480)

        screen.init_screen()

        assert screen.instruments[0].text == "Included"

    def test_nested_include_without_span_contributes_to_parent_scaling(self, fix, qtbot, tmp_path):
        grandchild = tmp_path / "grandchild.yaml"
        grandchild.write_text(
            """
instruments:
  - type: static_text
    row: 1
    column: 1
    span:
      rows: 3
      columns: 2
    options:
      text: Nested
""",
            encoding="utf-8",
        )
        child = tmp_path / "child.yaml"
        child.write_text(
            """
instruments:
  - type: include,grandchild.yaml
    row: 2
    column: 1
""",
            encoding="utf-8",
        )
        config = _config_with_instruments([
            {
                "type": "include,child.yaml",
                "row": 0,
                "column": 0,
                "span": {"rows": 10, "columns": 8},
            }
        ])
        screen = Screen(_TestParent(config, config_path=str(tmp_path)))
        qtbot.addWidget(screen)
        screen.resize(800, 480)

        screen.init_screen()

        assert screen.instruments[0].text == "Nested"
        assert screen.calc_includes({"type": "include,child.yaml"}, 10, 8) == [6, 4]
        assert screen.instrument_config[0]["row"] == pytest.approx(4.833333333333334)
        assert screen.instrument_config[0]["column"] == pytest.approx(3.333333333333333)

    def test_missing_include_raises_clear_error(self, fix, qtbot, tmp_path):
        config = _config_with_instruments([
            {"type": "include,missing.yaml", "row": 0, "column": 0}
        ])
        parent = _TestParent(
            config,
            config_path=str(tmp_path),
            preferences={"includes": {"missing.yaml": None}},
        )
        screen = Screen(parent)
        qtbot.addWidget(screen)

        with pytest.raises(Exception, match="Include file 'missing.yaml' not found"):
            screen.init_screen()

    def test_disabled_include_does_not_create_children(self, fix, qtbot, tmp_path):
        include_file = tmp_path / "disabled.yaml"
        include_file.write_text(
            """
instruments:
  - type: static_text
    row: 0
    column: 0
    options:
      text: Hidden
""",
            encoding="utf-8",
        )
        config = _config_with_instruments([
            {"type": "include,disabled.yaml", "disabled": True, "row": 0, "column": 0}
        ])
        parent = _TestParent(config, config_path=str(tmp_path))
        screen = Screen(parent)
        qtbot.addWidget(screen)

        screen.init_screen()

        assert screen.instruments == {}

    def test_non_string_non_bool_disabled_value_is_not_disabled(self, fix, qtbot, tmp_path):
        include_file = tmp_path / "numeric-disabled.yaml"
        include_file.write_text(
            """
instruments:
  - type: static_text
    disabled: 1
    row: 0
    column: 0
    options:
      text: Visible
""",
            encoding="utf-8",
        )
        config = _config_with_instruments([
            {"type": "include,numeric-disabled.yaml", "row": 0, "column": 0}
        ])
        screen = Screen(_TestParent(config, config_path=str(tmp_path)))
        qtbot.addWidget(screen)
        screen.resize(800, 480)

        screen.init_screen()

        assert screen.instruments[0].text == "Visible"

    @pytest.mark.parametrize(
        "disabled_value,enabled_preferences",
        [
            ("hidden-panel", {"hidden-panel": False}),
            ("not shown-panel", {"shown-panel": True}),
        ],
    )
    def test_disabled_include_preference_strings_skip_children(
        self, fix, qtbot, tmp_path, disabled_value, enabled_preferences
    ):
        include_file = tmp_path / "preference-disabled.yaml"
        include_file.write_text(
            """
instruments:
  - type: static_text
    row: 0
    column: 0
    options:
      text: Hidden
""",
            encoding="utf-8",
        )
        config = _config_with_instruments([
            {
                "type": "include,preference-disabled.yaml",
                "disabled": disabled_value,
                "row": 0,
                "column": 0,
            }
        ])
        screen = Screen(
            _TestParent(
                config,
                config_path=str(tmp_path),
                preferences={"enabled": enabled_preferences},
            )
        )
        qtbot.addWidget(screen)

        screen.init_screen()

        assert screen.instruments == {}

    @pytest.mark.parametrize(
        "child_disabled,enabled_preferences",
        [
            (True, {}),
            ("hidden-child", {"hidden-child": False}),
            ("not shown-child", {"shown-child": True}),
        ],
    )
    def test_disabled_included_children_are_skipped(
        self, fix, qtbot, tmp_path, child_disabled, enabled_preferences
    ):
        include_file = tmp_path / "child-disabled.yaml"
        include_file.write_text(
            f"""
instruments:
  - type: static_text
    disabled: {child_disabled if isinstance(child_disabled, bool) else repr(child_disabled)}
    row: 0
    column: 0
    options:
      text: Hidden
  - type: static_text
    row: 1
    column: 0
    options:
      text: Visible
""",
            encoding="utf-8",
        )
        config = _config_with_instruments([
            {"type": "include,child-disabled.yaml", "row": 0, "column": 0}
        ])
        screen = Screen(
            _TestParent(
                config,
                config_path=str(tmp_path),
                preferences={"enabled": enabled_preferences},
            )
        )
        qtbot.addWidget(screen)
        screen.resize(800, 480)

        screen.init_screen()

        assert [instrument.text for instrument in screen.instruments.values()] == ["Visible"]

    @pytest.mark.parametrize(
        "span,expected",
        [
            ({"rows": 3}, [5, 5]),
            ({"columns": 6}, [4, 7]),
            ({"rows": -1, "columns": -1}, [1, 4]),
        ],
    )
    def test_calc_includes_handles_partial_and_negative_spans(
        self, fix, qtbot, tmp_path, span, expected
    ):
        include_file = tmp_path / "span.yaml"
        span_yaml = "\n".join(f"      {key}: {value}" for key, value in span.items())
        include_file.write_text(
            f"""
instruments:
  - type: static_text
    row: 2
    column: 1
    span:
{span_yaml}
    options:
      text: Spanned
""",
            encoding="utf-8",
        )
        screen = Screen(_TestParent(_config_with_instruments([]), config_path=str(tmp_path)))
        qtbot.addWidget(screen)

        assert screen.calc_includes({"type": "include,span.yaml"}, 2, 4) == expected

    def test_calc_includes_handles_span_that_expands_columns_after_rows_are_set(
        self, fix, qtbot, tmp_path
    ):
        include_file = tmp_path / "wide-after-tall.yaml"
        include_file.write_text(
            """
instruments:
  - type: static_text
    row: 5
    column: 0
    span:
      rows: 2
      columns: 1
    options:
      text: Tall
  - type: static_text
    row: 0
    column: 3
    span:
      rows: 1
      columns: 3
    options:
      text: Wide
""",
            encoding="utf-8",
        )
        screen = Screen(_TestParent(_config_with_instruments([]), config_path=str(tmp_path)))
        qtbot.addWidget(screen)

        assert screen.calc_includes({"type": "include,wide-after-tall.yaml"}, 1, 4) == [7, 6]

    def test_calc_includes_nested_include_after_existing_span_uses_current_size(
        self, fix, qtbot, tmp_path
    ):
        grandchild = tmp_path / "grandchild-size.yaml"
        grandchild.write_text(
            """
instruments:
  - type: static_text
    row: 0
    column: 0
    span:
      rows: 4
      columns: 5
    options:
      text: Nested
""",
            encoding="utf-8",
        )
        child = tmp_path / "child-size.yaml"
        child.write_text(
            """
instruments:
  - type: static_text
    row: 0
    column: 0
    span:
      rows: 3
      columns: 2
    options:
      text: First
  - type: include,grandchild-size.yaml
    row: 1
    column: 1
""",
            encoding="utf-8",
        )
        screen = Screen(_TestParent(_config_with_instruments([]), config_path=str(tmp_path)))
        qtbot.addWidget(screen)

        assert screen.calc_includes({"type": "include,child-size.yaml"}, 1, 1) == [5, 6]

    @pytest.mark.parametrize(
        "disabled_value,enabled_preferences",
        [
            (True, {}),
            ("hidden-direct", {"hidden-direct": False}),
            ("not shown-direct", {"shown-direct": True}),
        ],
    )
    def test_load_instrument_skips_disabled_include_directly(
        self, fix, qtbot, tmp_path, disabled_value, enabled_preferences
    ):
        include_file = tmp_path / "direct-disabled.yaml"
        include_file.write_text(
            """
instruments:
  - type: static_text
    row: 0
    column: 0
    options:
      text: Hidden
""",
            encoding="utf-8",
        )
        screen = Screen(
            _TestParent(
                _config_with_instruments([]),
                config_path=str(tmp_path),
                preferences={"enabled": enabled_preferences},
            )
        )
        qtbot.addWidget(screen)
        screen.instruments = {}
        screen.instrument_config = {}
        screen.display_state_inst = {}

        count = screen.load_instrument(
            {
                "type": "include,direct-disabled.yaml",
                "disabled": disabled_value,
                "row": 0,
                "column": 0,
            },
            4,
        )

        assert count == 4
        assert screen.instruments == {}

    @pytest.mark.parametrize(
        "disabled_value,enabled_preferences",
        [
            (False, {}),
            ("shown-direct", {"shown-direct": True}),
            ("not hidden-direct", {"hidden-direct": False}),
        ],
    )
    def test_load_instrument_keeps_enabled_include_directly(
        self, fix, qtbot, tmp_path, disabled_value, enabled_preferences
    ):
        include_file = tmp_path / "direct-enabled.yaml"
        include_file.write_text(
            """
instruments:
  - type: static_text
    row: 0
    column: 0
    options:
      text: Visible
""",
            encoding="utf-8",
        )
        screen = Screen(
            _TestParent(
                _config_with_instruments([]),
                config_path=str(tmp_path),
                preferences={"enabled": enabled_preferences},
            )
        )
        qtbot.addWidget(screen)
        screen.instruments = {}
        screen.instrument_config = {}
        screen.display_state_inst = {}

        count = screen.load_instrument(
            {
                "type": "include,direct-enabled.yaml",
                "disabled": disabled_value,
                "row": 0,
                "column": 0,
            },
            0,
        )

        assert count == 1
        assert screen.instruments[0].text == "Visible"

    @pytest.mark.parametrize("disabled_value", [True, "hidden-nested"])
    def test_nested_disabled_include_returns_without_loading_children(
        self, fix, qtbot, tmp_path, disabled_value
    ):
        nested = tmp_path / "nested-disabled.yaml"
        nested.write_text(
            """
instruments:
  - type: static_text
    row: 0
    column: 0
    options:
      text: Hidden
""",
            encoding="utf-8",
        )
        parent = tmp_path / "parent-disabled.yaml"
        parent.write_text(
            f"""
instruments:
  - type: include,nested-disabled.yaml
    disabled: {disabled_value if isinstance(disabled_value, bool) else repr(disabled_value)}
    row: 0
    column: 0
""",
            encoding="utf-8",
        )
        config = _config_with_instruments([
            {"type": "include,parent-disabled.yaml", "row": 0, "column": 0}
        ])
        screen = Screen(
            _TestParent(
                config,
                config_path=str(tmp_path),
                preferences={"enabled": {"hidden-nested": False}},
            )
        )
        qtbot.addWidget(screen)

        screen.init_screen()

        assert screen.instruments == {}

    def test_instrument_specific_replacements_override_include_replacements(self, fix, qtbot, tmp_path):
        include_file = tmp_path / "replace.yaml"
        include_file.write_text(
            """
instruments:
  - type: static_text
    row: 0
    column: 0
    replace:
      label: CHILD
    options:
      text: "{label}-{id}"
""",
            encoding="utf-8",
        )
        config = _config_with_instruments([
            {
                "type": "include,replace.yaml",
                "row": 0,
                "column": 0,
                "replace": {"label": "PARENT"},
            }
        ])
        screen = Screen(_TestParent(config, config_path=str(tmp_path)))
        qtbot.addWidget(screen)
        screen.resize(800, 480)

        screen.init_screen()

        assert screen.instruments[0].text == "CHILD-1"

    def test_parent_display_state_is_inherited_and_child_state_can_override(self, fix, qtbot, tmp_path):
        include_file = tmp_path / "states.yaml"
        include_file.write_text(
            """
instruments:
  - type: static_text
    row: 0
    column: 0
    options:
      text: Parent
  - type: static_text
    display_state: 1
    row: 0
    column: 1
    options:
      text: Child
""",
            encoding="utf-8",
        )
        config = _config_with_instruments([
            {"type": "include,states.yaml", "display_state": 2, "row": 0, "column": 0}
        ])
        screen = Screen(_TestParent(config, config_path=str(tmp_path)))
        qtbot.addWidget(screen)
        screen.resize(800, 480)

        screen.init_screen()

        assert screen.display_state_inst[2] == [0]
        assert screen.display_state_inst[1] == [1]

    def test_load_instrument_with_existing_state_keeps_parent_state(self, fix, qtbot):
        screen = Screen(_TestParent(_config_with_instruments([])))
        qtbot.addWidget(screen)
        screen.instruments = {}
        screen.instrument_config = {}
        screen.display_state_inst = {3: []}

        count = screen.load_instrument(
            {
                "type": "static_text",
                "row": 0,
                "column": 0,
                "options": {"text": "Inherited"},
            },
            0,
            replacements={"{id}": "1"},
            state=3,
        )

        assert count == 1
        assert screen.display_state_inst[3] == [0]

    def test_load_instrument_missing_include_after_size_calculation_raises(self, fix, qtbot, tmp_path):
        screen = Screen(
            _TestParent(
                _config_with_instruments([]),
                config_path=str(tmp_path),
                preferences={"includes": {"missing-late.yaml": None}},
            )
        )
        qtbot.addWidget(screen)
        screen.instruments = {}
        screen.instrument_config = {}
        screen.display_state_inst = {}
        screen.calc_includes = lambda *args, **kwargs: [1, 1]

        with pytest.raises(Exception, match="Include file 'missing-late.yaml' not found"):
            screen.load_instrument({"type": "include,missing-late.yaml", "row": 0, "column": 0}, 0)


class TestScreenBuilderPreferencesAndOptions:

    def test_disabled_preference_string_controls_instrument_creation(self, fix, qtbot):
        config = _config_with_instruments([
            {
                "type": "static_text",
                "disabled": "hidden-feature",
                "row": 0,
                "column": 0,
                "options": {"text": "Hidden"},
            },
            {
                "type": "static_text",
                "disabled": "not enabled-feature",
                "row": 0,
                "column": 0,
                "options": {"text": "Also hidden"},
            },
            {
                "type": "static_text",
                "disabled": "shown-feature",
                "row": 0,
                "column": 0,
                "options": {"text": "Visible"},
            },
        ])
        parent = _TestParent(
            config,
            preferences={
                "enabled": {
                    "hidden-feature": False,
                    "enabled-feature": True,
                    "shown-feature": True,
                }
            },
        )
        screen = Screen(parent)
        qtbot.addWidget(screen)
        screen.resize(800, 480)

        screen.init_screen()

        assert [instrument.text for instrument in screen.instruments.values()] == ["Visible"]

    def test_top_level_not_disabled_false_preference_is_included(self, fix, qtbot):
        config = _config_with_instruments([
            {
                "type": "static_text",
                "disabled": "not hidden-feature",
                "row": 0,
                "column": 0,
                "options": {"text": "Visible"},
            }
        ])
        screen = Screen(
            _TestParent(config, preferences={"enabled": {"hidden-feature": False}})
        )
        qtbot.addWidget(screen)
        screen.resize(800, 480)

        screen.init_screen()

        assert screen.instruments[0].text == "Visible"

    def test_gauge_preferences_and_enabled_styles_are_merged_into_options(self, fix, qtbot):
        config = _config_with_instruments([
            {
                "type": "static_text",
                "preferences": "engine-1",
                "row": 0,
                "column": 0,
                "options": {"text": "EGT"},
            }
        ])
        parent = _TestParent(
            config,
            preferences={
                "style": {"basic": True, "night": True},
                "styles": {
                    "engine": {
                        "basic": {"font_family": "Liberation Sans"},
                    }
                },
                "gauges": {
                    "engine-1": {
                        "font_percent": 0.5,
                        "styles": {"night": {"alignment": "AlignRight"}},
                    }
                },
            },
        )
        screen = Screen(parent)
        qtbot.addWidget(screen)
        screen.resize(800, 480)

        screen.init_screen()

        widget = screen.instruments[0]
        assert widget.font_family == "Liberation Sans"
        assert widget.font_percent == 0.5
        assert widget.alignment == "AlignRight"

    def test_disabled_styles_and_none_preferences_are_ignored(self, fix, qtbot):
        config = _config_with_instruments([
            {
                "type": "static_text",
                "preferences": "engine-1",
                "row": 0,
                "column": 0,
                "options": {"text": "EGT"},
            }
        ])
        parent = _TestParent(
            config,
            preferences={
                "style": {"basic": False, "night": True},
                "styles": {
                    "engine": {
                        "basic": {"font_family": "Ignored"},
                        "night": None,
                    }
                },
                "gauges": {
                    "engine-1": {
                        "styles": {"basic": {"alignment": "Ignored"}, "night": None},
                    }
                },
            },
        )
        screen = Screen(parent)
        qtbot.addWidget(screen)
        screen.resize(800, 480)

        screen.init_screen()

        widget = screen.instruments[0]
        assert widget.font_family == "DejaVu Sans Condensed"
        assert widget.alignment != "Ignored"

    def test_preferences_without_matching_style_or_gauge_styles_use_defaults(self, fix, qtbot):
        config = _config_with_instruments([
            {
                "type": "static_text",
                "preferences": "missing-1",
                "row": 0,
                "column": 0,
                "options": {"text": "Missing"},
            },
            {
                "type": "static_text",
                "preferences": "plain-1",
                "row": 1,
                "column": 0,
                "options": {"text": "Plain"},
            },
        ])
        parent = _TestParent(
            config,
            preferences={
                "style": {"basic": True},
                "styles": {"other": {"basic": {"font_family": "Ignored"}}},
                "gauges": {"plain-1": {"font_percent": 0.25}},
            },
        )
        screen = Screen(parent)
        qtbot.addWidget(screen)
        screen.resize(800, 480)

        screen.init_screen()

        assert screen.instruments[0].font_family == "DejaVu Sans Condensed"
        assert screen.instruments[1].font_percent == 0.25

    def test_temperature_option_configures_numeric_unit_switching(self, fix, qtbot):
        config = _config_with_instruments([
            {
                "type": "numeric_display",
                "row": 0,
                "column": 0,
                "options": {"dbkey": "NUMOK", "temperature": True},
            }
        ])
        parent = _TestParent(config)
        screen = Screen(parent)
        qtbot.addWidget(screen)
        screen.resize(800, 480)

        screen.init_screen()

        widget = screen.instruments[0]
        assert widget.unitGroup == "Temperature"
        assert widget.unitsOverride1 == "°F"
        assert widget.unitsOverride2 == "°C"
        assert widget.conversionFunction1(0) == 32

    @pytest.mark.parametrize(
        "option,unit_group,unit1,unit2,converted",
        [
            ("pressure", "Pressure", "inHg", "hPa", pytest.approx(33.863889532610884)),
            ("altitude", "Altitude", "Ft", "M", pytest.approx(0.3047999902464003)),
        ],
    )
    def test_pressure_and_altitude_options_configure_numeric_unit_switching(
        self, fix, qtbot, option, unit_group, unit1, unit2, converted
    ):
        config = _config_with_instruments([
            {
                "type": "numeric_display",
                "row": 0,
                "column": 0,
                "options": {"dbkey": "NUMOK", option: True},
            }
        ])
        screen = Screen(_TestParent(config))
        qtbot.addWidget(screen)
        screen.resize(800, 480)

        screen.init_screen()

        widget = screen.instruments[0]
        assert widget.unitGroup == unit_group
        assert widget.unitsOverride1 == unit1
        assert widget.unitsOverride2 == unit2
        assert widget.conversionFunction2(1) == converted

    @pytest.mark.parametrize(
        "preferences,expected",
        [
            (None, "inHg"),                          # no units block: unit 1
            ({"units": {"Pressure": "hPa"}}, "hPa"),
            ({"units": {"Pressure": "HPA"}}, "hPa"),  # case-insensitive
            ({"units": {"Pressure": "mmHg"}}, "inHg"),  # unknown: ignored
            ({"units": {"Altitude": "M"}}, "inHg"),  # other group only
            ({"units": None}, "inHg"),
            ({"units": "hPa"}, "inHg"),               # malformed block
        ],
    )
    def test_units_preference_sets_boot_unit(self, fix, qtbot, preferences, expected):
        # AER-3916: the aircraft-level altimeter-setting unit arrives as
        # preferences units.Pressure and every pressure instrument boots in it.
        # pressure listed BEFORE dbkey: the default must not depend on order.
        config = _config_with_instruments([
            {
                "type": "numeric_display",
                "row": 0,
                "column": 0,
                "options": {"pressure": True, "dbkey": "NUMOK"},
            }
        ])
        screen = Screen(_TestParent(config, preferences=preferences))
        qtbot.addWidget(screen)
        screen.resize(800, 480)

        screen.init_screen()

        widget = screen.instruments[0]
        assert widget.unitsOverride == expected
        hpa = expected == "hPa"
        assert widget.conversionFunction(1) == pytest.approx(
            33.863889532610884 if hpa else 1)
        # The runtime units button still flips it from either start.
        hmi.actions.trigger("Set Instrument Units", "Pressure:Toggle")
        assert widget.unitsOverride == ("inHg" if hpa else "hPa")

    def test_units_preference_applies_to_altimeter_tape(self, fix, qtbot):
        config = _config_with_instruments([
            {
                "type": "altimeter_tape",
                "row": 0,
                "column": 0,
                "options": {"altitude": True},
            }
        ])
        screen = Screen(_TestParent(
            config, preferences={"units": {"Altitude": "M"}}))
        qtbot.addWidget(screen)
        screen.resize(800, 480)

        screen.init_screen()

        assert screen.instruments[0].unitsOverride == "M"

    def test_dbkey_option_sets_plain_attribute_when_widget_has_no_setter(self, fix, qtbot):
        config = _config_with_instruments([
            {
                "type": "static_text",
                "row": 0,
                "column": 0,
                "options": {"text": "Plain", "dbkey": "SYNTHETIC"},
            }
        ])
        screen = Screen(_TestParent(config))
        qtbot.addWidget(screen)
        screen.resize(800, 480)

        screen.init_screen()

        assert screen.instruments[0].dbkey == "SYNTHETIC"

    @pytest.mark.parametrize(
        "disabled_value,enabled_preferences",
        [
            (True, {}),
            ("hidden-option", {"hidden-option": False}),
            ("not shown-option", {"shown-option": True}),
        ],
    )
    def test_option_disabled_widgets_are_hidden(
        self, fix, qtbot, disabled_value, enabled_preferences
    ):
        config = _config_with_instruments([
            {
                "type": "static_text",
                "row": 0,
                "column": 0,
                "options": {"text": "Hidden", "disabled": disabled_value},
            }
        ])
        screen = Screen(
            _TestParent(config, preferences={"enabled": enabled_preferences})
        )
        qtbot.addWidget(screen)
        screen.resize(800, 480)

        screen.init_screen()

        assert screen.instruments[0].isHidden() is True

    def test_option_disabled_not_flag_keeps_widget_when_flag_off(self, fix, qtbot):
        """`options: {disabled: "not FLAG"}` on a plain instrument shows it
        when FLAG is off, the same as a top-level or ganged `not FLAG`.
        Before pyEfis #413 the whole string was looked up and raised KeyError."""
        config = _config_with_instruments([
            {
                "type": "static_text",
                "display_state": 2,
                "row": 0,
                "column": 0,
                "options": {"text": "Shown", "disabled": "not hidden-option"},
            }
        ])
        screen = Screen(
            _TestParent(config, preferences={"enabled": {"hidden-option": False}})
        )
        qtbot.addWidget(screen)
        screen.resize(800, 480)

        screen.init_screen()

        assert screen.display_state_inst[2] == [0]

    def test_encoder_order_option_registers_selectable_instrument(self, fix, qtbot):
        config = _config_with_instruments([
            {
                "type": "numeric_display",
                "row": 0,
                "column": 0,
                "options": {"dbkey": "NUMOK", "encoder_order": 2},
            }
        ])
        screen = Screen(_TestParent(config))
        qtbot.addWidget(screen)
        screen.resize(800, 480)

        screen.init_screen()

        assert screen.encoder_list == [{"inst": 0, "order": 2}]

    def test_encoder_order_is_ignored_for_display_state_widgets(self, fix, qtbot):
        config = _config_with_instruments([
            {
                "type": "numeric_display",
                "display_state": 1,
                "row": 0,
                "column": 0,
                "options": {"dbkey": "NUMOK", "encoder_order": 2},
            }
        ])
        screen = Screen(_TestParent(config))
        qtbot.addWidget(screen)
        screen.resize(800, 480)

        screen.init_screen()

        assert screen.encoder_list == []

    def test_unknown_instrument_type_raises_useful_error(self, fix, qtbot):
        config = _config_with_instruments([
            {"type": "flux_capacitor", "row": 0, "column": 0}
        ])
        screen = Screen(_TestParent(config))
        qtbot.addWidget(screen)

        with pytest.raises(ValueError, match="Unknown instrument type 'flux_capacitor'"):
            screen.init_screen()

    def test_button_without_config_raises_useful_error(self, fix, qtbot):
        config = _config_with_instruments([
            {"type": "button", "row": 0, "column": 0, "options": {}}
        ])
        screen = Screen(_TestParent(config))
        qtbot.addWidget(screen)

        with pytest.raises(ValueError, match="button needs options"):
            screen.init_screen()

    def test_encoder_order_option_ignores_non_selectable_widget(self, fix, qtbot):
        config = _config_with_instruments([
            {
                "type": "static_text",
                "row": 0,
                "column": 0,
                "options": {"text": "Plain", "encoder_order": 2},
            }
        ])
        screen = Screen(_TestParent(config))
        qtbot.addWidget(screen)
        screen.resize(800, 480)

        screen.init_screen()

        assert screen.encoder_list == []

    def test_egt_mode_switching_connects_vertical_bar_to_hmi_action(self, fix, qtbot):
        config = _config_with_instruments([
            {
                "type": "vertical_bar_gauge",
                "row": 0,
                "column": 0,
                "options": {"dbkey": "NUMOK", "egt_mode_switching": True},
            }
        ])
        screen = Screen(_TestParent(config))
        qtbot.addWidget(screen)
        screen.resize(800, 480)

        screen.init_screen()
        hmi.actions.setEgtMode.emit("normalize")

        assert screen.instruments[0].normalizeMode is True

    def test_altimeter_tape_accepts_custom_dbkey(self, fix, qtbot):
        config = _config_with_instruments([
            {
                "type": "altimeter_tape",
                "row": 0,
                "column": 0,
                "options": {"dbkey": "BARO"},
            }
        ])
        screen = Screen(_TestParent(config))
        qtbot.addWidget(screen)
        screen.resize(800, 480)

        screen.init_screen()

        assert screen.instruments[0].dbkey == "BARO"

    def test_virtual_vfr_instrument_is_constructed(self, fix, qtbot):
        config = _config_with_instruments([
            {"type": "virtual_vfr", "row": 0, "column": 0}
        ])
        screen = Screen(_TestParent(config))
        qtbot.addWidget(screen)
        screen.resize(800, 480)

        screen.init_screen()

        assert 0 in screen.instruments

    def test_weston_without_span_uses_unconstrained_constructor(self, fix, qtbot, monkeypatch):
        _FakeWeston.calls = []
        monkeypatch.setattr(weston_module, "Weston", _FakeWeston)
        screen = Screen(_TestParent(_config_with_instruments([]), config_path=str(Path.cwd())))
        qtbot.addWidget(screen)
        screen.layout = {"rows": 10, "columns": 10}
        screen.instruments = {}
        screen.instrument_config = {}

        screen.setup_instruments(
            0,
            {
                "type": "weston",
                "row": 0,
                "column": 0,
                "options": {
                    "socket": "wayland-test",
                    "ini": "weston.ini",
                    "command": "waydroid",
                    "args": [],
                },
            },
        )

        assert "wide" not in _FakeWeston.calls[0]
        assert "high" not in _FakeWeston.calls[0]

    def test_screen_encoder_inputs_are_connected_when_configured(self, fix, qtbot):
        config = _config_with_instruments([
            {
                "type": "numeric_display",
                "row": 0,
                "column": 0,
                "options": {"dbkey": "NUMOK", "encoder_order": 2},
            },
            {
                "type": "listbox",
                "row": 0,
                "column": 1,
                "options": {
                    "encoder_order": 1,
                    "lists": [{"name": "Radio", "file": "tests/data/listbox/list1.yaml"}],
                },
            },
        ])
        config["encoder"] = "INT"
        config["encoder_button"] = "HIDEBUTTON"
        screen = Screen(_TestParent(config, config_path="."))
        qtbot.addWidget(screen)
        screen.resize(800, 480)

        screen.init_screen()

        assert screen.encoder_list_sorted == [1, 0]
        assert screen.encoder_current_selection == 0
        assert screen.encoder_input is not None
        assert screen.encoder_button_input is not None

    def test_lookup_and_default_helpers_document_current_defaults(self, fix, qtbot):
        screen = Screen(_TestParent(_config_with_instruments([])))
        qtbot.addWidget(screen)

        assert screen.lookup_mapping("IAS", {"IAS": "Airspeed"}) == "Airspeed"
        assert screen.lookup_mapping("ALT", {"IAS": "Airspeed"}) == "ALT"
        assert screen.get_instrument_defaults("airspeed_box") == ["IAS", "GS", "TAS"]
        assert screen.get_instrument_defaults("airspeed_dial") == ["IAS"]
        assert screen.get_instrument_defaults("altimeter_trend_tape") == ["VS"]
        assert screen.get_instrument_defaults("atitude_indicator") == ["PITCH", "ROLL", "ALAT", "TAS"]
        assert screen.get_instrument_defaults("horizontal_situation_indicator") == ["COURSE", "CDI", "GSI", "HEAD", "BRG1", "BRG2", "BRG1SRC", "BRG2SRC"]
        assert screen.get_instrument_defaults("heading_tape") == ["HEAD"]
        assert screen.get_instrument_defaults("turn_coordinator") == ["ROT", "ALAT"]
        assert screen.get_instrument_defaults("vsi_pfd") == ["VS"]
        # virtual_vfr: the attitude keys plus the SVS camera's position keys
        # (COURSE went with the legacy CIFP overlay, VVFR1). The camera
        # height is TALT, not the baro-corrected ALT (SVSALT1).
        assert screen.get_instrument_defaults("virtual_vfr") == [
            "PITCH",
            "LAT",
            "LONG",
            "TALT",
            "ROLL",
            "ALAT",
            "TAS",
        ]
        assert screen.get_instrument_defaults("unknown") is None
        # heading_display migrated to the registry; its legacy default-options
        # entry (a no-op font_size) is gone, so the legacy accessor returns False.
        assert screen.get_instrument_default_options("heading_display") is False
        assert screen.get_instrument_default_options("static_text") is False


class TestScreenBuilderLayout:

    def test_grid_coordinates_honor_margins(self, fix, qtbot):
        config = _config_with_instruments([])
        config["layout"] = {
            "rows": 10,
            "columns": 20,
            "margin": {"top": 10, "bottom": 20, "left": 5, "right": 15},
        }
        screen = Screen(_TestParent(config))
        qtbot.addWidget(screen)
        screen.resize(1000, 500)
        screen.layout = config["layout"]

        top, left, right, bottom = screen.get_grid_margins()
        grid_x, grid_y, grid_width, grid_height = screen.get_grid_coordinates(2, 3)

        assert (top, left, right, bottom) == pytest.approx((50, 25, 75, 100))
        assert (grid_x, grid_y, grid_width, grid_height) == pytest.approx((115, 155, 45, 35))

    def test_grid_margins_ignore_out_of_range_values(self, fix, qtbot):
        screen = Screen(_TestParent(_config_with_instruments([])))
        qtbot.addWidget(screen)
        screen.resize(1000, 500)
        screen.layout = {
            "rows": 10,
            "columns": 10,
            "margin": {"top": 0, "bottom": 100, "left": -5, "right": 150},
        }

        assert screen.get_grid_margins() == (0, 0, 0, 0)

    def test_grid_layout_applies_span_shrink_and_justification(self, fix, qtbot):
        config = _config_with_instruments([
            {
                "type": "static_text",
                "row": 0,
                "column": 0,
                "span": {"rows": 2, "columns": 4},
                "move": {"shrink": 50, "justify": ["right", "bottom"]},
                "options": {"text": "Sized"},
            }
        ])
        screen = Screen(_TestParent(config))
        qtbot.addWidget(screen)
        screen.resize(1000, 500)

        screen.init_screen()

        assert screen.instruments[0].geometry().getRect() == (200, 50, 200, 50)

    def test_grid_layout_centers_shrunken_widgets_without_justify(self, fix, qtbot):
        config = _config_with_instruments([
            {
                "type": "static_text",
                "row": 0,
                "column": 0,
                "span": {"rows": 1, "columns": 1},
                "move": {"shrink": 25},
                "options": {"text": "Centered"},
            }
        ])
        config["layout"] = {"rows": 1, "columns": 1}
        screen = Screen(_TestParent(config))
        qtbot.addWidget(screen)
        screen.resize(400, 200)

        screen.init_screen()

        assert screen.instruments[0].geometry().getRect() == (50, 25, 300, 150)

    def test_grid_layout_left_top_justification(self, fix, qtbot):
        config = _config_with_instruments([
            {
                "type": "static_text",
                "row": 0,
                "column": 0,
                "span": {"rows": 1, "columns": 1},
                "move": {"shrink": 25, "justify": ["left", "top"]},
                "options": {"text": "Pinned"},
            }
        ])
        config["layout"] = {"rows": 1, "columns": 1}
        screen = Screen(_TestParent(config))
        qtbot.addWidget(screen)
        screen.resize(400, 200)

        screen.init_screen()

        assert screen.instruments[0].geometry().getRect() == (0, 0, 300, 150)

    def test_grid_layout_move_without_shrink_keeps_full_cell(self, fix, qtbot):
        config = _config_with_instruments([
            {
                "type": "static_text",
                "row": 0,
                "column": 0,
                "span": {"rows": 1, "columns": 1},
                "move": {"justify": ["right", "bottom"]},
                "options": {"text": "Full"},
            }
        ])
        config["layout"] = {"rows": 1, "columns": 1}
        screen = Screen(_TestParent(config))
        qtbot.addWidget(screen)
        screen.resize(400, 200)

        screen.init_screen()

        assert screen.instruments[0].geometry().getRect() == (0, 0, 400, 200)

    def test_grid_layout_ignores_negative_spans(self, fix, qtbot):
        config = _config_with_instruments([
            {
                "type": "static_text",
                "row": 0,
                "column": 0,
                "span": {"rows": -1, "columns": -1},
                "options": {"text": "Negative"},
            }
        ])
        config["layout"] = {"rows": 2, "columns": 2}
        screen = Screen(_TestParent(config))
        qtbot.addWidget(screen)
        screen.resize(400, 200)

        screen.init_screen()

        assert screen.instruments[0].geometry().getRect() == (0, 0, 200, 100)

    @pytest.mark.parametrize(
        "span,expected",
        [
            ({"rows": 2}, (0, 0, 200, 200)),
            ({"columns": 2}, (0, 0, 400, 100)),
        ],
    )
    def test_grid_layout_handles_partial_spans(self, fix, qtbot, span, expected):
        config = _config_with_instruments([
            {
                "type": "static_text",
                "row": 0,
                "column": 0,
                "span": span,
                "options": {"text": "Partial"},
            }
        ])
        config["layout"] = {"rows": 2, "columns": 2}
        screen = Screen(_TestParent(config))
        qtbot.addWidget(screen)
        screen.resize(400, 200)

        screen.init_screen()

        assert screen.instruments[0].geometry().getRect() == expected

    def test_grid_layout_raises_for_invalid_shrink(self, fix, qtbot):
        config = _config_with_instruments([
            {
                "type": "static_text",
                "row": 0,
                "column": 0,
                "move": {"shrink": 100},
                "options": {"text": "Bad"},
            }
        ])
        config["layout"] = {"rows": 1, "columns": 1}
        screen = Screen(_TestParent(config))
        qtbot.addWidget(screen)
        screen.resize(1000, 500)

        with pytest.raises(Exception, match="shrink must be a valid number"):
            screen.init_screen()

    def test_grid_layout_centers_ratio_limited_widgets_and_calls_setup(self, fix, qtbot):
        screen = Screen(_TestParent(_config_with_instruments([])))
        qtbot.addWidget(screen)
        screen.resize(300, 100)
        screen.layout = {"rows": 1, "columns": 1}
        widget = _RatioWidget(screen, ratio=1)
        screen.instruments = {0: widget}
        screen.instrument_config = {0: {"type": "ratio_widget", "row": 0, "column": 0}}

        screen.grid_layout()

        assert widget.geometry().getRect() == (100, 0, 100, 100)
        assert widget.setup_gauge_calls == 1

    @pytest.mark.parametrize(
        "width,height,ratio,expected",
        [
            (100, 300, 2, (100, 50, 10, 145)),
            (300, 100, 2, (200, 100, 60, 20)),
        ],
    )
    def test_get_bounding_box_keeps_requested_ratio(self, fix, qtbot, width, height, ratio, expected):
        screen = Screen(_TestParent(_config_with_instruments([])))
        qtbot.addWidget(screen)

        assert screen.get_bounding_box(width, height, 10, 20, ratio) == pytest.approx(expected)

    def test_get_bounding_box_handles_inner_dimension_limits(self, fix, qtbot):
        screen = Screen(_TestParent(_config_with_instruments([])))
        qtbot.addWidget(screen)

        assert screen.get_bounding_box(100, 150, 0, 0, 0.5) == pytest.approx((75, 150, 12.5, 0))
        assert screen.get_bounding_box(100, 100, 0, 0, 2) == pytest.approx((100, 50, 0, 25))

    def test_resize_event_reflows_when_either_dimension_changes(self, fix, qtbot):
        config = _config_with_instruments([
            {"type": "static_text", "row": 0, "column": 0, "options": {"text": "Resize"}}
        ])
        screen = Screen(_TestParent(config))
        qtbot.addWidget(screen)
        screen.resize(100, 100)
        screen.init_screen()
        screen.grid_layout_calls = 0
        original_grid_layout = screen.grid_layout

        def counted_grid_layout():
            screen.grid_layout_calls += 1
            original_grid_layout()

        screen.grid_layout = counted_grid_layout

        screen.resize(200, 100)
        screen.resizeEvent(None)
        assert screen.grid_layout_calls == 1

        screen.resize(300, 200)
        screen.resizeEvent(None)
        assert screen.grid_layout_calls == 2

    def test_horizontal_ganged_layout_places_grouped_widgets(self, fix, qtbot):
        config = _config_with_instruments([
            {
                "type": "ganged_static_text",
                "gang_type": "horizontal",
                "row": 0,
                "column": 0,
                "span": {"rows": 1, "columns": 1},
                "groups": [
                    {"instruments": [{"options": {"text": "A"}}]},
                    {"instruments": [{"options": {"text": "B"}}]},
                ],
            }
        ])
        config["layout"] = {"rows": 1, "columns": 1}
        screen = Screen(_TestParent(config))
        qtbot.addWidget(screen)
        screen.resize(400, 100)

        screen.init_screen()

        assert [screen.instruments[index].text for index in range(2)] == ["A", "B"]
        assert screen.instruments[0].geometry().getRect() == (0, 0, 196, 100)
        assert screen.instruments[1].geometry().getRect() == (204, 0, 196, 100)

    def test_vertical_ganged_layout_places_grouped_widgets(self, fix, qtbot):
        config = _config_with_instruments([
            {
                "type": "ganged_static_text",
                "gang_type": "vertical",
                "row": 0,
                "column": 0,
                "span": {"rows": 1, "columns": 1},
                "groups": [
                    {"instruments": [{"options": {"text": "Top"}}]},
                    {"instruments": [{"options": {"text": "Bottom"}}]},
                ],
            }
        ])
        config["layout"] = {"rows": 1, "columns": 1}
        screen = Screen(_TestParent(config))
        qtbot.addWidget(screen)
        screen.resize(400, 100)

        screen.init_screen()

        assert [screen.instruments[index].text for index in range(2)] == ["Top", "Bottom"]
        assert screen.instruments[0].geometry().getRect() == (0, 0, 400, 47)
        assert screen.instruments[1].geometry().getRect() == (0, 53, 400, 47)

    def test_ganged_layout_applies_group_gaps_and_ratio(self, fix, qtbot):
        screen = Screen(_TestParent(_config_with_instruments([])))
        qtbot.addWidget(screen)
        screen.resize(400, 200)
        screen.layout = {"rows": 1, "columns": 1}
        screen.instruments = {0: _RatioWidget(screen, ratio=1), 1: _RatioWidget(screen, ratio=1)}
        screen.instrument_config = {
            0: {
                "type": "ganged_ratio_widget",
                "gang_type": "horizontal",
                "row": 0,
                "column": 0,
                "groups": [{"gap": 10, "instruments": [{}, {}]}],
            }
        }

        screen.grid_layout()

        assert screen.instruments[0].geometry().getRect() == (0, 10, 180, 180)
        assert screen.instruments[1].geometry().getRect() == (220, 10, 180, 180)
        assert screen.instruments[0].setup_gauge_calls == 2

    def test_ganged_disabled_and_state_visibility(self, fix, qtbot):
        config = _config_with_instruments([
            {
                "type": "ganged_static_text",
                "gang_type": "horizontal",
                "display_state": 2,
                "row": 0,
                "column": 0,
                "groups": [
                    {
                        "common_options": {"disabled": False},
                        "instruments": [
                            {"options": {"text": "State"}},
                            {"options": {"text": "Bool", "disabled": True}},
                            {"options": {"text": "Pref", "disabled": "hidden-ganged"}},
                            {"options": {"text": "Not", "disabled": "not shown-ganged"}},
                        ],
                    }
                ],
            }
        ])
        screen = Screen(
            _TestParent(
                config,
                preferences={"enabled": {"hidden-ganged": False, "shown-ganged": True}},
            )
        )
        qtbot.addWidget(screen)
        screen.resize(800, 480)

        screen.init_screen()

        assert screen.display_state_inst[2] == [0]
        assert [screen.instruments[index].isHidden() for index in range(4)] == [
            True,
            True,
            True,
            True,
        ]

    def test_ganged_flag_missing_from_enabled_reads_off(self, fix, qtbot):
        """A flag an older preferences.yaml lacks reads as false, as it does
        beside `type:`, instead of stopping the screen (FUELC9)."""
        config = _config_with_instruments([
            {
                "type": "ganged_static_text",
                "gang_type": "horizontal",
                "row": 0,
                "column": 0,
                "groups": [
                    {
                        "instruments": [
                            {"options": {"text": "Pref", "disabled": "absent-flag"}},
                            {"options": {"text": "Not", "disabled": "not absent-flag"}},
                        ],
                    }
                ],
            }
        ])
        screen = Screen(_TestParent(config, preferences={"enabled": {}}))
        qtbot.addWidget(screen)
        screen.resize(800, 480)

        screen.init_screen()

        assert [screen.instruments[index].isHidden() for index in range(2)] == [
            True,
            False,
        ]

    def test_ganged_enabled_preference_disabled_options_remain_visible(self, fix, qtbot):
        config = _config_with_instruments([
            {
                "type": "ganged_static_text",
                "gang_type": "horizontal",
                "row": 0,
                "column": 0,
                "groups": [
                    {
                        "instruments": [
                            {"options": {"text": "Shown", "disabled": "shown-ganged"}},
                            {"options": {"text": "Not", "disabled": "not hidden-ganged"}},
                        ],
                    }
                ],
            }
        ])
        screen = Screen(
            _TestParent(
                config,
                preferences={"enabled": {"shown-ganged": True, "hidden-ganged": False}},
            )
        )
        qtbot.addWidget(screen)
        screen.resize(800, 480)

        screen.init_screen()

        assert [screen.instruments[index].isHidden() for index in range(2)] == [False, False]

    def test_ganged_display_state_one_remains_visible(self, fix, qtbot):
        config = _config_with_instruments([
            {
                "type": "ganged_static_text",
                "gang_type": "horizontal",
                "display_state": 1,
                "row": 0,
                "column": 0,
                "groups": [
                    {"instruments": [{"options": {"text": "State 1"}}]},
                ],
            }
        ])
        screen = Screen(_TestParent(config))
        qtbot.addWidget(screen)
        screen.resize(800, 480)

        screen.init_screen()

        assert screen.display_state_inst[1] == [0]
        assert screen.instruments[0].isHidden() is False

    def test_ganged_instrument_requires_gang_type(self, fix, qtbot):
        config = _config_with_instruments([
            {
                "type": "ganged_static_text",
                "row": 0,
                "column": 0,
                "groups": [{"instruments": [{"options": {"text": "A"}}]}],
            }
        ])
        screen = Screen(_TestParent(config))
        qtbot.addWidget(screen)

        with pytest.raises(Exception, match="must also have 'gang_type:'"):
            screen.init_screen()

    def test_draw_grid_creates_overlay_that_can_render(self, fix, qtbot):
        config = _config_with_instruments([])
        config["layout"] = {
            "rows": 20,
            "columns": 20,
            "draw_grid": True,
            "margin": {"top": 5, "bottom": 5, "left": 5, "right": 5},
        }
        screen = Screen(_TestParent(config))
        qtbot.addWidget(screen)
        screen.resize(400, 240)

        screen.init_screen()
        pixmap = QPixmap(screen.grid.size())
        pixmap.fill()
        screen.grid.render(pixmap)

        assert screen.grid.geometry().getRect() == (0, 0, 400, 240)
        assert screen.grid.textRect.width() > 0

    def test_grid_overlay_renders_without_margins(self, fix, qtbot):
        grid = screenbuilder.GridOverlay(layout={"rows": 10, "columns": 10})
        qtbot.addWidget(grid)
        grid.resize(200, 100)
        pixmap = QPixmap(grid.size())
        pixmap.fill()

        grid.render(pixmap)

        assert grid.textRect.width() > 0

    def test_grid_overlay_ignores_invalid_margins_when_rendering(self, fix, qtbot):
        grid = screenbuilder.GridOverlay(
            layout={
                "rows": 10,
                "columns": 10,
                "margin": {"top": 0, "bottom": 100, "left": -1, "right": 120},
            }
        )
        qtbot.addWidget(grid)
        grid.resize(200, 100)
        pixmap = QPixmap(grid.size())
        pixmap.fill()

        grid.render(pixmap)

        assert grid.textRect.width() > 0

    def test_init_screen_alias_and_resize_event_initialize_uninitialized_screen(self, fix, qtbot):
        config = _config_with_instruments([
            {"type": "static_text", "row": 0, "column": 0, "options": {"text": "Init"}}
        ])
        screen = Screen(_TestParent(config))
        qtbot.addWidget(screen)
        screen.resize(800, 480)

        screen.resizeEvent(None)

        assert screen.init is True

        guarded = Screen(_TestParent(_config_with_instruments([])))
        qtbot.addWidget(guarded)
        guarded.initScreen()

        assert guarded.init is True


class TestScreenBuilderExternalWidgets:

    @pytest.mark.parametrize(
        "instrument,expected",
        [
            (
                {
                    "type": "weston",
                    "row": 1,
                    "column": 2,
                    "span": {"rows": 2, "columns": 3},
                    "options": {
                        "socket": "wayland-test",
                        "ini": "weston.ini",
                        "command": "waydroid",
                        "args": ["show-full-ui"],
                    },
                },
                {"wide": 240, "high": 96},
            ),
            (
                {
                    "type": "weston",
                    "row": 0,
                    "column": 0,
                    "options": {
                        "socket": "wayland-test",
                        "ini": "weston.ini",
                        "command": "waydroid",
                        "args": [],
                    },
                },
                {},
            ),
        ],
    )
    def test_weston_config_is_translated_without_launching_weston(
        self, fix, qtbot, monkeypatch, instrument, expected
    ):
        _FakeWeston.calls = []
        monkeypatch.setattr(weston_module, "Weston", _FakeWeston)
        config = _config_with_instruments([instrument])
        screen = Screen(_TestParent(config, config_path=str(Path.cwd())))
        qtbot.addWidget(screen)
        screen.resize(800, 480)

        screen.init_screen()

        kwargs = _FakeWeston.calls[0]
        assert kwargs["socket"] == "wayland-test"
        assert kwargs["ini"].endswith("weston.ini")
        assert kwargs["command"] == "waydroid"
        assert kwargs["args"] == instrument["options"]["args"]
        for key, value in expected.items():
            assert kwargs[key] == value


class TestScreenBuilderDisplayStates:

    def test_display_state_timer_groups_visibility_and_callbacks(self, fix, qtbot, monkeypatch):
        fake_scheduler = _FakeSchedulerModule()
        monkeypatch.setattr(screenbuilder, "scheduler", fake_scheduler)
        config = _config_with_instruments([
            {
                "type": "static_text",
                "display_state": 1,
                "row": 0,
                "column": 0,
                "options": {"text": "State 1"},
            },
            {
                "type": "static_text",
                "display_state": 2,
                "row": 0,
                "column": 0,
                "options": {"text": "State 2"},
            },
        ])
        config["layout"] = {"rows": 10, "columns": 10, "display_state": {"interval": 250, "states": 2}}
        screen = Screen(_TestParent(config))
        qtbot.addWidget(screen)
        screen.resize(800, 480)

        screen.init_screen()

        assert fake_scheduler.initialized is True
        assert screen.timer.callbacks == [screen.change_display_states]
        assert screen.display_state_inst[1] == [0]
        assert screen.display_state_inst[2] == [1]
        assert screen.instruments[0].isHidden() is False
        assert screen.instruments[1].isHidden() is True

        screen.change_display_states()

        assert screen.display_state_current == 2
        assert screen.instruments[0].isHidden() is True
        assert screen.instruments[1].isHidden() is False

        screen.change_display_states()

        assert screen.display_state_current == 1
        assert screen.instruments[0].isHidden() is False
        assert screen.instruments[1].isHidden() is True

    def test_display_state_reuses_existing_scheduler_timer(self, fix, qtbot, monkeypatch):
        fake_scheduler = _FakeSchedulerModule()
        timer = _FakeTimer(250)
        fake_scheduler.scheduler.timers.append(timer)
        monkeypatch.setattr(screenbuilder, "scheduler", fake_scheduler)
        config = _config_with_instruments([
            {
                "type": "static_text",
                "display_state": 1,
                "row": 0,
                "column": 0,
                "options": {"text": "State"},
            },
        ])
        config["layout"] = {"rows": 10, "columns": 10, "display_state": {"interval": 250, "states": 2}}
        screen = Screen(_TestParent(config))
        qtbot.addWidget(screen)
        screen.resize(800, 480)

        screen.init_screen()

        assert fake_scheduler.scheduler.timers == [timer]
        assert timer.started is False
        assert timer.callbacks == [screen.change_display_states]

    def test_change_display_states_is_noop_with_less_than_two_states(self, fix, qtbot):
        screen = Screen(_TestParent(_config_with_instruments([])))
        qtbot.addWidget(screen)
        screen.display_states = 1
        screen.display_state_current = 1

        screen.change_display_states()

        assert screen.display_state_current == 1


class TestScreenBuilderEncoder:

    def _screen_with_encoder_widgets(self, qtbot):
        screen = Screen(_TestParent(_config_with_instruments([])))
        qtbot.addWidget(screen)
        screen.resize(800, 480)
        screen.show()
        qtbot.waitExposed(screen)
        screen.isVisible = lambda: True
        widgets = [_SelectableWidget(screen), _SelectableWidget(screen)]
        screen.instruments = {0: widgets[0], 1: widgets[1]}
        screen.encoder_list_sorted = [0, 1]
        screen.encoder_current_selection = 0
        screen.encoder_timeout = 10_000
        screen.encoder_timestamp = time.time_ns() // 1_000_000
        screen.encoder_control = False
        return screen, widgets

    def test_encoder_moves_highlight_to_next_enabled_widget(self, fix, qtbot):
        screen, widgets = self._screen_with_encoder_widgets(qtbot)

        screen.encoderChanged(1)

        assert screen.encoder_current_selection == 1
        assert widgets[0].highlight_calls == [False]
        assert widgets[1].highlight_calls == [True]
        assert screen.encoder_timer.isActive() is True

    def test_encoder_skips_disabled_widgets(self, fix, qtbot):
        screen, widgets = self._screen_with_encoder_widgets(qtbot)
        widgets[1].setEnabled(False)

        screen.encoderChanged(1)

        assert screen.encoder_current_selection == 0
        assert widgets[0].highlight_calls == [False, True]
        assert widgets[1].highlight_calls == []

    def test_encoder_timeout_clears_highlight_and_control(self, fix, qtbot):
        screen, widgets = self._screen_with_encoder_widgets(qtbot)
        screen.encoder_timestamp = 1
        screen.encoder_control = True

        screen.encoderChanged(0)

        assert widgets[0].highlight_calls == [False]
        assert screen.encoder_control is False
        assert screen.encoder_timestamp == 0

    def test_encoder_button_transfers_and_releases_control(self, fix, qtbot):
        screen, widgets = self._screen_with_encoder_widgets(qtbot)
        widgets[0].select_return = True
        widgets[0].changed_return = False

        screen.encoderButtonChanged(True)
        screen.encoderChanged(2)

        assert widgets[0].select_calls == 1
        assert widgets[0].changed_calls == [2]
        assert widgets[0].highlight_calls == [False]
        assert screen.encoder_control is False

    def test_encoder_button_ignores_clicks_when_screen_is_hidden(self, fix, qtbot):
        screen, widgets = self._screen_with_encoder_widgets(qtbot)
        screen.isVisible = lambda: False

        screen.encoderButtonChanged(True)

        assert widgets[0].select_calls == 0

    def test_encoder_ignores_movement_when_screen_is_hidden(self, fix, qtbot):
        screen, widgets = self._screen_with_encoder_widgets(qtbot)
        screen.isVisible = lambda: False

        screen.encoderChanged(1)

        assert screen.encoder_current_selection == 0
        assert widgets[0].highlight_calls == []

    def test_encoder_zero_value_before_timeout_is_noop(self, fix, qtbot):
        screen, widgets = self._screen_with_encoder_widgets(qtbot)

        screen.encoderChanged(0)

        assert widgets[0].highlight_calls == []
        assert screen.encoder_timestamp != 0

    def test_encoder_control_retained_restarts_timeout(self, fix, qtbot):
        screen, widgets = self._screen_with_encoder_widgets(qtbot)
        screen.encoder_control = True
        widgets[0].changed_return = True

        screen.encoderChanged(-2)

        assert widgets[0].changed_calls == [-2]
        assert screen.encoder_control is True
        assert screen.encoder_timer.isActive() is True

    def test_encoder_large_steps_wrap_selection(self, fix, qtbot):
        screen, widgets = self._screen_with_encoder_widgets(qtbot)

        screen.encoderChanged(5)

        assert screen.encoder_current_selection == 1
        assert widgets[1].highlight_calls == [True]

        screen.encoderChanged(-5)

        assert screen.encoder_current_selection == 0
        assert widgets[0].highlight_calls[-1] is True

    def test_encoder_does_not_advance_when_timed_out(self, fix, qtbot):
        screen, widgets = self._screen_with_encoder_widgets(qtbot)
        screen.encoder_timestamp = 1

        screen.encoderChanged(1)

        assert screen.encoder_current_selection == 0
        assert widgets[0].highlight_calls == [False, True]

    def test_encoder_all_disabled_clears_current_highlight(self, fix, qtbot):
        screen, widgets = self._screen_with_encoder_widgets(qtbot)
        for widget in widgets:
            widget.setEnabled(False)

        screen.encoderChanged(1)

        assert screen.encoder_current_selection == 0
        assert widgets[0].highlight_calls == [False]
        assert screen.encoder_timer.isActive() is False

    def test_encoder_button_noop_when_false_or_timed_out(self, fix, qtbot):
        screen, widgets = self._screen_with_encoder_widgets(qtbot)

        screen.encoderButtonChanged(False)
        screen.encoder_timestamp = 1
        screen.encoderButtonChanged(True)

        assert widgets[0].select_calls == 0

    def test_encoder_button_control_click_can_retain_and_release_control(self, fix, qtbot):
        screen, widgets = self._screen_with_encoder_widgets(qtbot)
        screen.encoder_control = True
        widgets[0].clicked_return = True

        screen.encoderButtonChanged(True)

        assert widgets[0].clicked_calls == 1
        assert screen.encoder_control is True
        assert screen.encoder_timer.isActive() is True

        widgets[0].clicked_return = False
        screen.encoderButtonChanged(True)

        assert widgets[0].clicked_calls == 2
        assert screen.encoder_control is False
        assert widgets[0].highlight_calls == [False]

    def test_encoder_negative_movement_skips_disabled_widget(self, fix, qtbot):
        screen, widgets = self._screen_with_encoder_widgets(qtbot)
        screen.encoder_current_selection = 1
        widgets[0].setEnabled(False)

        screen.encoderChanged(-1)

        assert screen.encoder_current_selection == 1
        assert widgets[1].highlight_calls == [False, True]

    def test_encoder_button_select_without_control_resets_highlight(self, fix, qtbot):
        screen, widgets = self._screen_with_encoder_widgets(qtbot)
        widgets[0].select_return = False

        screen.encoderButtonChanged(True)

        assert widgets[0].select_calls == 1
        assert screen.encoder_control is False
        assert widgets[0].highlight_calls == [False]


class TestScreenBuilderClose:

    def test_close_event_closes_each_instrument(self, fix, qtbot):
        screen = Screen(_TestParent(_config_with_instruments([])))
        qtbot.addWidget(screen)
        widgets = [_SelectableWidget(screen), _SelectableWidget(screen)]
        screen.instruments = {0: widgets[0], 1: widgets[1]}
        for widget in widgets:
            widget.closed = False
            widget.close = lambda checked_widget=widget: setattr(checked_widget, "closed", True)

        screen.closeEvent(None)

        assert [widget.closed for widget in widgets] == [True, True]

    def test_close_event_logs_instrument_close_failures(self, fix, qtbot, caplog):
        screen = Screen(_TestParent(_config_with_instruments([])))
        qtbot.addWidget(screen)
        widget = _SelectableWidget(screen)

        def close_with_error():
            raise RuntimeError("close failed")

        widget.close = close_with_error
        screen.instruments = {7: widget}

        screen.closeEvent(None)

        assert "Error closing instrument 7" in caplog.text

    def test_close_event_ignores_encoder_timer_stop_failures(self, fix, qtbot):
        class BrokenTimer:
            def stop(self):
                raise RuntimeError("timer stop failed")

        screen = Screen(_TestParent(_config_with_instruments([])))
        qtbot.addWidget(screen)
        screen.encoder_timer = BrokenTimer()
        screen.instruments = {}

        screen.closeEvent(None)

    def test_close_event_is_safe_when_encoder_timer_is_none(self, fix, qtbot):
        screen = Screen(_TestParent(_config_with_instruments([])))
        qtbot.addWidget(screen)
        screen.encoder_timer = None
        screen.instruments = {}

        screen.closeEvent(None)

    def test_close_event_before_init_is_safe(self, fix, qtbot):
        screen = Screen(_TestParent(_config_with_instruments([])))
        qtbot.addWidget(screen)

        screen.closeEvent(None)


class TestTabSection:
    """tab_section (pyEfis#131 / AER-172): a container instrument whose tabs
    are built through the exact same Screen/create_instrument() path a
    top-level screen uses, recursed against the container's own box."""

    def _build(self, qtbot, tabs, default_tab=0, options=None):
        opts = {"default_tab": default_tab}
        opts.update(options or {})
        config = _config_with_instruments([
            {
                "type": "tab_section",
                "row": 0,
                "column": 0,
                "span": {"rows": 10, "columns": 10},
                "options": opts,
                "tabs": tabs,
            },
        ])
        parent = _TestParent(config)
        screen = Screen(parent)
        qtbot.addWidget(screen)
        screen.resize(800, 480)
        screen.init_screen()
        return screen

    def test_tab_section_instrument_loaded(self, fix, qtbot):
        screen = self._build(qtbot, [
            {"label": "Engine", "layout": {"rows": 4, "columns": 4},
             "instruments": []},
            {"label": "Nav", "layout": {"rows": 4, "columns": 4},
             "instruments": []},
        ])
        assert 0 in screen.instruments
        tab_section = screen.instruments[0]
        assert tab_section.tab_bar.count() == 2
        assert tab_section.tab_bar.tabText(0) == "Engine"
        assert tab_section.tab_bar.tabText(1) == "Nav"

    def test_nested_instruments_are_built_through_the_same_pipeline(
        self, fix, qtbot
    ):
        """The real engineering lift: a tab's nested `instruments:` list is
        built via create_instrument(), same as a top-level screen."""
        screen = self._build(qtbot, [
            {"label": "Engine", "layout": {"rows": 4, "columns": 4},
             "instruments": [
                 {"type": "static_text", "row": 0, "column": 0,
                  "options": {"text": "OIL"}},
                 {"type": "static_text", "row": 1, "column": 0,
                  "options": {"text": "CHT"}},
             ]},
        ])
        tab_section = screen.instruments[0]
        page = tab_section._pages[0]
        assert isinstance(page, Screen)
        assert page.init is True
        assert len(page.instruments) == 2

    def test_nested_instruments_are_positioned_against_the_container_box(
        self, fix, qtbot
    ):
        """Nested instruments are laid out against the tab section's own
        width/height, not the enclosing screen's -- the coordinate-space
        recursion pyEfis#131 calls out as the real lift."""
        screen = self._build(qtbot, [
            {"label": "Engine", "layout": {"rows": 1, "columns": 1},
             "instruments": [
                 {"type": "static_text", "row": 0, "column": 0,
                  "span": {"rows": 1, "columns": 1},
                  "options": {"text": "OIL"}},
             ]},
        ])
        tab_section = screen.instruments[0]
        page = tab_section._pages[0]
        inst = page.instruments[0]
        # A single 1x1-grid instrument fills the whole tab content area
        # (below the tab bar), i.e. the container's box -- not the 800x480
        # enclosing screen.
        assert inst.width() == tab_section.stack.width()
        assert inst.height() == tab_section.stack.height()
        # The tab bar eats into the container's height, not its width -- the
        # content area is narrower vertically than the 800x480 enclosing
        # screen, proving the recursion uses the container's own box.
        assert tab_section.stack.width() == 800
        assert tab_section.stack.height() < 480

    def test_default_tab_selects_initial_page(self, fix, qtbot):
        screen = self._build(qtbot, [
            {"label": "A", "layout": {"rows": 1, "columns": 1}, "instruments": []},
            {"label": "B", "layout": {"rows": 1, "columns": 1}, "instruments": []},
            {"label": "C", "layout": {"rows": 1, "columns": 1}, "instruments": []},
        ], default_tab=2)
        tab_section = screen.instruments[0]
        assert tab_section.tab_bar.currentIndex() == 2
        assert tab_section.stack.currentIndex() == 2

    def test_default_tab_out_of_range_falls_back_to_zero(self, fix, qtbot):
        screen = self._build(qtbot, [
            {"label": "A", "layout": {"rows": 1, "columns": 1}, "instruments": []},
        ], default_tab=5)
        tab_section = screen.instruments[0]
        assert tab_section.tab_bar.currentIndex() == 0

    def _encoder_tabs(self):
        listbox = {
            "type": "listbox", "row": 0, "column": 0,
            "options": {"encoder_order": 1,
                        "lists": [{"name": "Radio",
                                   "file": "tests/data/listbox/list1.yaml"}]},
        }
        return [
            {"label": "A", "layout": {"rows": 4, "columns": 4},
             "instruments": [dict(listbox)]},
            {"label": "B", "layout": {"rows": 4, "columns": 4},
             "instruments": [dict(listbox)]},
        ]

    def _build_with_encoder(self, qtbot, tabs):
        config = _config_with_instruments([
            {"type": "tab_section", "row": 0, "column": 0,
             "span": {"rows": 10, "columns": 10},
             "options": {"default_tab": 0}, "tabs": tabs},
        ])
        config["encoder"] = "INT"
        config["encoder_button"] = "HIDEBUTTON"
        config["encoder_outer"] = "INT"
        config["encoder_timeout"] = 4000
        screen = Screen(_TestParent(config, config_path="."))
        qtbot.addWidget(screen)
        screen.resize(800, 480)
        screen.init_screen()
        return screen

    def test_tab_pages_inherit_the_screen_encoder_keys(self, fix, qtbot):
        """AER-810: an encoder_order instrument inside a tab must be driven by
        the screen's knob. Before, a page config had no encoder keys and its
        controller never connected."""
        screen = self._build_with_encoder(qtbot, self._encoder_tabs())
        for page in screen.instruments[0]._pages:
            assert page.encoder == "INT"
            assert page.encoder_button == "HIDEBUTTON"
            assert page.encoder_timeout == 4000
            assert page.encoder_outer == "INT"
            assert page.encoder_outer_input is not None
            assert page.encoder_list_sorted == [0]
            assert page.encoder_input is not None
            assert page.encoder_button_input is not None

    def test_only_the_visible_tab_takes_the_knob(self, fix, qtbot):
        """Both pages connect to the same keys; the controller's isVisible()
        guard keeps the hidden one out. Offscreen Qt reports every widget
        hidden, so (as the other encoder tests here do) each page's
        isVisible is pinned to the stack's current tab."""
        screen = self._build_with_encoder(qtbot, self._encoder_tabs())
        ts = screen.instruments[0]
        shown, hidden = ts._pages
        assert ts.stack.currentWidget() is shown
        shown.isVisible = lambda: ts.stack.currentWidget() is shown
        hidden.isVisible = lambda: ts.stack.currentWidget() is hidden
        calls = {0: [], 1: []}
        for n, page in enumerate((shown, hidden)):
            page.instruments[0].enc_highlight = (
                lambda on, n=n: calls[n].append(on))
        fix.db.set_value("INT", 1)
        assert calls[0] and calls[1] == []

    def test_tab_pages_without_screen_encoder_stay_unconnected(self, fix, qtbot):
        screen = self._build(qtbot, self._encoder_tabs())
        for page in screen.instruments[0]._pages:
            assert page.encoder is None
            assert page.encoder_input is None

    def test_empty_tabs_list_gets_one_default_tab(self, fix, qtbot):
        """Never an unrenderable state: a container with no authored tabs
        still shows one placeholder tab (matches the configurator's
        "starts with one default tab" convention, AER-173)."""
        screen = self._build(qtbot, [])
        tab_section = screen.instruments[0]
        assert tab_section.tab_bar.count() == 1

    def test_clicking_tab_bar_switches_the_visible_page(self, fix, qtbot):
        screen = self._build(qtbot, [
            {"label": "A", "layout": {"rows": 1, "columns": 1}, "instruments": []},
            {"label": "B", "layout": {"rows": 1, "columns": 1}, "instruments": []},
        ])
        tab_section = screen.instruments[0]
        tab_section.tab_bar.setCurrentIndex(1)
        assert tab_section.stack.currentIndex() == 1

    def test_close_event_closes_every_tab_page(self, fix, qtbot):
        screen = self._build(qtbot, [
            {"label": "A", "layout": {"rows": 1, "columns": 1}, "instruments": []},
            {"label": "B", "layout": {"rows": 1, "columns": 1}, "instruments": []},
        ])
        tab_section = screen.instruments[0]
        pages = list(tab_section._pages)
        closed = []
        for page in pages:
            page.close = lambda p=page: closed.append(p)

        tab_section.closeEvent(None)

        assert closed == pages

    def test_tab_label_is_actually_painted_pyefis_139(self, fix, qtbot):
        """Regression for pyEfis#139: a tab page IS a Screen, so the old
        hardcoded-black screenColor with no foreground role left the tab
        bar's inherited WindowText the same colour as the Window it sits
        on -- the label was present but invisible. Render the tab bar and
        assert enough pixels differ sharply from the background, i.e. glyph
        ink was actually painted, not merely the tab's own border/shadow
        (the fusion style outlines each tab in a ~30/255 off-black shade
        even with no fix at all -- a single differing pixel is that
        border, not text, and would make this pass unconditionally)."""
        screen = self._build(qtbot, [
            {"label": "WWWWWW", "layout": {"rows": 1, "columns": 1},
             "instruments": []},
        ])
        tab_section = screen.instruments[0]
        bar = tab_section.tab_bar
        bar.resize(max(bar.sizeHint().width(), 200), bar.sizeHint().height())

        pixmap = QPixmap(bar.size())
        pixmap.fill(QColor(0, 0, 0))
        bar.render(pixmap)
        image = pixmap.toImage()

        background = image.pixelColor(1, 1)
        mid_row = image.height() // 2
        SHARP_DELTA = 100  # well above the ~30/255 border-shading artifact
        glyph_pixels = sum(
            1 for x in range(image.width())
            if abs(image.pixelColor(x, mid_row).red() - background.red()) > SHARP_DELTA
        )
        assert glyph_pixels >= 5, (
            "tab label was not painted distinctly from its background "
            f"(only {glyph_pixels} sharply-differing pixels at the label's "
            "mid-row)"
        )

    def test_font_family_is_applied_to_the_tab_bar(self, fix, qtbot):
        """tab_section/__init__.py:65 assigned _font_family and read it
        nowhere (AER-664 finding #2) -- the tab bar's QFont must actually
        carry it."""
        screen = self._build(qtbot, [
            {"label": "A", "layout": {"rows": 1, "columns": 1}, "instruments": []},
        ])
        # Rebuild through create_instrument with an explicit font_family, the
        # same path a real screen uses (screenbuilder_preferences reads it
        # from options and passes it into every instrument builder).
        config = screen.instrument_config[0]
        config["options"]["font_family"] = "Liberation Mono"
        tab_section = screenbuilder_factory.create_instrument(
            screen, config, font_percent=None, font_family="Liberation Mono",
        )
        assert tab_section.tab_bar.font().family() == "Liberation Mono"

    def test_fg_bg_color_override_the_inherited_default(self, fix, qtbot):
        screen = self._build(qtbot, [
            {"label": "A", "layout": {"rows": 1, "columns": 1}, "instruments": []},
        ], options={"fg_color": "#ff00ff", "bg_color": "#00ffff"})
        tab_section = screen.instruments[0]

        assert tab_section.fg_color == "#ff00ff"
        assert tab_section.bg_color == "#00ffff"
        style = tab_section.tab_bar.styleSheet()
        assert "#ff00ff" in style
        assert "#00ffff" in style

    def test_fg_bg_color_unset_means_no_override(self, fix, qtbot):
        screen = self._build(qtbot, [
            {"label": "A", "layout": {"rows": 1, "columns": 1}, "instruments": []},
        ])
        tab_section = screen.instruments[0]

        assert tab_section.fg_color is None
        assert tab_section.bg_color is None
        assert tab_section.tab_bar.styleSheet() == ""

    @pytest.mark.parametrize("position,shape", [
        ("top", QTabBar.Shape.RoundedNorth),
        ("bottom", QTabBar.Shape.RoundedSouth),
        ("left", QTabBar.Shape.RoundedWest),
        ("right", QTabBar.Shape.RoundedEast),
    ])
    def test_tab_position_places_the_bar_on_the_named_edge(
        self, fix, qtbot, position, shape
    ):
        screen = self._build(qtbot, [
            {"label": "A", "layout": {"rows": 1, "columns": 1}, "instruments": []},
        ], options={"tab_position": position})
        tab_section = screen.instruments[0]
        bar = tab_section.tab_bar.geometry()
        stack = tab_section.stack.geometry()
        w, h = tab_section.width(), tab_section.height()

        assert tab_section.tab_bar.shape() == shape
        # The bar sits flush against its named edge, and the stack fills
        # everything else -- together they exactly cover the container with
        # no overlap.
        if position == "top":
            assert bar.left() == 0 and bar.top() == 0 and bar.width() == w
            assert stack.top() == bar.height() and stack.height() == h - bar.height()
        elif position == "bottom":
            assert bar.left() == 0 and bar.width() == w
            assert bar.top() == h - bar.height()
            assert stack.top() == 0 and stack.height() == h - bar.height()
        elif position == "left":
            assert bar.left() == 0 and bar.top() == 0 and bar.height() == h
            assert stack.left() == bar.width() and stack.width() == w - bar.width()
        else:  # right
            assert bar.top() == 0 and bar.height() == h
            assert bar.left() == w - bar.width()
            assert stack.left() == 0 and stack.width() == w - bar.width()

    def test_default_tab_position_is_pixel_identical_to_pre_aer664_layout(
        self, fix, qtbot
    ):
        """Guardrail: default top plus no colour override must reproduce
        the exact geometry the container used before this feature existed."""
        screen = self._build(qtbot, [
            {"label": "A", "layout": {"rows": 1, "columns": 1}, "instruments": []},
        ])
        tab_section = screen.instruments[0]
        bar_height = tab_section.tab_bar.sizeHint().height()

        assert tab_section.tab_bar.geometry().getRect() == (
            0, 0, tab_section.width(), bar_height)
        assert tab_section.stack.geometry().getRect() == (
            0, bar_height, tab_section.width(),
            tab_section.height() - bar_height)


# ── Flat svs_* editor props reach the renderer under the stripped name ────────
#
# AER-680: build_virtual_vfr strips the "svs_" prefix off every flat editor
# prop before handing the dict to SVSRenderer (svs_range_nm -> range_nm).
# svs_perf_log was declared/documented as a flat prop but svs.py kept reading
# it WITH the prefix (config.get("svs_perf_log", ...)), so the prop silently
# did nothing -- the only way to enable it was a literally double-prefixed
# key inside the legacy nested `svs:` block. apply_options/set_svs_config
# setattr raw and never flag an unknown key, so nothing else catches this
# class of mismatch. This test walks the declared prop table so a future
# rename on either side fails the build instead of surfacing on a bench
# months later.

class TestFlatSvsPropsReachRenderer:
    def _svs_prop_names(self):
        props = screenbuilder_factory.REGISTRY["virtual_vfr"].properties
        names = [p.name for p in props if p.name.startswith("svs_")]
        assert names, "virtual_vfr declared no svs_* props -- test is stale"
        return names

    def test_every_declared_prop_strips_to_a_key_svs_reads(self, qtbot):
        # svs.py hands its config to make_airport_db, which reads the
        # airport pack keys (BRF11), so that file counts as svs.py's too.
        source = "\n".join(
            p.read_text() for p in (
                Path(svs_module.__file__),
                Path(svs_module.__file__).with_name("airport_db.py")))
        missing = []
        for name in self._svs_prop_names():
            stripped = name[len("svs_"):]
            read_forms = (
                f'config.get("{stripped}"', f"config.get('{stripped}'",
                f'config["{stripped}"]', f"config['{stripped}']",
            )
            if not any(form in source for form in read_forms):
                missing.append((name, stripped))
        assert not missing, (
            "these svs_* editor props strip to a key svs.py never reads "
            f"(inert prop -- see AER-680): {missing}"
        )

    def test_build_svs_cfg_strips_prefix_for_every_declared_prop(self, qtbot):
        # Cross-check the other half of the pipeline: the flat-options ->
        # svs_cfg merge itself (screenbuilder_factory._build_svs_cfg) must
        # actually strip each declared name, not just the well-behaved ones.
        for name in self._svs_prop_names():
            stripped = name[len("svs_"):]
            sentinel = object()
            cfg = screenbuilder_factory._build_svs_cfg({name: sentinel})
            assert cfg.get(stripped) is sentinel, (
                f"{name!r} did not arrive in svs_cfg as {stripped!r}"
            )


# ── Every config value svs.py stores is read back somewhere ───────────────────
#
# G70 / pyEfis #395: svs_terrain_fill ("off = wireframe") was declared, stripped
# and read by svs.py -- so both AER-680 tests above passed -- but the stored
# self.terrain_fill was never consulted again, and no wireframe path existed.
# Turning the option off still drew filled terrain. The option was removed
# (Bill's ruling, 2026-11-07). This test closes the remaining gap: every
# attribute svs.py assigns from config.get() must be read back somewhere in
# the package, either as an attribute access or through getattr().

class TestSvsConfigAttributesAreUsed:
    _ASSIGN = re.compile(r"self\.(\w+)\s*=\s*[^\n]*config\.get\(")

    def test_every_config_attribute_is_read_somewhere(self, qtbot):
        svs_src = Path(svs_module.__file__).read_text()
        pkg = Path(svs_module.__file__).resolve().parents[2]
        all_src = "\n".join(p.read_text() for p in pkg.rglob("*.py"))
        attrs = self._ASSIGN.findall(svs_src)
        assert attrs, "no config-assigned attributes found -- test is stale"
        unused = []
        for attr in set(attrs):
            # The assignment itself is one `.attr`; a reader adds at least one
            # more, or reaches it by name through getattr().
            reads = len(re.findall(r"\." + attr + r"\b", all_src))
            reads += len(re.findall(
                r"getattr\([^)]*[\"']" + attr + r"[\"']", all_src))
            if reads < 2:
                unused.append(attr)
        assert not unused, (
            "svs.py stores these config values but nothing reads them "
            f"(inert option -- see pyEfis #395): {sorted(unused)}"
        )

    def test_terrain_fill_is_not_offered(self, qtbot):
        names = {p.name for p in
                 screenbuilder_factory.REGISTRY["virtual_vfr"].properties}
        assert "svs_terrain_fill" not in names

    @pytest.mark.parametrize("value", [True, False])
    def test_saved_screen_with_terrain_fill_still_loads(self, value, tmp_path,
                                                     qtbot):
        # A screen saved before the removal still carries the key, in either
        # state. It must pass through and be ignored, not break the renderer.
        cfg = screenbuilder_factory._build_svs_cfg(
            {"svs_terrain_fill": value, "svs_tile_path": str(tmp_path)})
        r = svs_module.SVSRenderer(cfg)
        assert not hasattr(r, "terrain_fill")
