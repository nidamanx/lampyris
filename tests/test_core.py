# SPDX-License-Identifier: AGPL-3.0-or-later
import json

import pytest

from lampyris import core
from lampyris.state import Start, Store

BOOT = "b0"
BENQ = "ddc:serial:FAKE00001"
PANEL = "backlight:intel_backlight"


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "state")


@pytest.fixture
def screens(fake_ddcutil, fake_backlight, monkeypatch):
    monkeypatch.setattr(core, "RETRY_PAUSES", (0, 0))
    return fake_ddcutil, fake_backlight


class Clock:
    """Start times of successive commands."""

    def __init__(self) -> None:
        self.ticks = 0

    def __call__(self) -> Start:
        self.ticks += 1
        return Start(BOOT, self.ticks)


@pytest.fixture
def start():
    return Clock()


def set_ddc(fake, **changes):
    state = fake.read()
    state["displays"][0].update(changes)
    fake.write(**state)


@pytest.mark.parametrize(
    ("current", "maximum", "expected"),
    [
        (80, 100, 40),
        (2, 100, 1),
        (1, 100, 1),
        (1982, 4882, 991),
        (60, 4882, 49),  # 1 % of 4882, rounded up
        (40, 4882, 40),  # already below the minimum: unchanged
    ],
)
def test_dimmed_value(current, maximum, expected):
    assert core.dimmed_value(current, maximum, 0.5) == expected


def test_dim_and_restore(screens, store, start):
    ddc, panel = screens
    report = core.dim(store, start())
    assert report.errors == []
    assert ddc.display(11)["brightness"] == 40
    assert panel.brightness("intel_backlight") == 991
    saved = store.load().screens
    assert (saved[BENQ].original, saved[BENQ].dimmed, saved[BENQ].address) == (80, 40, "11")
    assert (saved[PANEL].original, saved[PANEL].dimmed) == (1982, 991)

    report = core.restore(store, start())
    assert report.errors == []
    assert ddc.display(11)["brightness"] == 80
    assert panel.brightness("intel_backlight") == 1982
    assert store.load().screens == {}


def test_invalid_display_is_never_touched(screens, store, start):
    ddc, _ = screens
    core.dim(store, start())
    core.restore(store, start())
    assert not [c for c in ddc.calls() if c[:2] == ["--bus", "19"]]


def test_dim_twice_keeps_original(screens, store, start):
    ddc, _ = screens
    core.dim(store, start())
    report = core.dim(store, start())
    assert "BenQ EX240 (bus 11): already dimmed to 40" in report.lines
    assert ddc.display(11)["brightness"] == 40
    assert store.load().screens[BENQ].original == 80
    core.restore(store, start())
    assert ddc.display(11)["brightness"] == 80


def test_restore_without_state_calls_nothing(screens, store, start):
    ddc, panel = screens
    report = core.restore(store, start())
    assert (report.lines, report.errors) == ([], [])
    assert ddc.calls() == []
    assert panel.calls() == []


def test_restore_leaves_manual_change(screens, store, start):
    ddc, _ = screens
    core.dim(store, start())
    set_ddc(ddc, brightness=70)  # e.g. with the monitor's own buttons
    report = core.restore(store, start())
    assert report.errors == []
    assert "BenQ EX240 (bus 11): changed by hand to 70, not restored to 80" in report.lines
    assert ddc.display(11)["brightness"] == 70
    assert BENQ not in store.load().screens


def test_dim_replaces_stale_state(screens, store, start):
    ddc, _ = screens
    core.dim(store, start())
    set_ddc(ddc, brightness=70)
    core.dim(store, start())
    saved = store.load().screens[BENQ]
    assert (saved.original, saved.dimmed) == (70, 35)


def test_restore_retries_while_monitor_wakes(screens, store, start):
    ddc, _ = screens
    core.dim(store, start())
    set_ddc(ddc, fail=3)  # read + write of the first attempt, read of the second
    report = core.restore(store, start())
    assert report.errors == []
    assert ddc.display(11)["brightness"] == 80
    assert store.load().screens == {}


