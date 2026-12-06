"""The documentation must be true.

These tests read the Markdown files and compare them with the code: every
event and method is documented, quoted examples are the real files, links
lead somewhere, commands exist.  When one fails, fix the documentation (or
the code) - do not loosen the test.
"""

from __future__ import annotations

import ast
import importlib.util
import re
import shlex
from pathlib import Path

import pytest

from metrosim.__main__ import build_parser
from metrosim.api.director import LEVELS, Director
from metrosim.api.scenario import Scenario
from metrosim.audio import synth
from metrosim.core import rules
from metrosim.core.line import line_files, load_line
from metrosim.core.schedule import build_timetable
from metrosim.core.scoring import GRADES
from metrosim.core.sim import BUTTONS
from metrosim.input.bindings import ACTION_NAMES, DEFAULT_KEYS, hotas_x_profile
from metrosim.testing import Playtest, make_game

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"
SOURCE = ROOT / "src" / "metrosim"
SKILLS = ROOT / ".claude" / "skills"
MEDIA_TYPES = {".png", ".jpg", ".jpeg", ".webp", ".ogg", ".wav", ".ttf", ".otf"}

MARKDOWN = sorted(
    [
        ROOT / "README.md",
        ROOT / "AGENTS.md",
        ROOT / "CLAUDE.md",
        ROOT / "extensions" / "README.md",
        SOURCE / "data" / "assets" / "README.md",
        *DOCS.glob("*.md"),
        *SKILLS.glob("*/SKILL.md"),
    ]
)


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def name_of(path: Path) -> str:
    return str(path.relative_to(ROOT))


def section(text: str, heading: str) -> str:
    """The part of a Markdown text under ``heading``, up to the next heading of that level."""
    start = text.index(f"\n{heading}\n") + 1
    level = heading.split(" ")[0]
    following = re.search(rf"^{level} ", text[start + len(heading) :], re.M)
    end = start + len(heading) + following.start() if following else len(text)
    return text[start:end]


def code_blocks(text: str, language: str) -> list[str]:
    """The content of every fenced code block of one language."""
    return re.findall(rf"^ *```+ ?{language}\n(.*?)^ *```+ *$", text, re.M | re.S)


def without_code(text: str) -> str:
    """Markdown without its code blocks and inline code (for looking at links)."""
    text = re.sub(r"^ *```.*?^ *``` *$", "", text, flags=re.M | re.S)
    return re.sub(r"`[^`\n]*`", "", text)


def anchors(text: str) -> set[str]:
    """The link targets GitHub makes from the headings of a Markdown text."""
    found: set[str] = set()
    for heading in re.findall(r"^#{1,6} +(.+?) *$", without_fences(text), re.M):
        heading = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", heading)  # links: keep the text
        anchor = re.sub(r"[^\w\- ]", "", heading.lower()).replace(" ", "-")
        number, unique = 0, anchor
        while unique in found:
            number += 1
            unique = f"{anchor}-{number}"
        found.add(unique)
    return found


def without_fences(text: str) -> str:
    return re.sub(r"^ *```.*?^ *``` *$", "", text, flags=re.M | re.S)


# ---------------------------------------------------------------------- links
@pytest.mark.parametrize("path", MARKDOWN, ids=name_of)
def test_links_lead_somewhere(path):
    text = read(path)
    own_anchors = anchors(text)
    problems = []
    for target in re.findall(r"\]\(([^)\s]+)\)", without_code(text)):
        if target.startswith(("http://", "https://", "mailto:")):
            continue
        file_part, _, anchor = target.partition("#")
        other = (path.parent / file_part).resolve() if file_part else path
        if not other.exists():
            problems.append(f"{target}: there is no such file")
        elif anchor and other.suffix == ".md":
            known = own_anchors if other == path else anchors(read(other))
            if anchor not in known:
                problems.append(f"{target}: there is no such heading")
    assert not problems, f"{name_of(path)}: " + "; ".join(problems)


def test_the_tests_know_all_the_documents():
    assert len(MARKDOWN) >= 12
    assert all(path.is_file() for path in MARKDOWN)
    # CLAUDE.md pulls AGENTS.md in.
    assert "@AGENTS.md" in read(ROOT / "CLAUDE.md")


def test_anchors_follow_the_rules_of_github():
    text = "# A\n## Lesson 8 - Your own pictures\n### `[style]`: how it looks\n## A\n"
    assert anchors(text) == {"a", "lesson-8---your-own-pictures", "style-how-it-looks", "a-1"}


