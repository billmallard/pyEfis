import logging
import os
import importlib
import importlib.resources
import types
from unittest import mock

import pytest
import yaml

import pyefis.main as main_module


class FakeApp:
    instances = []

    # main() sets AA_ShareOpenGLContexts before constructing the app (it must
    # be set pre-construction for the SVS QOpenGLWidget share group), so the
    # stand-in needs a no-op class-level setAttribute.
    setAttribute = staticmethod(lambda *args, **kwargs: None)

    # Default matches the Beelink (X11); AER-2002 tests override this to
    # "eglfs" to exercise the Pi 5 SIGUSR1-screenshot-skip path.
    platformName = staticmethod(lambda: "xcb")

    def __init__(self, argv):
        self.argv = argv
        self.exec = mock.Mock(return_value=7)
        FakeApp.instances.append(self)


class FakeFixItem:
    def __init__(self):
        self.value = None
        # Real FIX items always carry the quality flags; gui's CAS-not-shown
        # watch reads them on every poll.
        self.old = False
        self.bad = False
        self.fail = False


class FakeResource:
    def __init__(self, name, path=None, children=None):
        self.name = name
        self._path = path
        self._children = children or []

    def iterdir(self):
        return iter(self._children)

    def is_dir(self):
        return bool(self._children)

    def as_posix(self):
        return str(self._path)


# BINDMERGE1: main supplies the stock bindings layer's include name when the
# preferences lack it, and BINDPANEL1 the empty panel layer's.
STOCK_INCLUDE = {"DATABINDING_STOCK": "databindings/stock.yaml",
                 "DATABINDING_MANAGED": "databindings/panel_none.yaml"}


@pytest.fixture
def config_files(tmp_path):
    config_file = tmp_path / "default.yaml"
    config_file.write_text("main: {}\n")
    preferences_file = tmp_path / "preferences.yaml"
    preferences_file.write_text(yaml.safe_dump({"enabled": {"AUTO_START": True}}))
    return config_file, preferences_file


@pytest.fixture
def patched_runtime(monkeypatch):
    FakeApp.instances = []
    version_item = FakeFixItem()
    fake_fms = mock.Mock()

    monkeypatch.delenv("INVOCATION_ID", raising=False)
    monkeypatch.setattr(main_module, "QApplication", FakeApp)
    monkeypatch.setattr(main_module.fix, "initialize", mock.Mock())
    monkeypatch.setattr(main_module.fix, "stop", mock.Mock())
    # The real one patches pyavtools' DB_Item class for the rest of the session.
    monkeypatch.setattr(main_module.fix_watchdog, "use_spec_flag_order", mock.Mock())
    fake_db = types.SimpleNamespace(get_item=mock.Mock(return_value=version_item))
    monkeypatch.setattr(
        main_module.fix, "db", fake_db, raising=False
    )
    monkeypatch.setattr(main_module.hmi, "initialize", mock.Mock())
    monkeypatch.setattr(main_module.hmi.keys, "initialize", mock.Mock())
    monkeypatch.setattr(main_module.gui, "initialize", mock.Mock())
    monkeypatch.setattr(main_module.gui, "mainWindow", object(), raising=False)
    # The real frame monitor installs an application-wide paint filter on
    # whatever QApplication this worker already has, keyed to the window
    # above. An object() window has no isAncestorOf, and the filter outlives
    # the test: every later Qt test on the worker that paints raised in the
    # event loop (22 setup errors in an unrelated PR's CI).
    monkeypatch.setattr(main_module.frame_monitor, "start", mock.Mock())
    monkeypatch.setattr(main_module.hooks, "initialize", mock.Mock())
    monkeypatch.setattr(main_module.logging, "basicConfig", mock.Mock())
    monkeypatch.setattr(main_module.logging.config, "dictConfig", mock.Mock())
    monkeypatch.setattr(main_module.logging.config, "fileConfig", mock.Mock())
    # Keep the log rate limit off the test process's own log handlers.
    monkeypatch.setattr(main_module.logfilter, "install", mock.Mock(return_value=None))
    monkeypatch.setattr(
        main_module.instrument_table,
        "external_module",
        mock.Mock(return_value=fake_fms),
    )
    monkeypatch.setattr(main_module, "create_config_dir", mock.Mock())

    return types.SimpleNamespace(version_item=version_item, fms=fake_fms)


def test_merge_dict_recursively_updates_nested_values():
    dest = {"main": {"width": 800, "height": 480}, "keep": True}
    override = {"main": {"height": 600}, "new": "value"}

    main_module.merge_dict(dest, override)

    assert dest == {
        "main": {"width": 800, "height": 600},
        "keep": True,
        "new": "value",
    }


def test_main_with_config_file_runs_startup_and_shutdown(
    monkeypatch, config_files, patched_runtime
):
    config_file, _preferences_file = config_files
    config = {
        "hooks": {"sample": {"module": "custom.hook"}},
        "keybindings": [{"key": "A"}],
        "FMS": {"module_dir": "/fms/path", "aircraft_config": "aircraft.yaml"},
    }
    monkeypatch.setattr(main_module.sys, "argv", ["pyefis", "--config-file", str(config_file)])
    monkeypatch.setattr(main_module.cfg, "from_yaml", mock.Mock(return_value=config))

    with pytest.raises(SystemExit) as exc:
        main_module.main()

    assert exc.value.code == 7
    main_module.create_config_dir.assert_not_called()
    main_module.cfg.from_yaml.assert_called_once_with(
        str(config_file), preferences={"enabled": {"AUTO_START": True},
                                       "includes": STOCK_INCLUDE}
    )
    main_module.fix.initialize.assert_called_once_with(config)
    main_module.hmi.initialize.assert_called_once_with(config)
    main_module.instrument_table.external_module.assert_called_once_with("FixIntf")
    patched_runtime.fms.start.assert_called_once_with("aircraft.yaml")
    main_module.gui.initialize.assert_called_once_with(
        config, str(config_file.parent), {"enabled": {"AUTO_START": True}, "includes": STOCK_INCLUDE}
    )
    assert patched_runtime.version_item.value == main_module.__version__
    main_module.hmi.keys.initialize.assert_called_once_with(
        main_module.gui.mainWindow, config["keybindings"]
    )
    main_module.hooks.initialize.assert_called_once_with(config["hooks"])
    main_module.fix.stop.assert_called_once_with()
    patched_runtime.fms.stop.assert_called_once_with()


def test_main_rate_limits_the_log_and_flushes_it_at_exit(
    monkeypatch, config_files, patched_runtime
):
    # BRF54: a warning from a hot loop must not fill the disk, on an install
    # whose edited default.yaml predates the setting too.
    config_file, _preferences_file = config_files
    monkeypatch.setattr(main_module.sys, "argv", ["pyefis", "--config-file", str(config_file)])
    monkeypatch.setattr(main_module.cfg, "from_yaml", mock.Mock(return_value={"hooks": {}}))
    limit = mock.Mock()
    main_module.logfilter.install.return_value = limit

    with pytest.raises(SystemExit):
        main_module.main()

    main_module.logfilter.install.assert_called_once_with(10, 1.0)
    limit.flush.assert_called_once_with()


