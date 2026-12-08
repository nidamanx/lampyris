# SPDX-License-Identifier: AGPL-3.0-or-later
from pathlib import Path

import pytest

from lampyris import config


@pytest.mark.parametrize("value", [300, 1, 86400])
def test_parse_delay(value):
    assert config.parse_delay(value) == value


@pytest.mark.parametrize("value", [0, -1, 86401, 10**20, 1.5, "300", "5m", True])
def test_parse_delay_rejects(value):
    with pytest.raises(ValueError):
        config.parse_delay(value)


@pytest.mark.parametrize("value", [20, 1, 100])
def test_parse_level(value):
    assert config.parse_level(value) == value


@pytest.mark.parametrize("value", [0, 101, -5, 20.5, "20", "20%", True])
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
    write(config_home, "delay = 120\nlevel = 35\n")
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


def test_save_writes_a_file_that_load_reads_back(config_home):
    file = config.save(config.Config(delay=120, level=35))
    assert file == config_home / "config.toml"
    assert config.load() == config.Config(delay=120, level=35)
    assert [p.name for p in config_home.iterdir()] == ["config.toml"]  # no temporary left


def test_save_replaces_the_whole_file(config_home):
    write(config_home, "# my note\nlevel = 50\n")
    config.save(config.Config(level=50))
    text = (config_home / "config.toml").read_text()
    assert "my note" not in text
    assert text == config.render(config.Config(level=50))