# ----------------------------------------------------------- the API reference
REFERENCE = read(DOCS / "api-reference.md")


def emitted_events() -> set[str]:
    """Every event name that the code passes to ``emit(...)``."""
    names = set()
    for path in SOURCE.rglob("*.py"):
        for node in ast.walk(ast.parse(read(path))):
            if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)):
                continue
            if node.func.attr == "emit" and node.args and isinstance(node.args[0], ast.Constant):
                names.add(node.args[0].value)
    return names


def test_every_event_is_in_the_reference():
    documented = set(re.findall(r"^\| `([a-z_]+)` \|", section(REFERENCE, "## Events"), re.M))
    emitted = emitted_events()
    assert len(emitted) > 40
    assert emitted - documented == set(), "events without documentation"
    assert documented - emitted == set(), "documented events that never happen"


#: Members that only the game itself uses.
INTERNAL = {"release_owned"}


def test_every_member_of_the_game_is_in_the_reference():
    game = make_game()
    public = {name for name in dir(game) if not name.startswith("_")} - INTERNAL
    missing = sorted(name for name in public if f"game.{name}" not in REFERENCE)
    assert missing == []


def test_every_member_of_a_scenario_is_in_the_reference():
    text = section(REFERENCE, "## Scenarios")
    public = {name for name in dir(Scenario) if not name.startswith("_")}
    assert sorted(name for name in public if f"`{name}" not in text and name not in text) == []
    for name in ("title", "description", "trigger", "chance", "once", "pauses_timetable"):
        assert f"| `{name}` |" in text, "the settings table"


def test_the_director_and_the_robot_are_in_the_reference():
    text = section(REFERENCE, "## The director")
    used_by_the_game = {"update", "opportunity", "scenario_ended", "owner_failed"}
    public = {name for name in dir(Director) if not name.startswith("_")} - used_by_the_game
    assert sorted(name for name in public if f"director.{name}" not in text) == []

    play = Playtest()
    public = {name for name in dir(play) if not name.startswith("_")}
    assert sorted(name for name in public if f"play.{name}" not in REFERENCE) == []


def test_sounds_buttons_and_levels_are_in_the_reference():
    sounds = section(REFERENCE, "## Sounds")
    assert sorted(name for name in synth.SOUNDS if f"`{name}`" not in sounds) == []
    buttons = section(REFERENCE, "## Buttons")
    assert sorted(name for name in BUTTONS if f"`{name}`" not in buttons) == []
    director = section(REFERENCE, "## The director")
    for level, chance in LEVELS.items():
        assert f"| `{level}` | {chance * 100:.0f}" in director, level


def test_the_points_table_shows_the_real_numbers():
    for text in (section(REFERENCE, "## The score"), section(README, "## How you are judged")):
        for _, points, _ in rules.STOP_BANDS:
            assert f"+{points}" in text
        for points in (rules.SMOOTH_STOP_POINTS, rules.ON_TIME_POINTS, rules.SLIGHTLY_LATE_POINTS):
            assert f"+{points}" in text
        for penalty in (
            rules.VERY_LATE_PENALTY,
            rules.EARLY_DEPARTURE_PENALTY,
            rules.SHORT_DWELL_PENALTY,
            rules.LEFT_BEHIND_PENALTY,
            rules.LEFT_BEHIND_MAX,
            rules.DOORS_BLOCKED_PENALTY,
            rules.OVERSPEED_TRIP_PENALTY,
            rules.HARSH_PENALTY,
            rules.EMERGENCY_BRAKE_PENALTY,
            rules.MISSED_STATION_PENALTY,
            rules.RED_SIGNAL_PENALTY,
            rules.COLLISION_PENALTY,
        ):
            assert f"-{penalty}" in text, penalty
    assert f"A ({GRADES[0][0] * 100:.0f} %" in section(README, "## How you are judged")


# ------------------------------------------------------------ quoted examples
GUIDE = read(DOCS / "extension-guide.md")


@pytest.mark.parametrize(
    "path", sorted((DOCS / "examples").glob("*.py")), ids=lambda path: path.stem
)
def test_the_guide_quotes_the_example_files_word_for_word(path):
    blocks = [block.strip() for block in code_blocks(GUIDE, "python")]
    assert read(path).strip() in blocks, (
        f"docs/extension-guide.md does not show docs/examples/{path.name} as it is - "
        "copy the file into the guide again"
    )


