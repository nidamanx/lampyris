# SPDX-License-Identifier: AGPL-3.0-or-later
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from lampyris.state import (
    Saved,
    Start,
    State,
    Store,
    is_superseded,
    parse_stat_starttime,
    process_start,
    state_dir,
)

SRC = Path(__file__).resolve().parent.parent / "src"
BOOT = "b0"


def saved():
    return Saved(backend="ddc", address="11", original=80, dimmed=40, maximum=100)


def test_state_dir_from_xdg(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    assert state_dir() == tmp_path / "lampyris"


@pytest.mark.parametrize("value", ["", "relative/dir"])
def test_state_dir_default(monkeypatch, tmp_path, value):
    monkeypatch.setenv("XDG_STATE_HOME", value)
    monkeypatch.setenv("HOME", str(tmp_path))
    assert state_dir() == tmp_path / ".local" / "state" / "lampyris"


def test_parse_stat_starttime_with_odd_comm():
    fields = [str(n) for n in range(3, 53)]  # fields 3..52
    fields[22 - 3] = "123456"
    stat = f"4242 (a b) (c) {' '.join(fields)}\n"
    assert parse_stat_starttime(stat) == 123456


def test_process_start_is_stable():
    first, second = process_start(), process_start()
    assert first == second
    assert first.boot_id and first.ticks > 0


@pytest.mark.parametrize(
    ("start", "last", "expected"),
    [
        (Start(BOOT, 10), None, False),
        (Start(BOOT, 10), Start(BOOT, 5), False),
        (Start(BOOT, 10), Start(BOOT, 10), False),
        (Start(BOOT, 10), Start(BOOT, 11), True),
        (Start(BOOT, 10), Start("other boot", 99), False),
    ],
)
def test_is_superseded(start, last, expected):
    assert is_superseded(start, last) is expected


def test_round_trip(tmp_path):
    store = Store(tmp_path)
    with store.transaction(Start(BOOT, 1)) as state:
        state.screens["ddc:serial:X"] = saved()
    loaded = store.load()
    ((key, stored),) = loaded.screens.items()
    assert key == "ddc:serial:X"
    assert stored == Saved("ddc", "11", 80, 40, 100, time=stored.time)
    assert loaded.last == Start(BOOT, 1)
    data = json.loads(store.path.read_text())
    assert data["schema"] == 1
    assert data["screens"]["ddc:serial:X"]["original"] == 80


def test_missing_file_is_empty_state(tmp_path):
    assert Store(tmp_path).load() == State()


def test_save_leaves_no_temporary_files(tmp_path):
    store = Store(tmp_path)
    store.save(State({"k": saved()}))
    store.save(State())
    assert sorted(p.name for p in tmp_path.iterdir()) == ["state.json"]


def test_directory_created_private(tmp_path):
    store = Store(tmp_path / "lampyris")
    with store.transaction(Start(BOOT, 1)):
        pass
    assert (tmp_path / "lampyris").stat().st_mode & 0o777 == 0o700


@pytest.mark.parametrize(
    "content",
    [
        "{not json",
        '{"schema": 99, "screens": {}}',
        '{"schema": 1, "screens": {"k": {"backend": "ddc"}}}',
        '{"schema": 1, "screens": {"k": {"backend": "ddc", "address": "1", '
        '"original": "80", "dimmed": 40, "maximum": 100, "time": "t"}}}',
        '{"schema": 1, "screens": {"k": {"backend": "hdmi", "address": "1", '
        '"original": 80, "dimmed": 40, "maximum": 100, "time": "t"}}}',
        '{"schema": 1, "screens": {"k": {"backend": "ddc", "address": 1, '
        '"original": 80, "dimmed": 40, "maximum": 100, "time": "t"}}}',
        '{"schema": 1, "screens": {"k": {"backend": "ddc", "address": "abc", '
        '"original": 80, "dimmed": 40, "maximum": 100, "time": "t"}}}',
        '{"schema": 1, "screens": {"k": {"backend": "backlight", "address": "../x", '
        '"original": 80, "dimmed": 40, "maximum": 100, "time": "t"}}}',
        '{"schema": 1, "screens": {"k": {"backend": "backlight", "address": "..", '
        '"original": 80, "dimmed": 40, "maximum": 100, "time": "t"}}}',
        '{"schema": 1, "screens": {"k": {"backend": "ddc", "address": "1", '
        '"original": -5, "dimmed": 40, "maximum": 100, "time": "t"}}}',
        '{"schema": 1, "screens": {"k": {"backend": "ddc", "address": "1", '
        '"original": 80, "dimmed": 140, "maximum": 100, "time": "t"}}}',
        '{"schema": 1, "screens": {"k": {"backend": "ddc", "address": "1", '
        '"original": 0, "dimmed": 0, "maximum": 0, "time": "t"}}}',
        '{"schema": 1}',
        '{"schema": 1, "screens": []}',
        '{"schema": 1, "screens": {"k": 5}}',
        '{"schema": 1, "screens": {}, "last": []}',
        '{"schema": 1, "screens": {}, "last": {"boot_id": "b"}}',
        '{"schema": 1, "screens": {}, "last": {"boot_id": "b", "ticks": "5"}}',
        '{"schema": 1, "screens": {}, "last": {"boot_id": "b", "ticks": true}}',
        "[]",
    ],
)
def test_damaged_file_is_kept_aside(tmp_path, content, caplog):
    store = Store(tmp_path)
    store.path.write_text(content)
    assert store.load() == State()
    assert not store.path.exists()
    (aside,) = tmp_path.glob("state.json.bad-*")
    assert aside.read_text() == content
    assert "state file unreadable" in caplog.text


def test_damaged_last_start_does_not_block_commands(tmp_path):
    store = Store(tmp_path)
    store.path.write_text(
        json.dumps({"schema": 1, "screens": {}, "last": {"boot_id": BOOT, "ticks": "5"}})
    )
    with store.transaction(Start(BOOT, 10)) as state:
        assert state == State()
    assert store.load().last == Start(BOOT, 10)


def test_superseded_command_does_nothing(tmp_path):
    store = Store(tmp_path)
    with store.transaction(Start(BOOT, 20)) as state:
        state.screens["k"] = saved()
    with store.transaction(Start(BOOT, 10)) as state:
        assert state is None
    assert store.load().last == Start(BOOT, 20)
    assert "k" in store.load().screens


def test_state_saved_after_error(tmp_path):
    store = Store(tmp_path)
    with pytest.raises(RuntimeError), store.transaction(Start(BOOT, 1)) as state:
        state.screens["k"] = saved()
        raise RuntimeError("second screen failed")
    assert "k" in store.load().screens


CHILD = """
import sys
from lampyris.state import Store, process_start
start = process_start()
with Store(__import__("pathlib").Path(sys.argv[1])).transaction(start) as state:
    print(start.ticks, "skipped" if state is None else "applied", flush=True)
"""


def child(directory):
    env = {**os.environ, "PYTHONPATH": str(SRC)}
    return subprocess.Popen(
        [sys.executable, "-c", CHILD, str(directory)], stdout=subprocess.PIPE, text=True, env=env
    )


def test_lock_serializes_processes(tmp_path):
    store = Store(tmp_path)
    with store.transaction(Start(BOOT, 0)):
        proc = child(tmp_path)
        with pytest.raises(subprocess.TimeoutExpired):
            proc.wait(timeout=0.5)
    out, _ = proc.communicate(timeout=10)
    assert out.split()[1] == "applied"


def test_later_command_wins_whatever_the_lock_order(tmp_path):
    # Both wait on the lock held here; when it is released either may get it first
    store = Store(tmp_path)
    boot = process_start().boot_id
    with store.transaction(Start(boot, 0)):
        older = child(tmp_path)
        time.sleep(0.1)  # 10 clock ticks: distinct start times
        newer = child(tmp_path)
        time.sleep(0.5)
    older_ticks, older_result = older.communicate(timeout=10)[0].split()
    newer_ticks, newer_result = newer.communicate(timeout=10)[0].split()
    assert int(newer_ticks) > int(older_ticks)
    assert newer_result == "applied"
    assert store.load().last.ticks == int(newer_ticks)
    # The older one either ran first (applied) or found the newer already done (skipped)
    assert older_result in {"applied", "skipped"}