def test_main_takes_the_log_rate_limit_from_the_config(
    monkeypatch, config_files, patched_runtime
):
    config_file, _preferences_file = config_files
    monkeypatch.setattr(main_module.sys, "argv", ["pyefis", "--config-file", str(config_file)])
    monkeypatch.setattr(main_module.cfg, "from_yaml", mock.Mock(return_value={
        "hooks": {}, "log rate limit": {"per interval": 0, "interval": 5.0}}))

    with pytest.raises(SystemExit):
        main_module.main()

    main_module.logfilter.install.assert_called_once_with(0, 5.0)


def test_shipped_config_sets_the_default_log_rate_limit():
    path = os.path.join(os.path.dirname(main_module.__file__), "config", "default.yaml")
    with open(path) as f:
        shipped = yaml.safe_load(f)
    assert shipped["log rate limit"] == {"per interval": 10, "interval": 1.0}


def test_main_sets_the_flag_order_before_the_fix_client_starts(
    monkeypatch, config_files, patched_runtime
):
    # NFX1: the interval outputs bind output_value when the gateway defines
    # each item, inside fix.initialize, so the override has to come first.
    config_file, _preferences_file = config_files
    monkeypatch.setattr(main_module.sys, "argv", ["pyefis", "--config-file", str(config_file)])
    monkeypatch.setattr(main_module.cfg, "from_yaml", mock.Mock(return_value={"hooks": {}}))
    order = main_module.fix_watchdog.use_spec_flag_order
    main_module.fix.initialize.side_effect = lambda config: (
        None if order.called else pytest.fail("fix.initialize ran before use_spec_flag_order"))

    with pytest.raises(SystemExit):
        main_module.main()

    order.assert_called_once_with()
    main_module.fix.initialize.assert_called_once()


def test_main_in_kiosk_mode_loads_no_keybindings(
    monkeypatch, config_files, patched_runtime
):
    # DEMO4: a demo kiosk has no keyboard, and a key must not reach exit
    config_file, _preferences_file = config_files
    config = {"hooks": {}, "keybindings": [{"key": "Q", "action": "exit"}],
              "kiosk": {"enabled": True}}
    monkeypatch.setattr(main_module.sys, "argv", ["pyefis", "--config-file", str(config_file)])
    monkeypatch.setattr(main_module.cfg, "from_yaml", mock.Mock(return_value=config))
    monkeypatch.setattr(main_module.kiosk, "initialize", mock.Mock())
    try:
        with pytest.raises(SystemExit):
            main_module.main()
        assert main_module.kiosk.locked()
        main_module.hmi.keys.initialize.assert_not_called()
        main_module.kiosk.initialize.assert_called_once_with(
            main_module.gui.mainWindow, main_module.fix, main_module.gui.screens)
    finally:
        main_module.kiosk.configure(None)


def test_main_builds_the_system_menu_after_the_kiosk(
    monkeypatch, config_files, patched_runtime
):
    # MENU1: built last, over every screen, banner and the DEMO marking
    config_file, _preferences_file = config_files
    monkeypatch.setattr(main_module.sys, "argv", ["pyefis", "--config-file", str(config_file)])
    monkeypatch.setattr(main_module.cfg, "from_yaml", mock.Mock(return_value={"hooks": {}}))
    order = []
    monkeypatch.setattr(main_module.kiosk, "initialize",
                        mock.Mock(side_effect=lambda *a: order.append("kiosk")))
    monkeypatch.setattr(main_module.system_menu, "initialize",
                        mock.Mock(side_effect=lambda *a: order.append("menu")))
    with pytest.raises(SystemExit):
        main_module.main()
    main_module.system_menu.initialize.assert_called_once_with(
        main_module.gui.mainWindow, main_module.fix, main_module.gui.screens)
    assert order == ["kiosk", "menu"]


def test_main_sigusr1_screenshot_disabled_on_eglfs(
    monkeypatch, config_files, patched_runtime, caplog
):
    # AER-2002: on the Pi 5 (eglfs), grabbing the SVS QOpenGLWidget can
    # black out the live SVS until restart. main() must recognize the
    # eglfs platform and arm the SIGUSR1 handler in skip mode instead of
    # its normal grab-and-save mode.
    config_file, _preferences_file = config_files
    monkeypatch.setattr(main_module.sys, "argv", ["pyefis", "--config-file", str(config_file)])
    monkeypatch.setattr(FakeApp, "platformName", staticmethod(lambda: "eglfs"))
    monkeypatch.setattr(main_module.cfg, "from_yaml", mock.Mock(return_value={"hooks": {}}))

    with caplog.at_level("INFO"):
        with pytest.raises(SystemExit):
            main_module.main()

    messages = "\n".join(r.message for r in caplog.records)
    assert "SIGUSR1 handler armed (eglfs: screenshot disabled, AER-2002" in messages
    assert "SIGUSR1 -> /tmp/pyefis_screenshot.png handler armed" not in messages


def test_main_sigusr1_screenshot_armed_normally_off_eglfs(
    monkeypatch, config_files, patched_runtime, caplog
):
    # Companion to the eglfs test above: confirm the Beelink (X11) path is
    # unchanged -- the normal grab-and-save handler still arms.
    config_file, _preferences_file = config_files
    monkeypatch.setattr(main_module.sys, "argv", ["pyefis", "--config-file", str(config_file)])
    monkeypatch.setattr(main_module.cfg, "from_yaml", mock.Mock(return_value={"hooks": {}}))

    with caplog.at_level("INFO"):
        with pytest.raises(SystemExit):
            main_module.main()

    messages = "\n".join(r.message for r in caplog.records)
    assert "SIGUSR1 -> /tmp/pyefis_screenshot.png handler armed" in messages


def test_main_disarms_the_sigusr1_screenshot_when_exec_returns(
    qapp, monkeypatch, config_files, patched_runtime
):
    # AER-7217: the screenshot QTimer is parentless and the SIGUSR1 handler
    # process-wide. With exec() stubbed (as every test here does) both used
    # to outlive main(), and the timer fired _maybe_screenshot inside a later
    # test on the same xdist worker and segfaulted it. Once exec() returns,
    # the timer must be stopped and disconnected and the handler restored.
    # qapp: a real QApplication, as on a CI worker, so the timer really runs.
    import signal
    import PyQt6.QtCore as qtcore

    timers = []

    class RecordingTimer(qtcore.QTimer):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            timers.append(self)

        def timeout_receivers(self):
            return self.receivers(self.timeout)

    monkeypatch.setattr(qtcore, "QTimer", RecordingTimer)
    config_file, _preferences_file = config_files
    monkeypatch.setattr(main_module.sys, "argv", ["pyefis", "--config-file", str(config_file)])
    monkeypatch.setattr(main_module.cfg, "from_yaml", mock.Mock(return_value={"hooks": {}}))
    before = signal.getsignal(signal.SIGUSR1)

    with pytest.raises(SystemExit):
        main_module.main()

    assert FakeApp.instances[0].exec.called
    assert len(timers) == 1
    assert timers[0].interval() == 100
    assert not timers[0].isActive()
    assert timers[0].timeout_receivers() == 0
    assert signal.getsignal(signal.SIGUSR1) is before


