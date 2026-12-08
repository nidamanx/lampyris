#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# Installs Lampyris for the current user, as plain readable files: the package in
# ~/.local/lib/lampyris and a short launcher in ~/.local/bin/lampyris. With --gnome,
# also the systemd user unit of the GNOME watcher, enabled and started.
set -euo pipefail

UNIT=io.github.nidamanx.Lampyris.service

usage() {
  cat <<USAGE
Usage: scripts/install.sh [-h] [--gnome | -u]

  --gnome  also install $UNIT, which dims the screens when
           GNOME is idle, and start it now and at every login
  -u       uninstall, the unit included; settings and saved state are kept

Installing again replaces the previous installation; an installed unit is updated
and restarted if it is running.
USAGE
}

gnome=0
uninstall=0
for arg in "$@"; do
  case $arg in
    -h | --help) usage; exit 0 ;;
    --gnome) gnome=1 ;;
    -u | --uninstall) uninstall=1 ;;
    *) usage >&2; exit 2 ;;
  esac
done
(( gnome && uninstall )) && { usage >&2; exit 2; }

root=$(cd "$(dirname "$0")/.." && pwd)
lib="$HOME/.local/lib/lampyris"
bin="$HOME/.local/bin/lampyris"
unit_dir="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
unit="$unit_dir/$UNIT"

user_systemctl() { systemctl --user "$@" >/dev/null 2>&1; }

if (( uninstall )); then
  if [[ -f $unit ]]; then
    user_systemctl disable --now "$UNIT" || true
    # Without a user session disable fails: remove its links by hand
    rm -f -- "$unit" "$unit_dir"/*.wants/"$UNIT"
    user_systemctl daemon-reload || true
    echo "removed $unit"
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
