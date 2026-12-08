# SPDX-License-Identifier: AGPL-3.0-or-later
import os
import subprocess
import sys
from pathlib import Path

import pytest

from lampyris import __version__
from lampyris.cli import main
from lampyris.watch.gnome import Watcher, blank_warning, idle_delay, self_command

ROOT = Path(__file__).resolve().parent.parent


class FakeMonitor:
    def __init__(self):
        self.idle = []  # (milliseconds, done) per request
        self.active = []  # done per request

    def add_idle_watch(self, milliseconds, done):
        self.idle.append((milliseconds, done))

    def add_active_watch(self, done):
        self.active.append(done)


@pytest.fixture
def setup():
    monitor = FakeMonitor()
    spawned = []
    stopped = []
    watcher = Watcher(monitor, spawned.append, stopped.append, delay=300, level=None)
    return watcher, monitor, spawned, stopped


def appear(watcher, monitor, idle_id=7):
    watcher.appeared()
    milliseconds, done = monitor.idle[-1]
    done(idle_id, None)
    return milliseconds


def test_start_restores_what_a_crash_left(setup):
    watcher, _, spawned, _ = setup
    watcher.start()
    assert spawned == [["restore"]]


def test_idle_dims_and_activity_restores(setup):
    watcher, monitor, spawned, _ = setup
    assert appear(watcher, monitor) == 300_000
    watcher.fired(7)
    assert spawned == [["dim"]]
    monitor.active[-1](8, None)
    watcher.fired(8)
    assert spawned[-1] == ["restore"]
    assert len(monitor.active) == 1


def test_active_watch_is_requested_again_after_each_dim(setup):
    watcher, monitor, spawned, _ = setup
    appear(watcher, monitor)
    for active_id in (8, 9):
        watcher.fired(7)
        monitor.active[-1](active_id, None)
        watcher.fired(active_id)
    assert spawned == [["dim"], ["restore"]] * 2
    assert len(monitor.active) == 2


def test_second_idle_event_while_dimmed_adds_no_second_active_watch(setup):
    watcher, monitor, spawned, _ = setup
    appear(watcher, monitor)
    watcher.fired(7)
    watcher.fired(7)
    assert len(monitor.active) == 1
    assert spawned == [["dim"]] * 2


def test_level_given_to_the_watcher_goes_to_every_dim():
    monitor, spawned = FakeMonitor(), []
    watcher = Watcher(monitor, spawned.append, [].append, delay=60, level=35)
    appear(watcher, monitor)
    watcher.fired(7)
    assert spawned == [["dim", "--level", "35"]]


def test_unknown_watch_ids_are_ignored(setup):
    watcher, monitor, spawned, _ = setup
    appear(watcher, monitor)
    watcher.fired(99)
    assert spawned == []


def test_failed_idle_watch_stops_the_watcher(setup, caplog):
    watcher, monitor, _, stopped = setup
    watcher.appeared()
    monitor.idle[-1][1](None, "no such method")
    assert stopped == [1]
    assert "cannot add the idle watch: no such method" in caplog.text


def test_failed_active_watch_restores_at_once(setup):
    watcher, monitor, spawned, _ = setup
    appear(watcher, monitor)
    watcher.fired(7)
    monitor.active[-1](None, "timeout")
    assert spawned[-1] == ["restore"]
    watcher.fired(7)
    assert len(monitor.active) == 2


def test_monitor_vanishing_stops_the_watcher(setup, caplog):
    watcher, monitor, _, stopped = setup
    appear(watcher, monitor)
    watcher.fired(7)
    watcher.vanished()
    assert stopped == [1]
    assert "left the session bus, exiting" in caplog.text


@pytest.mark.parametrize(
    ("delay", "idle_delay", "warned"),
    [(300, 600, False), (300, 300, True), (300, 120, True), (300, 0, False)],
)
def test_blank_warning(delay, idle_delay, warned):
    assert (blank_warning(delay, idle_delay) is not None) == warned


class FakeGio:
    """Just what idle_delay() uses of Gio: a schema source and Settings."""

    def __init__(self, keys):
        self.keys = keys  # None: no schema
        self.SettingsSchemaSource = self
        self.Settings = self

    def get_default(self):
        return self

    def lookup(self, _schema, _recursive):
        return None if self.keys is None else self

    def has_key(self, key):
        return key in self.keys

    def new(self, _schema):
        return self

    def get_value(self, key):
        value = self.keys[key]
        return type("Variant", (), {"unpack": lambda _self: value})()


@pytest.mark.parametrize(("keys", "seconds"), [({"idle-delay": 600}, 600), ({}, 0), (None, 0)])
def test_idle_delay(keys, seconds):
    assert idle_delay(FakeGio(keys)) == seconds


def test_self_command_runs_this_lampyris(tmp_path):
    argv, env = self_command("--version")
    result = subprocess.run(
        argv, env=os.environ | env, cwd=tmp_path, capture_output=True, text=True
    )
    assert result.stdout == f"lampyris {__version__}\n"


def test_self_command_from_the_installed_files(tmp_path):
    # A fake HOME and a fake systemctl: nothing real is touched
    (tmp_path / "systemctl").symlink_to(ROOT / "tests" / "fake_systemctl")
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "XDG_CONFIG_HOME")}
    env |= {
        "HOME": str(tmp_path),
        "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}",
        "FAKE_SYSTEMCTL_LOG": str(tmp_path / "systemctl.log"),
    }
    subprocess.run([ROOT / "scripts" / "install.sh"], env=env, check=True, capture_output=True)
    lib = tmp_path / ".local" / "lib" / "lampyris"
    code = (
        "import os, subprocess, sys\n"
        "from lampyris.watch.gnome import self_command\n"
        "argv, env = self_command('--version')\n"
        "sys.exit(subprocess.run(argv, env=os.environ | env).returncode)\n"
    )
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    result = subprocess.run(
        [sys.executable, "-c", f"import sys; sys.path.insert(0, {str(lib)!r})\n{code}"],
        env=env,
        cwd=tmp_path,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout == f"lampyris {__version__}\n"


@pytest.mark.parametrize(
    "argv",
    [
        ["watch"],
        ["watch", "--backend", "xfce"],
        ["watch", "--backend", "gnome", "--delay", "0"],
        ["watch", "--backend", "gnome", "--delay", "5m"],
        ["watch", "--backend", "gnome", "--level", "101"],
        ["watch", "--backend", "gnome", "--level", "20%"],
    ],
)
def test_watch_usage_errors(argv):
    with pytest.raises(SystemExit) as exc:
        main(argv)
    assert exc.value.code == 2


def test_watch_without_gi(monkeypatch, capsys):
    monkeypatch.setitem(sys.modules, "gi", None)
    assert main(["watch", "--backend", "gnome"]) == 1
    assert "needs python3-gi" in capsys.readouterr().err
