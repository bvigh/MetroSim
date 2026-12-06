"""Tests for finding and loading extension files."""

import sys
import textwrap
import types

import pytest

from metrosim.api import Scenario, on
from metrosim.api import loader as loader_module
from metrosim.testing import STEP, make_game

GOOD = """
    from metrosim.api import Scenario, on
    from metrosim.extensions.hungry_cat import HungryCat  # imported, not ours

    calls = []

    class PartyTrain(Scenario):
        title = "Party train"
        trigger = "manual"

    @on("horn")
    def honk_back(game, event):
        calls.append("{reply}")

    def setup(game):
        game.party_ready = True
"""

BROKEN = """
    from metrosim.api import Scenario

    class Oops(Scenario)
        title = "The colon is missing"
"""


def write(folder, name: str, text: str, **values) -> None:
    (folder / name).write_text(textwrap.dedent(text).format(**values), encoding="utf-8")


@pytest.fixture
def game():
    return make_game(strict=False)


@pytest.fixture(autouse=True)
def tidy_python():
    """Loading folders changes ``sys.path`` and ``sys.modules``: undo that after each test."""
    path = list(sys.path)
    modules = set(sys.modules)
    yield
    sys.path[:] = path
    for name in set(sys.modules) - modules:
        del sys.modules[name]


class TestBuiltInExamples:
    def test_all_examples_load(self, game):
        extensions = game.extensions.load_builtin()
        assert [extension.name for extension in extensions] == [
            "announcements",
            "bomb_on_train",
            "fire_at_station",
            "hungry_cat",
            "passenger_chatter",
            "police_chase",
            "stopped_train",
            "tunnel_emergency",
        ]
        assert all(extension.ok and extension.builtin for extension in extensions)
        assert game.errors == []
        assert sorted(scenario.scenario_name() for scenario in game.extensions.scenarios) == [
            "bomb_on_train",
            "fire_at_station",
            "hungry_cat",
            "police_chase",
            "stopped_train_ahead",
            "tunnel_emergency",
        ]

    def test_every_example_scenario_describes_itself(self, game):
        game.extensions.load_builtin()
        for scenario in game.extensions.scenarios:
            assert scenario.title, scenario
            assert scenario.description, scenario
            assert scenario.trigger in ("station", "departure", "tunnel"), scenario
            assert (sys.modules[scenario.__module__].__doc__ or "").startswith("Scenario:")

    def test_every_example_starts_with_an_explanation(self, game):
        for extension in game.extensions.load_builtin():
            assert len((extension.module.__doc__ or "").strip()) > 80, extension.name

    def test_only_some(self, game):
        extensions = game.extensions.load_builtin(only=["hungry_cat"])
        assert [extension.name for extension in extensions] == ["hungry_cat"]
        assert len(game.director.scenarios) == 1

    def test_the_chatter_extension_is_made_of_handlers(self, game):
        (chatter,) = game.extensions.load_builtin(only=["passenger_chatter"])
        assert chatter.scenarios == [] and len(chatter.handlers) >= 10
        assert ("harsh_braking", "hard_stop") in chatter.handlers or any(
            event == "harsh_braking" for event, _name in chatter.handlers
        )


