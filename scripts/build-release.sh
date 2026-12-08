#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# Builds the release files in dist/: lampyris-X.Y.Z.tar.gz, the source of the committed
# HEAD made by git archive, and SHA256SUMS. Used by the Release workflow and by every
# CI run, so that the release path is tested before a release.
set -euo pipefail

if [[ ${1-} == -h || ${1-} == --help ]]; then
  cat <<'USAGE'
Usage: scripts/build-release.sh [-h]

Writes dist/lampyris-X.Y.Z.tar.gz (X.Y.Z from src/lampyris/__init__.py), with every
file of HEAD under the folder lampyris-X.Y.Z/, and dist/SHA256SUMS. Uncommitted
changes are not included. dist/ is emptied first.
USAGE
  exit 0
fi
[[ $# -eq 0 ]] || { echo "Usage: scripts/build-release.sh [-h]" >&2; exit 2; }

cd "$(dirname "$0")/.."
ver=$(sed -n 's/^__version__ = "\(.*\)"$/\1/p' src/lampyris/__init__.py)
[[ -n $ver ]] || { echo "error: __version__ not found in src/lampyris/__init__.py" >&2; exit 1; }
name="lampyris-$ver"

if ! git diff --quiet HEAD --; then
  echo "warning: uncommitted changes are not in the release files" >&2
fi

rm -rf dist
mkdir dist
git archive --format=tar.gz --prefix="$name/" -o "dist/$name.tar.gz" HEAD
(cd dist && sha256sum "$name.tar.gz" >SHA256SUMS)
echo "dist/$name.tar.gz"
cat dist/SHA256SUMS
