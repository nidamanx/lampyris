# SPDX-License-Identifier: AGPL-3.0-or-later
import json
import shlex
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
TESTS = ROOT / "tests"
SCRIPT = ROOT / "contrib" / "swayidle" / "lampyris-swayidle"


@pytest.fixture
def adapter(tmp_path):
    """The script next to a fake lampyris, as installed, with a fake swayidle.

    PATH holds only the fakes and the few real tools the script needs, so a real
    swayidle or lampyris on this machine is never run.
    """
    directory = tmp_path / "it's here"  # quotes and spaces in the path
    directory.mkdir()
    script = directory / "lampyris-swayidle"
    shutil.copy(SCRIPT, script)
    (directory / "lampyris").symlink_to(TESTS / "fake_idle_tools")
    fakes = tmp_path / "fakes"
    fakes.mkdir()
    for name in ("bash", "cat", "readlink", "python3"):
        (fakes / name).symlink_to(shutil.which(name))
    (fakes / "swayidle").symlink_to(TESTS / "fake_idle_tools")
    env = {
        "PATH": str(fakes),
        "WAYLAND_DISPLAY": "wayland-1",
        "FAKE_IDLE_LOG": str(tmp_path / "calls.log"),
    }
    return script, env, fakes


def calls(env):
    log = Path(env["FAKE_IDLE_LOG"])
    if not log.exists():
        return []
    return [json.loads(line) for line in log.read_text().splitlines()]


def run(script, env, *args):
    return subprocess.run(
        ["/usr/bin/env", "bash", script, *args], env=env, capture_output=True, text=True
    )


def test_starts_swayidle_with_the_delay(adapter):
    script, env, _ = adapter
    env["FAKE_DELAY"] = "240"
    result = run(script, env)
    assert result.returncode == 0, result.stderr
    log = calls(env)
    assert log[:2] == [["lampyris", ["config", "--json"]], ["lampyris", ["restore"]]]
    name, args = log[2]
    assert name == "swayidle"
    assert args[:4] == ["-C", "/dev/null", "timeout", "240"]
    assert args[5] == "resume"
    # swayidle runs the commands with sh -c: the path with a quote survives
    lampyris = str(script.parent / "lampyris")
    assert shlex.split(args[4]) == [lampyris, "dim"]
    assert shlex.split(args[6]) == [lampyris, "restore"]
    assert len(args) == 7


def test_refuses_without_wayland(adapter):
    script, env, _ = adapter
    result = run(script, env | {"WAYLAND_DISPLAY": ""})
    assert result.returncode == 1
    assert "no Wayland display" in result.stderr
    assert calls(env) == []


def test_missing_swayidle(adapter):
    script, env, fakes = adapter
    (fakes / "swayidle").unlink()
    result = run(script, env)
    assert result.returncode == 1
    assert "swayidle not found" in result.stderr
    assert calls(env) == []


def test_usage(adapter):
    script, env, _ = adapter
    assert run(script, env, "--help").returncode == 0
    assert run(script, env, "--bogus").returncode == 2
