# Changelog

All notable changes to Lampyris are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Fixed

- A corrupted brightness reading from a monitor could leave it dimmed after
  `restore`, or be saved as the original brightness by `dim`: a value is now trusted
  only when read twice.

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
