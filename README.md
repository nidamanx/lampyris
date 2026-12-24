# Lampyris

**English** · [Italiano](README.it.md)

[![License: AGPL v3+](https://img.shields.io/badge/License-AGPL_v3%2B-blue.svg)](LICENSE)
![Linux](https://img.shields.io/badge/Linux-DDC%2FCI_%C2%B7_backlight-informational)
[![Internet](https://img.shields.io/badge/internet-no_access-brightgreen.svg)](#features)

> *Lampyris* (Latin): the firefly. Its light softly dims and comes back:
> so does the screen, dimming when you are away and back to normal as soon as you return.

Lampyris dims the brightness of your monitors and laptop screen on Linux after a period
of inactivity, and restores it as soon as you use the computer again. A dimmer screen
uses less power and, on OLED panels, wears the pixels less; it is also a warning that the
screen is about to turn off. It works with **external monitors** (through **DDC/CI**) and
with the laptop's **built-in screen** (through the kernel backlight).

## Why

Desktop environments that dim the screen before turning it off do it through the kernel
backlight, which only the laptop's built-in screen has (GNOME's dimming, for example,
leaves external monitors as they are). External monitors change brightness only through
DDC/CI. Lampyris dims every connected screen, external and built-in, in the same way.

---

## Contents

- [Features](#features)
- [Requirements](#requirements)
- [Installation](#installation)
  - [Updating](#updating)
  - [Uninstalling](#uninstalling)
  - [Verifying](#verifying)
- [Usage](#usage)
- [GNOME](#gnome)
- [X11: XFCE, i3 and others](#x11-xfce-i3-and-others)
- [Wayland: sway, labwc, Hyprland and others](#wayland-sway-labwc-hyprland-and-others)
- [Settings](#settings)
- [Supported environments](#supported-environments)
- [Known limitations](#known-limitations)
- [License and disclaimer](#license-and-disclaimer)

---

## Features

- Hardware brightness, not a filter on the image: DDC/CI (`ddcutil`) for external
  monitors, the kernel backlight for the built-in screen.
- Two commands, `lampyris dim` and `lampyris restore`, that any program detecting
  inactivity can run.
- `lampyris off` and `lampyris on` turn dimming off and back on, in every environment.
- On GNOME it detects inactivity by itself and respects requests not to go idle: no
  dimming while a video is playing.
- On X11 desktops (XFCE, i3, Openbox and many others) `lampyris-xss-lock` detects
  inactivity through `xss-lock`; on Wayland compositors (sway, labwc, Hyprland and many
  others) `lampyris-swayidle` does it through `swayidle`.
- Two settings, changed with `lampyris config`: the brightness while dimmed (default:
  20 % of each screen's maximum) and the inactivity before dimming (default: 300
  seconds).
- The original brightness is saved to a file. The GNOME watcher, `lampyris-xss-lock`
  and `lampyris-swayidle` restore it when they stop and, after a crash or a session
  ended while dimmed, as soon as they start again. A built-in screen whose brightness
  was changed by hand while dimmed is left as it is.
- No internet access and no data collected; root is not needed.

## Requirements

- Python 3.11 or later.
- For external monitors: `ddcutil` working for your user (`ddcutil detect` lists the
  monitor) and DDC/CI enabled in the monitor's menu (some models ship with it turned
  off).
- For the built-in screen: a device in `/sys/class/backlight/` and systemd-logind, which
  allows changing its brightness without root.
- For the GNOME watcher: the Python bindings for GObject (`python3-gi` on Debian).
- For X11 desktops: `xss-lock` and `xset` (`xss-lock` and `x11-xserver-utils` on
  Debian).
- For Wayland compositors other than GNOME: `swayidle`.

## Installation

Lampyris is installed for your user only, as plain Python files you can read: root is
needed only for the system packages.

1. Find your desktop and session type:

   ```bash
   echo $XDG_CURRENT_DESKTOP $XDG_SESSION_TYPE
   ```

   For example `GNOME wayland` or `XFCE x11`.

2. Install the packages it needs, with `ddcutil` for external monitors and `curl` (to
   download a release) or `git`:

   | Desktop | Packages (Debian) | Install option |
   |---|---|---|
   | GNOME (the output contains `GNOME`) | `python3-gi` | `--gnome` |
   | any other, on X11 | `xss-lock x11-xserver-utils` | `--xss-lock` |
   | any other, on Wayland | `swayidle` | `--swayidle` |

   For example, on XFCE:

   ```bash
   sudo apt install curl ddcutil xss-lock x11-xserver-utils
   ```

   After installing `ddcutil`, restart the computer, so that the `i2c-dev` module is
   loaded and your user can access the monitors. Check with `ddcutil detect`.

3. Download Lampyris, in one of two ways.

   From a release: a tested version, with files you can verify (see Verifying). Set
   `v` to the latest version on the
   [Releases](https://github.com/nidamanx/lampyris/releases) page:

   ```bash
   v=1.1.0
   curl -fLO https://github.com/nidamanx/lampyris/releases/download/v$v/lampyris-$v.tar.gz
   curl -fLO https://github.com/nidamanx/lampyris/releases/download/v$v/SHA256SUMS
   sha256sum -c SHA256SUMS
   tar -xzf lampyris-$v.tar.gz
   cd lampyris-$v
   ```

   From git: the latest code of the main branch, which changes with every commit:

   ```bash
   git clone https://github.com/nidamanx/lampyris.git
   cd lampyris
   ```

4. Install it with the option of your desktop:

   ```bash
   scripts/install.sh --xss-lock    # or --gnome, or --swayidle
   ```

   Keep this directory: it is used to uninstall, and with git to update. The code goes
   to `~/.local/lib/lampyris/`, and `~/.local/bin/lampyris` is a short launcher that
   runs it.

5. Finish for your desktop:
   - GNOME: the service is already running; turn off GNOME's own dimming (see GNOME).
   - X11: log out and in; `lampyris-xss-lock` then starts at every login (see X11).
   - Wayland: add `lampyris-swayidle` to the compositor's startup configuration, then
     log out and in (see Wayland).

6. Check with `lampyris --version`. If the command is not found, `~/.local/bin` is not
   in your `PATH` yet: on Debian it is added at login when the directory exists, so log
   out and in once.

Without an option, `scripts/install.sh` installs only the `lampyris` command, for a
program of your own that detects inactivity (see Supported environments).

### Updating

From a release: download and extract the new version as in step 3, then in its
directory run `scripts/install.sh`. The directory of the previous version can then be
deleted.

From git: in the directory cloned at installation (clone it again if it is gone):

```bash
git pull
scripts/install.sh
```

The option is not needed: the installation is replaced, and the GNOME service,
`lampyris-xss-lock` or `lampyris-swayidle` installed before are updated; settings and
saved state are kept. The GNOME service is restarted at once; `lampyris-xss-lock` and
`lampyris-swayidle` use the new version from the next login.

### Uninstalling

1. In the directory of a release or of the clone (download it again if it is gone):

   ```bash
   scripts/install.sh -u
   ```

   It removes Lampyris, stops and removes the GNOME service, and removes
   `lampyris-xss-lock` with its autostart entry and `lampyris-swayidle`. A
   `lampyris-xss-lock` or `lampyris-swayidle` already running stops at logout.
2. With `lampyris-swayidle`, remove its line from the compositor's configuration; with
   `hypridle`, remove the Lampyris listener from `hypridle.conf`.
3. Delete the settings and the saved state:

   ```bash
   rm -rf ~/.config/lampyris ~/.local/state/lampyris
   ```

4. On GNOME, if you turned off GNOME's own dimming, turn it back on:

   ```bash
   gsettings reset org.gnome.settings-daemon.plugins.power idle-dim
   ```

5. Delete the directory of the release or of the clone, and the downloaded files.

### Verifying

Every release is built by GitHub Actions from the tagged source code, with the
`lampyris-X.Y.Z.tar.gz` file and its SHA-256 checksum in `SHA256SUMS`.

- `sha256sum -c SHA256SUMS` (step 3) checks that the download is complete and equal to
  the published file. The checksum is also in the notes of each release.
- The build provenance attestation shows that the file was built by this repository's
  Release workflow. It needs the GitHub CLI 2.49 or newer, signed in (`gh auth login`):

  ```bash
  gh attestation verify lampyris-$v.tar.gz --repo nidamanx/lampyris
  ```

## Usage

```console
$ lampyris status
intel_backlight [backlight]: 2000/4882
BenQ EX240 (bus 11) [ddc]: 80/100
settings: dim to 20 % after 300 s (5 min) of inactivity
dimming: on
$ lampyris dim
intel_backlight: 2000 -> 976
BenQ EX240 (bus 11): 80 -> 20
$ lampyris restore
intel_backlight: 976 -> 2000
BenQ EX240 (bus 11): 20 -> 80
```

- `lampyris dim` saves the current brightness of every screen and lowers it.
  Running it again changes nothing and keeps the saved values.
- `lampyris restore` brings back the saved brightness. If you changed the brightness
  of the built-in screen by hand while it was dimmed, it is left as it is; external
  monitors always get the saved brightness back.
- `lampyris off` stops dimming, whatever runs `lampyris dim`, until `lampyris on`, also
  after a restart; screens dimmed at that moment are restored at once. `lampyris dim`
  then changes nothing; `lampyris restore` still works.
- `lampyris status` shows every screen, the values of `config.toml` (or the
  defaults) and whether dimming is on; `lampyris status --json` gives the same
  information for scripts.
- `lampyris config` shows the settings and changes them (see Settings).
- `lampyris --help` and `lampyris COMMAND --help` list the options.

Exit codes: 0 done, 1 an error on at least one screen (the others are handled), 2 wrong
usage, 3 no screen found (for `status`, only when no screen is left dimmed either).

## GNOME

`lampyris watch --backend gnome` follows GNOME's inactivity: it runs `dim` after the
set time without activity and `restore` at the first activity. While an application
asks GNOME not to go idle (a video playing, for example) nothing is dimmed.

`scripts/install.sh --gnome` installs it as the systemd user service
`io.github.nidamanx.Lampyris.service` and starts it now and at every login.

Its messages: `journalctl --user -u io.github.nidamanx.Lampyris.service`.

GNOME's own dimming lowers only the built-in screen, at half of the screen blank delay.
Turn it off, so that only Lampyris dims the screens: Settings → Power → Dim Screen (the
switch is shown only when GNOME controls the screen brightness), or this command:

```bash
gsettings set org.gnome.settings-daemon.plugins.power idle-dim false
```

The `delay` setting must be shorter than the time after which GNOME turns the screen off
(Settings → Power → Automatic Screen Blank;
`gsettings get org.gnome.desktop.session idle-delay` shows it in seconds); otherwise the
watcher writes a warning in its messages.

## X11: XFCE, i3 and others

Not tested yet by the author: reports, in the issues of this repository, are welcome,
whether it works or not.

`lampyris-xss-lock` runs `xss-lock`, which follows the X screen saver: after `delay`
seconds without activity it runs `lampyris dim`, and `lampyris restore` at the first
activity. It also runs `lampyris restore` when it starts, in case the previous session
ended while dimmed.

`scripts/install.sh --xss-lock` installs it in `~/.local/bin/` and adds
`~/.config/autostart/io.github.nidamanx.Lampyris.desktop`, which starts it at every
login on desktops that follow the XDG autostart standard, such as XFCE (not on GNOME,
which has its own watcher). With a window manager that does not, such as i3, start it
from its configuration, for example `exec --no-startup-id ~/.local/bin/lampyris-xss-lock`.
Its messages go where the session writes the errors of its programs, often
`~/.xsession-errors`.

- It sets the X screen saver timeout to `delay` and turns off its blanking
  (`xset s noblank`, `xset s noexpose`): the X screen saver no longer changes the
  screen, and turning the screen off stays with DPMS (`xset dpms`) or the desktop's
  power manager. Screen lockers that count from the X screen saver, such as
  light-locker, start counting from `delay`.
- xfce4-screensaver sets the X screen saver timeout to its own delay: with it running,
  the screens are dimmed when the screensaver starts.
- xfce4-power-manager pauses the X screen saver in presentation mode and while an
  application asks it not to go idle: Lampyris does not dim then either.
- xfce4-power-manager can also lower the built-in screen by itself: turn it off, so that
  only Lampyris dims the screens (Power Manager → Display → Brightness reduction →
  Reduce after: Never, both on battery and plugged in).
- `delay` can be at most 32767 seconds here, the longest X screen saver timeout.

## Wayland: sway, labwc, Hyprland and others

Not tested yet by the author on a real desktop: reports, in the issues of this
repository, are welcome, whether it works or not.

`lampyris-swayidle` runs its own `swayidle`, which follows the compositor's inactivity
(the `ext-idle-notify` protocol): after `delay` seconds without activity it runs
`lampyris dim`, and `lampyris restore` at the first activity and when it stops. It also
runs `lampyris restore` when it starts, in case the previous session ended while dimmed.
It does not read the `swayidle` configuration file: a `swayidle` you already run, for
the screen locker or to turn the screens off, keeps working as before.

`scripts/install.sh --swayidle` installs it in `~/.local/bin/`. Start it from the
compositor's startup configuration; for sway, add to `~/.config/sway/config`:

```
exec ~/.local/bin/lampyris-swayidle
```

- While an application asks the compositor not to go idle (the Wayland idle-inhibit
  protocol; in sway also the `inhibit_idle` command) nothing is dimmed.
- With `hypridle` instead of `swayidle`, add a listener to `hypridle.conf`, with the
  full path of the launcher, and run `lampyris restore` once at login:

  ```ini
  listener {
      timeout = 300
      on-timeout = /home/user/.local/bin/lampyris dim
      on-resume = /home/user/.local/bin/lampyris restore
  }
  ```

  The timeout is then set there, not by `delay`.

## Settings

Two settings, changed with `lampyris config`:

```console
$ lampyris config --delay 120 --level 30
saved to /home/user/.config/lampyris/config.toml: dim to 30 % after 120 s (2 min) of inactivity
lampyris: restarted io.github.nidamanx.Lampyris.service for the new delay
```

Without options it shows the current values (`--json` for scripts). It writes the
optional file `~/.config/lampyris/config.toml`, which can also be edited by hand; the
command rewrites the whole file, so comments added by hand are not kept:

```toml
# Lampyris settings, rewritten by `lampyris config`
delay = 300   # seconds of inactivity before dimming (1-86400)
level = 20    # brightness while dimmed, % of each screen's maximum (1-100)
```

- `delay`: seconds of inactivity before dimming (1–86400, one day). The GNOME
  watcher, `lampyris-xss-lock` and `lampyris-swayidle` read it when they start.
  `lampyris config` restarts the GNOME service if it is running, as in the example;
  when it cannot reach it, for example from an SSH session, it prints the command to
  run. After editing the file by hand, run
  `systemctl --user restart io.github.nidamanx.Lampyris.service` on GNOME. With
  `lampyris-xss-lock` and `lampyris-swayidle`, log out and in.
- `level`: brightness while dimmed, in % of each screen's maximum (1–100). It applies
  from the next dim. A screen already darker than this level is left as it is.
- The options take precedence over the file: `--level` of `dim` and `watch`, `--delay`
  of `watch`. A wrong value in the file is reported and replaced by its default.

## Supported environments

| Environment | Inactivity detection | Tested |
|---|---|---|
| GNOME 48 on Wayland | built into Lampyris (`lampyris watch --backend gnome`) | Debian 13 |

X11 desktops with `lampyris-xss-lock` and Wayland compositors with
`lampyris-swayidle`: not tested yet (see X11 and Wayland).

In other environments, any program that runs a command after a time without activity
and another one when activity resumes can run `lampyris dim` and `lampyris restore`.
Turning the screen off stays with the desktop environment or with that program.

## Known limitations

- Tested only on GNOME 48 on Wayland, with Debian 13; `lampyris-xss-lock` and
  `lampyris-swayidle` not tested yet.
- A monitor without DDC/CI, or with DDC/CI turned off in its menu, is not dimmed:
  Lampyris changes the hardware brightness and never puts a filter on the image.
- After a change of `delay`, `lampyris-xss-lock` and `lampyris-swayidle` use it from
  the next login (see Settings).
- `ddcutil` may write lines such as `Device /dev/i2c-21 lacks R/W permissions` in the
  journal for buses that are not monitors: they are harmless.

## License and disclaimer

Copyright (C) 2026 Nicola Davide Mannarelli ([@nidamanx](https://github.com/nidamanx))

This program is free software: you can redistribute it and/or modify it under the terms
of the **GNU Affero General Public License** as published by the Free Software
Foundation, either version 3 of the License, or (at your option) any later version
(`SPDX-License-Identifier: AGPL-3.0-or-later`). See the [LICENSE](LICENSE) file.

**Credit.** If you use this program, or parts of its code, in your work or in another
project, please credit *Lampyris* by Nicola Davide Mannarelli and link to this
repository. The **Cite this repository** button on GitHub, generated from
[CITATION.cff](CITATION.cff), gives a ready-made citation.

**Disclaimer.** This software is provided "as is", without warranty of any kind, express
or implied. In no event shall the author be liable for any claim, damages or other
liability arising from the use or misuse of this software.