def test_save_screenshot_repaints_the_gl_viewport_after_the_grab(qtbot, tmp_path):
    # AER-6639: on the Beelink, the grab left the AI's GL viewport to be
    # composed black at the next repaint of anything over it (a touch on the
    # HDG readout or the baro box), and a static bus never repainted the AI.
    # The screenshot must ask every GL widget to repaint once the grab is done.
    from PyQt6.QtGui import QPixmap
    from PyQt6.QtOpenGLWidgets import QOpenGLWidget
    from PyQt6.QtWidgets import QGraphicsView, QWidget

    events = []

    class Viewport(QOpenGLWidget):
        def update(self):
            events.append("repaint")

    window = QWidget()
    qtbot.addWidget(window)
    ai = QGraphicsView(window)       # the AI's shape: a view on a GL viewport
    ai.setViewport(Viewport())

    def grab():
        events.append("grab")
        pix = QPixmap(4, 4)
        pix.fill()
        return pix

    window.grab = grab
    path = tmp_path / "shot.png"

    assert main_module.save_screenshot(window, str(path)) is True
    assert path.exists()
    assert events == ["grab", "repaint"]


def test_save_screenshot_of_a_screen_saves_without_repainting(tmp_path):
    # app.primaryScreen() is the fallback target before the main window
    # exists; a screen has no widgets to repaint.
    from PyQt6.QtGui import QPixmap

    pix = QPixmap(4, 4)
    pix.fill()
    screen = mock.Mock(spec=["grabWindow"])
    screen.grabWindow.return_value = pix
    path = tmp_path / "shot.png"

    assert main_module.save_screenshot(screen, str(path)) is True
    screen.grabWindow.assert_called_once_with(0)
    assert path.exists()


def _window_with_a_never_shown_page(qtbot):
    # SHOTSTALL1: a shown window whose second screen has never been shown,
    # so its instruments' first resize events are still pending.
    from PyQt6.QtWidgets import QStackedWidget, QWidget

    class Instrument(QWidget):
        def __init__(self, parent):
            super().__init__(parent)
            self.resizes = 0

        def resizeEvent(self, event):
            self.resizes += 1

    window = QStackedWidget()
    qtbot.addWidget(window)
    window.addWidget(QWidget())
    page = QWidget()
    window.addWidget(page)
    gauges = [Instrument(page) for _ in range(3)]
    for g in gauges:
        g.resize(40, 30)
    window.resize(120, 90)
    window.show()
    qtbot.waitExposed(window)
    return window, gauges


def test_a_grab_delivers_the_resizes_a_hidden_screen_still_owes(qtbot):
    # The mechanism SHOTSTALL1 works around: the first grab of the window
    # lays out every never-shown screen, all inside the grab's one call.
    window, gauges = _window_with_a_never_shown_page(qtbot)
    assert [g.resizes for g in gauges] == [0, 0, 0]
    window.grab()
    assert [g.resizes for g in gauges] == [1, 1, 1]


def test_pending_geometry_delivers_them_a_slice_at_a_time_before_the_grab(qtbot):
    from PyQt6.QtCore import Qt

    window, gauges = _window_with_a_never_shown_page(qtbot)
    prep = main_module.PendingGeometry(window)
    # A zero budget is one widget per step: the loop gets control back
    # between them.
    while not prep.step(budget_s=0.0):
        assert prep.steps < 100
    assert [g.resizes for g in gauges] == [1, 1, 1]
    assert prep.delivered >= 3 and prep.steps > 3
    assert not any(g.testAttribute(Qt.WidgetAttribute.WA_PendingResizeEvent)
                   for g in gauges)
    assert all(g.updatesEnabled() for g in gauges)
    window.grab()
    assert [g.resizes for g in gauges] == [1, 1, 1]


def test_pending_geometry_skips_a_widget_deleted_while_queued(qtbot):
    from PyQt6 import sip

    _window, gauges = _window_with_a_never_shown_page(qtbot)
    prep = main_module.PendingGeometry(gauges[0])
    sip.delete(gauges[0])
    assert prep.step() is True
    assert prep.delivered == 0


def test_screenshot_job_writes_the_file_once_the_geometry_is_delivered(qtbot, tmp_path):
    window, gauges = _window_with_a_never_shown_page(qtbot)
    path = tmp_path / "shot.png"
    job = main_module.ScreenshotJob(str(path), budget_s=0.0)
    line = None
    while line is None:
        assert not path.exists()
        line = job.tick(window)
        assert job.busy == (line is None)
    assert path.exists()
    assert [g.resizes for g in gauges] == [1, 1, 1]
    assert line.startswith(f"screenshot save -> {path} (True) in ")
    assert "pending resizes first" in line


def test_screenshot_job_of_a_screen_saves_in_one_tick(tmp_path):
    from PyQt6.QtGui import QPixmap

    pix = QPixmap(4, 4)
    pix.fill()
    screen = mock.Mock(spec=["grabWindow"])
    screen.grabWindow.return_value = pix
    path = tmp_path / "shot.png"
    job = main_module.ScreenshotJob(str(path))

    line = job.tick(screen)

    assert line.startswith(f"screenshot save -> {path} (True) in ")
    assert "pending" not in line
    assert not job.busy


def test_main_config_search_checks_multiple_paths_before_match(
    monkeypatch, config_files, patched_runtime, tmp_path
):
    config_file, _preferences_file = config_files
    missing_path = tmp_path / "missing"
    matching_path = config_file.parent
    monkeypatch.setattr(main_module, "path_options", [str(missing_path), str(matching_path)])
    monkeypatch.setattr(main_module.sys, "argv", ["pyefis", "--config-file", str(config_file)])
    monkeypatch.setattr(main_module.cfg, "from_yaml", mock.Mock(return_value={"hooks": {}}))

    with pytest.raises(SystemExit):
        main_module.main()

    assert main_module.config_path == str(config_file.parent)


def test_main_config_search_handles_empty_path_options_with_config_file(
    monkeypatch, config_files, patched_runtime
):
    config_file, _preferences_file = config_files
    monkeypatch.setattr(main_module, "path_options", [])
    monkeypatch.setattr(main_module.sys, "argv", ["pyefis", "--config-file", str(config_file)])
    monkeypatch.setattr(main_module.cfg, "from_yaml", mock.Mock(return_value={"hooks": {}}))

    with pytest.raises(SystemExit):
        main_module.main()

    main_module.cfg.from_yaml.assert_called_once_with(
        str(config_file), preferences={"enabled": {"AUTO_START": True},
                                       "includes": STOCK_INCLUDE}
    )


def test_main_without_config_file_creates_user_config_and_uses_basic_logging(
    monkeypatch, tmp_path, patched_runtime
):
    config_dir = tmp_path / "makerplane" / "pyefis" / "config"
    config_dir.mkdir(parents=True)
    (config_dir / "default.yaml").write_text("main: {}\n")
    (config_dir / "preferences.yaml").write_text("{}\n")
    monkeypatch.setattr(main_module, "user_home", str(tmp_path))
    monkeypatch.setattr(main_module.sys, "argv", ["pyefis"])
    monkeypatch.setattr(main_module.cfg, "from_yaml", mock.Mock(return_value={"hooks": {}}))

    with pytest.raises(SystemExit) as exc:
        main_module.main()

    assert exc.value.code == 7
    main_module.create_config_dir.assert_called_once_with(
        f"{tmp_path}/makerplane/pyefis"
    )
    main_module.logging.basicConfig.assert_called_once_with()
    main_module.hmi.keys.initialize.assert_not_called()
    main_module.instrument_table.external_module.assert_not_called()