def test_restore_keeps_state_when_monitor_stays_off(screens, store, start):
    ddc, _ = screens
    core.dim(store, start())
    set_ddc(ddc, fail=99)
    report = core.restore(store, start())
    assert report.errors and "kept to retry at the next restore" in report.errors[0]
    assert BENQ in store.load().screens
    set_ddc(ddc, fail=0)
    core.restore(store, start())
    assert ddc.display(11)["brightness"] == 80
    assert store.load().screens == {}


def test_restore_finds_monitor_on_new_bus(screens, store, start):
    ddc, _ = screens
    core.dim(store, start())
    set_ddc(ddc, bus=12)
    report = core.restore(store, start())
    assert report.errors == []
    assert ddc.display(12)["brightness"] == 80
    assert store.load().screens == {}


def test_panel_write_failure_keeps_original(screens, store, start, monkeypatch):
    _, panel = screens
    monkeypatch.setenv("FAKE_BUSCTL_FAIL", "Call failed: Your session has no seat, refusing.")
    report = core.dim(store, start())
    assert report.errors == ["intel_backlight: Call failed: Your session has no seat, refusing."]
    assert store.load().screens[PANEL].original == 1982
    monkeypatch.delenv("FAKE_BUSCTL_FAIL")
    core.restore(store, start())
    assert panel.brightness("intel_backlight") == 1982
    assert PANEL not in store.load().screens


def test_superseded_command_does_nothing(screens, store):
    ddc, _ = screens
    core.restore(store, Start(BOOT, 10))
    report = core.dim(store, Start(BOOT, 5))
    assert report.superseded
    assert ddc.calls() == []


def test_panel_only_without_ddcutil(fake_backlight, store, start):
    report = core.dim(store, start())
    assert report.errors == []
    assert fake_backlight.brightness("intel_backlight") == 991


def test_no_screen_without_ddcutil(bin_dir, store, start, monkeypatch, tmp_path):
    from lampyris import backlight

    monkeypatch.setattr(backlight, "SYSFS", tmp_path / "none")
    with pytest.raises(core.NoScreens, match="ddcutil is not installed"):
        core.dim(store, start())


def test_no_screen_with_ddcutil(fake_ddcutil, store, start, monkeypatch, tmp_path):
    from lampyris import backlight

    monkeypatch.setattr(backlight, "SYSFS", tmp_path / "none")
    state = fake_ddcutil.read()
    state["displays"] = [d for d in state["displays"] if not d["valid"]]
    fake_ddcutil.write(**state)
    with pytest.raises(core.NoScreens, match="no monitor with DDC/CI"):
        core.dim(store, start())


def test_status(screens, store, start):
    ddc, _ = screens
    core.dim(store, start())
    set_ddc(ddc, valid=False)  # e.g. switched off: not detected, not readable
    result, report = core.status(store)
    by_key = {s.key: s for s in result}
    assert by_key[PANEL].current == 991
    assert by_key[PANEL].saved == 1982
    assert by_key[PANEL].dimmed
    assert by_key[BENQ].current is None
    assert by_key[BENQ].dimmed
    assert by_key[BENQ].error
    assert report.errors


def test_restore_when_already_back_by_hand(screens, store, start):
    ddc, _ = screens
    core.dim(store, start())
    set_ddc(ddc, brightness=80)
    report = core.restore(store, start())
    assert "BenQ EX240 (bus 11): already at 80" in report.lines
    assert BENQ not in store.load().screens
    assert ddc.calls()[-1][2] == "getvcp"  # nothing written


def test_restore_state_without_name(screens, store, start):
    # State files written before the name was saved
    core.dim(store, start())
    data = json.loads(store.path.read_text())
    for entry in data["screens"].values():
        del entry["name"]
    store.path.write_text(json.dumps(data))
    report = core.restore(store, start())
    assert "monitor (bus 11): 40 -> 80" in report.lines
    assert "intel_backlight: 991 -> 1982" in report.lines
