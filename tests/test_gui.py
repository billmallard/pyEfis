import sys
import types
import logging
from unittest import mock

import pytest
from PyQt6.QtCore import QEvent
from PyQt6.QtWidgets import QApplication, QWidget
from PyQt6 import sip

import pyefis.gui as gui
import pyefis.hmi as hmi


@pytest.fixture
def app(qtbot):
    test_app = QApplication.instance()
    if test_app is None:
        test_app = QApplication([])
    return test_app


@pytest.fixture(autouse=True)
def isolated_startup_notice(tmp_path, monkeypatch):
    # Keep initialize() from reading the real acknowledgment log.
    monkeypatch.setenv("MAKERPLANE_ACK_LOG",
                       str(tmp_path / "acknowledgments.jsonl"))


@pytest.fixture(autouse=True)
def reset_gui_state():
    gui.screens.clear()
    gui.log = logging.getLogger("tests.pyefis.gui")
    hmi.initialize({})
    yield
    for screen in gui.screens:
        if screen.object is not None:
            try:
                screen.object.close()
            except RuntimeError:
                pass
    gui.screens.clear()
    sys.modules.pop("qtui", None)


def _screen_module(name):
    module = types.ModuleType(name)

    class FakeScreen(QWidget):
        instances = []

        def __init__(self, parent=None):
            super().__init__(parent)
            self.init_count = 0
            self.closed = False
            self.shown = False
            self.hidden = False
            FakeScreen.instances.append(self)

        def show(self):
            self.shown = True
            self.hidden = False
            super().show()

        def hide(self):
            self.hidden = True
            self.shown = False
            super().hide()

        def initScreen(self):
            self.init_count += 1

        def close(self):
            self.closed = True
            try:
                return super().close()
            except RuntimeError:
                return False

    module.Screen = FakeScreen
    sys.modules[name] = module
    return module


def _screen_module_without_init(name):
    module = types.ModuleType(name)

    class FakeScreen(QWidget):
        instances = []

        def __init__(self, parent=None):
            super().__init__(parent)
            self.shown = False
            self.hidden = False
            FakeScreen.instances.append(self)

        def show(self):
            self.shown = True
            self.hidden = False
            super().show()

        def hide(self):
            self.hidden = True
            self.shown = False
            super().hide()

    module.Screen = FakeScreen
    sys.modules[name] = module
    return module


def _config(width=320, height=240, default=0, full=False, **extra_main):
    main = {
        "screenWidth": width,
        "screenHeight": height,
        "screenColor": "#102030",
        "nodeID": 7,
        "defaultScreen": default,
        "screenFullSize": full,
    }
    main.update(extra_main)
    return {"main": main}


def _add_screen(name, module_name, config=None, default=False):
    screen = gui.Screen(name, module_name, config or {})
    screen.default = default
    gui.screens.append(screen)
    return screen


def test_screen_wraps_module_object_and_emits_visibility_signals(app):
    _screen_module("tests.fake_gui_screen_signal")
    screen = gui.Screen(
        "PFD",
        "tests.fake_gui_screen_signal",
        {"setting": "value"},
    )
    screen.object = mock.Mock()
    shown = mock.Mock()
    hidden = mock.Mock()
    screen.screenShow.connect(shown)
    screen.screenHide.connect(hidden)

    screen.show()
    screen.hide()

    assert screen.name == "PFD"
    assert screen.config == {"setting": "value"}
    screen.object.show.assert_called_once_with()
    screen.object.hide.assert_called_once_with()
    shown.assert_called_once_with()
    hidden.assert_called_once_with()


def test_set_default_screen_by_index_name_and_missing(app):
    _screen_module("tests.fake_gui_screen_default")
    first = _add_screen("FIRST", "tests.fake_gui_screen_default")
    second = _add_screen("SECOND", "tests.fake_gui_screen_default")

    assert gui.setDefaultScreen(1) is True
    assert first.default is False
    assert second.default is True

    assert gui.setDefaultScreen("FIRST") is True
    assert first.default is True
    assert second.default is False

    assert gui.setDefaultScreen("MISSING") is False
    assert first.default is False
    assert second.default is False


