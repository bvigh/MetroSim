"""Finding and loading extensions.

An extension is simply a Python file.  The loader imports it and looks for

* classes that inherit from :class:`~metrosim.api.Scenario`,
* functions marked with :func:`~metrosim.api.on`,
* an optional function ``setup(game)``.

Extensions are loaded from three places:

1. the examples that ship with the game (``metrosim/extensions``),
2. the ``extensions`` folder next to where you start the game
   (or the folders given with ``--extensions``),
3. installed Python packages that declare a ``metrosim.extensions`` entry point.

A mistake in one extension (even a syntax error) never stops the game: the
problem is reported and the other extensions keep working.

Files whose name starts with an underscore (``_helpers.py``) are not loaded as
extensions, but the extensions next to them can ``import`` them.
"""

from __future__ import annotations

import importlib
import inspect
import linecache
import pkgutil
import sys
import traceback
from dataclasses import dataclass, field
from importlib import metadata
from pathlib import Path
from types import ModuleType
from typing import TYPE_CHECKING

from .game import ExtensionError
from .scenario import HANDLER_MARK, Scenario

if TYPE_CHECKING:  # pragma: no cover
    from .game import Game

ENTRY_POINT_GROUP = "metrosim.extensions"


@dataclass
class Extension:
    """One loaded extension file."""

    name: str
    path: Path | None = None
    builtin: bool = False
    module: ModuleType | None = None
    scenarios: list[type[Scenario]] = field(default_factory=list)
    handlers: list[tuple[str, str]] = field(default_factory=list)
    error: str = ""

    @property
    def ok(self) -> bool:
        return not self.error

    def __repr__(self) -> str:
        if self.error:
            return f"<Extension {self.name}: FAILED ({self.error})>"
        return (
            f"<Extension {self.name}: {len(self.scenarios)} scenario(s), "
            f"{len(self.handlers)} handler(s)>"
        )


