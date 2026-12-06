"""Tests for actors, bubbles, dialogs, radio messages and effects."""

import pytest

from metrosim.core.driver import Driver
from metrosim.core.stage import (
    LINGER,
    Actor,
    Bubble,
    Dialog,
    Effect,
    Objective,
    RadioMessage,
    Stage,
)

DT = 0.1


def advance(stage: Stage, seconds: float, train_position: float = 0.0) -> None:
    for _ in range(round(seconds / DT)):
        stage.update(DT, train_position)


class TestBubble:
    def test_longer_texts_stay_longer(self):
        assert Bubble("Hi").duration < Bubble("x" * 80).duration

    def test_expires(self):
        bubble = Bubble("Hi", duration=1.0)
        bubble.age = 0.9
        assert not bubble.expired
        bubble.age = 1.0
        assert bubble.expired


class TestActor:
    def test_unknown_lane_is_rejected(self):
        with pytest.raises(ValueError, match="lane"):
            Actor("cat", 10.0, lane="ceiling")

    def test_extra_options_are_kept_in_data(self):
        actor = Actor("cat", 10.0, name="Tom", lives=9)
        assert actor.data == {"name": "Tom", "lives": 9}

    def test_say_shows_a_bubble_that_disappears(self):
        stage = Stage()
        cat = stage.add_actor(Actor("cat", 10.0))
        cat.say("Meow", duration=1.0)
        assert cat.bubble.text == "Meow"
        advance(stage, 1.2)
        assert cat.bubble is None

    def test_walk_to_arrives_and_calls_back_once(self):
        stage = Stage()
        cat = stage.add_actor(Actor("cat", 10.0))
        arrivals = []
        cat.walk_to(13.0, speed=2.0, then=lambda: arrivals.append(cat.x))
        advance(stage, 1.0)
        assert 11.5 < cat.x < 12.5 and cat.is_walking and cat.facing == 1
        advance(stage, 1.0)
        assert cat.x == 13.0 and not cat.is_walking
        advance(stage, 1.0)
        assert arrivals == [13.0]

    def test_walk_backwards_turns_around(self):
        stage = Stage()
        cat = stage.add_actor(Actor("cat", 10.0))
        cat.walk_to(5.0, speed=1.0)
        advance(stage, 1.0)
        assert cat.facing == -1 and cat.velocity < 0

    def test_walk_to_another_actor(self):
        stage = Stage()
        cat = stage.add_actor(Actor("cat", 10.0))
        bowl = stage.add_actor(Actor("bowl", 14.0))
        cat.walk_to(bowl, speed=4.0)
        advance(stage, 2.0)
        assert cat.is_near(bowl, 0.1)

    def test_constant_velocity_moves_an_actor(self):
        stage = Stage()
        train = stage.add_actor(Actor("train", 100.0, lane="track"))
        train.velocity = 5.0
        advance(stage, 2.0)
        assert train.x == pytest.approx(110.0)

    def test_riding_the_train_follows_it(self):
        stage = Stage()
        thief = stage.add_actor(Actor("thief", 90.0))
        thief.ride_train(offset=10.0)
        stage.update(DT, train_position=250.0)
        assert thief.lane == "train" and thief.x == 240.0

    def test_removed_actors_leave_the_stage(self):
        stage = Stage()
        cat = stage.add_actor(Actor("cat", 10.0))
        cat.remove()
        assert stage.actors_of("cat") == []
        advance(stage, 0.1)
        assert stage.actors == []

    def test_leave_fades_the_actor_out(self):
        stage = Stage()
        cat = stage.add_actor(Actor("cat", 10.0))
        cat.leave(after=1.0)
        cat.leave(after=5.0)  # asking again never makes it stay longer
        advance(stage, 0.8)
        assert cat.alive and cat.opacity < 0.5
        advance(stage, 0.3)
        assert stage.actors == []

    def test_distance_to_accepts_actors_numbers_and_the_driver(self):
        cat = Actor("cat", 10.0)
        driver = Driver()
        driver.x = 13.0
        assert cat.distance_to(12.0) == 2.0
        assert cat.distance_to(driver) == 3.0
        with pytest.raises(TypeError):
            cat.distance_to("somewhere")

    def test_nearest_actor(self):
        stage = Stage()
        near = stage.add_actor(Actor("cat", 10.0))
        stage.add_actor(Actor("dog", 14.0))
        hidden = stage.add_actor(Actor("ghost", 9.9))
        hidden.visible = False
        assert stage.nearest_actor(9.0) is near
        assert stage.nearest_actor(30.0) is None
        assert stage.nearest_actor(12.5, max_distance=5).kind == "dog"


