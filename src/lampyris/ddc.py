# SPDX-License-Identifier: AGPL-3.0-or-later
"""External monitors over DDC/CI, through the ddcutil command."""

import re
import subprocess
from collections import Counter
from dataclasses import dataclass, replace

DDCUTIL = "ddcutil"
TIMEOUT = 15  # seconds; a normal call takes 0.1-2 s
BRIGHTNESS = "10"  # MCCS VCP code of the luminance


class DdcError(Exception):
    pass


class DdcMissing(DdcError):
    pass


@dataclass(frozen=True)
class Display:
    bus: int
    connector: str
    model: str
    serial: str
    valid: bool
    shared_serial: bool = False  # another connected monitor reports the same serial

    @property
    def key(self) -> str:
        """Identity kept in the state: the bus number can change between boots.

        Some models report the same serial (often "0") on every unit: two of them
        connected together are told apart by bus.
        """
        if self.serial and not self.shared_serial:
            return f"ddc:serial:{self.serial}"
        return f"ddc:model:{self.model}:bus:{self.bus}"


def _run(*args: str) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            [DDCUTIL, *args], capture_output=True, text=True, timeout=TIMEOUT, check=False
        )
    except FileNotFoundError as exc:
        raise DdcMissing(f"{DDCUTIL} not found") from exc
    except subprocess.TimeoutExpired as exc:
        raise DdcError(f"{DDCUTIL} {' '.join(args)}: no answer within {TIMEOUT} s") from exc


def _reason(result: subprocess.CompletedProcess[str]) -> str:
    lines = (result.stderr.strip() or result.stdout.strip()).splitlines()
    return lines[-1].strip() if lines else f"exit code {result.returncode}"


_HEADER = re.compile(r"(Display \d+|Invalid display)$")
_FIELD = re.compile(r"\s+([^:]+):\s*(.*)$")
_BUS = re.compile(r"/dev/i2c-(\d+)$")


def parse_detect(text: str) -> list[Display]:
    """Parse `ddcutil detect`: blocks start at column 0, fields are indented."""
    displays: list[Display] = []
    block: dict[str, str] | None = None

    def close() -> None:
        if block is None:
            return
        bus = _BUS.search(block.get("I2C bus", ""))
        if bus:  # displays on other transports (e.g. USB) cannot be addressed by bus
            displays.append(
                Display(
                    bus=int(bus.group(1)),
                    connector=block.get("DRM connector", ""),
                    model=block.get("Model", ""),
                    serial=block.get("Serial number", ""),
                    valid=block["header"] != "Invalid display",
                )
            )

    for line in text.splitlines():
        if not line.strip():
            continue
        if not line[0].isspace():
            close()
            header = _HEADER.match(line.strip())
            block = {"header": header.group(1)} if header else None
        elif block is not None:
            field = _FIELD.match(line)
            if field:
                block.setdefault(field.group(1).strip(), field.group(2).strip())
    close()
    # Invalid displays (e.g. the laptop panel) are never driven: they do not count
    serials = Counter(d.serial for d in displays if d.valid and d.serial)
    return [replace(d, shared_serial=serials[d.serial] > 1) for d in displays]


def detect() -> list[Display]:
    # Warnings about unrelated buses (EACCES) go to stderr and do not change the exit code
    result = _run("detect")
    if result.returncode != 0:
        raise DdcError(f"{DDCUTIL} detect: {_reason(result)}")
    return parse_detect(result.stdout)


def parse_getvcp(text: str) -> tuple[int, int]:
    """Parse `getvcp 10 --brief`, e.g. "VCP 10 C 80 100": current and maximum."""
    parts = text.split()
    if len(parts) == 5 and parts[:3] == ["VCP", BRIGHTNESS, "C"]:
        try:
            current, maximum = int(parts[3]), int(parts[4])
        except ValueError:
            pass
        else:
            # No upper bound on current: some monitors report more than their maximum
            if current >= 0 and maximum > 0:
                return current, maximum
    raise DdcError(f"unexpected {DDCUTIL} output: {text.strip()!r}")


def get_brightness(bus: int) -> tuple[int, int]:
    result = _run("--bus", str(bus), "getvcp", BRIGHTNESS, "--brief")
    if result.returncode != 0:
        raise DdcError(f"bus {bus}: {_reason(result)}")
    return parse_getvcp(result.stdout)


def set_brightness(bus: int, value: int) -> None:
    # No --noverify: ddcutil 2.2.0 warns "Both --verify and --noverify specified"
    result = _run("--bus", str(bus), "setvcp", BRIGHTNESS, str(value))
    if result.returncode != 0:
        raise DdcError(f"bus {bus}: {_reason(result)}")