def test_main_logs_what_the_config_seed_added(monkeypatch, tmp_path, patched_runtime, caplog):
    # AER-7606, BINDMERGE1: the seed runs before logging is set up, and under the bench's
    # xinit its print reaches no log, so main logs the notes afterwards.
    config_dir = tmp_path / "makerplane" / "pyefis" / "config"
    config_dir.mkdir(parents=True)
    (config_dir / "default.yaml").write_text("main: {}\n")
    (config_dir / "preferences.yaml").write_text("{}\n")
    monkeypatch.setattr(main_module, "user_home", str(tmp_path))
    monkeypatch.setattr(main_module.sys, "argv", ["pyefis"])
    monkeypatch.setattr(main_module.cfg, "from_yaml", mock.Mock(return_value={"hooks": {}}))
    note = "Removed 1 stock binding copies from x/databindings/default.yaml: TSBTN{id}53"
    main_module.create_config_dir.side_effect = \
        lambda _: main_module._seed_note(note)

    with caplog.at_level(logging.WARNING), pytest.raises(SystemExit):
        main_module.main()

    assert [r.getMessage() for r in caplog.records
            if r.levelno == logging.WARNING and "stock binding" in r.getMessage()] == [note]
    assert main_module.seed_notes == []


def test_main_merges_custom_preferences_and_configures_logging_dict(
    monkeypatch, config_files, patched_runtime
):
    config_file, preferences_file = config_files
    preferences_file.write_text(
        yaml.safe_dump({"display": {"brightness": 20}, "enabled": {}})
    )
    preferences_file.with_suffix(".yaml.custom").write_text(
        yaml.safe_dump({"display": {"brightness": 80}})
    )
    logging_config = {"version": 1}
    monkeypatch.setattr(main_module.sys, "argv", ["pyefis", "--config-file", str(config_file)])
    monkeypatch.setattr(
        main_module.cfg,
        "from_yaml",
        mock.Mock(return_value={"hooks": {}, "logging": logging_config}),
    )

    with pytest.raises(SystemExit):
        main_module.main()

    main_module.cfg.from_yaml.assert_called_once_with(
        str(config_file), preferences={"display": {"brightness": 80}, "enabled": {},
                                       "includes": STOCK_INCLUDE}
    )
    main_module.logging.config.dictConfig.assert_called_once_with(logging_config)


def test_main_uses_log_config_file_when_provided(
    monkeypatch, config_files, patched_runtime, tmp_path
):
    config_file, _preferences_file = config_files
    log_config = tmp_path / "logging.ini"
    log_config.write_text("[loggers]\nkeys=root\n")
    monkeypatch.setattr(
        main_module.sys,
        "argv",
        ["pyefis", "--config-file", str(config_file), "--log-config", str(log_config)],
    )
    monkeypatch.setattr(main_module.cfg, "from_yaml", mock.Mock(return_value={"hooks": {}}))

    with pytest.raises(SystemExit):
        main_module.main()

    passed_file = main_module.logging.config.fileConfig.call_args.args[0]
    assert passed_file.name == str(log_config)
    main_module.logging.config.dictConfig.assert_not_called()
    main_module.logging.basicConfig.assert_not_called()


@pytest.mark.parametrize(
    ("argv", "expected_level"),
    [
        (["pyefis", "--verbose"], main_module.logging.INFO),
        (["pyefis", "--debug"], main_module.logging.DEBUG),
    ],
)
def test_main_sets_requested_log_level(
    monkeypatch, config_files, patched_runtime, argv, expected_level
):
    config_file, _preferences_file = config_files
    logger = mock.Mock()
    # pytest's logging plugin iterates logging.getLogger().manager.loggerDict
    # around each test phase; with getLogger globally mocked, that attribute
    # must be a real iterable or the plugin raises in teardown ("'Mock' object
    # is not iterable") on newer pytest, leaking the patch and cascading errors
    # into every later test. A plain empty dict keeps the plugin happy.
    logger.manager.loggerDict = {}
    monkeypatch.setattr(
        main_module.sys, "argv", argv + ["--config-file", str(config_file)]
    )
    monkeypatch.setattr(main_module.logging, "getLogger", mock.Mock(return_value=logger))
    monkeypatch.setattr(main_module.cfg, "from_yaml", mock.Mock(return_value={"hooks": {}}))

    with pytest.raises(SystemExit):
        main_module.main()

    logger.setLevel.assert_called_once_with(expected_level)


def test_main_systemd_exits_when_auto_start_is_false(
    monkeypatch, config_files, patched_runtime
):
    config_file, _preferences_file = config_files
    monkeypatch.setattr(main_module.sys, "argv", ["pyefis", "--config-file", str(config_file)])
    monkeypatch.setitem(main_module.environ, "INVOCATION_ID", "systemd")
    monkeypatch.setattr(main_module.cfg, "from_yaml", mock.Mock(return_value={"auto start": False}))
    monkeypatch.setattr(main_module.os, "_exit", mock.Mock(side_effect=SystemExit(0)))

    with pytest.raises(SystemExit) as exc:
        main_module.main()

    assert exc.value.code == 0
    main_module.os._exit.assert_called_once_with(0)
    main_module.fix.initialize.assert_not_called()


def test_main_systemd_string_auto_start_checks_preferences_enabled(
    monkeypatch, config_files, patched_runtime
):
    config_file, preferences_file = config_files
    preferences_file.write_text(yaml.safe_dump({"enabled": {"AUTO_START": False}}))
    monkeypatch.setattr(main_module.sys, "argv", ["pyefis", "--config-file", str(config_file)])
    monkeypatch.setitem(main_module.environ, "INVOCATION_ID", "systemd")
    monkeypatch.setattr(
        main_module.cfg, "from_yaml", mock.Mock(return_value={"auto start": "AUTO_START"})
    )
    monkeypatch.setattr(main_module.os, "_exit", mock.Mock(side_effect=SystemExit(0)))

    with pytest.raises(SystemExit):
        main_module.main()

    main_module.os._exit.assert_called_once_with(0)


def test_main_systemd_string_auto_start_exits_when_enabled_section_missing(
    monkeypatch, config_files, patched_runtime
):
    config_file, preferences_file = config_files
    preferences_file.write_text(yaml.safe_dump({"display": {}}))
    monkeypatch.setattr(main_module.sys, "argv", ["pyefis", "--config-file", str(config_file)])
    monkeypatch.setitem(main_module.environ, "INVOCATION_ID", "systemd")
    monkeypatch.setattr(
        main_module.cfg, "from_yaml", mock.Mock(return_value={"auto start": "AUTO_START"})
    )
    monkeypatch.setattr(main_module.os, "_exit", mock.Mock(side_effect=SystemExit(0)))

    with pytest.raises(SystemExit):
        main_module.main()

    main_module.os._exit.assert_called_once_with(0)


@pytest.mark.parametrize("config", [{"auto start": "AUTO_START"}, {"auto start": True}])
def test_main_systemd_continues_when_auto_start_is_enabled(
    monkeypatch, config_files, patched_runtime, config
):
    config_file, _preferences_file = config_files
    config["hooks"] = {}
    monkeypatch.setattr(main_module.sys, "argv", ["pyefis", "--config-file", str(config_file)])
    monkeypatch.setitem(main_module.environ, "INVOCATION_ID", "systemd")
    monkeypatch.setattr(main_module.os, "_exit", mock.Mock())
    monkeypatch.setattr(main_module.cfg, "from_yaml", mock.Mock(return_value=config))

    with pytest.raises(SystemExit) as exc:
        main_module.main()

    assert exc.value.code == 7
    main_module.os._exit.assert_not_called()
    main_module.fix.initialize.assert_called_once_with(config)