class TestDialog:
    def test_kinds(self):
        assert Dialog("Read me").kind == "info"
        assert Dialog("Pick", ["a", "b"]).kind == "choice"
        assert Dialog("Press", button="horn").kind == "button"

    def test_at_most_four_choices(self):
        with pytest.raises(ValueError):
            Dialog("Pick", ["1", "2", "3", "4", "5"])

    def test_choosing_calls_back_and_closes(self):
        picked = []
        dialog = Dialog("Pick", ["a", "b"], on_choice=picked.append)
        assert not dialog.choose(5)
        assert dialog.choose(1)
        assert dialog.done and dialog.answer == 1 and dialog.answer_text == "b"
        assert picked == [1]
        assert not dialog.choose(0), "only one answer counts"

    def test_timeout(self):
        late = []
        dialog = Dialog("Pick", ["a"], timeout=1.0, on_timeout=lambda: late.append(True))
        dialog.update(0.6)
        assert not dialog.done and dialog.time_left == pytest.approx(0.4)
        dialog.update(0.6)
        assert dialog.done and dialog.timed_out and late == [True]
        assert not dialog.choose(0)

    def test_button_dialog_only_reacts_to_its_button(self):
        pressed = []
        dialog = Dialog("Call!", button="call_fire", on_choice=pressed.append)
        assert not dialog.choose(0)
        assert not dialog.press("horn")
        assert dialog.press("call_fire")
        assert dialog.done and pressed == [0]

    def test_dialogs_queue_up(self):
        stage = Stage()
        first = stage.show_dialog(Dialog("One", ["ok"]))
        second = stage.show_dialog(Dialog("Two", ["ok"]))
        assert stage.dialog is first
        first.choose(0)
        advance(stage, 0.1)
        assert stage.dialog is second
        second.choose(0)
        advance(stage, 0.1)
        assert stage.dialog is None


class TestMessagesAndEffects:
    def test_radio_messages_are_shown_one_after_another(self):
        stage = Stage()
        stage.add_message(RadioMessage("First", duration=1.0))
        stage.add_message(RadioMessage("Second", duration=1.0))
        assert stage.current_message.text == "First"
        advance(stage, 1.1)
        assert stage.current_message.text == "Second"
        advance(stage, 1.1)
        assert stage.current_message is None
        assert [message.text for message in stage.message_log] == ["First", "Second"]

    def test_effects_expire_and_shake_fades(self):
        stage = Stage()
        stage.add_effect(Effect("shake", duration=1.0, strength=2.0))
        assert stage.shake == pytest.approx(2.0)
        advance(stage, 0.5)
        assert 0.5 < stage.shake < 1.5
        advance(stage, 0.6)
        assert stage.effects == [] and stage.shake == 0.0

    def test_effect_on_the_train_moves_with_it(self):
        stage = Stage()
        effect = stage.add_effect(Effect("explosion", x=90.0, duration=5.0))
        effect.train_offset = 10.0
        stage.update(DT, train_position=300.0)
        assert effect.x == 290.0

    def test_voices_are_limited_to_three(self):
        stage = Stage()
        for number in range(5):
            stage.add_voice(f"line {number}", offset=5.0)
        assert [voice.bubble.text for voice in stage.voices] == ["line 2", "line 3", "line 4"]
        advance(stage, 10.0)
        assert stage.voices == []

    def test_objective_target_position(self):
        cat = Actor("cat", 42.0)
        assert Objective("Feed the cat", cat).target_x == 42.0
        assert Objective("Wait").target_x is None
        assert Objective("Go there", 7).target_x == 7.0


class TestOwnership:
    def test_remove_owned_cleans_up_after_a_scenario(self):
        stage = Stage()
        owner = object()
        mine = stage.add_actor(Actor("cat", 1.0, owner=owner))
        kept = stage.add_actor(Actor("statue", 2.0, owner=owner, keep=True))
        other = stage.add_actor(Actor("dog", 3.0))
        stage.show_dialog(Dialog("Mine", ["ok"], owner=owner))
        stage.show_dialog(Dialog("Queued", ["ok"], owner=owner))
        stage.show_dialog(Dialog("Somebody else's", ["ok"]))
        stage.objective = Objective("Do it", owner=owner)

        stage.remove_owned(owner)
        advance(stage, 0.1)
        assert mine.alive and mine.leaving is not None, "it lingers for a moment ..."
        assert mine.opacity == 1.0
        advance(stage, LINGER - 0.3)
        assert 0.0 < mine.opacity < 1.0, "... fades ..."
        advance(stage, 0.4)
        assert not mine.alive and kept.alive and other.alive, "... and is gone"
        assert kept.leaving is None and kept.opacity == 1.0
        assert stage.dialog is not None and stage.dialog.text == "Somebody else's"
        assert stage.objective is None

    def test_driver_helpers(self):
        driver = Driver()
        driver.give("cat food")
        assert driver.has("cat food") and not driver.has("fish")
        assert driver.take_item() == "cat food" and driver.item is None
        cat = Actor("cat", 2.0)
        driver.x = 1.0
        assert not driver.is_near(cat), "in the cab the driver is never 'near'"
        driver.in_cab = False
        assert driver.is_near(cat) and driver.is_outside
        driver.say("Here, kitty", duration=0.5)
        driver.update(0.6)
        assert driver.bubble is None
