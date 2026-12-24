# SPDX-License-Identifier: AGPL-3.0-or-later
import json

import pytest

from lampyris import core
from lampyris.state import Start, Store

BOOT = "b0"
BENQ = "ddc:serial:FAKE00001"
PANEL = "backlight:intel_backlight"
LEVEL = 40  # BenQ 80/100 -> 40, panel 1982/4882 -> 1953


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "state")


@pytest.fixture
def screens(fake_ddcutil, fake_backlight, monkeypatch):
    monkeypatch.setattr(core, "RETRY_PAUSES", (0, 0))
    monkeypatch.setattr(core, "SETTLE_TIMEOUT", 0)
    monkeypatch.setattr(core, "SETTLE_PAUSE", 0)
    monkeypatch.setattr(core, "VERIFY_PAUSE", 0)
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
    ("maximum", "level", "expected"),
    [
        (100, 20, 20),
        (100, 1, 1),
        (4882, 20, 976),
        (4882, 1, 49),  # 1 % of 4882, rounded up
        (10, 1, 1),  # never 0
        (100, 100, 100),
    ],
)
def test_dimmed_value(maximum, level, expected):
    assert core.dimmed_value(maximum, level) == expected


def test_dim_never_raises_a_darker_screen(screens, store, start):
    _, panel = screens
    panel.add("acpi_video0", 5, 100)
    report = core.dim(store, start(), LEVEL)
    assert "acpi_video0: 5 is not above the dim level 40" in report.lines
    assert panel.brightness("acpi_video0") == 5
    assert "backlight:acpi_video0" not in store.load().screens


def test_dim_and_restore(screens, store, start):
    ddc, panel = screens
    report = core.dim(store, start(), LEVEL)
    assert report.errors == []
    assert ddc.display(11)["brightness"] == 40
    assert panel.brightness("intel_backlight") == 1953
    saved = store.load().screens
    assert (saved[BENQ].original, saved[BENQ].dimmed, saved[BENQ].address) == (80, 40, "11")
    assert (saved[PANEL].original, saved[PANEL].dimmed) == (1982, 1953)

    report = core.restore(store, start())
    assert report.errors == []
    assert ddc.display(11)["brightness"] == 80
    assert panel.brightness("intel_backlight") == 1982
    assert store.load().screens == {}


def test_twin_monitors_keep_their_own_original(screens, store, start):
    ddc, _ = screens
    twins = [
        {"bus": 11, "connector": "DP-1", "model": "Twin", "serial": "0", "valid": True,
         "brightness": 80, "max": 100},
        {"bus": 12, "connector": "DP-2", "model": "Twin", "serial": "0", "valid": True,
         "brightness": 60, "max": 100},
    ]  # fmt: skip
    ddc.write(displays=twins)
    core.dim(store, start(), LEVEL)
    assert core.restore(store, start()).errors == []
    assert [ddc.display(11)["brightness"], ddc.display(12)["brightness"]] == [80, 60]


def test_invalid_display_is_never_touched(screens, store, start):
    ddc, _ = screens
    core.dim(store, start(), LEVEL)
    core.restore(store, start())
    assert not [c for c in ddc.calls() if c[:2] == ["--bus", "19"]]


def test_dim_twice_keeps_original(screens, store, start):
    ddc, _ = screens
    core.dim(store, start(), LEVEL)
    report = core.dim(store, start(), LEVEL)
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


def test_restore_sets_a_monitor_back_whatever_it_reports(screens, store, start):
    ddc, _ = screens
    core.dim(store, start(), LEVEL)
    set_ddc(ddc, brightness=50)  # reported for seconds by a monitor waking from sleep
    report = core.restore(store, start())
    assert report.errors == []
    assert "BenQ EX240 (bus 11): 50 -> 80" in report.lines
    assert ddc.display(11)["brightness"] == 80
    assert BENQ not in store.load().screens


def test_restore_waits_for_a_waking_monitor(screens, store, start, monkeypatch):
    ddc, _ = screens
    monkeypatch.setattr(core, "SETTLE_TIMEOUT", 30)
    core.dim(store, start(), LEVEL)
    calls = len(ddc.calls())
    set_ddc(ddc, garbage=[[30, 100], [50, 100], [50, 100]])  # as measured on a BenQ
    report = core.restore(store, start())
    assert report.errors == []
    assert "BenQ EX240 (bus 11): 40 -> 80" in report.lines
    verbs = [c[2] for c in ddc.calls()[calls:]]
    assert verbs == ["getvcp"] * 4 + ["setvcp", "getvcp"]
    assert store.load().screens == {}


def test_restore_writes_again_when_the_first_write_is_lost(screens, store, start):
    ddc, _ = screens
    core.dim(store, start(), LEVEL)
    set_ddc(ddc, garbage=[[40, 100], [40, 100]])  # the monitor went back to 40 once
    report = core.restore(store, start())
    assert report.errors == []
    assert sum("setvcp" in c for c in ddc.calls()) == 3  # dim, then two writes
    assert store.load().screens == {}