def test_main_exits_process_when_gui_initialize_fails(
    monkeypatch, config_files, patched_runtime
):
    # fix.initialize()/hmi.initialize() have already started non-daemon
    # background threads by the time gui.initialize() runs; if that failure
    # were allowed to unwind as a normal exception, those threads would
    # keep the process alive forever (AER-762). main() must instead force
    # an immediate process exit so a supervisor sees the death and can act.
    config_file, _preferences_file = config_files
    monkeypatch.setattr(main_module.sys, "argv", ["pyefis", "--config-file", str(config_file)])
    monkeypatch.setattr(main_module.cfg, "from_yaml", mock.Mock(return_value={"hooks": {}}))
    monkeypatch.setattr(
        main_module.gui, "initialize", mock.Mock(side_effect=RuntimeError("no display"))
    )
    monkeypatch.setattr(main_module.os, "_exit", mock.Mock(side_effect=SystemExit(1)))

    with pytest.raises(SystemExit) as exc:
        main_module.main()

    assert exc.value.code == 1
    main_module.os._exit.assert_called_once_with(1)
    # app.exec() must never be reached once GUI init has failed terminally.
    assert FakeApp.instances[0].exec.called is False


def _exit_mock(monkeypatch):
    # SystemExit stands in for the process dying, so main() stops where
    # os._exit() would have ended it.
    monkeypatch.setattr(main_module.os, "_exit", mock.Mock(side_effect=SystemExit(1)))


def test_main_exits_process_when_hmi_initialize_fails(
    monkeypatch, config_files, patched_runtime, caplog
):
    # STARTGUARD1: the FIX client's non-daemon thread is already running
    # when hmi.initialize() builds the bindings, so a bad binding condition
    # (hmi/data.py raises ValueError) must restart pyEfis, not leave the
    # main thread dead behind a live process and a black display.
    config_file, _preferences_file = config_files
    monkeypatch.setattr(main_module.sys, "argv", ["pyefis", "--config-file", str(config_file)])
    monkeypatch.setattr(main_module.cfg, "from_yaml", mock.Mock(return_value={"hooks": {}}))
    main_module.hmi.initialize.side_effect = ValueError("bad binding condition")
    _exit_mock(monkeypatch)

    with caplog.at_level(logging.CRITICAL), pytest.raises(SystemExit) as exc:
        main_module.main()

    assert exc.value.code == 1
    main_module.os._exit.assert_called_once_with(1)
    main_module.gui.initialize.assert_not_called()
    assert FakeApp.instances[0].exec.called is False
    assert "Fatal error initializing HMI - exiting" in caplog.text


@pytest.mark.parametrize("target,step", [
    ("kiosk.initialize", "kiosk"),
    ("system_menu.initialize", "system menu"),
    ("hooks.initialize", "hooks"),
])
def test_main_exits_process_when_a_step_after_the_gui_fails(
    monkeypatch, config_files, patched_runtime, caplog, target, step
):
    # STARTGUARD1: the guard spans every startup step up to app.exec(), not
    # only the GUI build.
    config_file, _preferences_file = config_files
    monkeypatch.setattr(main_module.sys, "argv", ["pyefis", "--config-file", str(config_file)])
    monkeypatch.setattr(main_module.cfg, "from_yaml", mock.Mock(return_value={"hooks": {}}))
    module, name = target.split(".")
    monkeypatch.setattr(getattr(main_module, module), name,
                        mock.Mock(side_effect=RuntimeError("planted")))
    _exit_mock(monkeypatch)

    with caplog.at_level(logging.CRITICAL), pytest.raises(SystemExit) as exc:
        main_module.main()

    assert exc.value.code == 1
    main_module.os._exit.assert_called_once_with(1)
    assert FakeApp.instances[0].exec.called is False
    assert "Fatal error initializing %s - exiting" % step in caplog.text


def test_main_boots_a_config_with_no_hooks_key(
    monkeypatch, config_files, patched_runtime
):
    # STARTGUARD1: a hand-written config with no hooks: key used to raise
    # KeyError after the FIX client started, hanging the display black.
    config_file, _preferences_file = config_files
    monkeypatch.setattr(main_module.sys, "argv", ["pyefis", "--config-file", str(config_file)])
    monkeypatch.setattr(main_module.cfg, "from_yaml", mock.Mock(return_value={}))
    _exit_mock(monkeypatch)

    with pytest.raises(SystemExit) as exc:
        main_module.main()

    assert exc.value.code == 7
    main_module.os._exit.assert_not_called()
    main_module.hooks.initialize.assert_called_once_with({})
    assert FakeApp.instances[0].exec.called is True


def test_create_config_dir_copies_new_changed_and_user_modified_files(
    monkeypatch, tmp_path
):
    source_new = tmp_path / "source-new.yaml"
    source_new.write_text("new")
    source_changed = tmp_path / "source-changed.yaml"
    source_changed.write_text("changed")
    source_custom = tmp_path / "source-custom.yaml"
    source_custom.write_text("custom source")
    source_same = tmp_path / "source-same.yaml"
    source_same.write_text("same")
    existing_changed = tmp_path / "out" / "config" / "changed.yaml"
    existing_custom = tmp_path / "out" / "config" / "custom.yaml"
    existing_same = tmp_path / "out" / "config" / "same.yaml"
    existing_changed.parent.mkdir(parents=True)
    existing_changed.write_text("old")
    existing_custom.write_text("user edited")
    existing_same.write_text("same")
    os.utime(existing_changed, (350039106.789, 350039106.789))
    os.utime(existing_same, (350039106.789, 350039106.789))

    nested = FakeResource("nested", children=[FakeResource("child.yaml", source_new)])
    root = FakeResource(
        "config",
        children=[
            FakeResource("new.yaml", source_new),
            FakeResource("changed.yaml", source_changed),
            FakeResource("custom.yaml", source_custom),
            FakeResource("same.yaml", source_same),
            nested,
        ],
    )

    def files(package):
        if package == "pyefis.config":
            return root
        if package == "pyefis.config.nested":
            return nested
        pytest.fail(f"unexpected package {package}")

    monkeypatch.setattr(importlib.resources, "files", files)

    main_module.create_config_dir(str(tmp_path / "out"))

    assert (tmp_path / "out" / "config" / "new.yaml").read_text() == "new"
    assert existing_changed.read_text() == "changed"
    assert existing_same.read_text() == "same"
    assert (tmp_path / "out" / "config" / "custom.yaml.dist").read_text() == "custom source"
    assert (tmp_path / "out" / "config" / "nested" / "child.yaml").read_text() == "new"


def test_create_config_dir_leaves_an_identical_dist_alone(monkeypatch, tmp_path):
    # PIBOOT2: an edited file's .dist is written once, not at every start.
    same_src = tmp_path / "same-src.yaml"
    same_src.write_text("stock v2")
    newer_src = tmp_path / "newer-src.yaml"
    newer_src.write_text("stock v3")
    out = tmp_path / "out" / "config"
    out.mkdir(parents=True)
    for name in ("same.yaml", "newer.yaml"):
        (out / name).write_text("user edited")
        (out / (name + ".dist")).write_text("stock v2")
        os.utime(out / (name + ".dist"), (1000000000, 1000000000))
    root = FakeResource("config", children=[
        FakeResource("same.yaml", same_src),
        FakeResource("newer.yaml", newer_src),
    ])
    monkeypatch.setattr(importlib.resources, "files", lambda package: root)

    main_module.create_config_dir(str(tmp_path / "out"))

    assert os.path.getmtime(out / "same.yaml.dist") == 1000000000
    assert (out / "same.yaml.dist").read_text() == "stock v2"
    assert (out / "newer.yaml.dist").read_text() == "stock v3"
    assert (out / "same.yaml").read_text() == "user edited"
    assert (out / "newer.yaml").read_text() == "user edited"


