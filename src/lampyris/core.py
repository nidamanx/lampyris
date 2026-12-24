# SPDX-License-Identifier: AGPL-3.0-or-later
"""dim, restore, off, on and status over every screen: external monitors and panels."""

import logging
import math
import time
from dataclasses import dataclass, field

from lampyris import backlight, ddc
from lampyris.backlight import BacklightError
from lampyris.ddc import DdcError, DdcMissing
from lampyris.state import Saved, Start, State, Store

log = logging.getLogger(__name__)

MIN_PERCENT = 1  # never below 1 % of the maximum, never 0
RETRY_PAUSES = (2, 4)  # seconds between restore attempts: a monitor waking from DPMS
# does not answer DDC at once
STABLE_READS = 3  # DDC reads tried before dim gives up on getting two equal ones
SETTLE_TIMEOUT = 30  # seconds restore waits for a waking monitor to report the dimmed value
SETTLE_PAUSE = 1  # seconds between those reads
VERIFY_PAUSE = 2  # seconds before restore reads a monitor again after writing

ScreenError = (DdcError, BacklightError)


class NoScreens(Exception):
    pass


@dataclass(frozen=True)
class Screen:
    key: str
    backend: str  # "ddc" or "backlight"
    address: str  # i2c bus number or backlight device name
    name: str

    def read(self) -> tuple[int, int]:
        if self.backend == "ddc":
            return ddc.get_brightness(int(self.address))
        return backlight.get_brightness(self.address)

    def write(self, value: int) -> None:
        if self.backend == "ddc":
            ddc.set_brightness(int(self.address), value)
        else:
            backlight.set_brightness(self.address, value)


@dataclass
class Report:
    lines: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    superseded: bool = False


def _ddc_screen(display: ddc.Display) -> Screen:
    name = display.model or display.connector or "monitor"
    return Screen(display.key, "ddc", str(display.bus), f"{name} (bus {display.bus})")


def discover(report: Report, *, note_missing_ddcutil: bool = False) -> list[Screen]:
    """Every built-in panel and every external monitor that speaks DDC/CI."""
    screens = [Screen(d.key, "backlight", d.name, d.name) for d in backlight.devices()]
    try:
        screens += [_ddc_screen(d) for d in ddc.detect() if d.valid]
    except DdcMissing:
        if not screens:
            raise NoScreens("no backlight device, and ddcutil is not installed") from None
        if note_missing_ddcutil:
            report.lines.append("ddcutil is not installed: external monitors are not handled")
    except DdcError as exc:
        report.errors.append(str(exc))
    if not screens and not report.errors:
        raise NoScreens("no backlight device and no monitor with DDC/CI")
    return screens


def dimmed_value(maximum: int, level: int) -> int:
    """Brightness while dimmed: level % of the maximum, never below 1 % of it."""
    minimum = max(1, math.ceil(maximum * MIN_PERCENT / 100))
    return max(round(maximum * level / 100), minimum)


def dim(store: Store, start: Start, level: int) -> Report:
    report = Report()
    with store.transaction(start) as state:
        if state is None:
            report.superseded = True
            return report
        if store.is_off():
            report.lines.append("lampyris is off: nothing dimmed")
            return report
        for screen in discover(report):
            _dim_one(screen, state, level, report)
    return report


def _read_stable(screen: Screen) -> tuple[int, int]:
    """Two equal reads in a row: a single DDC reply can be corrupted and still look valid.

    The value read here becomes the saved original, so a wrong one would be lost for good.
    """
    if screen.backend != "ddc":
        return screen.read()
    previous = screen.read()
    for _ in range(STABLE_READS - 1):
        current = screen.read()
        if current == previous:
            return current
        previous = current
    raise DdcError(f"{screen.name}: brightness readings do not agree, not dimmed")


def _dim_one(screen: Screen, state: State, level: int, report: Report) -> None:
    try:
        current, maximum = _read_stable(screen)
    except ScreenError as exc:
        report.errors.append(str(exc))
        return
    saved = state.screens.get(screen.key)
    if saved is not None and current == saved.dimmed:
        saved.address = screen.address  # the bus may have changed since
        saved.name = screen.name
        report.lines.append(f"{screen.name}: already dimmed to {current}")
        return
    # No state, or a stale one (brightness changed by hand, crash): start afresh
    state.screens.pop(screen.key, None)
    target = dimmed_value(maximum, level)
    if target >= current:
        # Dimming never raises a screen the user keeps darker
        report.lines.append(f"{screen.name}: {current} is not above the dim level {target}")
        return
    # Saved before writing: if the write half succeeds, restore still knows the original
    state.screens[screen.key] = Saved(
        screen.backend, screen.address, current, target, maximum, name=screen.name
    )
    try:
        screen.write(target)
    except ScreenError as exc:
        report.errors.append(str(exc))
        return
    report.lines.append(f"{screen.name}: {current} -> {target}")


def restore(store: Store, start: Start) -> Report:
    report = Report()
    with store.transaction(start) as state:
        if state is None:
            report.superseded = True
            return report
        _restore_all(state, report)
    return report


def turn_off(store: Store, start: Start) -> Report:
    """No dimming until turn_on; dimmed screens are restored at once."""
    report = Report()
    with store.transaction(start) as state:
        if state is None:
            report.superseded = True
            return report
        if store.is_off():
            report.lines.append("lampyris is already off")
        else:
            store.set_off(True)
            report.lines.append("lampyris is off: no dimming until lampyris on")
        _restore_all(state, report)
    return report