def test_main_window_paces_its_flushes(app, qtbot):
    """FLUSH1: the main window owns a flush pacer that its attitude
    indicators find through their window."""
    from pyefis import flush_pacer
    _screen_module("tests.fake_gui_screen_main_first")
    _add_screen("FIRST", "tests.fake_gui_screen_main_first", {}, True)
    window = gui.Main(_config(default=0), ".", {})
    qtbot.addWidget(window)
    assert isinstance(window.flush_pacer, flush_pacer.FlushPacer)
    assert flush_pacer.for_widget(QWidget(window)) is window.flush_pacer


def test_main_loads_screens_switches_and_exposes_config(app, qtbot):
    first_mod = _screen_module("tests.fake_gui_screen_main_first")
    second_mod = _screen_module("tests.fake_gui_screen_main_second")
    _add_screen("FIRST", "tests.fake_gui_screen_main_first", {"mode": "first"}, True)
    _add_screen("SECOND", "tests.fake_gui_screen_main_second", {"mode": "second"})

    window = gui.Main(_config(default=0), "/config/path", {"pref": True})
    qtbot.addWidget(window)

    assert window.preferences == {"pref": True}
    assert window.config_path == "/config/path"
    assert window.screenWidth == 320
    assert window.screenHeight == 240
    assert window.nodeID == 7
    assert window.running_screen == 0
    assert first_mod.Screen.instances[0].screenName == "FIRST"
    assert second_mod.Screen.instances[0].screenName == "SECOND"
    assert first_mod.Screen.instances[0].shown is True
    assert second_mod.Screen.instances[0].hidden is True
    assert second_mod.Screen.instances[0].init_count == 1
    assert window.get_config_item(second_mod.Screen.instances[0], "mode") == "second"
    assert window.get_config_item(QWidget(), "mode") is None

    window.showScreen("SECOND")
    assert window.running_screen == 1
    assert first_mod.Screen.instances[0].hidden is True
    assert second_mod.Screen.instances[0].shown is True

    window.showScreen(1)
    assert window.running_screen == 1

    window.showNextScreen()
    assert window.running_screen == 0

    window.showNextScreen()
    assert window.running_screen == 1

    window.showPrevScreen()
    assert window.running_screen == 0

    window.showScreen(0)
    assert window.running_screen == 0

    window.showPrevScreen()
    assert window.running_screen == 1

    with pytest.raises(KeyError):
        window.showScreen("NOPE")

    with pytest.raises(KeyError):
        window.showScreen(-1)


def test_main_skips_init_screen_when_hidden_screen_has_no_hook(app, qtbot):
    _screen_module("tests.fake_gui_screen_with_init")
    no_init_mod = _screen_module_without_init("tests.fake_gui_screen_without_init")
    _add_screen("FIRST", "tests.fake_gui_screen_with_init", {}, True)
    _add_screen("SECOND", "tests.fake_gui_screen_without_init")

    window = gui.Main(_config(default=0), ".", {})
    qtbot.addWidget(window)

    assert no_init_mod.Screen.instances[0].hidden is True


def _faulty_screen_module(name, where="init"):
    """A screen whose constructor (where="init") or initScreen (where="initScreen")
    raises once its widget exists, as a faulted instrument would (AER-6106)."""
    module = _screen_module(name)
    built = module.Screen

    class FaultyScreen(built):
        instances = []

        def __init__(self, parent=None):
            super().__init__(parent)
            FaultyScreen.instances.append(self)
            if where == "init":
                raise RuntimeError("planted constructor fault")

        def initScreen(self):
            raise RuntimeError("planted initScreen fault")

    if where == "init":
        FaultyScreen.initScreen = built.initScreen
    module.Screen = FaultyScreen
    return module