BINDINGS_DIR = os.path.join(os.path.dirname(main_module.__file__), "config", "databindings")
STOCK_BINDINGS = os.path.join(BINDINGS_DIR, "stock.yaml")
BUILDER_BINDINGS = os.path.join(BINDINGS_DIR, "default.yaml")
MAPCTL2_KEYS = ["TSBTN{id}%d" % n for n in range(53, 63)]


def old_bindings_file(keys_dropped=()):
    """databindings/default.yaml as an install edited before the stock layer
    has it: the stock entries themselves under `items:`, without *keys_dropped*
    (an edit made before those entries shipped)."""
    with open(STOCK_BINDINGS) as f:
        text = f.read()
    text = "# Data bindings allow mapping data changes to actions\n" + \
        text[text.index("items:\n"):]
    out, skip = [], False
    for line in text.splitlines(keepends=True):
        if line.startswith("  - key: "):
            skip = line.split()[2] in keys_dropped
        elif not line.startswith("    "):
            skip = False
        if not skip:
            out.append(line)
    return "".join(out)


def run_bindings_seed(monkeypatch, tmp_path, active_text=None, stock_text=None):
    """Seed an install whose databindings/default.yaml is *active_text* (an
    edited file; None for a fresh install) and whose stock.yaml is
    *stock_text*, then run create_config_dir over the real shipped files."""
    folder = tmp_path / "out" / "config" / "databindings"
    folder.mkdir(parents=True, exist_ok=True)
    if active_text is not None:
        (folder / "default.yaml").write_text(active_text)
    if stock_text is not None:
        (folder / "stock.yaml").write_text(stock_text)
    bindings = FakeResource("databindings", children=[
        FakeResource("default.yaml", BUILDER_BINDINGS),
        FakeResource("stock.yaml", STOCK_BINDINGS)])
    root = FakeResource("config", children=[bindings])

    def files(package):
        return {"pyefis.config": root,
                "pyefis.config.databindings": bindings}[package]

    monkeypatch.setattr(importlib.resources, "files", files)
    main_module.create_config_dir(str(tmp_path / "out"))
    return folder


from pyefis.hmi.stock_bindings_history import STOCK_KEY_HISTORY


def stock_items():
    with open(STOCK_BINDINGS) as f:
        return yaml.safe_load(f)["items"]


def test_old_bindings_file_keeps_only_what_the_builder_changed(monkeypatch, tmp_path, capsys):
    # BINDMERGE1: an install edited before the stock layer still holds copies
    # of the stock entries.  They are removed once, so stock.yaml provides
    # them; the builder's changed entry and own entry stay.
    edited = old_bindings_file(MAPCTL2_KEYS).replace(
        'args: "BARO, -0.01"', 'args: "BARO, -0.02"').replace(
        "items:\n", "items:\n  - key: OILP1\n    condition: < 25\n"
        "    action: Show Screen\n    args: EMS\n", 1)

    folder = run_bindings_seed(monkeypatch, tmp_path, edited)

    active = folder / "default.yaml"
    assert yaml.safe_load(active.read_text())["items"] == [
        {"key": "OILP1", "condition": "< 25", "action": "Show Screen", "args": "EMS"},
        {"key": "TSBTN{id}1", "condition": True, "action": "change value",
         "args": "BARO, -0.02", "repeat_delay": 300, "repeat_interval": 100}]
    # The comments stay; only the entries' lines go.
    assert "# Panel controls (DSP2)." in active.read_text()
    assert "lacks them, and these bindings are then skipped." in active.read_text()
    assert (folder / "default.yaml.bak").read_text() == edited
    assert (folder / "default.yaml.dist").exists()
    assert (folder / "stock.yaml").read_text() == open(STOCK_BINDINGS).read()
    out = capsys.readouterr().out
    keys = {b["key"] for b in stock_items()} - set(MAPCTL2_KEYS) - {"TSBTN{id}1"}
    assert "Removed {} stock binding copies".format(len(keys)) in out
    assert "TSBTN{id}2," in out and "TSBTN{id}1," not in out

    # A second start writes nothing.
    text, mtime = active.read_text(), active.stat().st_mtime_ns
    bak_mtime = (folder / "default.yaml.bak").stat().st_mtime_ns
    main_module.create_config_dir(str(tmp_path / "out"))
    assert active.read_text() == text
    assert active.stat().st_mtime_ns == mtime
    assert (folder / "default.yaml.bak").stat().st_mtime_ns == bak_mtime
    assert "Removed" not in capsys.readouterr().out


def test_a_copy_of_a_key_stock_no_longer_binds_stays(monkeypatch, tmp_path, capsys):
    # BINDPANEL1: the map page's keys left the stock layer.  An install edited
    # before the split still holds the old stock copies of them, and they are
    # now its only bindings on those keys, so the migration keeps them; a
    # copy of a key stock still binds goes as before.
    map_copy = STOCK_KEY_HISTORY["TSBTN{id}53"][0]
    baro_copy = [b for b in stock_items() if b["key"] == "TSBTN{id}2"]
    assert baro_copy in STOCK_KEY_HISTORY["TSBTN{id}2"]
    assert "TSBTN{id}53" not in {b["key"] for b in stock_items()}
    edited = yaml.safe_dump({"items": map_copy + baro_copy}, sort_keys=False)

    folder = run_bindings_seed(monkeypatch, tmp_path, edited)

    assert yaml.safe_load((folder / "default.yaml").read_text())["items"] == map_copy
    out = capsys.readouterr().out
    assert "Removed 1 stock binding copies" in out and "TSBTN{id}2" in out
    assert "TSBTN{id}53" not in out


def test_the_migration_runs_once_only(monkeypatch, tmp_path):
    # After the first start, a stock entry the builder copies in on purpose
    # stays: the builder's file is never written again.
    folder = run_bindings_seed(monkeypatch, tmp_path, old_bindings_file())
    copied = "items:\n  - key: TSBTN{id}53\n    condition: True\n" \
        "    action: toggle bit\n    args: MAPAIRPORTS\n"
    (folder / "default.yaml").write_text(copied)

    main_module.create_config_dir(str(tmp_path / "out"))

    assert (folder / "default.yaml").read_text() == copied


def test_fresh_install_gets_both_layers_and_no_backup(monkeypatch, tmp_path):
    folder = run_bindings_seed(monkeypatch, tmp_path)

    assert yaml.safe_load((folder / "default.yaml").read_text())["items"] is None
    assert yaml.safe_load((folder / "stock.yaml").read_text())["layer"] == "stock"
    assert not (folder / "default.yaml.bak").exists()
    assert (folder / main_module.STOCK_LAYER_MARKER).exists()


