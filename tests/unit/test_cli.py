"""Tests for the ``metrosim`` command."""

import pytest

from metrosim.__main__ import announcement_texts, build_parser, drive_options, main
from metrosim.config import Settings
from metrosim.core.line import load_line


@pytest.fixture(autouse=True)
def empty_folder(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)


def options_for(*arguments, settings=None):
    return drive_options(build_parser().parse_args(arguments), settings or Settings())


class TestOptions:
    def test_without_arguments_the_last_choice_counts(self):
        settings = Settings(line="budapest_m1", reverse=True, level="calm")
        options = options_for(settings=settings)
        assert [options.line, options.reverse, options.level] == ["budapest_m1", True, "calm"]
        assert options.builtin is True and options.autopilot is False

    def test_the_command_line_wins(self):
        settings = Settings(line="budapest_m1", reverse=True, level="calm")
        options = options_for("--line", "budapest_m2", "--events", "chaos", settings=settings)
        assert [options.line, options.reverse, options.level] == ["budapest_m2", False, "chaos"]

    def test_everything_at_once(self, tmp_path):
        options = options_for(
            "--line", "budapest_m1", "--reverse", "--from", "Opera", "--to", "Deák Ferenc tér",
            "--seed", "7", "--scenario", "hungry_cat", "--no-builtin", "--autopilot",
            "--extensions", "a.py", "--extensions", "more", "--lines", str(tmp_path),
        )  # fmt: skip
        assert [options.start, options.end, options.seed] == ["Opera", "Deák Ferenc tér", 7]
        assert options.reverse and options.autopilot and not options.builtin
        assert options.scenario == "hungry_cat"
        assert [path.name for path in options.extensions] == ["a.py", "more"]
        assert options.line_folders == [tmp_path]

    def test_a_strange_level_in_the_settings_file(self):
        assert options_for(settings=Settings(level="apocalypse")).level == "normal"

    def test_fullscreen_and_windowed(self):
        parser = build_parser()
        assert parser.parse_args([]).fullscreen is None, "as last time"
        assert parser.parse_args(["--fullscreen"]).fullscreen is True
        assert parser.parse_args(["--windowed"]).fullscreen is False
        with pytest.raises(SystemExit):
            parser.parse_args(["--fullscreen", "--windowed"])


class TestLists:
    def test_version(self, capsys):
        with pytest.raises(SystemExit) as stop:
            main(["--version"])
        assert stop.value.code == 0
        assert capsys.readouterr().out.startswith("MetroSim ")

    def test_lines(self, capsys):
        assert main(["--list-lines"]) == 0
        output = capsys.readouterr().out
        assert "budapest_m1" in output and "budapest_m2" in output
        assert "Déli pályaudvar - Örs vezér tere" in output

    def test_a_broken_line_is_listed_as_broken(self, capsys, tmp_path):
        (tmp_path / "one_stop.toml").write_text(
            'name = "X1"\n[[stations]]\nname = "Lonely"\n', encoding="utf-8"
        )
        assert main(["--list-lines", "--lines", str(tmp_path)]) == 0
        assert "cannot be used" in capsys.readouterr().out

    def test_scenarios(self, capsys):
        assert main(["--list-scenarios"]) == 0
        output = capsys.readouterr().out
        assert "hungry_cat  -  Hungry cat" in output
        assert "passenger_chatter (built-in): 13 event handler(s)" in output

    def test_scenarios_without_the_examples(self, capsys):
        assert main(["--list-scenarios", "--no-builtin"]) == 0
        assert "(none)" in capsys.readouterr().out

    def test_sounds(self, capsys):
        assert main(["--list-sounds"]) == 0
        output = capsys.readouterr().out
        assert "  horn\n" in output and "  rolling_steel\n" in output

    def test_announcements(self, capsys):
        assert main(["--list-announcements", "budapest_m2"]) == 0
        output = capsys.readouterr().out
        assert "a_deak_ferenc_ter_kovetkezik.ogg" in output
        assert "A Deák Ferenc tér következik." in output
        assert output.count("az_ors_vezer_tere_kovetkezik.ogg") == 1, "listed once"
        assert "a_deli_palyaudvar_fele" in output, "the other direction is there, too"

    def test_paris_says_every_name_twice(self, capsys):
        assert main(["--list-announcements", "paris_m1"]) == 0
        output = capsys.readouterr().out
        assert "  bastille_q.ogg\n      Bastille ?" in output
        assert "  bastille.ogg\n      Bastille." in output
        names = [line.strip() for line in output.splitlines() if line.endswith(".ogg")]
        assert len(names) == len(set(names)), "every recording has a name of its own"

    def test_announcement_texts(self):
        line = load_line("budapest_m1")
        texts = announcement_texts(line)
        assert "Az Opera következik." in texts
        assert all("{" not in text for text in texts), "every placeholder was filled in"
        assert len(texts) == len(set(texts))

    def test_a_whole_trip_needs_fewer_announcements(self, capsys):
        line = load_line("budapest_m1")
        whole = announcement_texts(line)
        assert "A Mexikói út, végállomás következik." in whole
        assert "Az Opera, végállomás következik." not in whole, "the Opera is not the end"
        assert "Mexikói út." not in whole, "the last station has a longer text"
        every = announcement_texts(line, partial=True)
        assert set(whole) < set(every)
        assert "Az Opera, végállomás következik." in every

        assert main(["--list-announcements", "budapest_m1"]) == 0
        needed, _, extra = capsys.readouterr().out.partition("Only heard when a trip ends")
        assert "a_mexikoi_ut_vegallomas_kovetkezik.ogg" in needed
        assert "az_opera_vegallomas_kovetkezik.ogg" in extra
        assert needed.count(".ogg\n") == 27 and extra.count(".ogg\n") == 18


class TestMistakes:
    def test_unknown_line(self, capsys):
        assert main(["--line", "atlantis_m9"]) == 2
        assert "no line called 'atlantis_m9'" in capsys.readouterr().err
        assert main(["--list-announcements", "atlantis_m9"]) == 2

    def test_unknown_station(self, capsys):
        assert main(["--line", "budapest_m2", "--to", "Atlantis"]) == 2
        assert "Cannot start: There is no station called 'Atlantis'." in capsys.readouterr().err

    def test_unknown_scenario(self, capsys):
        assert main(["--scenario", "alien_invasion"]) == 2
        assert "alien_invasion" in capsys.readouterr().err

    def test_a_line_that_disappeared_since_last_time(self, capsys):
        Settings(line="my_old_line").save()
        assert main(["--list-scenarios"]) == 0


@pytest.mark.ui
class TestScreenshot:
    def test_a_picture_of_the_menu(self, tmp_path, capsys):
        target = tmp_path / "pictures" / "menu.png"
        assert main(["--screenshot", str(target), "--frames", "5"]) == 0
        assert target.stat().st_size > 10_000
        assert str(target) in capsys.readouterr().out

    def test_a_picture_of_a_drive(self, tmp_path):
        target = tmp_path / "drive.png"
        arguments = ["--line", "budapest_m1", "--autopilot", "--events", "off", "--seed", "1"]
        assert main([*arguments, "--screenshot", str(target), "--frames", "20"]) == 0
        assert target.stat().st_size > 10_000

    def test_the_settings_file_is_left_alone(self, tmp_path):
        main(["--screenshot", str(tmp_path / "menu.png"), "--frames", "2"])
        assert not Settings.path().exists()
