# SPDX-License-Identifier: AGPL-3.0-or-later
"""Optional settings file: $XDG_CONFIG_HOME/lampyris/config.toml.

    delay = 300   # seconds of inactivity before dimming (1-86400)
    level = 20    # brightness while dimmed, % of each screen's maximum (1-100)

A missing file means the defaults. A mistake in it is reported and replaced by the
default, so a typo never stops a dim. `lampyris config` rewrites the whole file.
"""

import logging
import os
import tempfile
import tomllib
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger(__name__)

FILE = "config.toml"
DELAY = 300  # seconds
MAX_DELAY = 86400  # one day; far larger values overflow Mutter's idle watch
LEVEL = 20  # percent of the maximum


@dataclass(frozen=True)
class Config:
    delay: int = DELAY  # seconds
    level: int = LEVEL


def path() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME", "")
    root = Path(base) if base and Path(base).is_absolute() else Path.home() / ".config"
    return root / "lampyris" / FILE


def _is_whole(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)  # TOML true is an int


def parse_delay(value: object) -> int:
    """Whole seconds, 1 to one day."""
    if not _is_whole(value):
        raise ValueError(f"not a whole number of seconds: {value!r} (e.g. 300)")
    if not 1 <= value <= MAX_DELAY:
        raise ValueError(f"must be between 1 and {MAX_DELAY} seconds: {value!r}")
    return value


def parse_level(value: object) -> int:
    """Whole percent, 1-100."""
    if not _is_whole(value):
        raise ValueError(f"not a whole percentage: {value!r} (1-100, e.g. 20)")
    if not 1 <= value <= 100:
        raise ValueError(f"must be between 1 and 100: {value!r}")
    return value


def format_delay(seconds: int) -> str:
    """Seconds, and minutes when there is at least one: "330 s (5 min 30 s)"."""
    minutes, rest = divmod(seconds, 60)
    if not minutes:
        return f"{seconds} s"
    return f"{seconds} s ({minutes} min{f' {rest} s' if rest else ''})"


def describe(settings: Config) -> str:
    return f"dim to {settings.level} % after {format_delay(settings.delay)} of inactivity"


def render(settings: Config) -> str:
    """The settings file's text."""
    return (
        "# Lampyris settings, rewritten by `lampyris config`\n"
        f"{f'delay = {settings.delay}':<14}"
        f"# seconds of inactivity before dimming (1-{MAX_DELAY})\n"
        f"{f'level = {settings.level}':<14}"
        "# brightness while dimmed, % of each screen's maximum (1-100)\n"
    )


def save(settings: Config, file: Path | None = None) -> Path:
    """Write the whole file atomically: a reader never sees half of it."""
    file = file or path()
    file.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=file.parent, prefix=f".{FILE}.")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(render(settings))
        os.replace(tmp, file)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    return file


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
