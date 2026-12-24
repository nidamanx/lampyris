# Changelog

All notable changes to Lampyris are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [1.1.1] - 2026-12-24

### Fixed

- A monitor waking up from sleep could stay dimmed: for some seconds it can report
  another brightness and then load its own last one again, losing what was written.
  `restore` now waits until the monitor reports the dimmed brightness (up to 30
  seconds), always sets it back to the saved brightness and checks that it stays.
- `dim` saves a monitor's brightness only when two readings in a row agree, so that a
  corrupted reading is not kept as the original.

## [1.1.0] - 2026-12-09

### Changed

- `lampyris config` restarts the running GNOME service when `delay` changes.

## [1.0.0] - 2026-12-08

### Added

- `lampyris dim` and `lampyris restore`: lower the brightness of every screen and bring
  it back, external monitors through DDC/CI and the built-in screen through the kernel
  backlight.
- `lampyris off` and `lampyris on`, `lampyris status` (also `--json`), and
  `lampyris config` for the `delay` and `level` settings.
- A watcher for GNOME (`lampyris watch --backend gnome`), installed as a systemd user
  service by `scripts/install.sh --gnome`.
- `lampyris-xss-lock` for X11 desktops and `lampyris-swayidle` for Wayland compositors,
  installed by `scripts/install.sh --xss-lock` and `--swayidle`.
