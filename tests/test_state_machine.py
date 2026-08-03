import random

from dajuzhi.state_machine import PetStateMachine


def test_drag_interrupts_any_state_and_release_returns_to_idle():
    machine = PetStateMachine(state="sleep")
    machine.drag_started()
    assert machine.state == "drag"
    assert machine.mood == 68

    machine.drag_released()
    assert machine.state == "idle_stand"


def test_petting_increases_mood_and_ends_in_idle():
    machine = PetStateMachine(mood=98)
    machine.pet_started()
    assert machine.state == "pet_happy"
    assert machine.mood == 100

    machine.pet_ended()
    assert machine.state == "idle_stand"


def test_one_shot_animations_follow_approved_transitions():
    machine = PetStateMachine(state="sleep", rng=random.Random(2))
    machine.animation_finished()
    assert machine.state == "stretch"

    machine.animation_finished()
    assert machine.state == "idle_stand"

    machine.transition("pounce")
    machine.animation_finished()
    assert machine.state == "idle_stand"


def test_idle_decision_is_deterministic_with_injected_random_source():
    machine = PetStateMachine(rng=random.Random(1))
    assert machine.decide() == "walk"
    assert machine.state == "walk"


def test_mood_is_clamped_during_decay_and_events():
    machine = PetStateMachine(mood=1)
    machine.decay_mood(3)
    assert machine.mood == 0

    for _ in range(30):
        machine.pet_started()
    assert machine.mood == 100


def test_high_mood_reduces_sleep_weight_and_increases_affection_weight():
    low = PetStateMachine(mood=25).decision_weights("idle_sit")
    high = PetStateMachine(mood=90).decision_weights("idle_sit")
    assert high["sleep"] < low["sleep"]

    low_idle = PetStateMachine(mood=25).decision_weights("idle_stand")
    high_idle = PetStateMachine(mood=90).decision_weights("idle_stand")
    assert high_idle["rub"] > low_idle["rub"]


def test_idle_cat_is_more_likely_to_rest_than_start_walking():
    weights = PetStateMachine().decision_weights("idle_stand")
    assert weights["idle_stand"] > weights["walk"]


def test_curious_pounce_probability_applies_playfulness_modifier():
    class CapturingRandom:
        def __init__(self):
            self.weights = None

        def choices(self, values, weights):
            self.weights = weights
            return ["walk"]

    rng = CapturingRandom()
    machine = PetStateMachine(state="curious", rng=rng)

    machine.animation_finished()

    assert rng.weights[0] == 0.18


def test_run_arrival_uses_same_rest_transition_as_walk():
    machine = PetStateMachine(state="run", rng=random.Random(1))

    next_state = machine.destination_reached()

    assert next_state in {"idle_stand", "idle_sit"}
    assert machine.state == next_state
