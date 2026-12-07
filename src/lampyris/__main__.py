# SPDX-License-Identifier: AGPL-3.0-or-later
# Entry point of `python3 -m lampyris` and, copied to the archive root by
# scripts/build.sh, of the single-file build.
import sys

from lampyris.cli import main

sys.exit(main())
