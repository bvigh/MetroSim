# Assets that ship with the game

The game draws its pictures and synthesises its sounds itself, so this folder
is (almost) empty on purpose.  Files placed here - or in an `assets` folder
next to where you start the game - replace the built-in pictures and sounds:

```
sprites/<kind>.png            picture for actors of that kind ("cat", "unicorn" ...)
sprites/<kind>_<state>.png    ... while they are in that state ("cat_eat")
sounds/<name>.ogg             replaces a built-in sound ("horn", "meow" ...)
announcements/<text>.ogg      a recorded announcement
fonts/game.ttf                the font of the whole game
```

See `docs/assets.md` in the repository for the details and for where to get
or how to generate such files.

Everything that is added to *this* folder ships with the game and must be
listed in `CREDITS.md` with its author, source and licence.