class TestLoadingFiles:
    def test_a_file_with_a_scenario_a_handler_and_setup(self, game, tmp_path):
        write(tmp_path, "party.py", GOOD, reply="toot")
        extension = game.extensions.load_file(tmp_path / "party.py")

        assert extension.ok and extension.name == "party" and not extension.builtin
        assert [scenario.__name__ for scenario in extension.scenarios] == ["PartyTrain"]
        assert extension.handlers == [("horn", "honk_back")]
        assert game.party_ready is True, "setup(game) was called"
        assert game.director.find("party_train") is extension.scenarios[0]
        assert [s.__name__ for s in game.director.scenarios] == ["PartyTrain"], (
            "things a file merely imports are not registered"
        )

        game.press("horn")
        assert extension.module.calls == ["toot"]

    def test_a_folder(self, game, tmp_path):
        write(tmp_path, "b_second.py", GOOD, reply="b")
        write(tmp_path, "a_first.py", GOOD, reply="a")
        write(tmp_path, "_helpers.py", "VALUE = 42")
        (tmp_path / "notes.txt").write_text("not Python")
        extensions = game.extensions.load_directory(tmp_path)
        assert [extension.name for extension in extensions] == ["a_first", "b_second"]

    def test_extensions_can_import_their_helper_files(self, game, tmp_path):
        write(tmp_path, "_helpers.py", "VALUE = 42")
        write(tmp_path, "uses_helper.py", "import _helpers\nANSWER = _helpers.VALUE")
        (extension,) = game.extensions.load_directory(tmp_path)
        assert extension.ok, extension.error
        assert extension.module.ANSWER == 42

    def test_a_missing_folder_is_not_a_problem(self, game, tmp_path):
        assert game.extensions.load_directory(tmp_path / "nowhere") == []
        assert game.errors == []

    def test_a_syntax_error_is_reported_and_the_rest_still_loads(self, game, tmp_path, capsys):
        problems = []
        game.events.subscribe("extension_error", problems.append)
        write(tmp_path, "a_broken.py", BROKEN)
        write(tmp_path, "b_fine.py", GOOD, reply="ok")
        broken, fine = game.extensions.load_directory(tmp_path)

        assert not broken.ok and "SyntaxError" in broken.error
        assert fine.ok
        assert len(game.errors) == 1 and problems[0].error is game.errors[0]
        assert game.errors[0].source == "a_broken.py, line 4"
        assert "a_broken.py" in capsys.readouterr().err
        assert "FAILED" in repr(broken)

    def test_an_error_while_importing_is_reported(self, game, tmp_path, capsys):
        write(tmp_path, "crash.py", "import this_module_does_not_exist")
        extension = game.extensions.load_file(tmp_path / "crash.py")
        assert "ModuleNotFoundError" in extension.error
        assert len(game.errors) == 1

    def test_an_error_in_setup_is_reported(self, game, tmp_path, capsys):
        write(tmp_path, "bad_setup.py", "def setup(game):\n    game.no_such_thing()")
        extension = game.extensions.load_file(tmp_path / "bad_setup.py")
        assert extension.ok, "the file itself is fine"
        assert "AttributeError" in game.errors[0].message
        assert game.errors[0].source == "bad_setup.py, line 2"

    def test_strict_games_refuse_broken_extension_files(self, tmp_path, capsys):
        write(tmp_path, "broken.py", BROKEN)
        with pytest.raises(AssertionError, match="broken.py"):
            make_game(extensions=[tmp_path / "broken.py"])

    def test_make_game_loads_files_and_folders(self, tmp_path):
        write(tmp_path, "party.py", GOOD, reply="x")
        assert len(make_game(extensions=[tmp_path / "party.py"]).director.scenarios) == 1
        assert len(make_game(extensions=[tmp_path]).director.scenarios) == 1