def test_restore_keeps_state_when_writes_never_stick(screens, store, start):
    ddc, _ = screens
    core.dim(store, start(), LEVEL)
    set_ddc(ddc, garbage=[[40, 100]] * 3)
    report = core.restore(store, start())
    assert report.errors == [
        "BenQ EX240 (bus 11): reports 40 after writing 80 (kept to retry at the next restore)"
    ]
    assert store.load().screens[BENQ].original == 80


def test_restore_keeps_state_when_the_write_cannot_be_read_back(screens, store, start):
    ddc, _ = screens
    core.dim(store, start(), LEVEL)
    # Both writes succeed, both read-backs fail
    set_ddc(ddc, garbage=[[40, 100]], fail_getvcp_after_write=True)
    report = core.restore(store, start())
    assert report.errors == [
        "BenQ EX240 (bus 11): cannot be read after writing 80 (kept to retry at the next restore)"
    ]
    assert store.load().screens[BENQ].original == 80


def test_restore_leaves_a_panel_changed_by_hand(screens, store, start):
    _, panel = screens
    core.dim(store, start(), LEVEL)
    (panel.sysfs / "intel_backlight" / "brightness").write_text("3000\n")
    report = core.restore(store, start())
    assert report.errors == []
    assert "intel_backlight: changed by hand to 3000, not restored to 1982" in report.lines
    assert panel.brightness("intel_backlight") == 3000
    assert PANEL not in store.load().screens


def test_dim_replaces_stale_state(screens, store, start):
    ddc, _ = screens
    core.dim(store, start(), LEVEL)
    set_ddc(ddc, brightness=70)
    core.dim(store, start(), LEVEL)
    saved = store.load().screens[BENQ]
    assert (saved.original, saved.dimmed) == (70, 40)


def test_dim_ignores_a_corrupted_read(screens, store, start):
    ddc, _ = screens
    set_ddc(ddc, garbage=[[50, 100]])
    report = core.dim(store, start(), LEVEL)
    assert report.errors == []
    assert store.load().screens[BENQ].original == 80


def test_dim_gives_up_when_reads_never_agree(screens, store, start):
    ddc, _ = screens
    set_ddc(ddc, garbage=[[50, 100], [60, 100]])
    report = core.dim(store, start(), LEVEL)
    assert report.errors == ["BenQ EX240 (bus 11): brightness readings do not agree, not dimmed"]
    assert ddc.display(11)["brightness"] == 80
    assert BENQ not in store.load().screens


def test_restore_is_not_fooled_by_a_corrupted_read(screens, store, start):
    ddc, _ = screens
    core.dim(store, start(), LEVEL)
    set_ddc(ddc, garbage=[[50, 100]])
    report = core.restore(store, start())
    assert report.errors == []
    assert ddc.display(11)["brightness"] == 80
    assert store.load().screens == {}


def test_restore_retries_while_monitor_wakes(screens, store, start):
    ddc, _ = screens
    core.dim(store, start(), LEVEL)
    set_ddc(ddc, fail=3)  # the read, then the writes of the first two attempts
    report = core.restore(store, start())
    assert report.errors == []
    assert ddc.display(11)["brightness"] == 80
    assert store.load().screens == {}


def test_restore_keeps_state_when_monitor_stays_off(screens, store, start):
    ddc, _ = screens
    core.dim(store, start(), LEVEL)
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
    core.dim(store, start(), LEVEL)
    set_ddc(ddc, bus=12)
    report = core.restore(store, start())
    assert report.errors == []
    assert ddc.display(12)["brightness"] == 80
    assert store.load().screens == {}


def test_panel_write_failure_keeps_original(screens, store, start, monkeypatch):
    _, panel = screens
    monkeypatch.setenv("FAKE_BUSCTL_FAIL", "Call failed: Your session has no seat, refusing.")
    report = core.dim(store, start(), LEVEL)
    assert report.errors == ["intel_backlight: Call failed: Your session has no seat, refusing."]
    assert store.load().screens[PANEL].original == 1982
    monkeypatch.delenv("FAKE_BUSCTL_FAIL")
    core.restore(store, start())
    assert panel.brightness("intel_backlight") == 1982
    assert PANEL not in store.load().screens


def test_superseded_command_does_nothing(screens, store):
    ddc, _ = screens
    core.restore(store, Start(BOOT, 10))
    report = core.dim(store, Start(BOOT, 5), LEVEL)
    assert report.superseded
    assert ddc.calls() == []


def test_panel_only_without_ddcutil(fake_backlight, store, start):
    report = core.dim(store, start(), LEVEL)
    assert report.errors == []
    assert fake_backlight.brightness("intel_backlight") == 1953