@pytest.mark.parametrize("where", ["init", "initScreen"])
def test_main_drops_a_non_flight_screen_that_fails_to_build(app, qtbot, where):
    flight_mod = _screen_module("tests.fake_gui_screen_drop_flight")
    bad_mod = _faulty_screen_module("tests.fake_gui_screen_drop_bad_" + where, where)
    after_mod = _screen_module("tests.fake_gui_screen_drop_after")
    _add_screen("PFD", "tests.fake_gui_screen_drop_flight", {}, True)
    _add_screen("MAP", "tests.fake_gui_screen_drop_bad_" + where)
    _add_screen("EMS", "tests.fake_gui_screen_drop_after")

    window = gui.Main(_config(), ".", {})
    qtbot.addWidget(window)
    window.show()

    assert [s.name for s in gui.screens] == ["PFD", "EMS"]
    assert window.dropped_screens == ["MAP"]
    assert window.running_screen == 0
    assert flight_mod.Screen.instances[0].isVisible()
    # The screens after the faulted one are still built.
    assert after_mod.Screen.instances[0].init_count == 1
    # The half-built widget is not left on the window to paint over the PFD.
    assert not bad_mod.Screen.instances[0].isVisible()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)
    assert sip.isdeleted(bad_mod.Screen.instances[0])

    # A button or annunciation pointing at the dropped screen is ignored; an
    # unknown name still raises, as before.
    window.showScreen("MAP")
    assert window.running_screen == 0
    with pytest.raises(KeyError):
        window.showScreen("NOPE")
    # The ``show screen`` action logs it instead: a raise in a Qt slot
    # aborts pyEfis (TESS7).
    window.actShowScreen("NOPE")
    assert window.running_screen == 0
    window.actShowScreen("EMS")
    assert window.running_screen == 1


def test_main_boots_the_flight_screen_when_the_boot_screen_is_dropped(app, qtbot):
    _faulty_screen_module("tests.fake_gui_screen_boot_bad")
    flight_mod = _screen_module("tests.fake_gui_screen_boot_flight")
    _add_screen("DataStatus", "tests.fake_gui_screen_boot_bad", {}, True)
    _add_screen("PFD", "tests.fake_gui_screen_boot_flight")

    window = gui.Main(_config(), ".", {}, flight_screen="PFD")
    qtbot.addWidget(window)
    window.show()

    assert [s.name for s in gui.screens] == ["PFD"]
    assert gui.screens[0].default is True
    assert window.running_screen == 0
    assert flight_mod.Screen.instances[0].isVisible()


@pytest.mark.parametrize("where", ["init", "initScreen"])
def test_main_still_raises_when_the_flight_screen_fails_to_build(app, where):
    _faulty_screen_module("tests.fake_gui_screen_flight_bad_" + where, where)
    _screen_module("tests.fake_gui_screen_flight_other")
    _add_screen("DataStatus", "tests.fake_gui_screen_flight_other", {}, True)
    _add_screen("PFD", "tests.fake_gui_screen_flight_bad_" + where)

    with pytest.raises(RuntimeError, match="planted"):
        gui.Main(_config(), ".", {}, flight_screen="PFD")


def test_main_uses_primary_screen_when_size_not_configured(app, qtbot, monkeypatch):
    _screen_module("tests.fake_gui_screen_primary_size")
    _add_screen("FIRST", "tests.fake_gui_screen_primary_size", {}, True)
    fake_size = mock.Mock()
    fake_size.width.return_value = 111
    fake_size.height.return_value = 222
    fake_screen = mock.Mock()
    fake_screen.size.return_value = fake_size
    monkeypatch.setattr(gui.QApplication, "primaryScreen", mock.Mock(return_value=fake_screen))

    config = _config(width=0, height=0, default=0, screenColor=None, nodeID=99)
    window = gui.Main(config, ".", {})
    qtbot.addWidget(window)

    assert window.screenWidth == 111
    assert window.screenHeight == 222
    assert window.nodeID == 99


