"""The simulation core: everything that happens in the game world.

Nothing in this package imports pygame.  That is on purpose:

* the rules of the game can be unit-tested without opening a window, and
* extensions can be tested with plain ``pytest``.

The ``metrosim.ui`` package *draws* what this package *simulates*.
"""