def test_no_screen_without_ddcutil(bin_dir, store, start, monkeypatch, tmp_path):
    from lampyris import backlight

    monkeypatch.setattr(backlight, "SYSFS", tmp_path / "none")
    with pytest.raises(core.NoScreens, match="ddcutil is not installed"):
        core.dim(store, start(), LEVEL)


def test_no_screen_with_ddcutil(fake_ddcutil, store, start, monkeypatch, tmp_path):
    from lampyris import backlight

    monkeypatch.setattr(backlight, "SYSFS", tmp_path / "none")
    state = fake_ddcutil.read()
    state["displays"] = [d for d in state["displays"] if not d["valid"]]
    fake_ddcutil.write(**state)
    with pytest.raises(core.NoScreens, match="no monitor with DDC/CI"):
        core.dim(store, start(), LEVEL)


def test_status(screens, store, start):
    ddc, _ = screens
    core.dim(store, start(), LEVEL)
    set_ddc(ddc, valid=False)  # e.g. switched off: not detected, not readable
    result, report = core.status(store)
    by_key = {s.key: s for s in result}
    assert by_key[PANEL].current == 1953
    assert by_key[PANEL].saved == 1982
    assert by_key[PANEL].dimmed
    assert by_key[BENQ].current is None
    assert by_key[BENQ].dimmed
    assert by_key[BENQ].error
    assert report.errors


def test_restore_writes_a_monitor_already_back(screens, store, start):
    ddc, _ = screens
    core.dim(store, start(), LEVEL)
    set_ddc(ddc, brightness=80)
    report = core.restore(store, start())
    assert "BenQ EX240 (bus 11): 80 -> 80" in report.lines
    assert BENQ not in store.load().screens
    assert ["--bus", "11", "setvcp", "10", "80"] in ddc.calls()


def test_restore_state_without_name(screens, store, start):
    # State files written before the name was saved
    core.dim(store, start(), LEVEL)
    data = json.loads(store.path.read_text())
    for entry in data["screens"].values():
        del entry["name"]
    store.path.write_text(json.dumps(data))
    report = core.restore(store, start())
    assert "monitor (bus 11): 40 -> 80" in report.lines
    assert "intel_backlight: 1953 -> 1982" in report.lines


def test_status_lists_a_dimmed_monitor_when_no_screen_is_found(
    fake_ddcutil, store, start, monkeypatch, tmp_path
):
    from lampyris import backlight

    monkeypatch.setattr(backlight, "SYSFS", tmp_path / "none")
    core.dim(store, start(), LEVEL)
    fake_ddcutil.write(displays=[])  # monitor switched off or unplugged
    screens, report = core.status(store)
    assert [(s.key, s.dimmed, s.saved, s.current) for s in screens] == [(BENQ, True, 80, None)]
    assert report.lines == ["no backlight device and no monitor with DDC/CI"]
    assert len(report.errors) == 1


def test_off_restores_and_stops_dimming(screens, store, start):
    ddc, panel = screens
    core.dim(store, start(), LEVEL)
    report = core.turn_off(store, start())
    assert report.errors == []
    assert ddc.display(11)["brightness"] == 80
    assert panel.brightness("intel_backlight") == 1982
    assert store.load().screens == {}

    calls = len(ddc.calls())
    report = core.dim(store, start(), LEVEL)
    assert report.lines == ["lampyris is off: nothing dimmed"]
    assert len(ddc.calls()) == calls  # not even a detect
    assert store.load().screens == {}

    core.turn_on(store, start())
    core.dim(store, start(), LEVEL)
    assert ddc.display(11)["brightness"] == 40


def test_off_keeps_a_failed_restore_to_retry(screens, store, start):
    ddc, _ = screens
    core.dim(store, start(), LEVEL)
    set_ddc(ddc, fail=99)  # stays as a monitor in DPMS off
    report = core.turn_off(store, start())
    assert report.errors
    assert store.is_off()
    assert BENQ in store.load().screens
    set_ddc(ddc, fail=0)
    assert core.restore(store, start()).errors == []
    assert ddc.display(11)["brightness"] == 80


def test_dim_started_before_off_does_nothing(screens, store):
    ddc, _ = screens
    core.turn_off(store, Start(BOOT, 10))
    report = core.dim(store, Start(BOOT, 5), LEVEL)
    assert report.superseded
    assert ddc.calls() == []


def test_monitor_reporting_above_its_maximum_is_restored(screens, store, start):
    ddc, _ = screens
    set_ddc(ddc, brightness=120)  # some firmware reports more than the maximum
    core.dim(store, start(), LEVEL)
    assert store.load().screens[BENQ].original == 120
    assert core.restore(store, start()).errors == []
    assert ddc.display(11)["brightness"] == 120
