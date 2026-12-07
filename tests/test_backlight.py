# SPDX-License-Identifier: AGPL-3.0-or-later
import re

import pytest

from lampyris import backlight
from lampyris.backlight import BacklightError, Device


def test_devices(fake_backlight):
    fake_backlight.add("acpi_video0", 50, 100)
    assert backlight.devices() == [Device("acpi_video0"), Device("intel_backlight")]


def test_no_backlight_class(monkeypatch, tmp_path):
    monkeypatch.setattr(backlight, "SYSFS", tmp_path / "missing")
    assert backlight.devices() == []


def test_key():
    assert Device("intel_backlight").key == "backlight:intel_backlight"


def test_get(fake_backlight):
    assert backlight.get_brightness("intel_backlight") == (1982, 4882)


def test_get_unreadable(fake_backlight):
    (fake_backlight.sysfs / "intel_backlight" / "brightness").write_text("garbage\n")
    with pytest.raises(BacklightError, match="cannot read"):
        backlight.get_brightness("intel_backlight")


def test_set_through_logind(fake_backlight):
    backlight.set_brightness("intel_backlight", 991)
    assert fake_backlight.brightness("intel_backlight") == 991
    assert fake_backlight.calls() == [
        [
            "call",
            "org.freedesktop.login1",
            "/org/freedesktop/login1/session/auto",
            "org.freedesktop.login1.Session",
            "SetBrightness",
            "ssu",
            "backlight",
            "intel_backlight",
            "991",
        ]
    ]


def test_set_failure(fake_backlight, monkeypatch):
    monkeypatch.setenv("FAKE_BUSCTL_FAIL", "Call failed: Your session has no seat, refusing.")
    with pytest.raises(
        BacklightError,
        match=re.escape("intel_backlight: Call failed: Your session has no seat, refusing."),
    ):
        backlight.set_brightness("intel_backlight", 991)
    assert fake_backlight.brightness("intel_backlight") == 1982


def test_busctl_missing(bin_dir):
    with pytest.raises(BacklightError, match="busctl not found"):
        backlight.set_brightness("intel_backlight", 991)
