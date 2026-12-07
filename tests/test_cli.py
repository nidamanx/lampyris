# SPDX-License-Identifier: AGPL-3.0-or-later
import subprocess
from pathlib import Path

import pytest

from lampyris import __version__
from lampyris.cli import main

ROOT = Path(__file__).resolve().parent.parent


def test_version(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert capsys.readouterr().out == f"lampyris {__version__}\n"


def test_unknown_option_is_usage_error():
    with pytest.raises(SystemExit) as exc:
        main(["--no-such-option"])
    assert exc.value.code == 2


def test_single_file_build(tmp_path):
    out = tmp_path / "lampyris"
    subprocess.run([ROOT / "scripts" / "build.sh", "-o", out], check=True, capture_output=True)
    result = subprocess.run([out, "--version"], capture_output=True, text=True)
    assert result.returncode == 0
    assert result.stdout == f"lampyris {__version__}\n"

    result = subprocess.run([out, "--no-such-option"], capture_output=True, text=True)
    assert result.returncode == 2
