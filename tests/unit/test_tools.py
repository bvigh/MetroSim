"""Tests for the helper scripts in ``tools/``."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parents[2] / "tools"

#: A stand-in for a speech program: it writes the sentence into the "sound" file.
FAKE_SPEECH = """
import sys
file, text = sys.argv[1], sys.argv[2]
if "Opera" in text and "--no-opera" in sys.argv:
    sys.exit("I cannot pronounce Opera")
open(file, "w", encoding="utf-8").write(text)
"""


def load_tool(name: str):
    spec = importlib.util.spec_from_file_location(name, TOOLS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def voice(tmp_path, monkeypatch):
    """The voice script, started in an empty folder, with a pretend speech program."""
    monkeypatch.chdir(tmp_path)
    program = tmp_path / "fake_speech.py"
    program.write_text(FAKE_SPEECH, encoding="utf-8")
    tool = load_tool("voice_announcements")
    tool.command = f'"{sys.executable}" "{program}" {{file}} {{text}}'
    return tool


class TestVoiceAnnouncements:
    def test_every_announcement_gets_a_file(self, voice, tmp_path, capsys):
        assert voice.main(["budapest_m1", "--command", voice.command]) == 0
        folder = tmp_path / "assets" / "announcements"
        files = sorted(path.name for path in folder.glob("*.wav"))
        assert len(files) == 27
        assert (folder / "az_opera_kovetkezik.wav").read_text(encoding="utf-8") == (
            "Az Opera következik."
        )
        assert "27 recordings made, 0 were already there" in capsys.readouterr().out
        credits = (tmp_path / "assets" / "CREDITS.md").read_text(encoding="utf-8")
        assert "announcements of `budapest_m1`" in credits and "hu_HU-anna-medium" in credits

    def test_existing_files_are_kept(self, voice, tmp_path, capsys):
        folder = tmp_path / "assets" / "announcements"
        folder.mkdir(parents=True)
        (folder / "az_opera_kovetkezik.wav").write_text("my own recording", encoding="utf-8")
        assert voice.main(["budapest_m1", "--command", voice.command]) == 0
        assert (folder / "az_opera_kovetkezik.wav").read_text(encoding="utf-8") == (
            "my own recording"
        )
        assert "26 recordings made, 1 were already there" in capsys.readouterr().out

        assert voice.main(["budapest_m1", "--command", voice.command, "--force"]) == 0
        assert (folder / "az_opera_kovetkezik.wav").read_text(encoding="utf-8") == (
            "Az Opera következik."
        )
        credits = (tmp_path / "assets" / "CREDITS.md").read_text(encoding="utf-8")
        assert credits.count("budapest_m1") == 1, "noted once"

    def test_the_texts_for_shorter_trips(self, voice, tmp_path):
        assert voice.main(["budapest_m1", "--command", voice.command, "--all"]) == 0
        folder = tmp_path / "assets" / "announcements"
        assert len(list(folder.glob("*.wav"))) == 27 + 18
        assert (folder / "az_opera_vegallomas_kovetkezik.wav").is_file()

    def test_paris_gets_a_question_and_an_answer(self, voice, tmp_path):
        out = tmp_path / "voice"
        assert voice.main(["paris_m1", "--command", voice.command, "--out", str(out)]) == 0
        assert (out / "bastille_q.wav").read_text(encoding="utf-8") == "Bastille ?"
        assert (out / "bastille.wav").read_text(encoding="utf-8") == "Bastille."

    def test_a_dry_run_makes_nothing(self, voice, tmp_path, capsys):
        assert voice.main(["budapest_m2", "--dry-run"]) == 0
        output = capsys.readouterr().out
        assert "a_deak_ferenc_ter_kovetkezik.wav" in output
        assert "28 recordings would be made" in output
        assert not (tmp_path / "assets").exists()

    def test_a_program_that_fails_is_reported(self, voice, tmp_path, capsys):
        command = voice.command + " --no-opera"
        assert voice.main(["budapest_m1", "--command", command]) == 1
        assert "I cannot pronounce Opera" in capsys.readouterr().err
        assert not (tmp_path / "assets" / "announcements" / "az_opera_kovetkezik.wav").exists()

    def test_a_program_that_is_not_there(self, voice, capsys):
        assert voice.main(["budapest_m1", "--command", "no-such-speech-program {file} {text}"]) == 1
        assert "That did not work" in capsys.readouterr().err

    def test_without_piper_the_script_says_what_to_do(self, voice, capsys):
        # Piper is not installed where the tests run - the script must explain itself.
        if importlib.util.find_spec("piper_tts") is not None:
            pytest.skip("Piper is installed here")
        assert voice.main(["budapest_m1"]) == 1
        assert "piper_tts.download_voices hu_HU-anna-medium" in capsys.readouterr().err

    def test_mistakes(self, voice, tmp_path, capsys):
        assert voice.main(["atlantis_m9"]) == 2
        assert "no line called 'atlantis_m9'" in capsys.readouterr().err
        assert voice.main(["budapest_m1", "--command", "speak {nonsense}"]) == 1
        assert "not understood" in capsys.readouterr().err

        (tmp_path / "lines").mkdir()
        (tmp_path / "lines" / "quiet.toml").write_text(
            'name = "Q"\ntrain = "generic_metro"\n'
            '[[stations]]\nname = "One"\n[[stations]]\nname = "Two"\ndistance = 900\n',
            encoding="utf-8",
        )
        assert voice.main(["quiet"]) == 0
        assert "has no [announcements]" in capsys.readouterr().out

    def test_a_line_in_another_language_needs_a_voice(self, voice, tmp_path, capsys):
        (tmp_path / "lines").mkdir()
        (tmp_path / "lines" / "roma.toml").write_text(
            'name = "A"\ntrain = "generic_metro"\n'
            '[announcements]\nlanguage = "it"\nnext = "Prossima fermata: {station}."\n'
            '[[stations]]\nname = "Uno"\n[[stations]]\nname = "Due"\ndistance = 900\n',
            encoding="utf-8",
        )
        assert voice.main(["roma"]) == 2
        assert "choose a voice with --voice" in capsys.readouterr().out
        assert voice.main(["roma", "--command", voice.command]) == 0, "no {voice} needed here"
