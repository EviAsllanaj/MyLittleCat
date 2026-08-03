from dataclasses import FrozenInstanceError

import pytest

from dajuzhi.config import (
    BEHAVIOR_RECONSIDER_MAX_S,
    BEHAVIOR_RECONSIDER_MIN_S,
    DEBUG_PROFILE,
    GROOMING_COOLDOWN_S,
    GROOMING_ELIGIBLE_THRESHOLD,
    MICRO_ACTION_MAX_GAP_S,
    MICRO_ACTION_MIN_GAP_S,
    NEED_TICK_S,
    PRODUCTION_PROFILE,
)
from dajuzhi.needs import NeedState, circadian_activity_multiplier


def test_need_state_is_immutable():
    state = NeedState()

    with pytest.raises(FrozenInstanceError):
        state.energy = 0.0


def test_need_state_clamps_finite_constructor_values_to_normalized_range():
    state = NeedState(
        energy=1.2,
        arousal=-0.1,
        grooming_urge=2.0,
        social_interest=-5.0,
        disturbance=1.01,
    )

    assert state == NeedState(
        energy=1.0,
        arousal=0.0,
        grooming_urge=1.0,
        social_interest=0.0,
        disturbance=1.0,
    )


@pytest.mark.parametrize(
    "field",
    ["energy", "arousal", "grooming_urge", "social_interest", "disturbance"],
)
@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_need_state_rejects_non_finite_constructor_values(field, value):
    with pytest.raises(ValueError):
        NeedState(**{field: value})


def test_resting_restores_energy_and_calms_arousal_while_grooming_urge_grows():
    state = NeedState()

    updated = state.step(60.0, "RESTING")

    assert updated.energy == pytest.approx(0.7042)
    assert updated.arousal == pytest.approx(0.188)
    assert updated.grooming_urge == pytest.approx(0.4521)


def test_locomoting_consumes_energy_and_increases_grooming_urge():
    state = NeedState()

    updated = state.step(60.0, "LOCOMOTING")

    assert updated.energy == pytest.approx(0.6877)
    assert updated.arousal == pytest.approx(0.1958)
    assert updated.grooming_urge == pytest.approx(0.4581)


def test_grooming_uses_the_grooming_need_rate():
    updated = NeedState().step(60.0, "GROOMING")

    assert updated.energy == pytest.approx(0.6985)
    assert updated.arousal == pytest.approx(0.1958)
    assert updated.grooming_urge == pytest.approx(0.3441)


def test_cursor_impulse_clamps_arousal_and_disturbance_then_rest_decays_disturbance():
    state = NeedState(arousal=0.95, disturbance=0.90)

    startled = state.step(1.0, "RESTING", cursor_impulse=1.0)
    rested = startled.step(30.0, "RESTING")

    assert startled.arousal == 1.0
    assert startled.disturbance == 1.0
    assert rested.disturbance < startled.disturbance


def test_circadian_activity_peaks_morning_and_evening_and_dips_midday():
    assert circadian_activity_multiplier(7.0) >= 1.05
    assert circadian_activity_multiplier(21.0) >= 1.05
    assert circadian_activity_multiplier(14.0) <= 0.75


def test_circadian_activity_wraps_hours_into_a_24_hour_day():
    assert circadian_activity_multiplier(31.0) == pytest.approx(
        circadian_activity_multiplier(7.0)
    )
    assert circadian_activity_multiplier(-3.0) == pytest.approx(
        circadian_activity_multiplier(21.0)
    )


def test_circadian_activity_is_continuous_across_midnight():
    assert circadian_activity_multiplier(23.999) == pytest.approx(
        circadian_activity_multiplier(0.001), abs=0.001
    )


def test_delta_is_clamped_before_rate_scale_is_applied():
    updated = NeedState().step(200.0, "RESTING", rate_scale=2.0)

    assert updated.energy == pytest.approx(0.7168)
    assert updated.arousal == pytest.approx(0.152)
    assert updated.grooming_urge == pytest.approx(0.4584)


def test_positive_contact_and_drag_apply_exact_social_and_disturbance_impulses():
    contacted = NeedState().step(0.0, "RESTING", positive_contact=1.0)
    dragged = NeedState().step(0.0, "RESTING", dragged=True)

    assert contacted.social_interest == pytest.approx(0.73)
    assert dragged.social_interest == pytest.approx(0.59)
    assert dragged.arousal == pytest.approx(0.45)
    assert dragged.disturbance == pytest.approx(0.40)


def test_contact_and_drag_impulses_clamp_all_need_values():
    state = NeedState(
        arousal=0.90,
        grooming_urge=1.0,
        social_interest=0.98,
        disturbance=0.80,
    )

    updated = state.step(
        0.0,
        "RESTING",
        cursor_impulse=1.0,
        positive_contact=1.0,
        dragged=True,
    )

    assert updated.arousal == 1.0
    assert updated.grooming_urge == 1.0
    assert updated.social_interest == 1.0
    assert updated.disturbance == 1.0


def test_negative_cursor_and_contact_inputs_are_clamped_to_zero():
    state = NeedState(arousal=0.5, social_interest=0.5, disturbance=0.5)

    baseline = state.step(0.0, "RESTING")
    updated = state.step(
        0.0,
        "RESTING",
        cursor_impulse=-1.0,
        positive_contact=-1.0,
    )

    assert updated == baseline


@pytest.mark.parametrize("rate_scale", [-1.0, float("nan"), float("inf")])
def test_step_rejects_negative_or_non_finite_rate_scale(rate_scale):
    with pytest.raises(ValueError):
        NeedState().step(1.0, "RESTING", rate_scale=rate_scale)


@pytest.mark.parametrize(
    "mode",
    ["RESTING", "OBSERVING", "GROOMING", "LOCOMOTING", "INTERACTING", "DRAGGED"],
)
def test_step_accepts_each_supported_mode(mode):
    NeedState().step(1.0, mode)


@pytest.mark.parametrize("mode", ["resting", "MOVING", "RESTIGN", ""])
def test_step_rejects_unsupported_or_misspelled_modes(mode):
    with pytest.raises(ValueError):
        NeedState().step(1.0, mode)


def test_grooming_region_reduces_grooming_urge_and_arousal_without_underflow():
    state = NeedState(arousal=0.02, grooming_urge=0.03)

    updated = state.after_grooming_region(10.0)

    assert updated.grooming_urge == 0.0
    assert updated.arousal == pytest.approx(0.01)


def test_need_timing_thresholds_and_profiles_match_the_behavior_contract():
    assert NEED_TICK_S == 1.0
    assert (BEHAVIOR_RECONSIDER_MIN_S, BEHAVIOR_RECONSIDER_MAX_S) == (12.0, 45.0)
    assert GROOMING_ELIGIBLE_THRESHOLD == 0.66
    assert GROOMING_COOLDOWN_S == 8 * 60.0
    assert (MICRO_ACTION_MIN_GAP_S, MICRO_ACTION_MAX_GAP_S) == (5.0, 25.0)
    assert dict(PRODUCTION_PROFILE) == {
        "time_scale": 1.0,
        "grooming_hold_scale": 1.0,
        "need_rate_scale": 1.0,
    }
    assert dict(DEBUG_PROFILE) == {
        "time_scale": 20.0,
        "grooming_hold_scale": 0.15,
        "need_rate_scale": 20.0,
    }


@pytest.mark.parametrize("profile", [PRODUCTION_PROFILE, DEBUG_PROFILE])
def test_behavior_profiles_are_immutable(profile):
    with pytest.raises(TypeError):
        profile["time_scale"] = 2.0
