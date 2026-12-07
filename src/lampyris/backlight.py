# SPDX-License-Identifier: AGPL-3.0-or-later
"""Built-in panels through the kernel backlight.

Reading sysfs needs no privilege; writing goes through systemd-logind
(SetBrightness), which lets the user of the session change it without root.
"""

import subprocess
from dataclasses import dataclass
from pathlib import Path

SYSFS = Path("/sys/class/backlight")
BUSCTL = "busctl"
TIMEOUT = 5  # seconds


class BacklightError(Exception):
    pass


@dataclass(frozen=True)
class Device:
    name: str

    @property
    def key(self) -> str:
        return f"backlight:{self.name}"


def devices() -> list[Device]:
    try:
        return [Device(entry.name) for entry in sorted(SYSFS.iterdir())]
    except FileNotFoundError:
        return []


def _read_int(path: Path) -> int:
    try:
        return int(path.read_text().strip())
    except (OSError, ValueError) as exc:
        raise BacklightError(f"cannot read {path}: {exc}") from exc


def get_brightness(name: str) -> tuple[int, int]:
    """Current and maximum value, in the device's own units."""
    return _read_int(SYSFS / name / "brightness"), _read_int(SYSFS / name / "max_brightness")


def set_brightness(name: str, value: int) -> None:
    args = [
        BUSCTL,
        "call",
        "org.freedesktop.login1",
        "/org/freedesktop/login1/session/auto",
        "org.freedesktop.login1.Session",
        "SetBrightness",
        "ssu",
        "backlight",
        name,
        str(value),
    ]
    try:
        result = subprocess.run(args, capture_output=True, text=True, timeout=TIMEOUT, check=False)
    except FileNotFoundError as exc:
        raise BacklightError(f"{BUSCTL} not found") from exc
    except subprocess.TimeoutExpired as exc:
        raise BacklightError(f"{name}: logind gave no answer within {TIMEOUT} s") from exc
    if result.returncode != 0:
        lines = result.stderr.strip().splitlines()
        reason = lines[-1] if lines else f"exit code {result.returncode}"
        raise BacklightError(f"{name}: {reason}")