def turn_on(store: Store, start: Start) -> Report:
    report = Report()
    with store.transaction(start) as state:
        if state is None:
            report.superseded = True
            return report
        if store.is_off():
            store.set_off(False)
            report.lines.append("lampyris is on: screens are dimmed again when idle")
        else:
            report.lines.append("lampyris is already on")
    return report


def _restore_all(state: State, report: Report) -> None:
    for key, saved in list(state.screens.items()):
        if _restore_one(key, saved, report):
            del state.screens[key]


def _saved_screen(key: str, saved: Saved) -> Screen:
    if saved.backend == "ddc":
        return Screen(key, "ddc", saved.address, saved.name or f"monitor (bus {saved.address})")
    return Screen(key, "backlight", saved.address, saved.name or saved.address)


def _relocate(screen: Screen) -> Screen:
    """Find a monitor whose bus number changed (other port, reboot) by its identity."""
    try:
        for display in ddc.detect():
            if display.key == screen.key and display.valid:
                return _ddc_screen(display)
    except DdcError:
        pass
    return screen


def _restore_one(key: str, saved: Saved, report: Report) -> bool:
    """Restore one screen; True when its state can be dropped."""
    screen = _saved_screen(key, saved)
    if saved.backend == "ddc":
        return _restore_monitor(screen, saved, report)
    try:
        current, _ = screen.read()
    except ScreenError:
        current = None
    if current == saved.original:
        report.lines.append(f"{screen.name}: already at {current}")
        return True
    if current is not None and current != saved.dimmed:
        report.lines.append(
            f"{screen.name}: changed by hand to {current}, not restored to {saved.original}"
        )
        return True
    try:
        screen.write(saved.original)
    except ScreenError as exc:
        report.errors.append(f"{exc} (kept to retry at the next restore)")
        return False
    report.lines.append(f"{screen.name}: {saved.dimmed} -> {saved.original}")
    return True


def _settled(screen: Screen, saved: Saved) -> int | None:
    """Wait until a monitor reports the dimmed value again; the value last read.

    A monitor waking from sleep can report other values for seconds (30, then 50, for
    about 9 s on a BenQ) and then load its own last value again: a write made before
    that is lost. A monitor that never reports the dimmed value is written after
    SETTLE_TIMEOUT anyway.
    """
    deadline = time.monotonic() + SETTLE_TIMEOUT
    while True:
        try:
            current, _ = screen.read()
        except ScreenError:
            current = None
        if current == saved.dimmed or time.monotonic() >= deadline:
            return current
        time.sleep(SETTLE_PAUSE)


def _write_monitor(screen: Screen, saved: Saved, report: Report) -> Screen | None:
    """Write the original, with retries; the screen as last found, None on failure."""
    for attempt in range(len(RETRY_PAUSES) + 1):
        try:
            screen.write(saved.original)
        except ScreenError as exc:
            if attempt == len(RETRY_PAUSES):
                report.errors.append(f"{exc} (kept to retry at the next restore)")
                return None
            if attempt == 0:
                screen = _relocate(screen)
                saved.address, saved.name = screen.address, screen.name
            time.sleep(RETRY_PAUSES[attempt])
            continue
        return screen
    return None


def _restore_monitor(screen: Screen, saved: Saved, report: Report) -> bool:
    """Always write the original back, once the monitor is settled, and check it.

    What a monitor reports cannot tell a change by hand: a waking monitor reports
    transient values. The value read is only reported.
    """
    before = _settled(screen, saved)
    for _ in range(2):  # a second write if the first one was lost
        written = _write_monitor(screen, saved, report)
        if written is None:
            return False
        screen = written
        time.sleep(VERIFY_PAUSE)
        try:
            current, _ = screen.read()
        except ScreenError:
            current = None
        if current == saved.original:
            break
    else:
        found = "cannot be read" if current is None else f"reports {current}"
        report.errors.append(
            f"{screen.name}: {found} after writing {saved.original} "
            "(kept to retry at the next restore)"
        )
        return False
    shown = saved.dimmed if before is None else before  # read failed: waking from DPMS
    report.lines.append(f"{screen.name}: {shown} -> {saved.original}")
    return True


@dataclass
class ScreenStatus:
    key: str
    backend: str
    address: str
    name: str
    current: int | None
    maximum: int | None
    saved: int | None
    dimmed: bool
    error: str | None


def status(store: Store) -> tuple[list[ScreenStatus], Report]:
    report = Report()
    state = store.load()
    try:
        found = discover(report, note_missing_ddcutil=True)
    except NoScreens as exc:
        if not state.screens:
            raise
        report.lines.append(str(exc))  # nothing found now: the dimmed screens still show
        found = []
    keys = {screen.key for screen in found}
    # Dimmed screens not seen now (monitor off or unplugged) are still listed
    screens = found + [_saved_screen(k, s) for k, s in state.screens.items() if k not in keys]
    result = []
    for screen in screens:
        saved = state.screens.get(screen.key)
        current = maximum = error = None
        try:
            current, maximum = screen.read()
        except ScreenError as exc:
            error = str(exc)
            report.errors.append(error)
        result.append(
            ScreenStatus(
                screen.key,
                screen.backend,
                screen.address,
                screen.name,
                current,
                maximum,
                saved.original if saved else None,
                saved is not None,
                error,
            )
        )
    return result, report
