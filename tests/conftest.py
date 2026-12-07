# SPDX-License-Identifier: AGPL-3.0-or-later
import json
import sys
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parent

BENQ = {
    "bus": 11,
    "connector": "card0-DP-3",
    "model": "BenQ EX240",
    "serial": "FAKE00001",
    "valid": True,
    "brightness": 80,
    "max": 100,
}
PANEL = {"bus": 19, "connector": "card1-eDP-1", "model": "", "serial": "", "valid": False}


class FakeDdcutil:
    def __init__(self, path: Path) -> None:
        self.path = path

    def write(self, **state) -> None:
        self.path.write_text(json.dumps(state))

    def read(self) -> dict:
        return json.loads(self.path.read_text())

    def display(self, bus: int) -> dict:
        return next(d for d in self.read()["displays"] if d["bus"] == bus)

    def calls(self) -> list[list[str]]:
        return self.read().get("calls", [])


@pytest.fixture(autouse=True)
def config_home(tmp_path, monkeypatch):
    """Tests never read the real ~/.config; write config.toml here to use settings."""
    directory = tmp_path / "xdg-config"
    monkeypatch.setenv("XDG_CONFIG_HOME", str(directory))
    return directory / "lampyris"


@pytest.fixture
def bin_dir(tmp_path, monkeypatch):
    """An empty directory used as the whole PATH: only the fakes linked here exist."""
    directory = tmp_path / "bin"
    directory.mkdir()
    # The fakes' "#!/usr/bin/env python3" needs python3 on PATH: the one running the tests
    (directory / "python3").symlink_to(sys.executable)
    monkeypatch.setenv("PATH", str(directory))
    return directory


@pytest.fixture
def fake_ddcutil(bin_dir, tmp_path, monkeypatch):
    (bin_dir / "ddcutil").symlink_to(TESTS / "fake_ddcutil")
    fake = FakeDdcutil(tmp_path / "ddcutil.json")
    monkeypatch.setenv("FAKE_DDCUTIL_STATE", str(fake.path))
    fake.write(displays=[dict(BENQ), dict(PANEL)])
    return fake


class FakeBacklight:
    def __init__(self, sysfs: Path, log: Path) -> None:
        self.sysfs = sysfs
        self.log = log

    def add(self, name: str, brightness: int, maximum: int) -> None:
        device = self.sysfs / name
        device.mkdir()
        (device / "brightness").write_text(f"{brightness}\n")
        (device / "max_brightness").write_text(f"{maximum}\n")
        (device / "type").write_text("raw\n")

    def brightness(self, name: str) -> int:
        return int((self.sysfs / name / "brightness").read_text())

    def calls(self) -> list[list[str]]:
        if not self.log.exists():
            return []
        return [json.loads(line) for line in self.log.read_text().splitlines()]


@pytest.fixture
def fake_backlight(bin_dir, tmp_path, monkeypatch):
    """A fake /sys/class/backlight with the reference laptop's panel, and a fake busctl."""
    from lampyris import backlight

    (bin_dir / "busctl").symlink_to(TESTS / "fake_busctl")
    sysfs = tmp_path / "sysfs"
    sysfs.mkdir()
    monkeypatch.setattr(backlight, "SYSFS", sysfs)
    monkeypatch.setenv("FAKE_SYSFS", str(sysfs))
    fake = FakeBacklight(sysfs, tmp_path / "busctl.log")
    monkeypatch.setenv("FAKE_BUSCTL_LOG", str(fake.log))
    fake.add("intel_backlight", 1982, 4882)
    return fake