def test_main_raises_when_no_display_available(app, monkeypatch):
    _screen_module("tests.fake_gui_screen_no_display")
    _add_screen("FIRST", "tests.fake_gui_screen_no_display", {}, True)
    monkeypatch.setattr(gui.QApplication, "primaryScreen", mock.Mock(return_value=None))

    config = _config(width=0, height=0, default=0)
    with pytest.raises(RuntimeError, match="No display available"):
        gui.Main(config, ".", {})


def test_main_events_running_screen_and_exit(app, qtbot, monkeypatch):
    _screen_module("tests.fake_gui_screen_events")
    _add_screen("FIRST", "tests.fake_gui_screen_events", {}, True)
    window = gui.Main(_config(default=0), ".", {})
    qtbot.addWidget(window)

    seen = {
        "show": mock.Mock(),
        "close": mock.Mock(),
        "press": mock.Mock(),
        "release": mock.Mock(),
    }
    window.windowShow.connect(seen["show"])
    window.windowClose.connect(seen["close"])
    window.keyPress.connect(seen["press"])
    window.keyRelease.connect(seen["release"])
    event = QEvent(QEvent.Type.None_)

    window.showEvent(event)
    window.closeEvent(event)
    window.keyPressEvent(event)
    window.keyReleaseEvent(event)

    seen["show"].assert_called_once_with(event)
    seen["close"].assert_called_once_with(event)
    seen["press"].assert_called_once_with(event)
    seen["release"].assert_called_once_with(event)
    assert window.getRunningScreen() == "Unknown"

    class NamedIndex(int):
        pass

    window.running_screen = NamedIndex(0)
    window.running_screen.name = "RUNNING"
    assert window.getRunningScreen() == gui.screens[window.running_screen].name

    monkeypatch.setattr(gui.fix, "stop", mock.Mock())
    monkeypatch.setattr(gui.time, "sleep", mock.Mock())
    monkeypatch.setattr(gui.QCoreApplication, "quit", mock.Mock())

    window.doExit()

    assert gui.screens[0].object.closed is True
    gui.fix.stop.assert_called_once_with()
    gui.time.sleep.assert_called_once_with(5)
    gui.QCoreApplication.quit.assert_called_once_with()


