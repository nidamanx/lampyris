# SPDX-License-Identifier: AGPL-3.0-or-later
import json
import os
import shlex
import shutil
import signal
import subprocess
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
TESTS = ROOT / "tests"
SCRIPT = ROOT / "contrib" / "xss-lock" / "lampyris-xss-lock"


@pytest.fixture
def adapter(tmp_path):
    """The script next to a fake lampyris, as installed, with fake xset and xss-lock.

    PATH holds only the fakes and the few real tools the script needs, so a real
    xss-lock or lampyris on this machine is never run.
    """
    directory = tmp_path / "it's here"  # quotes and spaces in the path
    directory.mkdir()
    script = directory / "lampyris-xss-lock"
    shutil.copy(SCRIPT, script)
    (directory / "lampyris").symlink_to(TESTS / "fake_idle_tools")
    fakes = tmp_path / "fakes"
    fakes.mkdir()
    for name in ("bash", "cat", "readlink", "sleep", "python3"):
        (fakes / name).symlink_to(shutil.which(name))
    for name in ("xset", "xss-lock"):
        (fakes / name).symlink_to(TESTS / "fake_idle_tools")
    env = {
        "PATH": str(fakes),
        "DISPLAY": ":0",
        "XDG_SESSION_TYPE": "x11",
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


def test_starts_xss_lock_with_the_delay(adapter):
    script, env, _ = adapter
    env["FAKE_DELAY"] = "240"
    result = run(script, env)
    assert result.returncode == 0, result.stderr
    log = calls(env)
    assert log[:3] == [
        ["lampyris", ["config", "--json"]],
        ["lampyris", ["restore"]],
        ["xset", ["s", "240", "32767", "s", "noblank", "s", "noexpose"]],
    ]
    name, args = log[3]
    assert name == "xss-lock"
    assert args[:2] == ["--ignore-sleep", "-n"]
    assert args[3:] == ["--", "true"]
    # xss-lock splits the notifier with shell rules: the path with a quote survives
    assert shlex.split(args[2]) == [str(script), "--notify"]


def test_delay_longer_than_x_allows(adapter):
    script, env, _ = adapter
    env["FAKE_DELAY"] = "32768"
    result = run(script, env)
    assert result.returncode == 1
    assert "longer than the X screen saver allows" in result.stderr
    assert [name for name, _ in calls(env)] == ["lampyris"]


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"XDG_SESSION_TYPE": "wayland"}, "Wayland session"),
        ({"DISPLAY": ""}, "no X display"),
    ],
)
def test_refuses_without_x11(adapter, change, message):
    script, env, _ = adapter
    result = run(script, env | change)
    assert result.returncode == 1
    assert message in result.stderr
    assert calls(env) == []


@pytest.mark.parametrize("tool", ["xss-lock", "xset"])
def test_missing_tool(adapter, tool):
    script, env, fakes = adapter
    (fakes / tool).unlink()
    result = run(script, env)
    assert result.returncode == 1
    assert f"{tool} not found" in result.stderr
    assert calls(env) == []


def test_usage(adapter):
    script, env, _ = adapter
    assert run(script, env, "--help").returncode == 0
    assert run(script, env, "--bogus").returncode == 2


def wait_for(predicate, timeout=5.0):
    deadline = time.monotonic() + timeout
    while not predicate():
        assert time.monotonic() < deadline, "timed out"
        time.sleep(0.02)


def group_alive(pgid):
    try:
        os.killpg(pgid, 0)
    except ProcessLookupError:
        return False
    return True


@pytest.mark.parametrize("sig", [signal.SIGHUP, signal.SIGTERM])
@pytest.mark.parametrize("dim_seconds", ["0", "2"])
def test_notifier_dims_then_restores_on_signal(adapter, sig, dim_seconds):
    script, env, _ = adapter
    env["FAKE_DIM_SECONDS"] = dim_seconds  # "2": the signal comes while dim still runs
    notifier = subprocess.Popen(
        ["/usr/bin/env", "bash", script, "--notify"], env=env, start_new_session=True
    )
    try:
        wait_for(lambda: calls(env) == [["lampyris", ["dim"]]])
        time.sleep(0.2)  # into the wait for the dim, or for the sleep after it
        notifier.send_signal(sig)
        assert notifier.wait(timeout=1.5) == 0  # without waiting for a slow dim
        assert calls(env) == [["lampyris", ["dim"]], ["lampyris", ["restore"]]]
        if dim_seconds == "0":
            # The sleep is gone with the notifier: nothing left in its process group
            wait_for(lambda: not group_alive(notifier.pid))
    finally:
        if group_alive(notifier.pid):
            os.killpg(notifier.pid, signal.SIGKILL)
