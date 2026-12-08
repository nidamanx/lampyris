# SPDX-License-Identifier: AGPL-3.0-or-later
from pathlib import Path

import pytest

from lampyris import config


@pytest.mark.parametrize(("value", "seconds"), [(300, 300), (1, 1), ("20", 20), (" 90 ", 90)])
def test_parse_delay(value, seconds):
    assert config.parse_delay(value) == seconds


@pytest.mark.parametrize("value", [0, "0", 1.5, "1.5", "5m", "20s", "x", "-1", True, ""])
def test_parse_delay_rejects(value):
    with pytest.raises(ValueError):
        config.parse_delay(value)


@pytest.mark.parametrize(
    ("value", "level"), [(20, 20), ("20", 20), ("20%", 20), (1, 1), (100, 100)]
)
def test_parse_level(value, level):
    assert config.parse_level(value) == level


@pytest.mark.parametrize("value", [0, 101, 20.5, "x", "20.5", True, "-5"])
def test_parse_level_rejects(value):
    with pytest.raises(ValueError):
        config.parse_level(value)


@pytest.mark.parametrize(
    ("seconds", "text"),
    [(300, "300 s (5 min)"), (60, "60 s (1 min)"), (20, "20 s"), (90, "90 s (1 min 30 s)")],
)
def test_format_delay(seconds, text):
    assert config.format_delay(seconds) == text


def test_path_follows_xdg(config_home):
    assert config.path() == config_home / "config.toml"


def test_relative_xdg_is_ignored(monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", "relative")
    assert config.path() == Path.home() / ".config" / "lampyris" / "config.toml"


def write(config_home, text):
    config_home.mkdir(parents=True, exist_ok=True)
    (config_home / "config.toml").write_text(text)


def test_missing_file_gives_the_defaults(caplog):
    assert config.load() == config.Config(delay=300, level=20)
    assert caplog.text == ""


def test_settings_are_read(config_home):
    write(config_home, 'delay = 120\nlevel = "35%"\n')
    assert config.load() == config.Config(delay=120, level=35)


def test_syntax_error_gives_the_defaults(config_home, caplog):
    write(config_home, "level = = 3\n")
    assert config.load() == config.Config()
    assert "using the defaults" in caplog.text


def test_bad_value_falls_back_for_that_key_only(config_home, caplog):
    write(config_home, 'delay = "soon"\nlevel = 30\n')
    assert config.load() == config.Config(delay=300, level=30)
    assert "delay: not a whole number of seconds" in caplog.text


def test_unknown_key_is_reported(config_home, caplog):
    write(config_home, "ratio = 0.5\n")
    assert config.load() == config.Config()
    assert "unknown setting 'ratio' ignored" in caplog.text