def test_the_guide_quotes_the_example_test():
    blocks = [block.strip() for block in code_blocks(GUIDE, "python")]
    assert read(DOCS / "examples" / "tests" / "test_lost_teddy.py").strip() in blocks


def test_the_example_line_is_quoted_and_can_be_driven():
    example = DOCS / "examples" / "lines" / "toytown.toml"
    assert read(example).strip() in [block.strip() for block in code_blocks(LINES, "toml")]
    line = load_line("toytown", extra_directories=[example.parent])
    names = [station.name for station in line.stations]
    assert names == ["Castle Street", "Marzipan Square", "Zoo"]
    assert line.scenery_at(line.terminus.position) == "surface"
    assert line.speed_limit_kmh_at(line.terminus.position - 50) == 30

    play = Playtest(line)
    assert play.drive_until(lambda: play.sim.finished, timeout=900)
    assert play.game.score.total == play.game.score.possible


def test_the_train_table_of_the_lines_page_can_be_loaded(tmp_path):
    """The ``[train]`` example of docs/lines.md is a complete, working train."""
    (train,) = [block for block in code_blocks(LINES, "toml") if block.startswith("[train]")]
    stations = '[[stations]]\nname = "One"\n[[stations]]\nname = "Two"\ndistance = 900\n'
    (tmp_path / "own.toml").write_text(f'name = "O"\n{train}\n{stations}', encoding="utf-8")
    line = load_line("own", extra_directories=[tmp_path])
    assert line.train.name == "Toy train" and line.train.length == 48.0
    assert line.train.style["stripe"] == "#FFFFFF"


# ------------------------------------------------------------------ the README
README = read(ROOT / "README.md")
LINES = read(DOCS / "lines.md")
ASSETS = read(DOCS / "assets.md")


def load_snippet(tmp_path: Path, number: int) -> Path:
    """One of the Python examples of the README, saved as an extension file."""
    snippets = code_blocks(section(README, "## Write your own extension"), "python")
    path = tmp_path / f"snippet_{number}.py"
    path.write_text(snippets[number], encoding="utf-8")
    return path


def test_the_first_example_of_the_readme_works(tmp_path):
    play = Playtest(extensions=[load_snippet(tmp_path, 0)])
    play.drive_to_next_station()
    assert "Hello, Béta tér!" in play.said


def test_the_scenario_of_the_readme_works(tmp_path):
    play = Playtest(extensions=[load_snippet(tmp_path, 1)])
    play.drive_to_next_station()
    scenario = play.start_scenario("lost_teddy")
    before = play.game.score.total
    assert "teddy" in play.sim.holds
    play.leave_cab()
    play.walk_to(scenario.teddy)
    play.press("action")
    assert scenario.outcome == "success"
    assert play.game.score.total == before + 80
    assert "teddy" not in play.sim.holds


def test_every_option_of_the_command_line_is_in_the_readme():
    options = [
        option
        for action in build_parser()._actions
        for option in action.option_strings
        if option.startswith("--") and option not in ("--help", "--version")
    ]
    assert len(options) > 15
    assert sorted(option for option in options if option not in README) == []


KEY_NAMES = {
    "up": "↑",
    "down": "↓",
    "left": "←",
    "right": "→",
    "escape": "Esc",
    "backspace": "Backspace",
    "space": "Space",
}


def test_the_keys_of_the_readme_are_the_real_ones():
    keys = section(README, "## Keys")
    for action, names in DEFAULT_KEYS.items():
        name = KEY_NAMES.get(names[0], names[0].upper())
        assert f"`{name}`" in keys, f"{action}: the key {name} is missing"


def test_the_joystick_table_of_the_readme_is_the_real_layout():
    table = section(README, "### Thrustmaster T.Flight Hotas X")
    profile = hotas_x_profile()
    assert len(profile.buttons) == 12
    for action, (button,) in profile.buttons.items():
        (row,) = re.findall(rf"^\| Button {button + 1}\b.*$", table, re.M)
        wanted = ACTION_NAMES[action].lower().replace(" (hold)", "")
        assert wanted in row.lower(), f"button {button + 1} should be: {wanted}"


