# SPDX-License-Identifier: AGPL-3.0-or-later
import json
import os
import subprocess
from pathlib import Path

import pytest

from lampyris import __version__

ROOT = Path(__file__).resolve().parent.parent
TESTS = ROOT / "tests"
UNIT = "io.github.nidamanx.Lampyris.service"
DESKTOP = "io.github.nidamanx.Lampyris.desktop"


@pytest.fixture
def home(tmp_path):
    """A fake HOME and a fake systemctl: the real home and user manager are never touched."""
    fakes = tmp_path / "fakes"
    fakes.mkdir()
    (fakes / "systemctl").symlink_to(TESTS / "fake_systemctl")
    home = tmp_path / "home"
    home.mkdir()
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "XDG_CONFIG_HOME")}
    env |= {
        "HOME": str(home),
        "PATH": f"{fakes}{os.pathsep}{os.environ['PATH']}",
        "FAKE_SYSTEMCTL_LOG": str(tmp_path / "systemctl.log"),
    }
    return home, env


def install(env, *args):
    return subprocess.run(
        [ROOT / "scripts" / "install.sh", *args], env=env, capture_output=True, text=True
    )


def systemctl_calls(env):
    log = Path(env["FAKE_SYSTEMCTL_LOG"])
    return [json.loads(line)[1] for line in log.read_text().splitlines()]


def unit_path(home):
    return home / ".config" / "systemd" / "user" / UNIT


def test_install_and_uninstall(home):
    home, env = home
    result = install(env)
    assert result.returncode == 0, result.stderr
    launcher = home / ".local" / "bin" / "lampyris"
    assert not unit_path(home).exists()
    assert not Path(env["FAKE_SYSTEMCTL_LOG"]).exists()

    result = subprocess.run([launcher, "--version"], env=env, capture_output=True, text=True)
    assert result.stdout == f"lampyris {__version__}\n"
    result = subprocess.run([launcher, "--no-such-option"], env=env, capture_output=True)
    assert result.returncode == 2

    assert install(env, "-u").returncode == 0
    assert not launcher.exists()
    assert not (home / ".local" / "lib" / "lampyris").exists()


def test_gnome_installs_and_enables_the_unit(home):
    home, env = home
    result = install(env, "--gnome")
    assert result.returncode == 0, result.stderr
    assert unit_path(home).read_text() == (ROOT / "contrib" / "systemd" / UNIT).read_text()
    assert systemctl_calls(env) == ["daemon-reload", "is-active", "enable"]

    assert install(env, "-u").returncode == 0
    assert not unit_path(home).exists()
    assert systemctl_calls(env)[-2:] == ["disable", "daemon-reload"]


def test_reinstall_updates_and_restarts_a_running_unit(home):
    home, env = home
    assert install(env, "--gnome").returncode == 0
    unit_path(home).write_text("old\n")
    env["FAKE_SYSTEMCTL_ACTIVE"] = "1"
    Path(env["FAKE_SYSTEMCTL_LOG"]).unlink()

    result = install(env)  # without --gnome: the installed unit is kept up to date
    assert result.returncode == 0, result.stderr
    assert sorted(p.name for p in (home / ".local" / "lib").iterdir()) == ["lampyris"]
    assert f"restarted {UNIT}" in result.stdout
    assert unit_path(home).read_text() == (ROOT / "contrib" / "systemd" / UNIT).read_text()
    assert systemctl_calls(env) == ["daemon-reload", "is-active", "restart"]


def test_gnome_without_a_user_session(home):
    home, env = home
    env["FAKE_SYSTEMCTL_FAIL"] = "1"
    result = install(env, "--gnome")
    assert result.returncode == 1
    assert "no systemd user session" in result.stderr
    assert unit_path(home).exists()


def test_uninstall_without_a_user_session_removes_the_links(home):
    home, env = home
    assert install(env, "--gnome").returncode == 0
    wants = unit_path(home).parent / "graphical-session.target.wants"
    wants.mkdir()
    (wants / UNIT).symlink_to(unit_path(home))  # what a real enable creates
    env["FAKE_SYSTEMCTL_FAIL"] = "1"
    assert install(env, "-u").returncode == 0
    assert not (wants / UNIT).is_symlink()
    assert not unit_path(home).exists()


def test_reinstall_without_a_user_session_does_not_ask_to_enable(home):
    _, env = home
    assert install(env, "--gnome").returncode == 0
    env["FAKE_SYSTEMCTL_FAIL"] = "1"
    result = install(env)
    assert result.returncode == 0
    assert "try-restart" in result.stderr
    assert "enable" not in result.stderr


def xss_paths(home):
    return home / ".local" / "bin" / "lampyris-xss-lock", home / ".config" / "autostart" / DESKTOP


def exec_line(autostart):
    return next(line for line in autostart.read_text().splitlines() if line.startswith("Exec="))


def test_xss_lock_installs_the_script_and_the_autostart_entry(home):
    home, env = home
    result = install(env, "--xss-lock")
    assert result.returncode == 0, result.stderr
    script, autostart = xss_paths(home)
    assert script.read_bytes() == (ROOT / "contrib" / "xss-lock" / "lampyris-xss-lock").read_bytes()
    assert os.access(script, os.X_OK)
    assert exec_line(autostart) == f'Exec="{script}"'
    assert "NotShowIn=GNOME;" in autostart.read_text().splitlines()
    assert not Path(env["FAKE_SYSTEMCTL_LOG"]).exists()

    result = install(env, "-u")
    assert result.returncode == 0, result.stderr
    assert not script.exists()
    assert not autostart.exists()


def test_autostart_exec_is_escaped(tmp_path, home):
    _, env = home
    odd = tmp_path / 'a "b" $c %d'
    odd.mkdir()
    env["HOME"] = str(odd)
    assert install(env, "--xss-lock").returncode == 0
    script, autostart = xss_paths(odd)
    escaped = str(script).replace('"', '\\\\"').replace("$", "\\\\$").replace("%", "%%")
    assert exec_line(autostart) == f'Exec="{escaped}"'


def test_reinstall_updates_the_script_but_not_a_removed_autostart_entry(home):
    home, env = home
    assert install(env, "--xss-lock").returncode == 0
    script, autostart = xss_paths(home)
    script.write_text("old\n")
    autostart.unlink()

    assert install(env).returncode == 0
    assert script.read_bytes() == (ROOT / "contrib" / "xss-lock" / "lampyris-xss-lock").read_bytes()
    assert not autostart.exists()


def test_swayidle_installs_the_script(home):
    home, env = home
    result = install(env, "--swayidle")
    assert result.returncode == 0, result.stderr
    script = home / ".local" / "bin" / "lampyris-swayidle"
    assert script.read_bytes() == (ROOT / "contrib" / "swayidle" / "lampyris-swayidle").read_bytes()
    assert os.access(script, os.X_OK)
    assert f"exec {script}" in result.stdout
    assert not (home / ".config" / "autostart").exists()

    script.write_text("old\n")
    assert install(env).returncode == 0  # an installed script is kept up to date
    assert script.read_bytes() == (ROOT / "contrib" / "swayidle" / "lampyris-swayidle").read_bytes()

    assert install(env, "-u").returncode == 0
    assert not script.exists()


def test_usage_errors(home):
    _, env = home
    assert install(env, "--gnome", "-u").returncode == 2
    assert install(env, "--gnome", "--xss-lock").returncode == 2
    assert install(env, "--xss-lock", "-u").returncode == 2
    assert install(env, "--swayidle", "--xss-lock").returncode == 2
    assert install(env, "--xfce").returncode == 2
