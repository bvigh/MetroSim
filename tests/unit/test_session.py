"""Tests for putting a drive together (line + simulation + extensions)."""

import shutil
import textwrap

import pytest

from metrosim.core.line import data_directory
from metrosim.session import DriveOptions, available_lines, create_game, line_folders, user_folders

EXTENSION = """
    from metrosim.api import Scenario

    class PartyTrain(Scenario):
        title = "Party train"
        trigger = "manual"
"""


@pytest.fixture(autouse=True)
def empty_folder(tmp_path, monkeypatch):
    """Start every test in an empty folder: no ``extensions`` or ``lines`` of the player."""
    monkeypatch.chdir(tmp_path)
    return tmp_path


def copy_line(folder, name: str) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    shutil.copy(data_directory() / "lines" / "budapest_m1.toml", folder / f"{name}.toml")


class TestFolders:
    def test_the_player_has_two_folders_of_each_kind(self, empty_folder):
        here, settings = user_folders("extensions")
        assert here == empty_folder / "extensions"
        assert settings.name == "extensions" and settings.parent != empty_folder

    def test_line_folders(self, tmp_path):
        extra = tmp_path / "more"
        assert line_folders(DriveOptions(line_folders=[extra]))[-1] == extra
        assert line_folders(DriveOptions(line_folders=[extra], user_folders=False)) == [extra]
        assert len(line_folders()) == 2


class TestAvailableLines:
    def test_the_lines_that_come_with_the_game(self):
        lines = available_lines()
        assert {"budapest_m1", "budapest_m2"} <= set(lines)
        assert lines["budapest_m2"]["name"] == "M2"
        assert len(lines["budapest_m2"]["stations"]) == 11

    def test_a_line_in_the_players_folder(self, empty_folder):
        copy_line(empty_folder / "lines", "my_line")
        assert "my_line" in available_lines()
        assert "my_line" not in available_lines(DriveOptions(user_folders=False))

    def test_a_line_in_an_extra_folder(self, tmp_path):
        copy_line(tmp_path / "elsewhere", "other_line")
        options = DriveOptions(line_folders=[tmp_path / "elsewhere"], user_folders=False)
        assert "other_line" in available_lines(options)

    def test_a_broken_line_file_is_left_out(self, empty_folder, capsys):
        (empty_folder / "lines").mkdir()
        (empty_folder / "lines" / "broken.toml").write_text("name = [unfinished", "utf-8")
        lines = available_lines()
        assert "broken" not in lines and "budapest_m1" in lines
        assert "broken.toml" in capsys.readouterr().out


class TestCreateGame:
    def test_the_default_game(self):
        game = create_game()
        assert game.sim.line.id == "budapest_m2"
        assert game.director.level == "normal"
        names = {scenario.scenario_name() for scenario in game.director.scenarios}
        assert {"hungry_cat", "fire_at_station", "bomb_on_train"} <= names
        assert not game.errors
        assert not game.sim.started, "the caller starts the game"

    def test_line_direction_and_part_of_the_line(self):
        options = DriveOptions(
            line="budapest_m1", reverse=True, start="Oktogon", end="Deák Ferenc tér", level="off"
        )
        line = create_game(options).sim.line
        assert [station.name for station in line.stations] == [
            "Oktogon",
            "Opera",
            "Bajcsy-Zsilinszky út",
            "Deák Ferenc tér",
        ]

    def test_without_the_examples(self):
        game = create_game(DriveOptions(builtin=False))
        assert game.director.scenarios == []

    def test_an_extension_file(self, tmp_path):
        path = tmp_path / "party.py"
        path.write_text(textwrap.dedent(EXTENSION), encoding="utf-8")
        game = create_game(DriveOptions(builtin=False, extensions=[path]))
        assert [scenario.__name__ for scenario in game.director.scenarios] == ["PartyTrain"]

    def test_the_players_extension_folder(self, empty_folder):
        (empty_folder / "extensions").mkdir()
        (empty_folder / "extensions" / "party.py").write_text(textwrap.dedent(EXTENSION), "utf-8")
        assert len(create_game(DriveOptions(builtin=False)).director.scenarios) == 1
        game = create_game(DriveOptions(builtin=False, user_folders=False))
        assert game.director.scenarios == []

    def test_a_requested_scenario_waits_in_the_queue(self):
        game = create_game(DriveOptions(scenario="hungry_cat"))
        assert [scenario.scenario_name() for scenario in game.director.queue] == ["hungry_cat"]

    def test_the_same_seed_gives_the_same_passengers(self):
        def waiting(seed):
            game = create_game(DriveOptions(seed=seed, level="off"))
            game.start()
            return [round(person.x, 3) for person in game.sim.passengers.people]

        assert waiting(5) == waiting(5)
        assert waiting(5) != waiting(6)

    def test_mistakes_are_reported(self):
        with pytest.raises(KeyError):
            create_game(DriveOptions(line="atlantis_m9"))
        with pytest.raises(KeyError):
            create_game(DriveOptions(end="Atlantis"))
        with pytest.raises(KeyError):
            create_game(DriveOptions(scenario="alien_invasion"))
        with pytest.raises(ValueError):
            create_game(DriveOptions(level="apocalypse"))
