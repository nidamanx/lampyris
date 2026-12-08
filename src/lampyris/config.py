# SPDX-License-Identifier: AGPL-3.0-or-later
"""Optional settings file: $XDG_CONFIG_HOME/lampyris/config.toml.

    delay = 300   # seconds of inactivity before dimming
    level = 20    # brightness while dimmed, % of each screen's maximum (1-100)

A missing file means the defaults. A mistake in it is reported and replaced by the
default, so a typo never stops a dim.
"""

import logging
import os
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger(__name__)

FILE = "config.toml"
DELAY = 300  # seconds
LEVEL = 20  # percent of the maximum

_PERCENT = re.compile(r"(\d+)\s*%?")


@dataclass(frozen=True)
class Config:
    delay: int = DELAY  # seconds
    level: int = LEVEL


def path() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME", "")
    root = Path(base) if base and Path(base).is_absolute() else Path.home() / ".config"
    return root / "lampyris" / FILE


def parse_delay(value: object) -> int:
    """Whole seconds, at least 1, as a number or text."""
    if isinstance(value, bool):
        raise ValueError(f"not a whole number of seconds: {value!r}")
    if isinstance(value, int):
        seconds = value
    elif isinstance(value, str) and value.strip().isdigit():
        seconds = int(value)
    else:
        raise ValueError(f"not a whole number of seconds: {value!r} (e.g. 300)")
    if seconds < 1:
        raise ValueError(f"must be at least 1 second: {value!r}")
    return seconds


def parse_level(value: object) -> int:
    """Whole percent 1-100, as a number or text with an optional %."""
    if isinstance(value, bool):
        raise ValueError(f"not a percentage: {value!r}")
    if isinstance(value, int):
        number = value
    else:
        match = _PERCENT.fullmatch(str(value).strip())
        if not match:
            raise ValueError(f"not a whole percentage: {value!r} (1-100, e.g. 20)")
        number = int(match[1])
    if not 1 <= number <= 100:
        raise ValueError(f"must be between 1 and 100: {value!r}")
    return number


def format_delay(seconds: int) -> str:
    """Seconds, and minutes when there is at least one: "330 s (5 min 30 s)"."""
    minutes, rest = divmod(seconds, 60)
    if not minutes:
        return f"{seconds} s"
    return f"{seconds} s ({minutes} min{f' {rest} s' if rest else ''})"


def load(file: Path | None = None) -> Config:
    file = file or path()
    try:
        data = tomllib.loads(file.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return Config()
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
        log.warning("%s: %s; using the defaults", file, exc)
        return Config()

    values = {}
    for key, parse in (("delay", parse_delay), ("level", parse_level)):
        if key in data:
            try:
                values[key] = parse(data[key])
            except ValueError as exc:
                log.warning("%s: %s: %s; using the default", file, key, exc)
    for key in sorted(data.keys() - {"delay", "level"}):
        log.warning("%s: unknown setting %r ignored", file, key)
    return Config(**values)
