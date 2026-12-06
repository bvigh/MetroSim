"""Tests for the settings file."""

import json
from pathlib import Path

import pytest

from metrosim import config
from metrosim.config import Settings, config_dir


class TestConfigDir:
    def test_the_environment_variable_wins(self, monkeypatch, tmp_path):
        monkeypatch.setenv("METROSIM_CONFIG_DIR", str(tmp_path / "mine"))
        assert config_dir() == tmp_path / "mine"

    def test_linux(self, monkeypatch, tmp_path):
        monkeypatch.delenv("METROSIM_CONFIG_DIR")
        monkeypatch.setattr(config.sys, "platform", "linux")
        monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
        assert config_dir() == tmp_path / "metrosim"
        monkeypatch.delenv("XDG_CONFIG_HOME")
        assert config_dir() == Path.home() / ".config" / "metrosim"

    def test_windows(self, monkeypatch, tmp_path):
        monkeypatch.delenv("METROSIM_CONFIG_DIR")
        monkeypatch.setattr(config.sys, "platform", "win32")
        monkeypatch.setenv("APPDATA", str(tmp_path))
        assert config_dir() == tmp_path / "MetroSim"

    def test_mac(self, monkeypatch):
        monkeypatch.delenv("METROSIM_CONFIG_DIR")
        monkeypatch.setattr(config.sys, "platform", "darwin")
        assert config_dir() == Path.home() / "Library" / "Application Support" / "MetroSim"


class TestSettings:
    def test_defaults_without_a_file(self):
        assert not Settings.path().exists()
        settings = Settings.load()
        assert settings == Settings()
        assert settings.line == "budapest_m2" and settings.level == "normal"

    def test_save_and_load(self):
        settings = Settings(line="budapest_m1", reverse=True, volume=0.3, zoom=24.0)
        settings.bindings = {"keys": {"horn": ["q"]}}
        assert settings.save() is True
        assert Settings.load() == settings

    def test_the_file_is_readable_json(self):
        Settings(line="Örs vezér tere").save()
        text = Settings.path().read_text(encoding="utf-8")
        assert "Örs vezér tere" in text, "letters with accents are kept as they are"
        assert json.loads(text)["level"] == "normal"

    @pytest.mark.parametrize("content", ["", "{ this is not json", "[1, 2, 3]", '"text"'])
    def test_a_broken_file_gives_the_defaults(self, content):
        Settings.path().parent.mkdir(parents=True, exist_ok=True)
        Settings.path().write_text(content, encoding="utf-8")
        assert Settings.load() == Settings()

    def test_values_of_the_wrong_kind_are_ignored(self):
        Settings.path().parent.mkdir(parents=True, exist_ok=True)
        Settings.path().write_text(
            json.dumps(
                {
                    "line": 7,
                    "reverse": "yes",
                    "volume": "loud",
                    "fullscreen": 1,
                    "zoom": 24,
                    "level": "calm",
                    "bindings": [],
                    "unknown": "ignored",
                }
            ),
            encoding="utf-8",
        )
        settings = Settings.load()
        assert settings.line == "budapest_m2"
        assert settings.reverse is False
        assert settings.volume == 0.8
        assert settings.fullscreen is False
        assert settings.zoom == 24.0 and isinstance(settings.zoom, float)
        assert settings.level == "calm"
        assert settings.bindings == {}
        assert not hasattr(settings, "unknown")

    def test_saving_where_it_is_impossible(self, monkeypatch, tmp_path):
        blocker = tmp_path / "a_file"
        blocker.write_text("in the way")
        monkeypatch.setenv("METROSIM_CONFIG_DIR", str(blocker / "below"))
        assert Settings().save() is False
