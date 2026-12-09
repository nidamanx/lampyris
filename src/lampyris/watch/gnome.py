# SPDX-License-Identifier: AGPL-3.0-or-later
"""GNOME watcher: Mutter's idle monitor drives `lampyris dim` and `lampyris restore`.

Needs python3-gi, imported only by run(). The decisions live in Watcher, which knows
nothing about D-Bus. Every dim and restore runs as a child process: the loop never
waits for ddcutil, and the start time of each child keeps the events in order.
"""

import logging
import os
import signal
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Protocol

import lampyris
from lampyris.config import format_delay

log = logging.getLogger(__name__)

BUS_NAME = "org.gnome.Mutter.IdleMonitor"
OBJECT_PATH = "/org/gnome/Mutter/IdleMonitor/Core"
INTERFACE = "org.gnome.Mutter.IdleMonitor"
SESSION_SCHEMA = "org.gnome.desktop.session"
SERVICE = "io.github.nidamanx.Lampyris.service"  # contrib/systemd, installed by --gnome
STOP_TIMEOUT = 60  # seconds; restore retries a sleeping monitor for about 6 s
RESTART_TIMEOUT = STOP_TIMEOUT + 30  # the old watcher may wait STOP_TIMEOUT for restore

WatchDone = Callable[[int | None, str | None], None]


class GiMissing(Exception):
    pass


class IdleMonitor(Protocol):
    def add_idle_watch(self, milliseconds: int, done: WatchDone) -> None: ...
    def add_active_watch(self, done: WatchDone) -> None: ...


def self_command(*args: str) -> tuple[list[str], dict[str, str]]:
    """Command and extra environment that run this same lampyris.

    Works from a source tree and from an installed copy: the directory that holds the
    package goes first on PYTHONPATH.
    """
    root = str(Path(lampyris.__file__).parent.parent)
    path = os.pathsep.join(p for p in (root, os.environ.get("PYTHONPATH")) if p)
    return [sys.executable, "-m", "lampyris", *args], {"PYTHONPATH": path}


