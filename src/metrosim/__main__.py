"""Start the game: ``metrosim`` or ``python -m metrosim``.

Run ``metrosim --help`` to see what can be chosen on the command line.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from . import __version__
from .api.director import LEVELS
from .config import Settings
from .core.line import announcement_file_name, announcement_texts, build_line, load_trains
from .session import DriveOptions, available_lines, create_game


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="metrosim",
        description="Drive a metro train: keep to the timetable, mind the doors, expect surprises.",
        epilog="Without any options the game starts with its menu.",
    )
    parser.add_argument("--version", action="version", version=f"MetroSim {__version__}")

    trip = parser.add_argument_group("what to drive (any of these skips the menu)")
    trip.add_argument("--line", metavar="ID", help="the line, see --list-lines")
    trip.add_argument("--reverse", action="store_true", help="drive the line the other way")
    trip.add_argument("--from", dest="start", metavar="STATION", help="first station of the trip")
    trip.add_argument("--to", dest="end", metavar="STATION", help="last station of the trip")
    trip.add_argument("--autopilot", action="store_true", help="let the computer drive")
    trip.add_argument("--scenario", metavar="NAME", help="start this scenario as soon as it can")
    trip.add_argument("--menu", action="store_true", help="show the menu all the same")

    game = parser.add_argument_group("the game")
    game.add_argument("--events", choices=list(LEVELS), help="how often surprises happen")
    game.add_argument("--seed", type=int, help="the same number gives the same passengers")
    game.add_argument(
        "--extensions",
        action="append",
        default=[],
        type=Path,
        metavar="PATH",
        help="an extension file or a folder of extensions (can be given several times)",
    )
    game.add_argument(
        "--no-builtin",
        action="store_true",
        help="do not load the example extensions that come with the game",
    )
    game.add_argument(
        "--lines",
        action="append",
        default=[],
        type=Path,
        metavar="FOLDER",
        help="a folder with your own line files (can be given several times)",
    )

    window = parser.add_argument_group("window and sound")
    screen = window.add_mutually_exclusive_group()
    screen.add_argument("--fullscreen", action="store_true", default=None, help="fill the screen")
    screen.add_argument("--windowed", action="store_false", dest="fullscreen", help="use a window")
    window.add_argument("--mute", action="store_true", help="no sound")
    window.add_argument(
        "--assets",
        action="append",
        default=[],
        type=Path,
        metavar="FOLDER",
        help="a folder with your own pictures and sounds (can be given several times)",
    )

    info = parser.add_argument_group("lists (print and quit)")
    info.add_argument("--list-lines", action="store_true", help="the lines you can drive")
    info.add_argument("--list-scenarios", action="store_true", help="the loaded extensions")
    info.add_argument("--list-sounds", action="store_true", help="the names of all sounds")
    info.add_argument(
        "--list-announcements",
        metavar="LINE",
        help="every announcement of a line with the file name for a recording of it",
    )

    shot = parser.add_argument_group("pictures for documentation and tests")
    shot.add_argument(
        "--screenshot", type=Path, metavar="FILE", help="run without a window and save a picture"
    )
    shot.add_argument(
        "--frames", type=int, default=240, metavar="N", help="frames to run first (default 240)"
    )
    return parser


def drive_options(args: argparse.Namespace, settings: Settings) -> DriveOptions:
    """What to drive: the command line wins over what was chosen last time."""
    options = DriveOptions(
        line=args.line or settings.line,
        reverse=args.reverse or (settings.reverse and args.line is None),
        start=args.start,
        end=args.end,
        level=args.events or settings.level,
        seed=args.seed,
        scenario=args.scenario,
        extensions=list(args.extensions),
        builtin=not args.no_builtin,
        autopilot=args.autopilot,
        line_folders=list(args.lines),
    )
    if options.level not in LEVELS:
        options.level = "normal"
    return options


# ------------------------------------------------------------------- the lists
def list_lines(options: DriveOptions) -> None:
    trains = load_trains()
    print("Lines you can drive:\n")
    for line_id, data in available_lines(options).items():
        try:
            line = build_line(data, trains)
        except (KeyError, ValueError, IndexError, TypeError) as error:
            reason = error.args[0] if error.args else error
            print(f"  {line_id}\n      cannot be used: {reason}\n")
            continue
        length = (line.terminus.position - line.origin.position) / 1000.0
        title = f"{line.city} {line.name}".strip()
        print(f"  {line_id}")
        print(f"      {title}: {line.origin.name} - {line.terminus.name}")
        print(f"      {len(line.stations)} stations, {length:.1f} km, train: {line.train.name}\n")
    print("Drive one with:  metrosim --line ID   (add --reverse for the other direction)")


def list_scenarios(options: DriveOptions) -> None:
    game = create_game(options)
    print("Extensions:\n")
    print(game.extensions.summary() or "  (none)")
    print("\nScenarios:\n")
    for scenario in sorted(game.director.scenarios, key=lambda cls: cls.scenario_name()):
        print(f"  {scenario.scenario_name()}  -  {scenario.display_title()}")
        description = " ".join((scenario.description or scenario.__doc__ or "").split())
        print(f"      starts: {scenario.trigger}.  {description}\n")
    print("Try one with:  metrosim --scenario NAME   (or press F2 during a drive)")


def list_sounds() -> None:
    from .audio import synth

    print("Sounds an extension can play with game.sound(name):\n")
    for name in sorted(synth.SOUNDS):
        print(f"  {name}")
    print("\nSounds that play all the time (a replacement must be a seamless loop):\n")
    for name in sorted(synth.LOOPS):
        print(f"  {name}")
    kinds = ", ".join(f"motor_{kind}_0" for kind in sorted(synth.MOTOR_PITCH))
    last = synth.MOTOR_LEVELS - 1
    print(f"  motor_0 ... motor_{last}   (slow to fast; for one kind of motor: {kinds} ...)")
    print("\nA file assets/sounds/NAME.ogg (or .wav) replaces the built-in sound of that name.")


def all_announcements(line_id: str, options: DriveOptions) -> tuple[list[str], list[str]]:
    """The announcements of a line in both directions.

    Returns two lists: the texts a trip over the whole line needs, and those
    that are only heard when a trip ends at another station.
    """
    data = available_lines(options)[line_id]
    trains = load_trains()
    needed: list[str] = []
    extra: list[str] = []
    for partial, texts in ((False, needed), (True, extra)):
        for reverse in (False, True):
            line = build_line(data, trains, reverse=reverse)
            for text in announcement_texts(line, partial=partial):
                if text not in needed and text not in extra:
                    texts.append(text)
    return needed, extra


def list_announcements(line_id: str, options: DriveOptions) -> int:
    if line_id not in available_lines(options):
        print(f"There is no line called {line_id!r}. Try --list-lines.", file=sys.stderr)
        return 2
    needed, extra = all_announcements(line_id, options)
    print(f"The announcements of {line_id}.")
    print("Put a recording into assets/announcements/ under the name shown (.ogg or .wav):\n")
    for text in needed:
        print(f"  {announcement_file_name(text)}.ogg")
        print(f"      {text}\n")
    if extra:
        print("Only heard when a trip ends at another station (--to):\n")
        for text in extra:
            print(f"  {announcement_file_name(text)}.ogg")
            print(f"      {text}\n")
    return 0


# --------------------------------------------------------------------- running
def take_screenshot(args: argparse.Namespace, options: DriveOptions, straight: bool) -> int:
    from .ui.app import App, AppOptions

    app = App(
        AppOptions(
            drive=options,
            skip_menu=straight,
            headless=True,
            mute=True,
            assets=list(args.assets),
            ignore_settings=True,
        )
    )
    try:
        app.run_frames(max(1, args.frames))
        print(app.screenshot(args.screenshot))
    finally:
        app.shutdown()
    return 0


def main(argv: list[str] | None = None) -> int:
    """The ``metrosim`` command.  Returns the exit code."""
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
    args = build_parser().parse_args(argv)
    settings = Settings.load()
    options = drive_options(args, settings)
    if args.list_lines:
        list_lines(options)
        return 0
    if args.list_sounds:
        list_sounds()
        return 0
    if args.list_announcements:
        return list_announcements(args.list_announcements, options)

    lines = available_lines(options)
    if options.line not in lines:
        if args.line:
            print(f"There is no line called {args.line!r}. Try --list-lines.", file=sys.stderr)
            return 2
        options.line = next(iter(lines))
    if args.list_scenarios:
        list_scenarios(options)
        return 0

    wanted = (args.line, args.start, args.end, args.scenario)
    straight = (any(wanted) or args.reverse or args.autopilot) and not args.menu
    if straight:
        # Mistakes in the names should be reported here, not in a crashed window.
        try:
            game = create_game(options)
            if options.scenario:
                game.director.find(options.scenario)
        except (KeyError, ValueError, IndexError) as error:
            print(f"Cannot start: {error.args[0] if error.args else error}", file=sys.stderr)
            return 2
    if args.screenshot:
        return take_screenshot(args, options, straight)

    from .ui.app import App, AppOptions

    app = App(
        AppOptions(
            drive=options,
            skip_menu=straight,
            mute=args.mute,
            fullscreen=args.fullscreen,
            assets=list(args.assets),
        )
    )
    return app.run()


if __name__ == "__main__":
    sys.exit(main())
