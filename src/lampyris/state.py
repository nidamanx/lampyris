# SPDX-License-Identifier: AGPL-3.0-or-later
"""Saved brightness of dimmed screens, shared by every lampyris process.

The state file survives a crash of the caller and a logout. Every command works
inside one transaction: an exclusive lock, then load, change, atomic save. The file
"off", next to it, turns dimming off until it is removed.
"""

import fcntl
import json
import logging
import os
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path

log = logging.getLogger(__name__)

SCHEMA = 1
STATE_FILE = "state.json"
LOCK_FILE = "state.lock"
OFF_FILE = "off"


@dataclass(frozen=True)
class Start:
    """When a process was started: boot id plus clock ticks since that boot."""

    boot_id: str
    ticks: int


@dataclass
class Saved:
    """One dimmed screen: what to restore and what we set."""

    backend: str  # "ddc" or "backlight"
    address: str  # i2c bus number or backlight device name, as last seen
    original: int
    dimmed: int
    maximum: int
    time: str = field(default_factory=lambda: datetime.now(UTC).isoformat(timespec="seconds"))
    name: str = ""  # for messages only; older state files lack it


@dataclass
class State:
    screens: dict[str, Saved] = field(default_factory=dict)
    last: Start | None = None  # start of the last command applied


def state_dir() -> Path:
    # The XDG spec says to ignore relative paths
    xdg = os.environ.get("XDG_STATE_HOME", "")
    base = Path(xdg) if xdg and Path(xdg).is_absolute() else Path.home() / ".local" / "state"
    return base / "lampyris"


def parse_stat_starttime(stat: str) -> int:
    # Field 2 (comm) is in parentheses and may contain spaces and ")": split at the last one.
    # The rest starts at field 3; starttime is field 22.
    rest = stat[stat.rindex(")") + 2 :].split()
    return int(rest[22 - 3])


def process_start() -> Start:
    """Start of this process, set by the kernel at fork (not affected by Python startup)."""
    boot_id = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    ticks = parse_stat_starttime(Path("/proc/self/stat").read_text())
    return Start(boot_id, ticks)


def is_superseded(start: Start, last: Start | None) -> bool:
    """True if a command started after this one was already applied.

    flock serializes commands but does not keep their arrival order: a dim and a
    restore fired together must end as the later one says. Equal ticks (same clock
    tick) are not superseded: then the lock order decides.
    """
    return last is not None and last.boot_id == start.boot_id and last.ticks > start.ticks


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _valid_address(backend: str, address: str) -> bool:
    if backend == "ddc":
        return address.isascii() and address.isdigit()  # i2c bus number
    # A device name in /sys/class/backlight, never a path
    return address not in ("", ".", "..") and "/" not in address and "\0" not in address


def _decode(data: object) -> State:
    """State from parsed JSON; ValueError or TypeError for anything unexpected."""
    if not isinstance(data, dict) or data.get("schema") != SCHEMA:
        raise ValueError("unknown format")
    raw = data.get("screens")
    if not isinstance(raw, dict) or not all(isinstance(v, dict) for v in raw.values()):
        raise ValueError("screens is not a table of screens")
    screens = {key: Saved(**value) for key, value in raw.items()}
    for saved in screens.values():
        if saved.backend not in ("ddc", "backlight") or not isinstance(saved.address, str):
            raise ValueError("unknown screen")
        # Written by dim, but the file can be edited or damaged: restore must not stop
        # on an address it cannot use, nor write a negative value. original has no upper
        # bound: some monitors report a current value above their maximum
        if not _valid_address(saved.backend, saved.address):
            raise ValueError(f"address {saved.address!r} is not valid")
        for name in ("original", "dimmed", "maximum"):
            if not _is_int(getattr(saved, name)):
                raise ValueError(f"{name} is not an integer")
        if not (saved.maximum > 0 and 0 <= saved.dimmed <= saved.maximum and saved.original >= 0):
            raise ValueError("brightness out of range")
    last = data.get("last")
    if last is not None:
        last = Start(**last)
        if not isinstance(last.boot_id, str) or not _is_int(last.ticks):
            raise ValueError("last command start is not valid")
    return State(screens, last)


def _encode(state: State) -> dict:
    return {
        "schema": SCHEMA,
        "last": asdict(state.last) if state.last else None,
        "screens": {key: asdict(saved) for key, saved in state.screens.items()},
    }


class Store:
    def __init__(self, directory: Path | None = None) -> None:
        self.directory = directory or state_dir()
        self.path = self.directory / STATE_FILE
        self.off_path = self.directory / OFF_FILE

    def is_off(self) -> bool:
        return self.off_path.exists()

    def set_off(self, off: bool) -> None:
        """Change it inside a transaction, so that a dim never runs halfway through."""
        if off:
            self.off_path.touch()
        else:
            self.off_path.unlink(missing_ok=True)

    def load(self) -> State:
        try:
            text = self.path.read_text()
        except FileNotFoundError:
            return State()
        try:
            return _decode(json.loads(text))
        except (ValueError, TypeError) as exc:
            # Keep the damaged file for the user instead of overwriting it
            aside = self.path.with_name(f"{STATE_FILE}.bad-{datetime.now(UTC):%Y%m%dT%H%M%S}")
            self.path.replace(aside)
            log.warning("state file unreadable (%s), moved to %s", exc, aside)
            return State()

    def save(self, state: State) -> None:
        fd, tmp = tempfile.mkstemp(dir=self.directory, prefix=f".{STATE_FILE}.")
        try:
            with os.fdopen(fd, "w") as f:
                json.dump(_encode(state), f, indent=2)
                f.write("\n")
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.path)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise
        dir_fd = os.open(self.directory, os.O_RDONLY)
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)

    @contextmanager
    def transaction(self, start: Start) -> Iterator[State | None]:
        """Lock, load and yield the state; save it on exit, even after an error.

        Yields None when a later command was already applied: the caller must do
        nothing. Saving after an error keeps the originals recorded before it.
        """
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        with open(self.directory / LOCK_FILE, "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            state = self.load()
            if is_superseded(start, state.last):
                yield None
                return
            try:
                yield state
            finally:
                state.last = start
                self.save(state)