def test_initialize_loads_screens_menu_fms_window_and_button_timeout(
    app,
    fix,
    monkeypatch,
):
    _screen_module("tests.fake_gui_screen_initialize_one")
    _screen_module("tests.fake_gui_screen_initialize_two")
    menu_instance = mock.Mock()
    menu_class = mock.Mock(return_value=menu_instance)
    monkeypatch.setattr(gui.hmi.menu, "Menu", menu_class)
    monkeypatch.setattr(gui.scheduler, "initialize", mock.Mock())

    class FakeTimer:
        def __init__(self):
            self.callbacks = []
            self.started = False

        def add_callback(self, callback):
            self.callbacks.append(callback)

        def start(self):
            self.started = True

    timer = FakeTimer()
    fake_scheduler = mock.Mock()
    fake_scheduler.timers = []
    fake_scheduler.getTimer.side_effect = [None, timer]
    monkeypatch.setattr(gui.scheduler, "scheduler", fake_scheduler, raising=False)
    monkeypatch.setattr(gui.scheduler, "IntervalTimer", mock.Mock(return_value=timer))

    qtui = types.ModuleType("qtui")
    qtui_widget = mock.Mock()
    qtui.FMSUI = mock.Mock(return_value=qtui_widget)
    sys.modules["qtui"] = qtui

    config = {
        "main": {
            "screenWidth": 320,
            "screenHeight": 240,
            "screenColor": "#000000",
            "defaultScreen": "SECOND",
            "screenFullSize": False,
            "button_timeout": 12,
        },
        "screens": {
            "FIRST": {"module": "tests.fake_gui_screen_initialize_one"},
            "SECOND": {"module": "tests.fake_gui_screen_initialize_two"},
        },
        "menu": {"items": []},
        "FMS": {
            "module_dir": "/tmp/fms",
            "flight_plan_dir": "/tmp/plans",
            "ui_width": 640,
        },
    }

    gui.initialize(config, "/config", {"includes": {}})

    # gui._ensure_data_status_screen injects the data-status screen (the
    # annunciation opens it) but boots the configured flight screen, with the
    # startup notice as a banner over it -- nothing blocking (BACKLOG L3). The
    # fixture's IAS has no Vgnd aux, so it cannot read "on the ground" (BOOT1).
    # gui._ensure_about_screen then appends the built-in About screen (L4).
    assert [screen.name for screen in gui.screens] == ["FIRST", "SECOND", "DataStatus", "About"]
    assert gui.screens[0].default is False
    assert gui.screens[1].default is True
    assert gui.screens[2].default is False
    assert gui.mainWindow.running_screen == 1
    assert gui.screens[1].object.isVisible()
    banner = gui.mainWindow.startupNotice
    assert banner is not None and banner.isVisible()
    assert banner.parentWidget() is gui.mainWindow
    menu_class.assert_called_once_with(gui.mainWindow, {"items": []})
    menu_instance.start.assert_called_once_with()
    qtui.FMSUI.assert_called_once_with("/tmp/plans", gui.mainWindow)
    qtui_widget.resize.assert_called_once_with(640, 65)
    qtui_widget.move.assert_called_once_with(30, 32)
    menu_instance.register_target.assert_called_once_with("FMS", qtui_widget)
    gui.scheduler.initialize.assert_called_once_with()
    gui.scheduler.IntervalTimer.assert_called_once_with(12)
    assert len(timer.callbacks) == 1

    timer.callbacks[0]()
    assert fix.db.get_item("HIDEBUTTON").value is True
    fix.db.get_item("HIDEBUTTON").value = False
    assert timer.started is True


def test_initialize_boots_flight_screen_not_data_status_and_fullscreen(
        app, monkeypatch):
    _screen_module("tests.fake_gui_screen_initialize_full")
    config = {
        "main": {
            "screenWidth": 320,
            "screenHeight": 240,
            "screenColor": "#000000",
            "screenFullSize": True,
        },
        "screens": {
            "FIRST": {"module": "tests.fake_gui_screen_initialize_full"},
        },
    }
    show_full_screen = mock.Mock()
    monkeypatch.setattr(gui.Main, "showFullScreen", show_full_screen)

    gui.initialize(config, ".", {})

    # With no configured defaultScreen, screen 0 boots; the injected
    # data-status and About screens are loaded but not booted.
    assert [screen.name for screen in gui.screens] == ["FIRST", "DataStatus", "About"]
    assert gui.screens[0].default is True
    assert gui.screens[1].default is False
    show_full_screen.assert_called_once_with()


def test_initialize_uses_default_fms_width_and_existing_button_timer(
    app,
    fix,
    monkeypatch,
):
    _screen_module("tests.fake_gui_screen_initialize_defaults")
    menu_instance = mock.Mock()
    monkeypatch.setattr(gui.hmi.menu, "Menu", mock.Mock(return_value=menu_instance))
    monkeypatch.setattr(gui.scheduler, "initialize", mock.Mock())

    timer = mock.Mock()
    fake_scheduler = mock.Mock()
    fake_scheduler.getTimer.return_value = timer
    monkeypatch.setattr(gui.scheduler, "scheduler", fake_scheduler, raising=False)
    interval_timer = mock.Mock()
    monkeypatch.setattr(gui.scheduler, "IntervalTimer", interval_timer)

    qtui = types.ModuleType("qtui")
    qtui_widget = mock.Mock()
    qtui.FMSUI = mock.Mock(return_value=qtui_widget)
    sys.modules["qtui"] = qtui

    config = {
        "main": {
            "screenWidth": 320,
            "screenHeight": 240,
            "screenColor": "#000000",
            "screenFullSize": False,
            "button_timeout": 99,
        },
        "screens": {
            "FIRST": {"module": "tests.fake_gui_screen_initialize_defaults"},
        },
        "menu": {"items": []},
        "FMS": {
            "module_dir": "/tmp/fms",
            "flight_plan_dir": "/tmp/plans",
        },
    }

    gui.initialize(config, ".", {})

    qtui_widget.resize.assert_called_once_with(1000, 65)
    timer.add_callback.assert_called_once()
    interval_timer.assert_not_called()


