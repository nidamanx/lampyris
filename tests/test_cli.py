# SPDX-License-Identifier: AGPL-3.0-or-later
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from lampyris import __version__
from lampyris.cli import main
from lampyris.state import Start, Store, process_start

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def state_home(tmp_path, monkeypatch, config_home):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "xdg-state"))
    # Level from the settings file: BenQ 80/100 -> 40, panel 1982/4882 -> 1953
    config_home.mkdir(parents=True)
    (config_home / "config.toml").write_text("level = 40\n")
    return tmp_path / "xdg-state" / "lampyris"


def test_version(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert capsys.readouterr().out == f"lampyris {__version__}\n"


@pytest.mark.parametrize(
    "argv", [["--no-such-option"], ["dim", "--level", "0"], ["dim", "--level", "x"]]
)
def test_usage_errors(argv):
    with pytest.raises(SystemExit) as exc:
        main(argv)
    assert exc.value.code == 2


def test_no_command_is_usage_error(capsys):
    assert main([]) == 2
    assert "usage: lampyris" in capsys.readouterr().err


def test_dim_restore_status(fake_ddcutil, fake_backlight, state_home, capsys):
    assert main(["dim"]) == 0
    assert capsys.readouterr().out == (
        "intel_backlight: 1982 -> 1953\nBenQ EX240 (bus 11): 80 -> 40\n"
    )

    assert main(["status", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["schema"] == 1
    benq = next(s for s in data["screens"] if s["backend"] == "ddc")
    assert benq == {
        "key": "ddc:serial:FAKE00001",
        "backend": "ddc",
        "address": "11",
        "name": "BenQ EX240 (bus 11)",
        "current": 40,
        "maximum": 100,
        "saved": 80,
        "dimmed": True,
        "error": None,
    }

    assert main(["status"]) == 0
    assert "BenQ EX240 (bus 11) [ddc]: 40/100, dimmed (saved 80)" in capsys.readouterr().out

    assert main(["restore"]) == 0
    assert fake_ddcutil.display(11)["brightness"] == 80
    assert fake_backlight.brightness("intel_backlight") == 1982
    assert (state_home / "state.json").exists()


def test_dim_level_option_beats_the_settings_file(fake_ddcutil, fake_backlight, state_home):
    assert main(["dim", "--level", "25%"]) == 0
    assert fake_ddcutil.display(11)["brightness"] == 25


def test_dim_default_level_without_settings_file(fake_ddcutil, fake_backlight, state_home):
    (state_home.parent.parent / "xdg-config" / "lampyris" / "config.toml").unlink()
    assert main(["dim"]) == 0
    assert fake_ddcutil.display(11)["brightness"] == 20
    assert fake_backlight.brightness("intel_backlight") == 976


def test_bad_settings_file_still_dims(fake_ddcutil, fake_backlight, state_home, caplog):
    (state_home.parent.parent / "xdg-config" / "lampyris" / "config.toml").write_text("level = 0\n")
    assert main(["dim"]) == 0
    assert fake_ddcutil.display(11)["brightness"] == 20
    assert "level: must be between 1 and 100" in caplog.text


def test_partial_failure_is_exit_1(fake_ddcutil, fake_backlight, state_home, monkeypatch):
    monkeypatch.setenv("FAKE_BUSCTL_FAIL", "Call failed: Your session has no seat, refusing.")
    assert main(["dim"]) == 1
    assert fake_ddcutil.display(11)["brightness"] == 40


def test_no_screen_is_exit_3(bin_dir, state_home, monkeypatch, tmp_path, capsys):
    from lampyris import backlight

    monkeypatch.setattr(backlight, "SYSFS", tmp_path / "none")
    assert main(["dim"]) == 3
    assert "ddcutil is not installed" in capsys.readouterr().err
    assert main(["restore"]) == 0  # nothing saved: nothing to do, whatever the screens


def run_cli(*args):
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
    return subprocess.Popen(
        [sys.executable, "-m", "lampyris", *args],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def test_concurrent_dim_then_restore(fake_ddcutil, fake_backlight, state_home):
    # Both wait on the lock held here; whatever order they get it, restore was last
    state_home.mkdir(parents=True)
    with Store(state_home).transaction(Start(process_start().boot_id, 0)):
        dim = run_cli("dim")
        time.sleep(0.1)  # distinct start times
        restore = run_cli("restore")
        time.sleep(0.5)
    assert dim.wait(timeout=30) == 0
    assert restore.wait(timeout=30) == 0
    assert fake_ddcutil.display(11)["brightness"] == 80
    assert fake_backlight.brightness("intel_backlight") == 1982
    assert Store(state_home).load().screens == {}


def test_install_and_uninstall(tmp_path):
    install = ROOT / "scripts" / "install.sh"
    subprocess.run([install, "-p", tmp_path], check=True, capture_output=True)
    launcher = tmp_path / "bin" / "lampyris"
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    result = subprocess.run([launcher, "--version"], env=env, capture_output=True, text=True)
    assert result.returncode == 0
    assert result.stdout == f"lampyris {__version__}\n"

    result = subprocess.run([launcher, "--no-such-option"], env=env, capture_output=True)
    assert result.returncode == 2

    subprocess.run([install, "-u", "-p", tmp_path], check=True, capture_output=True)
    assert not launcher.exists()
    assert not (tmp_path / "lib" / "lampyris").exists()
