"""Give a line its voice: make a sound file of every announcement.

The game shows announcements as text and plays a chime.  If there is a
recording of a text in ``assets/announcements``, the game also *says* it.
This script makes those recordings with a text-to-speech program.

By default that program is Piper, which is free and runs on your own
computer.  Fetch a voice once, then let it speak::

    uv run --with piper-tts python -m piper_tts.download_voices hu_HU-anna-medium --data-dir voices
    uv run --with piper-tts python tools/voice_announcements.py budapest_m2

Any other program works too - say how it is started with ``--command``.  In
the command ``{text}`` stands for the sentence and ``{file}`` for the sound
file to write (``{voice}``, ``{data_dir}`` and ``{python}`` are there as well)::

    python tools/voice_announcements.py paris_m1 --command "my-tts --out {file} {text}"

See ``docs/assets.md`` for the voices, their licences and other ways.
"""

from __future__ import annotations

import argparse
import shlex
import subprocess
import sys
from datetime import date
from pathlib import Path

from metrosim.__main__ import all_announcements
from metrosim.core.line import announcement_file_name
from metrosim.session import DriveOptions, available_lines

#: How Piper is started.  Every word is one argument; nothing goes through a shell.
PIPER = "{python} -m piper_tts -m {voice} --data-dir {data_dir} -f {file} -- {text}"

#: A good free voice for the language of a line (see docs/assets.md).
VOICES = {
    "hu": "hu_HU-anna-medium",
    "fr": "fr_FR-siwis-medium",
    "en": "en_GB-alan-medium",
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Make a sound file of every announcement of a line.",
        epilog="The files go to assets/announcements, where the game finds them.",
    )
    parser.add_argument("line", help="the line, see: metrosim --list-lines")
    parser.add_argument("--voice", help="the voice (default: one that fits the language)")
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=Path("voices"),
        help="where the voices are (default: voices)",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("assets") / "announcements",
        help="folder for the recordings (default: assets/announcements)",
    )
    parser.add_argument("--command", default=PIPER, help="how the speech program is started")
    parser.add_argument(
        "--lines", type=Path, action="append", default=[], help="a folder with your own line files"
    )
    parser.add_argument(
        "--all", action="store_true", help="also the texts for trips that end at another station"
    )
    parser.add_argument("--force", action="store_true", help="make existing files again")
    parser.add_argument("--dry-run", action="store_true", help="only show what would be done")
    return parser


def speak(command: str, text: str, file: Path, voice: str, data_dir: Path) -> str:
    """Run the speech program for one sentence.  Returns ``""`` or what went wrong."""
    words = {
        "text": text,
        "file": str(file),
        "voice": voice,
        "data_dir": str(data_dir),
        "python": sys.executable,
    }
    try:
        arguments = [part.format(**words) for part in shlex.split(command)]
    except (KeyError, IndexError, ValueError) as error:
        return f"the command is not understood ({error})"
    try:
        result = subprocess.run(arguments, capture_output=True, text=True, timeout=300)
    except (OSError, subprocess.TimeoutExpired) as error:
        return str(error)
    if result.returncode != 0:
        lines = (result.stderr or result.stdout).strip().splitlines()
        return lines[-1] if lines else f"the program ended with code {result.returncode}"
    if not file.is_file() or file.stat().st_size == 0:
        return "the program did not write the file"
    return ""


def add_credit(folder: Path, line_id: str, voice: str, command: str) -> None:
    """Note in ``CREDITS.md`` next to the recordings where they come from."""
    credits = folder.parent / "CREDITS.md"
    program = shlex.split(command)[0] if command != PIPER else "Piper"
    entry = (
        f"- `{folder.name}/` - announcements of `{line_id}`: synthetic speech, "
        f"made with {program}, voice `{voice}`, on {date.today().isoformat()}."
    )
    old = credits.read_text(encoding="utf-8") if credits.is_file() else "# Credits\n\n"
    if f"announcements of `{line_id}`" not in old:
        credits.write_text(old.rstrip("\n") + "\n" + entry + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    options = DriveOptions(line_folders=list(args.lines))
    lines = available_lines(options)
    if args.line not in lines:
        print(f"There is no line called {args.line!r}. Try: metrosim --list-lines", file=sys.stderr)
        return 2
    needed, extra = all_announcements(args.line, options)
    texts = needed + (extra if args.all else [])
    if not texts:
        print(f"The line {args.line} has no [announcements] in its file.")
        return 0

    language = lines[args.line].get("announcements", {}).get("language", "")
    voice = args.voice or VOICES.get(language, "")
    if not voice and "{voice}" in args.command:
        print(f"Please choose a voice with --voice (language of the line: {language or '?'}).")
        return 2

    made = skipped = 0
    if not args.dry_run:
        args.out.mkdir(parents=True, exist_ok=True)
    for text in texts:
        file = args.out / f"{announcement_file_name(text)}.wav"
        if file.is_file() and not args.force:
            skipped += 1
            continue
        print(f"{file.name}\n    {text}")
        if args.dry_run:
            continue
        problem = speak(args.command, text, file, voice, args.data_dir)
        if problem:
            print(f"\nThat did not work: {problem}", file=sys.stderr)
            if args.command == PIPER:
                print(
                    "Is Piper there, and the voice?  Try:\n"
                    "  uv run --with piper-tts python -m piper_tts.download_voices "
                    f"{voice} --data-dir {args.data_dir}\n"
                    "and start this script with:  uv run --with piper-tts python "
                    "tools/voice_announcements.py ...",
                    file=sys.stderr,
                )
            return 1
        made += 1
    if args.dry_run:
        print(f"\n{len(texts) - skipped} recordings would be made, {skipped} are already there.")
        return 0
    if made:
        add_credit(args.out, args.line, voice, args.command)
    print(f"\n{made} recordings made, {skipped} were already there.  Folder: {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