class TestReloading:
    def test_reload_reads_the_files_again(self, game, tmp_path):
        reloaded = []
        game.events.subscribe("extensions_reloaded", reloaded.append)
        write(tmp_path, "party.py", GOOD, reply="one")
        (first,) = game.extensions.load_directory(tmp_path)

        write(tmp_path, "party.py", GOOD.replace("Party train", "Disco train"), reply="two")
        (second,) = game.extensions.reload()

        assert second is not first and len(game.extensions.extensions) == 1
        assert game.director.find("party_train").title == "Disco train"
        assert len(game.director.scenarios) == 1
        game.press("horn")
        assert second.module.calls == ["two"] and first.module.calls == []
        assert reloaded[0].extensions == [second]

    def test_new_files_are_picked_up_and_deleted_ones_forgotten(self, game, tmp_path):
        write(tmp_path, "old.py", GOOD, reply="old")
        game.extensions.load_directory(tmp_path)
        (tmp_path / "old.py").unlink()
        write(tmp_path, "new.py", "from metrosim.api import Scenario\nclass Fresh(Scenario): pass")
        (extension,) = game.extensions.reload()
        assert extension.name == "new"
        assert [scenario.__name__ for scenario in game.director.scenarios] == ["Fresh"]

    def test_a_running_scenario_from_a_reloaded_file_is_stopped(self, game, tmp_path):
        write(tmp_path, "party.py", GOOD, reply="x")
        game.extensions.load_directory(tmp_path)
        scenario = game.director.start("party_train")
        game.extensions.reload()
        assert scenario.outcome == "finished" and game.director.active is None

    def test_a_mistake_made_while_the_game_runs_can_be_fixed(self, game, tmp_path, capsys):
        write(tmp_path, "party.py", GOOD, reply="x")
        game.extensions.load_directory(tmp_path)
        write(tmp_path, "party.py", BROKEN)
        (broken,) = game.extensions.reload()
        assert not broken.ok and game.director.scenarios == []
        write(tmp_path, "party.py", GOOD, reply="fixed")
        (fixed,) = game.extensions.reload()
        assert fixed.ok and len(game.director.scenarios) == 1

    def test_helper_files_are_read_again_too(self, game, tmp_path):
        write(tmp_path, "_helpers.py", "VALUE = 1")
        write(tmp_path, "uses_helper.py", "import _helpers\nANSWER = _helpers.VALUE")
        game.extensions.load_directory(tmp_path)
        write(tmp_path, "_helpers.py", "VALUE = 2222")
        (extension,) = game.extensions.reload()
        assert extension.module.ANSWER == 2222

    def test_built_in_examples_are_reloaded_as_well(self, game):
        game.extensions.load_builtin(only=["hungry_cat", "passenger_chatter"])
        handlers = len(game.events._handlers.get("horn", []))
        extensions = game.extensions.reload()
        assert sorted(extension.name for extension in extensions) == [
            "hungry_cat",
            "passenger_chatter",
        ]
        assert len(game.director.scenarios) == 1
        assert len(game.events._handlers.get("horn", [])) == handlers, "no handler is doubled"


class TestOtherWaysIn:
    def test_load_module(self, game):
        module = types.ModuleType("my_test_extension")
        calls = []

        class Local(Scenario):
            pass

        @on("horn")
        def honk(game, event):
            calls.append(event.name)

        Local.__module__ = honk.__module__ = module.__name__
        module.Local = Local
        module.honk = honk
        extension = game.extensions.load_module(module)
        assert extension.name == "my_test_extension"
        assert extension.scenarios == [Local]
        game.press("horn")
        assert calls == ["horn"]

    def test_installed_packages_can_bring_extensions(self, game, monkeypatch, capsys):
        module = types.ModuleType("plugin_module")

        class FromPackage(Scenario):
            pass

        FromPackage.__module__ = module.__name__
        module.FromPackage = FromPackage

        class GoodEntryPoint:
            name = "good_plugin"

            def load(self):
                return module

        class BadEntryPoint:
            name = "bad_plugin"

            def load(self):
                raise ImportError("this plugin is broken")

        def entry_points(group):
            assert group == loader_module.ENTRY_POINT_GROUP
            return [GoodEntryPoint(), BadEntryPoint()]

        monkeypatch.setattr(loader_module.metadata, "entry_points", entry_points)
        good, bad = game.extensions.load_entry_points()
        assert good.ok and good.scenarios == [FromPackage]
        assert not bad.ok and "broken" in bad.error

    def test_summary(self, game, tmp_path, capsys):
        game.extensions.load_builtin(only=["hungry_cat", "passenger_chatter"])
        write(tmp_path, "broken.py", BROKEN)
        write(tmp_path, "empty.py", "X = 1")
        game.extensions.load_directory(tmp_path)
        summary = game.extensions.summary()
        assert "hungry_cat (built-in): hungry_cat" in summary
        assert "event handler(s)" in summary
        assert "! broken" in summary and "SyntaxError" in summary
        assert "nothing found" in summary


def test_handlers_of_a_loaded_extension_run_inside_the_game_loop(tmp_path):
    """A complete little extension, loaded from a file and played."""
    source = """
        from metrosim.api import on

        @on("doors_opened")
        def greet(game, event):
            game.say("Good morning " + event.station.name + "!", who=game.driver)
    """
    write(tmp_path, "greeter.py", source)
    game = make_game(extensions=[tmp_path / "greeter.py"])
    game.start()
    game.press("doors_open")
    for _ in range(round(3 / STEP)):
        game.update(STEP)
    assert game.driver.bubble.text == "Good morning Alfa!"
