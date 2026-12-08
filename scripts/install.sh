#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# Installs Lampyris for the current user, as plain readable files: the package in
# ~/.local/lib/lampyris and a short launcher in ~/.local/bin/lampyris. With --gnome,
# also the systemd user unit of the GNOME watcher, enabled and started; with --xss-lock,
# the X11 adapter and its autostart entry; with --swayidle, the Wayland adapter.
set -euo pipefail

UNIT=io.github.nidamanx.Lampyris.service
DESKTOP=io.github.nidamanx.Lampyris.desktop

usage() {
  cat <<USAGE
Usage: scripts/install.sh [-h] [--gnome | --xss-lock | --swayidle | -u]

  --gnome     also install $UNIT, which dims the screens when
              GNOME is idle, and start it now and at every login
  --xss-lock  also install lampyris-xss-lock, which dims the screens when an X11
              session is idle (XFCE, i3 and many others), started at every login
  --swayidle  also install lampyris-swayidle, which dims the screens when a
              Wayland session is idle (sway, labwc, Hyprland and many others),
              started from the compositor's configuration
  -u          uninstall, unit and autostart entry included; settings and saved
              state are kept

Installing again replaces the previous installation; an installed unit is updated
and restarted if it is running, an installed lampyris-xss-lock or
lampyris-swayidle is updated.
USAGE
}

gnome=0
xss=0
sway=0
uninstall=0
for arg in "$@"; do
  case $arg in
    -h | --help) usage; exit 0 ;;
    --gnome) gnome=1 ;;
    --xss-lock) xss=1 ;;
    --swayidle) sway=1 ;;
    -u | --uninstall) uninstall=1 ;;
    *) usage >&2; exit 2 ;;
  esac
done
(( gnome + xss + sway + uninstall > 1 )) && { usage >&2; exit 2; }

root=$(cd "$(dirname "$0")/.." && pwd)
lib="$HOME/.local/lib/lampyris"
bin="$HOME/.local/bin/lampyris"
unit_dir="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
unit="$unit_dir/$UNIT"
xss_bin="$HOME/.local/bin/lampyris-xss-lock"
sway_bin="$HOME/.local/bin/lampyris-swayidle"
autostart="${XDG_CONFIG_HOME:-$HOME/.config}/autostart/$DESKTOP"

user_systemctl() { systemctl --user "$@" >/dev/null 2>&1; }

if (( uninstall )); then
  if [[ -f $unit ]]; then
    user_systemctl disable --now "$UNIT" || true
    # Without a user session disable fails: remove its links by hand
    rm -f -- "$unit" "$unit_dir"/*.wants/"$UNIT"
    user_systemctl daemon-reload || true
    echo "removed $unit"
  fi
  if [[ -f $autostart || -f $xss_bin ]]; then
    rm -f -- "$autostart" "$xss_bin"
    echo "removed $xss_bin and $autostart; a running one stops at logout"
  fi
  if [[ -f $sway_bin ]]; then
    rm -f -- "$sway_bin"
    echo "removed $sway_bin; remove it from the compositor's configuration too"
  fi
  rm -rf -- "$lib" "$lib.new" "$lib.old"
  rm -f -- "$bin"
  echo "removed $bin and $lib"
  exit 0
fi

python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' \
  || { echo "error: Lampyris needs Python 3.11 or later" >&2; exit 1; }

rm -rf -- "$lib.new" "$lib.old"
mkdir -p "$lib.new" "$(dirname "$bin")"
cp -r "$root/src/lampyris" "$lib.new/"
find "$lib.new" -name __pycache__ -type d -prune -exec rm -rf {} +
# Swapped in with two renames: a dim or restore that a running watcher starts during a
# reinstall finds the old or the new package, never a half-copied one
if [[ -d $lib ]]; then
  mv -- "$lib" "$lib.old"
fi
mv -- "$lib.new" "$lib"
rm -rf -- "$lib.old"

# repr() quotes the path safely for Python, whatever characters it holds
lib_literal=$(python3 -c 'import sys; print(repr(sys.argv[1]))' "$lib")
cat >"$bin" <<EOF
#!/usr/bin/env python3
# Lampyris launcher, written by scripts/install.sh: runs the package in $lib
import sys

sys.path.insert(0, $lib_literal)
from lampyris.cli import main

sys.exit(main())
EOF
chmod 755 "$bin"
echo "installed $bin"

if (( xss )) || [[ -f $xss_bin ]]; then
  install -m 755 "$root/contrib/xss-lock/lampyris-xss-lock" "$xss_bin"
  echo "installed $xss_bin"
fi
# An autostart entry removed by the user is not brought back by an update
if (( xss )) || [[ -f $autostart ]]; then
  mkdir -p "$(dirname "$autostart")"
  # Exec gets the full path, quoted and escaped as the Desktop Entry spec requires
  python3 - "$root/contrib/xss-lock/$DESKTOP" "$autostart" "$xss_bin" <<'PY'
import re
import sys
from pathlib import Path

source, target, program = sys.argv[1:]
quoted = '"' + re.sub(r'(["`$\\])', r"\\\1", program) + '"'
value = quoted.replace("\\", "\\\\").replace("%", "%%")
lines = [
    f"Exec={value}" if line.startswith("Exec=") else line
    for line in Path(source).read_text().splitlines()
]
Path(target).write_text("\n".join(lines) + "\n")
PY
  echo "installed $autostart"
  if (( xss )); then
    command -v xss-lock >/dev/null \
      || echo "warning: lampyris-xss-lock needs xss-lock (Debian, Ubuntu: sudo apt install xss-lock)" >&2
    echo "lampyris-xss-lock starts at the next login; to start it now: lampyris-xss-lock &"
  fi
fi

if (( sway )) || [[ -f $sway_bin ]]; then
  install -m 755 "$root/contrib/swayidle/lampyris-swayidle" "$sway_bin"
  echo "installed $sway_bin"
  if (( sway )); then
    command -v swayidle >/dev/null \
      || echo "warning: lampyris-swayidle needs swayidle (Debian, Ubuntu: sudo apt install swayidle)" >&2
    echo "start it from the compositor's configuration, for example for sway:"
    echo "  exec $sway_bin"
  fi
fi

(( gnome )) || [[ -f $unit ]] || exit 0

if (( gnome )) && ! python3 -c 'import gi' 2>/dev/null; then
  echo "warning: the GNOME watcher needs python3-gi (Debian, Ubuntu: sudo apt install python3-gi)" >&2
fi
mkdir -p "$unit_dir"
install -m 644 "$root/contrib/systemd/$UNIT" "$unit"
echo "installed $unit"
if ! user_systemctl daemon-reload; then
  echo "warning: no systemd user session here; from the desktop session run:" >&2
  if (( gnome )); then
    echo "  systemctl --user daemon-reload && systemctl --user enable --now $UNIT" >&2
    exit 1
  fi
  # Only the update of an installed unit is pending: never enable what the user disabled
  echo "  systemctl --user daemon-reload && systemctl --user try-restart $UNIT" >&2
  exit 0
fi
status=0
if user_systemctl is-active "$UNIT"; then
  if user_systemctl restart "$UNIT"; then
    echo "restarted $UNIT"
  else
    echo "warning: could not restart $UNIT: systemctl --user status $UNIT" >&2
    status=1
  fi
fi
if (( gnome )); then
  if user_systemctl enable --now "$UNIT"; then
    echo "enabled $UNIT: it runs now and at every login"
  else
    echo "warning: could not enable $UNIT: systemctl --user status $UNIT" >&2
    status=1
  fi
fi
exit "$status"
