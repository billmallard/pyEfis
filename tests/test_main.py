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
    monkeypatch.setattr(main_module.hooks, "initialize", mock.Mock())
    monkeypatch.setattr(main_module.logging, "basicConfig", mock.Mock())
    monkeypatch.setattr(main_module.logging.config, "dictConfig", mock.Mock())
    monkeypatch.setattr(main_module.logging.config, "fileConfig", mock.Mock())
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
        str(config_file), preferences={"enabled": {"AUTO_START": True}}
    )
    main_module.fix.initialize.assert_called_once_with(config)
    main_module.hmi.initialize.assert_called_once_with(config)
    main_module.instrument_table.external_module.assert_called_once_with("FixIntf")
    patched_runtime.fms.start.assert_called_once_with("aircraft.yaml")
    main_module.gui.initialize.assert_called_once_with(
        config, str(config_file.parent), {"enabled": {"AUTO_START": True}}
    )
    assert patched_runtime.version_item.value == main_module.__version__
    main_module.hmi.keys.initialize.assert_called_once_with(
        main_module.gui.mainWindow, config["keybindings"]
    )
    main_module.hooks.initialize.assert_called_once_with(config["hooks"])
    main_module.fix.stop.assert_called_once_with()
    patched_runtime.fms.stop.assert_called_once_with()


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
        str(config_file), preferences={"enabled": {"AUTO_START": True}}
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
    # AER-7606: the seed runs before logging is set up, and under the bench's
    # xinit its print reaches no log, so main logs the notes afterwards.
    config_dir = tmp_path / "makerplane" / "pyefis" / "config"
    config_dir.mkdir(parents=True)
    (config_dir / "default.yaml").write_text("main: {}\n")
    (config_dir / "preferences.yaml").write_text("{}\n")
    monkeypatch.setattr(main_module, "user_home", str(tmp_path))
    monkeypatch.setattr(main_module.sys, "argv", ["pyefis"])
    monkeypatch.setattr(main_module.cfg, "from_yaml", mock.Mock(return_value={"hooks": {}}))
    note = "Added stock bindings to x/databindings/default.yaml: TSBTN{id}53"
    main_module.create_config_dir.side_effect = \
        lambda _: main_module._seed_note(note)

    with caplog.at_level(logging.WARNING), pytest.raises(SystemExit):
        main_module.main()

    assert [r.getMessage() for r in caplog.records
            if r.levelno == logging.WARNING and "stock bindings" in r.getMessage()] == [note]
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
        str(config_file), preferences={"display": {"brightness": 80}, "enabled": {}}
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


STOCK_BINDINGS = os.path.join(
    os.path.dirname(main_module.__file__), "config", "databindings", "default.yaml")
MAPCTL2_KEYS = ["TSBTN{id}%d" % n for n in range(53, 63)]


def drop_bindings(text, keys):
    """The stock bindings text without the entries on *keys*, as an install
    edited before those entries shipped would have it."""
    out, skip = [], False
    for line in text.splitlines(keepends=True):
        if line.startswith("  - key: "):
            skip = line.split()[2] in keys
        elif not line.startswith("    "):
            skip = False
        if not skip:
            out.append(line)
    return "".join(out)


def run_bindings_seed(monkeypatch, tmp_path, active_text):
    """Seed an install whose databindings/default.yaml is an edited
    *active_text*, then run create_config_dir over the real stock file."""
    active = tmp_path / "out" / "config" / "databindings" / "default.yaml"
    active.parent.mkdir(parents=True)
    active.write_text(active_text)
    bindings = FakeResource(
        "databindings", children=[FakeResource("default.yaml", STOCK_BINDINGS)])
    root = FakeResource("config", children=[bindings])

    def files(package):
        return {"pyefis.config": root,
                "pyefis.config.databindings": bindings}[package]

    monkeypatch.setattr(importlib.resources, "files", files)
    main_module.create_config_dir(str(tmp_path / "out"))
    return active


