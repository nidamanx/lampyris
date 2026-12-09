# SPDX-License-Identifier: AGPL-3.0-or-later
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from lampyris import __version__, config
from lampyris.cli import main
from lampyris.state import Start, Store, process_start

ROOT = Path(__file__).resolve().parent.parent
UNIT = "io.github.nidamanx.Lampyris.service"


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
    assert data["enabled"] is True
    assert data["settings"] == {"delay": 300, "level": 40}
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
    out = capsys.readouterr().out
    assert "BenQ EX240 (bus 11) [ddc]: 40/100, dimmed (saved 80)" in out
    assert out.endswith("settings: dim to 40 % after 300 s (5 min) of inactivity\ndimming: on\n")

    assert main(["restore"]) == 0
    assert fake_ddcutil.display(11)["brightness"] == 80
    assert fake_backlight.brightness("intel_backlight") == 1982
    assert (state_home / "state.json").exists()


def test_off_and_on(fake_ddcutil, fake_backlight, state_home, capsys):
    assert main(["dim"]) == 0
    capsys.readouterr()

    assert main(["off"]) == 0
    assert capsys.readouterr().out == (
        "lampyris is off: no dimming until lampyris on\n"
        "intel_backlight: 1953 -> 1982\n"
        "BenQ EX240 (bus 11): 40 -> 80\n"
    )
    assert (state_home / "off").exists()

    assert main(["dim"]) == 0
    assert capsys.readouterr().out == "lampyris is off: nothing dimmed\n"
    assert fake_ddcutil.display(11)["brightness"] == 80

    assert main(["status", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["enabled"] is False
    assert main(["status"]) == 0
    assert capsys.readouterr().out.endswith("dimming: off (lampyris on turns it back on)\n")

    assert main(["off"]) == 0
    assert capsys.readouterr().out == "lampyris is already off\n"

    assert main(["on"]) == 0
    assert capsys.readouterr().out == "lampyris is on: screens are dimmed again when idle\n"
    assert not (state_home / "off").exists()
    assert main(["on"]) == 0
    assert capsys.readouterr().out == "lampyris is already on\n"
    assert main(["dim"]) == 0
    assert fake_ddcutil.display(11)["brightness"] == 40


def test_dim_level_option_beats_the_settings_file(fake_ddcutil, fake_backlight, state_home):
    assert main(["dim", "--level", "25"]) == 0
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
    # communicate() reads and closes the pipes: wait() alone leaves them open
    for process in (dim, restore):
        process.communicate(timeout=30)
        assert process.returncode == 0
    assert fake_ddcutil.display(11)["brightness"] == 80
    assert fake_backlight.brightness("intel_backlight") == 1982
    assert Store(state_home).load().screens == {}


def test_config_shows_the_defaults_without_a_file(config_home, capsys):
    assert main(["config"]) == 0
    assert capsys.readouterr().out == config.render(config.Config())
    assert not (config_home / "config.toml").exists()


@pytest.fixture
def fake_systemctl(bin_dir, tmp_path, monkeypatch):
    """systemctl on PATH; without this fixture and with bin_dir there is none."""
    (bin_dir / "systemctl").symlink_to(ROOT / "tests" / "fake_systemctl")
    log = tmp_path / "systemctl.log"
    monkeypatch.setenv("FAKE_SYSTEMCTL_LOG", str(log))

    def calls() -> list[list[str]]:
        if not log.exists():
            return []
        return [json.loads(line) for line in log.read_text().splitlines()]

    return calls


def test_config_saves_new_values(config_home, bin_dir, capsys):
    assert main(["config", "--delay", "120", "--level", "30"]) == 0
    out, err = capsys.readouterr()
    assert out.startswith("saved to ")
    assert out.endswith("dim to 30 % after 120 s (2 min) of inactivity\n")
    assert f"systemctl --user restart {UNIT}" in err
    assert config.load() == config.Config(delay=120, level=30)


def test_config_delay_restarts_the_running_gnome_watcher(
    config_home, fake_systemctl, monkeypatch, capsys
):
    monkeypatch.setenv("FAKE_SYSTEMCTL_ACTIVE", "1")
    assert main(["config", "--delay", "120", "--json"]) == 0
    out, err = capsys.readouterr()
    assert json.loads(out) == {"delay": 120, "level": config.LEVEL}
    assert err == f"lampyris: restarted {UNIT} for the new delay\n"
    assert fake_systemctl() == [
        ["--user", "--quiet", "is-active", UNIT],
        ["--user", "reset-failed", UNIT],
        ["--user", "restart", UNIT],
    ]


def test_config_delay_without_running_watcher_gives_advice(config_home, fake_systemctl, capsys):
    assert main(["config", "--delay", "120"]) == 0
    assert "at the next login" in capsys.readouterr().err
    assert fake_systemctl() == [["--user", "--quiet", "is-active", UNIT]]


def test_config_delay_failed_restart_keeps_the_settings(
    config_home, fake_systemctl, monkeypatch, capsys
):
    monkeypatch.setenv("FAKE_SYSTEMCTL_ACTIVE", "1")
    monkeypatch.setenv("FAKE_SYSTEMCTL_FAIL_COMMAND", "restart")
    assert main(["config", "--delay", "120"]) == 0
    err = capsys.readouterr().err
    assert err == f"lampyris: could not restart {UNIT}: systemctl --user status {UNIT}\n"
    assert config.load().delay == 120


def test_config_level_only_keeps_the_delay_and_restarts_nothing(
    config_home, fake_systemctl, monkeypatch, capsys
):
    assert main(["config", "--delay", "90"]) == 0
    capsys.readouterr()
    monkeypatch.setenv("FAKE_SYSTEMCTL_ACTIVE", "1")
    calls = len(fake_systemctl())
    assert main(["config", "--level", "10", "--json"]) == 0
    out, err = capsys.readouterr()
    assert json.loads(out) == {"delay": 90, "level": 10}
    assert err == ""
    assert len(fake_systemctl()) == calls


def test_config_same_delay_restarts_nothing(config_home, fake_systemctl, monkeypatch, capsys):
    monkeypatch.setenv("FAKE_SYSTEMCTL_ACTIVE", "1")
    assert main(["config", "--delay", str(config.DELAY)]) == 0
    assert capsys.readouterr().err == ""
    assert fake_systemctl() == []


@pytest.mark.parametrize("argv", [["config", "--level", "0"], ["config", "--delay", "5m"]])
def test_config_usage_errors(argv, config_home):
    with pytest.raises(SystemExit) as exc:
        main(argv)
    assert exc.value.code == 2
    assert not (config_home / "config.toml").exists()