def test_edited_stock_file_is_replaced_and_kept_as_bak(monkeypatch, tmp_path, capsys):
    edited = open(STOCK_BINDINGS).read().replace("BARO, -0.01", "BARO, -0.05")

    folder = run_bindings_seed(monkeypatch, tmp_path, stock_text=edited)

    assert (folder / "stock.yaml").read_text() == open(STOCK_BINDINGS).read()
    assert (folder / "stock.yaml.bak").read_text() == edited
    assert "stock.yaml was edited" in capsys.readouterr().out


@pytest.mark.parametrize("edited", [
    # a flow-style list: no entry lines to remove.
    "items: [{key: 'TSBTN{id}4', condition: True, action: set value, args: 'TRIMP,0'}]\n",
    "items: [\n",
])
def test_bindings_file_that_cannot_be_migrated_is_left_alone(
        monkeypatch, tmp_path, capsys, edited):
    folder = run_bindings_seed(monkeypatch, tmp_path, edited)

    assert (folder / "default.yaml").read_text() == edited
    assert "Bindings not migrated" in capsys.readouterr().out
    # No marker: the next start tries again, and says so again
    assert not (folder / main_module.STOCK_LAYER_MARKER).exists()
    main_module.create_config_dir(str(tmp_path / "out"))
    assert (folder / "default.yaml").read_text() == edited
    assert "Bindings not migrated" in capsys.readouterr().out


def test_an_edited_half_of_a_launcher_pair_keeps_the_other_half(monkeypatch, tmp_path):
    # TSBTN{id}44 is two entries: show the screen, then the page.  Layering
    # replaces a key whole, so the migration must too: removing the unedited
    # half would leave the key with only the edited one.
    edited = old_bindings_file().replace("    args: fpl\n", "    args: dto\n", 1)
    on44 = [b for b in yaml.safe_load(edited)["items"] if b["key"] == "TSBTN{id}44"]
    assert [b["args"] for b in on44] == ["flight_plan, FLIGHTPLAN", "dto"]

    folder = run_bindings_seed(monkeypatch, tmp_path, edited)

    left = yaml.safe_load((folder / "default.yaml").read_text())["items"]
    assert [b for b in left if b["key"] == "TSBTN{id}44"] == on44
    assert [b["key"] for b in left] == ["TSBTN{id}44", "TSBTN{id}44"]


def test_a_copy_of_an_older_stock_entry_is_removed(monkeypatch, tmp_path, capsys):
    # A file edited before AER-6954 holds RANGE -/+ as `change value MAPRANGE`;
    # stock is `step value` now.  It is a stock copy too, or it would shadow
    # the stock layer for good.
    old37 = [v for v in STOCK_KEY_HISTORY["TSBTN{id}37"]
             if v[0]["action"] == "change value"]
    assert old37 and "MAPRANGE" in old37[0][0]["args"]
    current37 = [b for b in stock_items() if b["key"] == "TSBTN{id}37"]
    assert old37[0] != current37
    entry = old37[0][0]
    edited = "items:\n" + "".join(
        "  - " + "\n    ".join("%s: %s" % (k, yaml.safe_dump(v, default_flow_style=True).strip().rstrip(".").strip())
                              for k, v in e.items()) + "\n"
        for e in old37[0])
    edited += "  - key: OILP1\n    action: Show Screen\n    args: EMS\n"
    assert yaml.safe_load(edited)["items"][0] == entry

    folder = run_bindings_seed(monkeypatch, tmp_path, edited)

    assert yaml.safe_load((folder / "default.yaml").read_text())["items"] == [
        {"key": "OILP1", "action": "Show Screen", "args": "EMS"}]
    assert "TSBTN{id}37" in capsys.readouterr().out


def test_config_without_the_stock_include_still_loads_the_stock_layer(tmp_path):
    # A top-level default.yaml edited before the stock layer has only
    # DATABINDING_CONFIG; its databindings/default.yaml may now be near-empty.
    (tmp_path / "databindings").mkdir()
    (tmp_path / "databindings" / "stock.yaml").write_text(open(STOCK_BINDINGS).read())
    own = {"key": "OILP1", "action": "Show Screen", "args": "EMS"}
    config = {"databindings": [own]}
    prefs = {"includes": {"DATABINDING_STOCK": "databindings/stock.yaml"}}
    main_module.seed_notes.clear()

    main_module.add_stock_bindings_layer(config, str(tmp_path), prefs)

    assert config["databindings"][-1] == own
    assert [dict(b, layer=None) for b in config["databindings"][:-1]] == \
        [dict(b, layer=None) for b in stock_items()]
    assert {b["layer"] for b in config["databindings"][:-1]} == {"stock"}
    assert "does not load the stock bindings layer" in main_module.seed_notes[0]
    main_module.seed_notes.clear()

    # A config that loads it, or a directory without the file, is left alone.
    loaded = list(config["databindings"])
    main_module.add_stock_bindings_layer(config, str(tmp_path), prefs)
    assert config["databindings"] == loaded
    other = {"databindings": [own]}
    main_module.add_stock_bindings_layer(other, str(tmp_path / "x"), prefs)
    assert other == {"databindings": [own]}
    assert main_module.seed_notes == []


def test_config_without_the_panel_include_still_loads_the_panel_layer(tmp_path):
    # A top-level default.yaml edited before the panel layer has only the
    # stock and builder includes: a panel layer config-pull wrote would never
    # load.  It goes after stock and before the builder's file.
    (tmp_path / "databindings").mkdir()
    panel = {"key": "TSBTN{id}53", "action": "set value", "args": "MAPFIXES,true"}
    (tmp_path / "databindings" / "managed.yaml").write_text(
        yaml.safe_dump({"layer": "panel", "items": [panel]}))
    stock = {"key": "TSBTN{id}53", "action": "toggle bool", "args": "MAPAIRPORTS",
             "layer": "stock"}
    own = {"key": "OILP1", "action": "Show Screen", "args": "EMS"}
    config = {"databindings": [stock, own]}
    prefs = {"includes": {"DATABINDING_MANAGED": "databindings/managed.yaml"}}
    main_module.seed_notes.clear()

    main_module.add_panel_bindings_layer(config, str(tmp_path), prefs)

    assert config["databindings"] == [stock, dict(panel, layer="panel"), own]
    assert "does not load the panel bindings layer" in main_module.seed_notes[0]
    main_module.seed_notes.clear()

    # A config that loads it, an empty layer, a missing file or no name is
    # left alone.
    loaded = list(config["databindings"])
    main_module.add_panel_bindings_layer(config, str(tmp_path), prefs)
    assert config["databindings"] == loaded
    (tmp_path / "databindings" / "panel_none.yaml").write_text(
        open(os.path.join(BINDINGS_DIR, "panel_none.yaml")).read())
    for includes in ({"DATABINDING_MANAGED": "databindings/panel_none.yaml"},
                     {"DATABINDING_MANAGED": "databindings/gone.yaml"}, {}):
        other = {"databindings": [stock, own]}
        main_module.add_panel_bindings_layer(other, str(tmp_path),
                                             {"includes": includes})
        assert other == {"databindings": [stock, own]}
    assert main_module.seed_notes == []


def import_main_with_path_state(monkeypatch, path, env=None, isdir=None):
    monkeypatch.delitem(main_module.sys.modules, "pyefis.main", raising=False)
    monkeypatch.setattr(main_module.sys, "path", path[:])
    monkeypatch.setattr(main_module.os, "environ", env or {})
    if isdir is not None:
        monkeypatch.setattr(main_module.os.path, "isdir", isdir)
    imported = importlib.import_module("pyefis.main")
    monkeypatch.setitem(main_module.sys.modules, "pyefis.main", main_module)
    return imported