def restart_service() -> bool | None:
    """Restart the watcher's unit if it is running, so that it reads the settings again.

    True: restarted; False: running, but the restart failed; None: not running, or no
    systemctl or user manager to ask (for example over SSH).
    """

    def systemctl(*args: str, timeout: int) -> bool:
        try:
            done = subprocess.run(
                ["systemctl", "--user", *args, SERVICE],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=timeout,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            return False
        return done.returncode == 0

    if not systemctl("--quiet", "is-active", timeout=10):
        return None
    # Manual restarts count against StartLimitBurst: a few changes in a row would leave
    # the unit failed and the screens never dimmed
    systemctl("reset-failed", timeout=10)
    return systemctl("restart", timeout=RESTART_TIMEOUT)


def blank_warning(delay: int, idle_delay: int) -> str | None:
    if idle_delay and delay >= idle_delay:
        return (
            f"the dim after {format_delay(delay)} comes too late: GNOME blanks the screens "
            f"after {format_delay(idle_delay)} (idle-delay); use a shorter --delay or delay "
            "in the settings file"
        )
    return None


class Watcher:
    """Turns idle monitor events into dim and restore commands."""

    def __init__(
        self,
        monitor: IdleMonitor,
        spawn: Callable[[list[str]], None],
        stop: Callable[[int], None],
        delay: int,
        level: int | None,
    ) -> None:
        self.monitor = monitor
        self.spawn = spawn
        self.stop = stop
        self.delay = delay
        self.level = level  # None: every dim reads the settings file
        self.idle_id: int | None = None
        self.active_id: int | None = None
        self.dimmed = False  # a dim ran and no activity was seen since

    def start(self) -> None:
        # Brightness left dimmed by a crash or a killed session comes back first
        self.spawn(["restore"])

    def appeared(self) -> None:
        def done(watch_id: int | None, error: str | None) -> None:
            if watch_id is None:
                log.error("cannot add the idle watch: %s", error)
                self.stop(1)
                return
            self.idle_id = watch_id
            log.info("dimming after %s of inactivity", format_delay(self.delay))

        self.monitor.add_idle_watch(self.delay * 1000, done)

    def vanished(self) -> None:
        # Activity can no longer be seen: leave, which restores the brightness;
        # systemd starts the watcher again (Restart=on-failure)
        log.error("%s left the session bus, exiting", BUS_NAME)
        self.stop(1)

    def fired(self, watch_id: int) -> None:
        if watch_id == self.idle_id:
            self._idle()
        elif watch_id == self.active_id:
            self.active_id = None
            self._restore()

    def _idle(self) -> None:
        self.spawn(["dim"] if self.level is None else ["dim", "--level", str(self.level)])
        if self.dimmed:
            return  # the active watch is already requested
        self.dimmed = True

        def done(watch_id: int | None, error: str | None) -> None:
            if watch_id is None:
                log.error("cannot add the activity watch, restoring now: %s", error)
                self._restore()
                return
            self.active_id = watch_id

        self.monitor.add_active_watch(done)

    def _restore(self) -> None:
        self.dimmed = False
        self.spawn(["restore"])


def idle_delay(gio) -> int:
    """GNOME's blank delay in seconds; 0 when unknown (reading a missing key aborts)."""
    source = gio.SettingsSchemaSource.get_default()
    schema = source.lookup(SESSION_SCHEMA, True) if source is not None else None
    if schema is None or not schema.has_key("idle-delay"):
        return 0
    return int(gio.Settings.new(SESSION_SCHEMA).get_value("idle-delay").unpack())


def run(delay: int, level: int | None) -> int:
    try:
        import gi

        gi.require_version("Gio", "2.0")
        gi.require_version("GLib", "2.0")
        from gi.repository import Gio, GLib
    except (ImportError, ValueError) as exc:
        raise GiMissing(
            "the GNOME watcher needs python3-gi (Debian, Ubuntu: sudo apt install python3-gi)"
        ) from exc

    loop = GLib.MainLoop()
    status = 0

    def spawn(args: list[str]) -> None:
        argv, env = self_command(*args)
        launcher = Gio.SubprocessLauncher.new(Gio.SubprocessFlags.NONE)
        for name, value in env.items():
            launcher.setenv(name, value, True)
        try:
            child = launcher.spawnv(argv)
        except GLib.Error as exc:
            log.error("cannot run %s: %s", args[0], exc.message)
            return
        child.wait_async(None, finished, args[0])

    def finished(child, result, name: str) -> None:
        try:
            child.wait_finish(result)
        except GLib.Error as exc:
            log.error("%s: %s", name, exc.message)
            return
        if child.get_if_signaled():
            log.warning("%s killed by signal %d", name, child.get_term_sig())
        elif child.get_exit_status() != 0:
            log.warning("%s exited with status %d", name, child.get_exit_status())

    def stop(code: int) -> None:
        nonlocal status
        status = status or code
        loop.quit()

    class Mutter:
        connection = None

        def add_idle_watch(self, milliseconds: int, done: WatchDone) -> None:
            self._call("AddIdleWatch", GLib.Variant("(t)", (milliseconds,)), done)

        def add_active_watch(self, done: WatchDone) -> None:
            self._call("AddUserActiveWatch", None, done)

        def _call(self, method: str, params, done: WatchDone) -> None:
            def reply(connection, result, *_user_data) -> None:
                try:
                    (watch_id,) = connection.call_finish(result).unpack()
                except GLib.Error as exc:
                    done(None, exc.message)
                    return
                done(watch_id, None)

            self.connection.call(
                BUS_NAME,
                OBJECT_PATH,
                INTERFACE,
                method,
                params,
                GLib.VariantType("(u)"),
                Gio.DBusCallFlags.NONE,
                -1,
                None,
                reply,
            )

    mutter = Mutter()
    watcher = Watcher(mutter, spawn, stop, delay, level)

    def on_signal(_connection, _sender, _path, _interface, _signal, params, *_user_data) -> None:
        watcher.fired(params.unpack()[0])

    def appeared(connection, _name, owner: str) -> None:
        mutter.connection = connection
        connection.signal_subscribe(
            owner,
            INTERFACE,
            "WatchFired",
            OBJECT_PATH,
            None,
            Gio.DBusSignalFlags.NONE,
            on_signal,
        )
        watcher.appeared()

    def vanished(_connection, _name) -> None:
        # Also called at start while Mutter is not there yet: then keep waiting
        if mutter.connection is not None:
            watcher.vanished()

    def on_stop_signal() -> bool:
        stop(0)
        return GLib.SOURCE_REMOVE

    warning = blank_warning(delay, idle_delay(Gio))
    if warning:
        log.warning(warning)
    watcher.start()
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, on_stop_signal)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGINT, on_stop_signal)
    Gio.bus_watch_name(
        Gio.BusType.SESSION, BUS_NAME, Gio.BusNameWatcherFlags.NONE, appeared, vanished
    )
    loop.run()

    # Leaving (logout, stop, failure): give the brightness back and wait for it
    argv, env = self_command("restore")
    try:
        subprocess.run(argv, env=os.environ | env, timeout=STOP_TIMEOUT, check=False)
    except subprocess.TimeoutExpired:
        log.error("restore did not finish within %d s", STOP_TIMEOUT)
    return status
