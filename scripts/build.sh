#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# Builds Lampyris as one executable file with the standard zipapp module.
set -euo pipefail

usage() {
  cat <<'USAGE'
Usage: scripts/build.sh [-h] [-o OUTPUT]

  -o OUTPUT  file to write (default: dist/lampyris)

The result runs with any python3 >= 3.11 on PATH and needs nothing else.
USAGE
}

root=$(cd "$(dirname "$0")/.." && pwd)
output="$root/dist/lampyris"
while getopts ':ho:' opt; do
  case $opt in
    h) usage; exit 0 ;;
    o) output=$OPTARG ;;
    *) usage >&2; exit 2 ;;
  esac
done

stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
cp -r "$root/src/lampyris" "$stage/"
find "$stage" -name __pycache__ -type d -prune -exec rm -rf {} +
# zipapp's generated __main__.py drops main()'s return value: use ours, which exits with it
cp "$root/src/lampyris/__main__.py" "$stage/__main__.py"

mkdir -p "$(dirname "$output")"
python3 -m zipapp "$stage" -p '/usr/bin/env python3' -c -o "$output"
echo "built $output"