def test_import_path_setup_skips_when_paths_are_already_present(monkeypatch):
    imported = import_main_with_path_state(
        monkeypatch,
        ["/already/pyAvTools", "/already/pyAvMap"],
    )

    assert imported.sys.path == ["/already/pyAvTools", "/already/pyAvMap"]


def test_import_path_setup_uses_tools_env_and_neighbor_map(monkeypatch):
    imported = import_main_with_path_state(
        monkeypatch,
        ["/app"],
        env={"TOOLS_PATH": "/tools-env"},
        isdir=lambda path: path == os.path.join("..", "pyAvMap"),
    )

    assert "/tools-env" in imported.sys.path
    assert os.path.join("..", "pyAvMap") in imported.sys.path


def test_import_path_setup_uses_neighbor_tools_and_map_env(monkeypatch):
    imported = import_main_with_path_state(
        monkeypatch,
        ["/app"],
        env={"MAP_PATH": "/map-env"},
        isdir=lambda path: path == os.path.join("..", "pyAvTools"),
    )

    assert os.path.join("..", "pyAvTools") in imported.sys.path
    assert "/map-env" in imported.sys.path


def test_import_path_setup_uses_map_env_and_skips_missing_tools_env(monkeypatch):
    imported = import_main_with_path_state(
        monkeypatch,
        ["/app"],
        env={"MAP_PATH": "/map-env"},
        isdir=lambda _path: False,
    )

    assert "/map-env" in imported.sys.path
    assert "/app" in imported.sys.path


def test_main_keeps_running_and_records_a_watchdog_that_failed_to_start(
    monkeypatch, config_files, patched_runtime
):
    """LINK-STR-001: main starts the watchdog from the main section, and a start
    that raises does not stop the display."""
    # AER-5983 path 1: a malformed FixLinkTimeout raises inside start(); the
    # display still boots, and the reason reaches gui for the cue.
    config_file, _preferences_file = config_files
    monkeypatch.setattr(main_module.fix_watchdog, "off_reason", None)
    monkeypatch.setattr(main_module.sys, "argv", ["pyefis", "--config-file", str(config_file)])
    monkeypatch.setattr(main_module.cfg, "from_yaml", mock.Mock(
        return_value={"main": {"FixLinkTimeout": "2s"}, "hooks": {}}))

    with pytest.raises(SystemExit) as exc:
        main_module.main()

    assert exc.value.code == 7
    main_module.gui.initialize.assert_called_once()
    assert main_module.fix_watchdog.off_reason == main_module.fix_watchdog.OFF_START_FAILED


def test_main_logs_the_three_build_lines_at_startup(
    monkeypatch, config_files, patched_runtime, caplog, tmp_path
):
    # BRF15: the startup log carries the same three lines as the About screen.
    from pyefis import build_identity
    from pyefis.instruments import data_status
    config_file, _preferences_file = config_files
    monkeypatch.setattr(main_module.sys, "argv", ["pyefis", "--config-file", str(config_file)])
    monkeypatch.setattr(main_module.cfg, "from_yaml", mock.Mock(return_value={"hooks": {}}))
    monkeypatch.setattr(build_identity, "pyefis_build", lambda: "baseline-2026-12-03")
    items = {"GATEWAY_VERSION": "2.3.0", "GATEWAY_BUILD": "baseline-2026-12-03"}

    def get_item(key, wait=True):
        item = FakeFixItem()
        item.value = items.get(key)
        return item
    main_module.fix.db.get_item = get_item
    status = tmp_path / "status.json"
    status.write_text('{"updater": {"version": "0.9.0", "build": "v0.9.0"}}')
    monkeypatch.setattr(data_status, "DEFAULT_STATUS_PATH", str(status))

    with caplog.at_level("INFO"):
        with pytest.raises(SystemExit):
            main_module.main()

    assert [r.getMessage() for r in caplog.records if r.getMessage().startswith("Build: ")] == [
        f"Build: pyEfis {main_module.__version__}, baseline-2026-12-03",
        "Build: fix-gateway 2.3.0, baseline-2026-12-03",
        "Build: pyefis-data 0.9.0, v0.9.0",
    ]


# GLFIN1 (pyEfis#1093): name a vendor Qt syncs with glFlush, on the V3D only.
def _drm(tmp_path, **cards):
    """A fake /sys/class/drm: one entry per card, its device/driver a symlink
    to a directory named after the kernel driver."""
    root = tmp_path / "drm"
    for card, driver in cards.items():
        target = tmp_path / "drivers" / driver
        target.mkdir(parents=True, exist_ok=True)
        (root / card / "device").mkdir(parents=True)
        (root / card / "device" / "driver").symlink_to(target)
    return str(root)


def test_v3d_flush_sync_sets_a_vendor_qt_flushes_for(tmp_path):
    env = {}
    note = main_module.v3d_flush_sync(
        env, _drm(tmp_path, card0="v3d", card1="vc4-drm"))
    assert env == {"force_gl_vendor": main_module.V3D_GL_VENDOR}
    assert "GLFIN1" in note
    # Qt's list (qopenglfunctions.cpp, flushShared): a substring match.
    assert any(v in env["force_gl_vendor"]
               for v in ("Apple", "ATI", "Intel", "NVIDIA"))
    assert env["force_gl_vendor"].startswith("Broadcom")


def test_v3d_flush_sync_leaves_other_gpus_alone(tmp_path):
    env = {}
    assert main_module.v3d_flush_sync(
        env, _drm(tmp_path, card0="i915", card1="vc4-drm")) is None
    assert env == {}


def test_v3d_flush_sync_keeps_an_existing_force_gl_vendor(tmp_path):
    env = {"force_gl_vendor": "mine"}
    assert main_module.v3d_flush_sync(env, _drm(tmp_path, card0="v3d")) is None
    assert env == {"force_gl_vendor": "mine"}


def test_v3d_flush_sync_opt_out_keeps_glfinish(tmp_path):
    env = {"PYEFIS_GL_FINISH": "1"}
    assert main_module.v3d_flush_sync(env, _drm(tmp_path, card0="v3d")) is None
    assert "force_gl_vendor" not in env


def test_v3d_flush_sync_without_drm_sysfs(tmp_path):
    env = {}
    assert main_module.v3d_flush_sync(env, str(tmp_path / "none")) is None
    assert env == {}


def test_main_sets_the_gl_vendor_before_the_app_and_logs_it(
    monkeypatch, config_files, patched_runtime, caplog
):
    # Mesa reads force_gl_vendor when the first GL display opens, so it must be
    # in the environment before QApplication exists.
    config_file, _preferences_file = config_files
    monkeypatch.setattr(main_module.sys, "argv", ["pyefis", "--config-file", str(config_file)])
    monkeypatch.setattr(main_module.cfg, "from_yaml", mock.Mock(return_value={"hooks": {}}))
    order = []
    monkeypatch.setattr(main_module, "v3d_flush_sync",
                        lambda: order.append("sync") or "GLFIN1 note")
    real_init = FakeApp.__init__
    monkeypatch.setattr(FakeApp, "__init__",
                        lambda self, argv: (order.append("app"), real_init(self, argv))[1])

    with caplog.at_level(logging.INFO), pytest.raises(SystemExit):
        main_module.main()

    assert order == ["sync", "app"]
    assert "GLFIN1 note" in caplog.messages
