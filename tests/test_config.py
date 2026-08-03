from dajuzhi.config import (
    ANIMATIONS,
    AUTONOMY_DECISION_MAX_MS,
    AUTONOMY_DECISION_MIN_MS,
    CURSOR_CURIOSITY_BASE_CHANCE,
    PERSONALITY,
    RUN_SPEED_PX_S,
    WALK_SPEED_PX_S,
    WINDOW_HEIGHT,
    WINDOW_WIDTH,
)


EXPECTED_FRAME_COUNTS = {
    "idle_stand": 4,
    "idle_sit": 4,
    "walk": 8,
    "run": 6,
    "sleep": 4,
    "pet_happy": 6,
    "drag": 4,
    "curious": 4,
    "pounce": 6,
    "rub": 6,
    "stretch": 6,
}


def test_animation_catalog_matches_approved_states_and_frame_counts():
    assert {name: spec.frame_count for name, spec in ANIMATIONS.items()} == (
        EXPECTED_FRAME_COUNTS
    )


def test_animation_intervals_are_positive_and_sleep_is_slow():
    assert all(spec.frame_interval_ms > 0 for spec in ANIMATIONS.values())
    assert ANIMATIONS["sleep"].frame_interval_ms == 300


def test_personality_values_are_normalized():
    assert all(0.0 <= value <= 1.0 for value in PERSONALITY.values())


def test_window_size_matches_specification():
    assert (WINDOW_WIDTH, WINDOW_HEIGHT) == (200, 200)


def test_autonomous_behavior_uses_calm_realistic_timing():
    assert (AUTONOMY_DECISION_MIN_MS, AUTONOMY_DECISION_MAX_MS) == (20_000, 60_000)
    assert (WALK_SPEED_PX_S, RUN_SPEED_PX_S) == (20.0, 50.0)
    assert CURSOR_CURIOSITY_BASE_CHANCE == 0.05
