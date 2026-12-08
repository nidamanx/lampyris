# Security Policy

## Supported versions

Only the latest release receives fixes.

| Version | Supported |
| ------- | --------- |
| latest  | yes       |
| older   | no        |

## Reporting a vulnerability

Please **do not open a public issue** for security problems.

Use GitHub's private reporting instead: open the **Security** tab of this
repository and click **Report a vulnerability**. You will get a private
channel with the maintainer.

Useful details to include:

- version (`lampyris --version`) and how you installed it;
- distribution, desktop or window manager, `ddcutil --version`;
- steps to reproduce;
- the impact you expect.

## What is in scope

- Anything that lets another local user or process change screen brightness
  through Lampyris, or makes Lampyris run commands it was not configured to
  run.
- State or configuration files created by Lampyris that other users can read
  or write, and files written outside the user's own directories.
- Any request for elevated privileges (Lampyris runs as the desktop user).
- Release integrity: a release whose checksum or build provenance attestation
  does not match what the README says.

## What is out of scope

- Access to the i2c devices and to the backlight granted by the distribution
  (udev rules, `i2c` group, systemd-logind).
- Bugs in `ddcutil`, in systemd-logind, in the idle daemons, in the desktop
  or in the monitor's firmware.
- Unofficial builds and packages.

## Disclosure

This is a personal project maintained on a best-effort basis. Reports are
acknowledged as soon as reasonably possible and fixes are released before any
public disclosure.
