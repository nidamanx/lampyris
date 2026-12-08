#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# Installs Lampyris for the current user, as plain readable files: the package in
# PREFIX/lib/lampyris and a short launcher in PREFIX/bin/lampyris.
set -euo pipefail

usage() {
  cat <<'USAGE'
Usage: scripts/install.sh [-h] [-u] [-p PREFIX]

  -p PREFIX  where to install (default: ~/.local)
  -u         uninstall; settings and saved state are kept

Installing again replaces the previous installation.
USAGE
}

prefix="$HOME/.local"
uninstall=0
while getopts ':hup:' opt; do
  case $opt in
    h) usage; exit 0 ;;
    u) uninstall=1 ;;
    p) prefix=$OPTARG ;;
    *) usage >&2; exit 2 ;;
  esac
done

[[ -n $prefix ]] || { echo "error: empty PREFIX" >&2; exit 2; }
root=$(cd "$(dirname "$0")/.." && pwd)
lib="$prefix/lib/lampyris"
bin="$prefix/bin/lampyris"

rm -rf -- "$lib"
rm -f -- "$bin"
if (( uninstall )); then
  echo "removed $bin and $lib"
  exit 0
fi

python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' \
  || { echo "error: Lampyris needs Python 3.11 or later" >&2; exit 1; }

mkdir -p "$lib" "$(dirname "$bin")"
cp -r "$root/src/lampyris" "$lib/"
find "$lib" -name __pycache__ -type d -prune -exec rm -rf {} +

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
