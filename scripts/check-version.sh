#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# Fails if a file disagrees with __version__ in src/lampyris/__init__.py.
# The download example of both READMEs (v=X.Y.Z) must name it too.
# Before the first release CHANGELOG.md has no released section and CITATION.cff no
# version: those checks start with the first release.
set -euo pipefail

usage() {
  cat <<'USAGE'
Usage: scripts/check-version.sh [-h] [--release]

  --release  also require a released section "## [version] - YYYY-MM-DD" in
             CHANGELOG.md and the same version and date in CITATION.cff

Checks that __version__ is X.Y.Z, that README.md and README.it.md download it
(v=X.Y.Z) and, when present, the latest released section of CHANGELOG.md, version
and date-released in CITATION.cff.
USAGE
}

release=0
for arg in "$@"; do
  case $arg in
    -h | --help) usage; exit 0 ;;
    --release) release=1 ;;
    *) usage >&2; exit 2 ;;
  esac
done
cd "$(dirname "$0")/.."
for file in src/lampyris/__init__.py README.md README.it.md CHANGELOG.md CITATION.cff; do
  [[ -f $file ]] || { echo "::error file=$file::missing"; exit 1; }
done

src=src/lampyris/__init__.py
ver=$(sed -n 's/^__version__ = "\(.*\)"$/\1/p' "$src")
echo "version=$ver"
[[ -n $ver ]] || { echo "::error file=$src::__version__ not found"; exit 1; }
# Semantic Versioning X.Y.Z only: the version becomes the tag and the release title
[[ $ver =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo "::error file=$src::__version__ '$ver' is not X.Y.Z"; exit 1; }

fail=0
expect() {  # file, what, found, wanted
  if [[ $3 != "$4" ]]; then
    echo "::error file=$1::$2 is '$3', expected '$4'"
    fail=1
  fi
}

for readme in README.md README.it.md; do
  shown=$(sed -n 's/^ *v=\([^ ]*\)$/\1/p' "$readme" | head -n 1)
  expect "$readme" "download version (v=)" "$shown" "$ver"
done

released=$(grep -m1 -E '^## \[[0-9]' CHANGELOG.md || true)
date=""
if [[ -n $released ]]; then
  date=$(sed -n 's/^## \[[^]]*\] - \([0-9]\{4\}-[0-9]\{2\}-[0-9]\{2\}\)$/\1/p' <<<"$released")
  expect CHANGELOG.md "latest release" "$released" "## [$ver] - ${date:-YYYY-MM-DD}"
elif (( release )); then
  echo "::error file=CHANGELOG.md::no released section: move [Unreleased] to ## [$ver] - YYYY-MM-DD"
  fail=1
fi

cff_ver=$(sed -n 's/^version: "\{0,1\}\([^"]*\)"\{0,1\}$/\1/p' CITATION.cff)
cff_date=$(sed -n 's/^date-released: "\{0,1\}\([^"]*\)"\{0,1\}$/\1/p' CITATION.cff)
if [[ -n $cff_ver || $release == 1 ]]; then
  expect CITATION.cff "version" "$cff_ver" "$ver"
fi
if [[ -n $cff_date || $release == 1 ]]; then
  expect CITATION.cff "date-released" "$cff_date" "${date:-YYYY-MM-DD}"
fi

exit "$fail"
