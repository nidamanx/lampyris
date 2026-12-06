# Lampyris

**English** · [Italiano](README.it.md)

[![License: AGPL v3+](https://img.shields.io/badge/License-AGPL_v3%2B-blue.svg)](LICENSE)
![Linux](https://img.shields.io/badge/Linux-DDC%2FCI_%C2%B7_backlight-informational)

> *Lampyris* (Latin): the firefly. Its light softly dims and comes back:
> so does the screen, dimming when you are away and back to normal as soon as you return.

Lampyris dims your screens after a period of inactivity, as a warning before the screen
turns off, and restores the previous brightness as soon as you use the computer again.
It works with **external monitors** (through **DDC/CI**) and with the laptop's
**built-in screen** (through the kernel backlight).

## Why

Desktop environments dim only the laptop's screen, which has a backlight controlled by
the kernel, and not all of them do it. External monitors have no such backlight: their
brightness can only be changed through DDC/CI, so the "dim before blank" step does
nothing on them. Lampyris handles every connected screen the same way, in any desktop
environment or window manager.

## Features

- Hardware brightness, not a filter on the image: DDC/CI (`ddcutil`) for external
  monitors, the kernel backlight for the built-in screen.
- Simple commands, the same in every desktop environment: `lampyris dim` and
  `lampyris restore`.
- Works with the programs that detect inactivity, such as `xidlehook`, `xss-lock`,
  `swayidle`, `hypridle` and many others.
- On GNOME it works on its own and respects requests not to go idle: no dimming while
  you watch a video.
- Two settings: how much to dim (default: to 50 % of the current brightness) and after
  how long without activity (default: 5 minutes). Set a delay shorter than the time
  after which the screen turns off.
- The original brightness is saved and restored even after an unexpected interruption.
- No internet access and no data collected; root is not needed.

## Requirements

- For external monitors: `ddcutil` working for your user (`ddcutil detect` lists the
  monitor) and DDC/CI enabled in the monitor's menu (some models ship with it turned
  off).
- For the built-in screen: a device in `/sys/class/backlight/` and systemd-logind, which
  allows changing its brightness without root.
- Python 3.11 or later.

## Supported environments

Except on GNOME, where it has built-in inactivity detection, Lampyris does not detect
inactivity by itself: it is started by a program that does. Turning the screen off stays
with the desktop environment or with that program.

| Environment | Inactivity detection |
|---|---|
| GNOME (Wayland and X11) | built into Lampyris |
| XFCE and other X11 window managers (i3, Openbox and many others) | `xidlehook` or `xss-lock` |
| wlroots compositors (sway, labwc, river and many others) | `swayidle` |
| Hyprland | `hypridle` |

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