def test_edited_bindings_file_gets_new_stock_bindings(monkeypatch, tmp_path, capsys):
    # AER-7606: the Beelink's file was edited before MAPCTL2 shipped, so it
    # never got TSBTN{id}53-62 and every map page key did nothing.
    with open(STOCK_BINDINGS) as f:
        stock_text = f.read()
    edited = drop_bindings(stock_text, MAPCTL2_KEYS)
    assert "TSBTN{id}53" not in edited
    # The user's own edits: a stock binding changed, and a binding of their own.
    edited = edited.replace('args: "BARO, -0.01"', 'args: "BARO, -0.02"')
    edited = edited.replace(
        "items:\n",
        "items:\n  - key: OILP1\n    condition: < 25\n    action: Show Screen\n"
        "    args: EMS\n", 1)
    before = yaml.safe_load(edited)["items"]

    active = run_bindings_seed(monkeypatch, tmp_path, edited)

    merged = yaml.safe_load(active.read_text())["items"]
    stock = yaml.safe_load(stock_text)["items"]
    assert merged[:len(before)] == before
    assert [b["key"] for b in merged[len(before):]] == MAPCTL2_KEYS
    assert merged[len(before):] == [b for b in stock if b["key"] in MAPCTL2_KEYS]
    assert {"key": "TSBTN{id}53", "condition": True, "action": "toggle bit",
            "args": "MAPAIRPORTS"} in merged
    assert merged[1]["args"] == "BARO, -0.02"
    # The stock comment naming each button file comes along.
    assert "  - key: TSBTN{id}53    # buttons/map-airports.yaml\n" in active.read_text()
    # ...but not the stock file's closing comment block after the last entry.
    assert active.read_text().count("# Currently the hmi action class:") == 1
    assert (active.parent / "default.yaml.dist").read_text() == stock_text
    assert "TSBTN{id}53" in capsys.readouterr().out

    # A second start finds nothing missing and leaves the file alone.
    text = active.read_text()
    main_module.create_config_dir(str(tmp_path / "out"))
    assert active.read_text() == text


def test_user_binding_on_stock_key_is_kept_not_duplicated(monkeypatch, tmp_path):
    with open(STOCK_BINDINGS) as f:
        stock_text = f.read()
    edited = drop_bindings(stock_text, MAPCTL2_KEYS[1:]).replace(
        "args: MAPAIRPORTS", "args: MAPROADS")

    active = run_bindings_seed(monkeypatch, tmp_path, edited)

    merged = yaml.safe_load(active.read_text())["items"]
    on53 = [b for b in merged if b["key"] == "TSBTN{id}53"]
    assert on53 == [{"key": "TSBTN{id}53", "condition": True,
                     "action": "toggle bit", "args": "MAPROADS"}]
    assert [b["key"] for b in merged[-9:]] == MAPCTL2_KEYS[1:]


def test_bindings_at_column_zero_get_stock_entries_at_column_zero(monkeypatch, tmp_path):
    edited = ("items:\n- key: TSBTN{id}1\n  condition: True\n"
              "  action: change value\n  args: \"BARO, -0.05\"\n")

    active = run_bindings_seed(monkeypatch, tmp_path, edited)

    merged = yaml.safe_load(active.read_text())["items"]
    assert merged[0]["args"] == "BARO, -0.05"
    assert "TSBTN{id}53" in [b["key"] for b in merged]
    assert "\n- key: TSBTN{id}53" in active.read_text()


@pytest.mark.parametrize("edited", [
    # items is not the last top-level key: appending would land elsewhere.
    "items:\n  - key: TSBTN{id}1\n    condition: True\n    action: exit\n"
    "other:\n  a: 1\n",
    # a flow-style list cannot take an appended block entry.
    "items: [{key: TSBTN{id}1, condition: True, action: exit}]\n",
    "items: [\n",
])
def test_bindings_file_that_cannot_take_an_append_is_left_alone(
        monkeypatch, tmp_path, capsys, edited):
    active = run_bindings_seed(monkeypatch, tmp_path, edited)

    assert active.read_text() == edited
    assert "Bindings not merged" in capsys.readouterr().out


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