class ExtensionManager:
    """Loads extensions into a game."""

    def __init__(self, game: Game) -> None:
        self.game = game
        self.extensions: list[Extension] = []
        self.directories: list[Path] = []

    # ---------------------------------------------------------------- loading
    def load_builtin(self, only: list[str] | None = None) -> list[Extension]:
        """Load the example extensions that ship with the game."""
        package = importlib.import_module("metrosim.extensions")
        loaded = []
        for info in pkgutil.iter_modules(package.__path__):
            if info.name.startswith("_") or (only is not None and info.name not in only):
                continue
            extension = Extension(info.name, builtin=True)
            try:
                module = importlib.import_module(f"metrosim.extensions.{info.name}")
            except Exception as error:
                self._failed(extension, error)
            else:
                self._register(extension, module)
            loaded.append(extension)
        return loaded

    def load_directory(self, directory: Path | str) -> list[Extension]:
        """Load every ``*.py`` file in a folder (files starting with ``_`` are skipped)."""
        directory = Path(directory)
        if directory not in self.directories:
            self.directories.append(directory)
        if not directory.is_dir():
            return []
        # Extensions may import helper modules that live next to them.
        folder = str(directory.resolve())
        if folder not in sys.path:
            sys.path.append(folder)
        return [
            self.load_file(path)
            for path in sorted(directory.glob("*.py"))
            if not path.name.startswith("_")
        ]

    def load_file(self, path: Path | str) -> Extension:
        """Load one extension file."""
        path = Path(path)
        extension = Extension(path.stem, path=path)
        module_name = f"metrosim_user_extension_{path.stem}"
        module = ModuleType(module_name)
        module.__file__ = str(path)
        try:
            # Compiling the text ourselves (instead of a normal import) makes
            # sure that a file that was just saved is really read again.
            source = path.read_text(encoding="utf-8")
            linecache.checkcache(str(path))
            code = compile(source, str(path), "exec")
            sys.modules[module_name] = module
            exec(code, module.__dict__)
        except Exception as error:
            sys.modules.pop(module_name, None)
            self._failed(extension, error)
        else:
            self._register(extension, module)
        return extension

    def load_module(self, module: ModuleType, name: str | None = None) -> Extension:
        """Load an already imported module as an extension (handy in tests)."""
        extension = Extension(name or module.__name__.rsplit(".", 1)[-1])
        self._register(extension, module)
        return extension

    def load_entry_points(self) -> list[Extension]:
        """Load extensions from installed packages."""
        loaded = []
        for entry_point in metadata.entry_points(group=ENTRY_POINT_GROUP):
            extension = Extension(entry_point.name)
            try:
                module = entry_point.load()
            except Exception as error:
                self._failed(extension, error)
            else:
                self._register(extension, module)
            loaded.append(extension)
        return loaded

    def reload(self) -> list[Extension]:
        """Read all extension files again (key F5 in the game).

        Whatever the old versions put into the game (a running scenario,
        event handlers, timers) is removed first.
        """
        game = self.game
        old = list(self.extensions)
        for extension in old:
            if extension.path is None and not extension.builtin:
                continue  # from an installed package or a test: keep as it is
            if (
                game.director.active is not None
                and type(game.director.active) in extension.scenarios
            ):
                game.director.cancel()
            for scenario in extension.scenarios:
                game.director.unregister(scenario)
            game.release_owned(extension)
            self.extensions.remove(extension)

        loaded: list[Extension] = []
        for extension in old:
            if extension.builtin:
                loaded.append(self._reload_builtin(extension))
        # Helper modules next to the extensions must be read again, too.
        folders = {str(directory.resolve()) for directory in self.directories}
        for name, module in list(sys.modules.items()):
            file = getattr(module, "__file__", None)
            if isinstance(file, str) and str(Path(file).parent.resolve()) in folders:
                del sys.modules[name]
        importlib.invalidate_caches()
        for directory in list(self.directories):
            loaded.extend(self.load_directory(directory))
        game.events.emit("extensions_reloaded", extensions=loaded)
        return loaded

    def _reload_builtin(self, old: Extension) -> Extension:
        extension = Extension(old.name, builtin=True)
        try:
            if old.module is not None:
                module = importlib.reload(old.module)
            else:
                module = importlib.import_module(f"metrosim.extensions.{old.name}")
        except Exception as error:
            self._failed(extension, error)
        else:
            self._register(extension, module)
        return extension

    # --------------------------------------------------------------- internals
    def _register(self, extension: Extension, module: ModuleType) -> None:
        game = self.game
        extension.module = module
        self.extensions.append(extension)
        for name, thing in list(vars(module).items()):
            if getattr(thing, "__module__", None) != module.__name__:
                continue  # imported from somewhere else
            if inspect.isclass(thing) and issubclass(thing, Scenario) and thing is not Scenario:
                game.director.register(thing)
                extension.scenarios.append(thing)
            elif inspect.isfunction(thing) and hasattr(thing, HANDLER_MARK):
                for event_name in getattr(thing, HANDLER_MARK):
                    self._subscribe(extension, event_name, thing)
                    extension.handlers.append((event_name, name))
        setup = getattr(module, "setup", None)
        if inspect.isfunction(setup) and setup.__module__ == module.__name__:
            game._call(extension, setup, game)

    def _subscribe(self, extension: Extension, event_name: str, function) -> None:
        game = self.game

        def deliver(event) -> None:
            game._call(extension, function, game, event)

        game.events.subscribe(event_name, deliver, owner=extension)

    def _failed(self, extension: Extension, error: Exception) -> None:
        extension.error = f"{type(error).__name__}: {error}"
        self.extensions.append(extension)
        details = "".join(traceback.format_exception(type(error), error, error.__traceback__))
        line = ""
        if isinstance(error, SyntaxError) and error.lineno:
            line = f", line {error.lineno}"
        source = f"{extension.path.name if extension.path else extension.name}{line}"
        problem = ExtensionError(source, extension.error, details, self.game.time)
        self.game.errors.append(problem)
        print(f"[metrosim] Could not load the extension {source}:\n{details}", file=sys.stderr)
        self.game.events.emit("extension_error", error=problem)

    # ------------------------------------------------------------------ views
    @property
    def scenarios(self) -> list[type[Scenario]]:
        """All scenario classes that were loaded."""
        return list(self.game.director.scenarios)

    def summary(self) -> str:
        """A short text describing what was loaded."""
        lines = []
        for extension in self.extensions:
            origin = "built-in" if extension.builtin else str(extension.path or "package")
            if extension.error:
                lines.append(f"  ! {extension.name} ({origin}): {extension.error}")
                continue
            parts = [scenario.scenario_name() for scenario in extension.scenarios]
            if extension.handlers:
                parts.append(f"{len(extension.handlers)} event handler(s)")
            lines.append(f"  - {extension.name} ({origin}): {', '.join(parts) or 'nothing found'}")
        return "\n".join(lines)