def test_initialize_raises_when_screen_module_fails(app):
    config = {
        "main": {
            "screenWidth": 320,
            "screenHeight": 240,
            "screenColor": "#000000",
            "screenFullSize": False,
        },
        "screens": {
            "BROKEN": {"module": "tests.fake_gui_missing_module"},
        },
    }

    with pytest.raises(ModuleNotFoundError):
        gui.initialize(config, ".", {})


# -- show screen for (FPLTAB1, AER-8140) --------------------------------------

def _fpl_window(qtbot, nested_on_pfd):
    """A PFD that boots, and a stock FLIGHTPLAN screen. With *nested_on_pfd*
    the PFD places a flight_plan in a nested page, as a tab_section's Flight
    Plan tab does (the page is a Screen of its own with its own configs)."""
    _screen_module("tests.fake_gui_screen_fpltab_pfd")
    _screen_module("tests.fake_gui_screen_fpltab_fpl")
    _add_screen("PFD", "tests.fake_gui_screen_fpltab_pfd", default=True)
    _add_screen("FLIGHTPLAN", "tests.fake_gui_screen_fpltab_fpl")
    window = gui.Main(_config(), ".", {})
    qtbot.addWidget(window)
    pfd, fpl = (s.object for s in gui.screens)
    pfd.instrument_config = {0: {"type": "airspeed_tape"},
                             1: {"type": "tab_section"}}
    page = QWidget(QWidget(pfd))
    page.instrument_config = {0: {"type": "flight_plan" if nested_on_pfd
                                  else "moving_map"}}
    fpl.instrument_config = {0: {"type": "flight_plan"}}
    return window


def test_show_screen_for_stays_on_a_screen_holding_the_instrument(app, qtbot):
    window = _fpl_window(qtbot, nested_on_pfd=True)
    window.actShowScreenFor("flight_plan, FLIGHTPLAN")
    assert gui.screens[window.running_screen].name == "PFD"


def test_show_screen_for_falls_back_to_the_named_screen(app, qtbot):
    window = _fpl_window(qtbot, nested_on_pfd=False)
    window.actShowScreenFor("flight_plan, FLIGHTPLAN")
    assert gui.screens[window.running_screen].name == "FLIGHTPLAN"
    # Already on a screen that holds one: it stays.
    window.actShowScreenFor("flight_plan, PFD")
    assert gui.screens[window.running_screen].name == "FLIGHTPLAN"


def test_show_screen_for_an_unknown_fallback_is_logged_not_raised(
        app, qtbot, caplog):
    window = _fpl_window(qtbot, nested_on_pfd=False)
    with caplog.at_level(logging.ERROR, logger="tests.pyefis.gui"):
        window.actShowScreenFor("flight_plan, NOPE")
    assert gui.screens[window.running_screen].name == "PFD"
    assert "show screen NOPE: no such screen" in caplog.text


def test_show_screen_for_is_a_registered_hmi_action(app, qtbot):
    window = _fpl_window(qtbot, nested_on_pfd=False)
    hmi.actions.showScreenFor.connect(window.actShowScreenFor)
    try:
        hmi.actions.trigger("show screen for", "flight_plan, FLIGHTPLAN")
    finally:
        hmi.actions.showScreenFor.disconnect(window.actShowScreenFor)
    assert gui.screens[window.running_screen].name == "FLIGHTPLAN"
