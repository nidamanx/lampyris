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


@pytest.fixture
def bin_dir(tmp_path, monkeypatch):
    """An empty directory used as the whole PATH: only the fakes linked here exist."""
    directory = tmp_path / "bin"
    directory.mkdir()
    monkeypatch.setenv("PATH", str(directory))
    return directory


@pytest.fixture
def fake_ddcutil(bin_dir, tmp_path, monkeypatch):
    (bin_dir / "ddcutil").symlink_to(TESTS / "fake_ddcutil")
    # The fake's "#!/usr/bin/env python3" needs python3 on PATH: the one running the tests
    (bin_dir / "python3").symlink_to(sys.executable)
    fake = FakeDdcutil(tmp_path / "ddcutil.json")
    monkeypatch.setenv("FAKE_DDCUTIL_STATE", str(fake.path))
    fake.write(displays=[dict(BENQ), dict(PANEL)])
    return fake
