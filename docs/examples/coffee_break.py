"""A driver who dreams of coffee: timers and the setup() function."""

DREAMS = ["I could do with a coffee...", "Only a few more stations.", "Is it lunchtime yet?"]


def setup(game):
    # Called once when the extension is loaded.
    game.every(90, daydream)


def daydream(game):
    if game.train.is_moving and game.chance(0.5):
        game.say(game.random.choice(DREAMS), who=game.driver, style="thought")