def test_every_line_is_in_the_tables():
    shipped = sorted(line_files())
    assert shipped == ["budapest_m1", "budapest_m2", "paris_m1"]
    for line_id in shipped:
        line = load_line(line_id)
        length = (line.terminus.position - line.origin.position) / 1000.0
        minutes = round(build_timetable(line).duration / 60.0)
        for name, text in (("README.md", README), ("docs/lines.md", LINES)):
            (row,) = re.findall(rf"^\| `{line_id}` \|.*$", text, re.M)
            assert f"| {len(line.stations)} |" in row, f"{name}: stations of {line_id}"
            assert f"| {length:.1f} km |" in row, f"{name}: length of {line_id}"
        (row,) = re.findall(rf"^\| `{line_id}` \|.*$", LINES, re.M)
        assert f"| {minutes} min |" in row, f"docs/lines.md: timetable of {line_id}"


def test_the_readme_lists_the_scenarios_that_come_with_the_game():
    game = make_game(builtin=True)
    surprises = section(README, "## Surprises")
    titles = [scenario.display_title() for scenario in game.director.scenarios]
    assert len(titles) == 6
    assert sorted(title for title in titles if f"**{title}**" not in surprises) == []


# ------------------------------------------------------------------- commands
def commands(prefix: str) -> list[tuple[str, str]]:
    """Every command in a ``bash`` block of any document that starts with ``prefix``."""
    found = []
    for path in MARKDOWN:
        for block in code_blocks(read(path), "bash"):
            for line in block.splitlines():
                line = line.strip()
                if line.startswith(prefix):
                    found.append((name_of(path), line))
    return found


def test_the_game_commands_in_the_documents_exist():
    found = commands("uv run metrosim")
    assert len(found) > 10
    parser = build_parser()
    for where, command in found:
        arguments = shlex.split(command, comments=True)[3:]
        try:
            parser.parse_args(arguments)
        except SystemExit as stop:
            # --help ends with 0; anything else is an option that does not exist.
            assert stop.code == 0, f"{where}: {command}"


def test_the_voice_commands_in_the_documents_exist():
    spec = importlib.util.spec_from_file_location(
        "voice_announcements", ROOT / "tools" / "voice_announcements.py"
    )
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    found = [
        (where, command)
        for where, command in commands("uv run")
        if "tools/voice_announcements.py" in command
    ]
    assert len(found) >= 3
    for where, command in found:
        words = shlex.split(command)
        arguments = words[words.index("tools/voice_announcements.py") + 1 :]
        try:
            tool.build_parser().parse_args(arguments)
        except SystemExit:
            pytest.fail(f"{where}: {command}")
    # The voices the documents name are the ones the script picks.
    for voice in tool.VOICES.values():
        if not voice.startswith("en_"):
            assert voice in ASSETS


# ------------------------------------------------------------------ the media
def test_sounds_and_announcements_are_explained_for_people_with_files():
    sounds = section(ASSETS, "## Sounds")
    assert sorted(name for name in [*synth.SOUNDS, *synth.LOOPS] if f"`{name}`" not in sounds) == []
    for kind in synth.MOTOR_PITCH:
        assert f"motor_{kind}_0" in sounds
    for line_id in line_files():
        assert f"`{line_id}`" in section(ASSETS, "## Announcements")


@pytest.mark.parametrize(
    "folder",
    [SOURCE / "data" / "assets", DOCS / "examples" / "assets"],
    ids=name_of,
)
def test_every_media_file_has_its_credits(folder):
    credits = read(folder / "CREDITS.md")
    media = [path for path in folder.rglob("*") if path.suffix.lower() in MEDIA_TYPES]
    missing = [
        str(path.relative_to(folder))
        for path in media
        if f"`{path.relative_to(folder).as_posix()}`" not in credits
    ]
    assert missing == [], f"add these files to {name_of(folder / 'CREDITS.md')}"


def test_the_players_own_media_stay_out_of_git():
    ignored = read(ROOT / ".gitignore").splitlines()
    assert "/assets/" in ignored and "/voices/" in ignored


# ------------------------------------------------------------------ the skills
def test_every_skill_has_a_name_and_says_when_to_use_it():
    folders = sorted(path for path in SKILLS.iterdir() if path.is_dir())
    assert [folder.name for folder in folders] == [
        "add-media",
        "add-metro-line",
        "check-visuals",
        "create-extension",
    ]
    agents = read(ROOT / "AGENTS.md")
    for folder in folders:
        text = read(folder / "SKILL.md")
        assert text.startswith("---\n"), "front matter comes first"
        front = text.split("---\n")[1]
        assert f"name: {folder.name}\n" in front
        (description,) = re.findall(r"^description: (.+)$", front, re.M)
        assert len(description) > 80
        assert re.search(r"\bUse (when|after)\b", description), "says when to use it"
        assert f"`{folder.name}`" in agents, "AGENTS.md lists the skill"
