# Your extensions

Every `.py` file in this folder is loaded when the game starts from the
folder above - and again when you press **F5** during a drive.

1. Copy [`_template.py`](_template.py) and give the copy a name without the
   underscore, for example `party_train.py`.  (Files that begin with `_` are
   not loaded; that is why the template can stay here.)
2. Start the game: `uv run metrosim`
3. Change your file, press **F5**, look.  **F2** starts a scenario by hand,
   **F3** shows what the game is doing and every mistake it found.

A mistake in an extension never breaks the game: you get a red note with the
file and the line number, and the full error in the terminal.

- [The extension guide](../docs/extension-guide.md) - nine lessons, from four
  lines to a tested scenario.
- [The API reference](../docs/api-reference.md) - every event and method.
- [The built-in extensions](../src/metrosim/extensions) - bigger examples.

Tests for your extensions go into `extensions/tests` (the game does not look
into sub-folders) and run with `uv run pytest extensions/tests` -
[lesson 7](../docs/extension-guide.md#lesson-7---testing-your-extension) shows how.
