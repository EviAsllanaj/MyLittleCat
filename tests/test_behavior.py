from collections import deque
from dataclasses import FrozenInstanceError
from math import isfinite
from random import Random

import pytest

from dajuzhi.behavior import (
    REGION_ADJACENCY,
    TARGET_RANGES,
    ActivityLedger,
    ActivitySample,
    BehaviorMode,
    BehaviorPlanner,
    BehaviorPlan,
    GroomingPlan,
    GroomingSessionBuilder,
    GroomRegion,
    PlanStep,
)
from dajuzhi.needs import NeedState


def test_behavior_modes_have_exact_uppercase_string_values():
    assert [(mode.name, mode.value) for mode in BehaviorMode] == [
        ("RESTING", "RESTING"),
        ("OBSERVING", "OBSERVING"),
        ("GROOMING", "GROOMING"),
        ("LOCOMOTING", "LOCOMOTING"),
        ("INTERACTING", "INTERACTING"),
        ("DRAGGED", "DRAGGED"),
    ]


def test_target_ranges_match_the_behavior_contract():
    assert TARGET_RANGES == {
        BehaviorMode.RESTING: (0.55, 0.70),
        BehaviorMode.OBSERVING: (0.15, 0.25),
        BehaviorMode.GROOMING: (0.04, 0.07),
        BehaviorMode.LOCOMOTING: (0.02, 0.05),
        BehaviorMode.INTERACTING: (0.00, 0.08),
        BehaviorMode.DRAGGED: (0.00, 0.01),
    }


def test_activity_sample_is_immutable():
    sample = ActivitySample(
        ended_at=10.0,
        mode=BehaviorMode.RESTING,
        duration_s=2.0,
    )

    with pytest.raises(FrozenInstanceError):
        sample.duration_s = 3.0


def test_ledger_keeps_samples_in_a_private_deque_and_exposes_a_tuple():
    ledger = ActivityLedger()

    assert isinstance(ledger._samples, deque)
    assert ledger.samples == ()


def test_ledger_constructor_does_not_accept_external_sample_storage():
    with pytest.raises(TypeError, match="samples"):
        ActivityLedger(samples=deque())


def test_samples_snapshot_cannot_mutate_or_track_the_internal_deque():
    ledger = ActivityLedger()
    ledger.record(ended_at=1.0, mode=BehaviorMode.RESTING, duration_s=1.0)
    snapshot = ledger.samples

    with pytest.raises(AttributeError):
        snapshot.append(
            ActivitySample(2.0, BehaviorMode.OBSERVING, 1.0)
        )

    ledger.record(ended_at=2.0, mode=BehaviorMode.OBSERVING, duration_s=1.0)
    assert len(snapshot) == 1
    assert len(ledger.samples) == 2


@pytest.mark.parametrize(
    "window_s", [0.0, -1.0, float("nan"), float("inf"), float("-inf")]
)
def test_ledger_rejects_nonpositive_or_nonfinite_window(window_s):
    with pytest.raises(ValueError, match="window_s"):
        ActivityLedger(window_s=window_s)


@pytest.mark.parametrize(
    "ended_at", [float("nan"), float("inf"), float("-inf")]
)
def test_record_rejects_nonfinite_timestamp(ended_at):
    ledger = ActivityLedger()

    with pytest.raises(ValueError, match="ended_at"):
        ledger.record(
            ended_at=ended_at,
            mode=BehaviorMode.RESTING,
            duration_s=1.0,
        )


def test_record_rejects_out_of_order_timestamp_without_mutating_ledger():
    ledger = ActivityLedger()
    ledger.record(ended_at=10.0, mode=BehaviorMode.RESTING, duration_s=1.0)

    with pytest.raises(ValueError, match="monotonically nondecreasing"):
        ledger.record(
            ended_at=9.0,
            mode=BehaviorMode.OBSERVING,
            duration_s=1.0,
        )

    assert len(ledger.samples) == 1


def test_record_keeps_timestamp_order_after_all_samples_are_trimmed():
    ledger = ActivityLedger(window_s=10.0)
    ledger.record(ended_at=10.0, mode=BehaviorMode.RESTING, duration_s=1.0)
    ledger.shares(now=20.0)

    assert not ledger.samples
    with pytest.raises(ValueError, match="monotonically nondecreasing"):
        ledger.record(
            ended_at=9.0,
            mode=BehaviorMode.OBSERVING,
            duration_s=1.0,
        )


def test_record_accepts_equal_consecutive_timestamps():
    ledger = ActivityLedger()
    ledger.record(ended_at=10.0, mode=BehaviorMode.RESTING, duration_s=1.0)
    ledger.record(ended_at=10.0, mode=BehaviorMode.OBSERVING, duration_s=1.0)

    assert len(ledger.samples) == 2


def test_record_rejects_mode_that_is_not_a_behavior_mode():
    ledger = ActivityLedger()

    with pytest.raises(TypeError, match="BehaviorMode"):
        ledger.record(ended_at=1.0, mode="RESTING", duration_s=1.0)


@pytest.mark.parametrize(
    "duration_s", [float("nan"), float("inf"), float("-inf")]
)
def test_record_rejects_nonfinite_duration(duration_s):
    ledger = ActivityLedger()

    with pytest.raises(ValueError, match="duration_s"):
        ledger.record(
            ended_at=1.0,
            mode=BehaviorMode.RESTING,
            duration_s=duration_s,
        )


@pytest.mark.parametrize("now", [float("nan"), float("inf"), float("-inf")])
def test_shares_rejects_nonfinite_now(now):
    with pytest.raises(ValueError, match="now"):
        ActivityLedger().shares(now=now)


@pytest.mark.parametrize("now", [float("nan"), float("inf"), float("-inf")])
def test_budget_factor_rejects_nonfinite_now(now):
    with pytest.raises(ValueError, match="now"):
        ActivityLedger().budget_factor(BehaviorMode.RESTING, now=now)


def test_shares_discard_samples_outside_the_rolling_window():
    ledger = ActivityLedger(window_s=100.0)
    ledger.record(ended_at=0.0, mode=BehaviorMode.LOCOMOTING, duration_s=20.0)
    ledger.record(ended_at=90.0, mode=BehaviorMode.RESTING, duration_s=20.0)

    shares = ledger.shares(now=120.0)

    assert shares[BehaviorMode.LOCOMOTING] == 0.0
    assert shares[BehaviorMode.RESTING] == 1.0


def test_sample_ending_inside_window_contributes_its_full_duration():
    ledger = ActivityLedger(window_s=100.0)
    ledger.record(ended_at=30.0, mode=BehaviorMode.LOCOMOTING, duration_s=100.0)
    ledger.record(ended_at=120.0, mode=BehaviorMode.RESTING, duration_s=100.0)

    shares = ledger.shares(now=120.0)

    assert shares[BehaviorMode.LOCOMOTING] == 0.5
    assert shares[BehaviorMode.RESTING] == 0.5


def test_sample_at_exact_window_cutoff_is_removed():
    ledger = ActivityLedger(window_s=100.0)
    ledger.record(ended_at=20.0, mode=BehaviorMode.RESTING, duration_s=5.0)
    ledger.record(ended_at=21.0, mode=BehaviorMode.OBSERVING, duration_s=5.0)

    shares = ledger.shares(now=120.0)

    assert shares[BehaviorMode.RESTING] == 0.0
    assert shares[BehaviorMode.OBSERVING] == 1.0


def test_empty_ledger_returns_zero_share_for_every_mode():
    assert ActivityLedger().shares(now=0.0) == {
        mode: 0.0 for mode in BehaviorMode
    }


def test_zero_duration_ledger_returns_zero_share_for_every_mode():
    ledger = ActivityLedger()
    ledger.record(ended_at=1.0, mode=BehaviorMode.RESTING, duration_s=0.0)

    assert ledger.shares(now=1.0) == {mode: 0.0 for mode in BehaviorMode}


def test_negative_duration_is_recorded_as_zero_and_contributes_nothing():
    ledger = ActivityLedger()
    ledger.record(ended_at=1.0, mode=BehaviorMode.LOCOMOTING, duration_s=-5.0)
    ledger.record(ended_at=2.0, mode=BehaviorMode.RESTING, duration_s=10.0)

    shares = ledger.shares(now=2.0)

    assert ledger.samples[0].duration_s == 0.0
    assert shares[BehaviorMode.LOCOMOTING] == 0.0
    assert shares[BehaviorMode.RESTING] == 1.0


def test_shares_sum_to_one_when_recorded_duration_is_nonzero():
    ledger = ActivityLedger()
    ledger.record(ended_at=1.0, mode=BehaviorMode.RESTING, duration_s=3.0)
    ledger.record(ended_at=2.0, mode=BehaviorMode.OBSERVING, duration_s=1.0)

    assert sum(ledger.shares(now=2.0).values()) == pytest.approx(1.0)


def test_shares_normalize_large_finite_durations_without_overflow():
    ledger = ActivityLedger()
    ledger.record(
        ended_at=1.0,
        mode=BehaviorMode.RESTING,
        duration_s=1e308,
    )
    ledger.record(
        ended_at=2.0,
        mode=BehaviorMode.OBSERVING,
        duration_s=1e308,
    )

    shares = ledger.shares(now=2.0)

    assert all(isfinite(share) for share in shares.values())
    assert shares[BehaviorMode.RESTING] == pytest.approx(0.5)
    assert shares[BehaviorMode.OBSERVING] == pytest.approx(0.5)
    assert sum(shares.values()) == pytest.approx(1.0)


def test_over_budget_locomotion_is_strongly_suppressed():
    ledger = ActivityLedger()
    ledger.record(ended_at=1.0, mode=BehaviorMode.LOCOMOTING, duration_s=6.0)
    ledger.record(ended_at=2.0, mode=BehaviorMode.RESTING, duration_s=94.0)

    assert ledger.budget_factor(BehaviorMode.LOCOMOTING, now=2.0) == 0.05


def test_over_budget_interaction_is_strongly_suppressed():
    ledger = ActivityLedger()
    ledger.record(ended_at=1.0, mode=BehaviorMode.INTERACTING, duration_s=9.0)
    ledger.record(ended_at=2.0, mode=BehaviorMode.RESTING, duration_s=91.0)

    assert ledger.budget_factor(BehaviorMode.INTERACTING, now=2.0) == 0.05


def test_over_budget_grooming_is_moderately_suppressed():
    ledger = ActivityLedger()
    ledger.record(ended_at=1.0, mode=BehaviorMode.GROOMING, duration_s=8.0)
    ledger.record(ended_at=2.0, mode=BehaviorMode.RESTING, duration_s=92.0)

    assert ledger.budget_factor(BehaviorMode.GROOMING, now=2.0) == 0.25


@pytest.mark.parametrize(
    "mode", [BehaviorMode.RESTING, BehaviorMode.LOCOMOTING]
)
def test_empty_ledger_has_full_budget_factor(mode):
    assert ActivityLedger().budget_factor(mode, now=0.0) == 1.0


def test_share_at_target_maximum_keeps_full_budget_factor():
    ledger = ActivityLedger()
    ledger.record(ended_at=1.0, mode=BehaviorMode.GROOMING, duration_s=7.0)
    ledger.record(ended_at=2.0, mode=BehaviorMode.RESTING, duration_s=93.0)

    assert ledger.budget_factor(BehaviorMode.GROOMING, now=2.0) == 1.0


@pytest.mark.parametrize("mode", ["RESTING", "LOCOMOTING", ""])
def test_budget_factor_rejects_mode_that_is_not_a_behavior_mode(mode):
    with pytest.raises(TypeError, match="BehaviorMode"):
        ActivityLedger().budget_factor(mode, now=0.0)


def test_groom_regions_and_adjacency_match_the_grooming_contract():
    assert [(region.name, region.value) for region in GroomRegion] == [
        ("PAW_FACE", "PAW_FACE"),
        ("CHEST", "CHEST"),
        ("FLANK", "FLANK"),
        ("HINDLEG", "HINDLEG"),
        ("TAIL", "TAIL"),
    ]
    assert REGION_ADJACENCY == {
        GroomRegion.PAW_FACE: (GroomRegion.CHEST, GroomRegion.FLANK),
        GroomRegion.CHEST: (GroomRegion.PAW_FACE, GroomRegion.FLANK),
        GroomRegion.FLANK: (
            GroomRegion.CHEST,
            GroomRegion.HINDLEG,
            GroomRegion.TAIL,
            GroomRegion.PAW_FACE,
        ),
        GroomRegion.HINDLEG: (GroomRegion.FLANK, GroomRegion.TAIL),
        GroomRegion.TAIL: (GroomRegion.FLANK, GroomRegion.HINDLEG),
    }


def test_one_hundred_grooming_plans_obey_structure_and_value_ranges():
    builder = GroomingSessionBuilder(Random(20260802))

    for _ in range(100):
        plan = builder.build()
        pauses = [step for step in plan.steps if step.clip == "groom_pause"]
        groom_clips = {
            builder.clip_for(region) for region in GroomRegion
        }
        region_steps = [
            step for step in plan.steps if step.clip in groom_clips
        ]

        assert 2 <= len(plan.regions) <= 7
        assert plan.steps[0] == PlanStep("sit_to_groom")
        assert plan.steps[-1] == PlanStep("groom_settle")
        assert len(pauses) == len(plan.regions) - 1
        assert len(region_steps) == len(plan.regions)
        assert all(
            left != right
            for left, right in zip(plan.regions, plan.regions[1:])
        )
        assert all(
            right in REGION_ADJACENCY[left]
            for left, right in zip(plan.regions, plan.regions[1:])
        )
        assert all(2 <= step.repeats <= 5 for step in region_steps)
        assert all(0.4 <= step.hold_s <= 1.8 for step in pauses)


def test_grooming_builder_maps_paw_face_to_its_named_clip():
    builder = GroomingSessionBuilder(Random(1))

    assert builder.clip_for(GroomRegion.PAW_FACE) == "groom_paw_face"


def test_grooming_builder_is_deterministic_for_a_fixed_seed():
    first = GroomingSessionBuilder(Random(713)).build()
    second = GroomingSessionBuilder(Random(713)).build()

    assert first == second


def test_every_groom_region_clip_is_reachable_across_many_seeds():
    reached = set()

    for seed in range(500):
        builder = GroomingSessionBuilder(Random(seed))
        plan = builder.build()
        reached.update(step.clip for step in plan.steps)

    assert reached.issuperset(
        {
            "groom_paw_face",
            "groom_chest",
            "groom_flank",
            "groom_hindleg",
            "groom_tail",
        }
    )


def test_grooming_plan_value_objects_are_frozen_and_use_tuples():
    step = PlanStep("groom_pause", hold_s=0.5)
    plan = GroomingPlan(
        regions=(GroomRegion.PAW_FACE, GroomRegion.CHEST),
        steps=(step,),
    )

    assert isinstance(plan.regions, tuple)
    assert isinstance(plan.steps, tuple)
    with pytest.raises(FrozenInstanceError):
        step.hold_s = 1.0
    with pytest.raises(FrozenInstanceError):
        plan.steps = ()


def test_high_grooming_urge_selects_full_grooming_session():
    planner = BehaviorPlanner(Random(3))

    plan = planner.choose(
        now=1000.0,
        local_hour=14.0,
        pose="sit_neutral",
        needs=NeedState(
            energy=0.7,
            arousal=0.1,
            grooming_urge=0.95,
        ),
    )

    assert plan.mode is BehaviorMode.GROOMING
    assert plan.steps[0] == PlanStep("sit_to_groom")
    assert plan.steps[-1] == PlanStep("groom_settle")


def test_high_disturbance_prefers_observing_over_grooming():
    planner = BehaviorPlanner(Random(3))

    plan = planner.choose(
        now=1000.0,
        local_hour=14.0,
        pose="sit_neutral",
        needs=NeedState(
            energy=0.7,
            arousal=0.8,
            grooming_urge=0.95,
            disturbance=0.9,
        ),
    )

    assert plan == BehaviorPlan(
        mode=BehaviorMode.OBSERVING,
        steps=(PlanStep("sit_to_stand"), PlanStep("idle_ear_twitch")),
    )


def test_consecutive_urgent_observations_do_not_repeat_micro_clip():
    planner = BehaviorPlanner(Random(3))
    needs = NeedState(
        energy=0.7,
        arousal=0.8,
        grooming_urge=0.95,
        disturbance=0.9,
    )

    first = planner.choose(1000.0, 14.0, "stand_neutral", needs)
    second = planner.choose(1030.0, 14.0, "stand_neutral", needs)

    assert first.steps == (PlanStep("idle_ear_twitch"),)
    assert second.steps[-1].clip in {
        "idle_blink",
        "idle_ear_twitch",
        "idle_tail_tip",
    }
    assert second.steps[-1].clip != first.steps[-1].clip


def test_exhausted_cat_always_rests_and_never_selects_locomotion():
    planner = BehaviorPlanner(Random(7))

    plans = [
        planner.choose(
            now=1000.0 + index * 30.0,
            local_hour=7.0,
            pose="stand_neutral",
            needs=NeedState(energy=0.08, arousal=0.4),
        )
        for index in range(50)
    ]

    assert all(plan.mode is BehaviorMode.RESTING for plan in plans)
    assert all(
        plan.steps
        == (PlanStep("stand_to_sit"), PlanStep("idle_sit_still", hold_s=45.0))
        for plan in plans
    )


def test_recent_grooming_cooldown_blocks_even_urgent_grooming():
    planner = BehaviorPlanner(Random(3))
    planner.last_grooming_ended_at = 900.0

    plan = planner.choose(
        now=1000.0,
        local_hour=14.0,
        pose="sit_neutral",
        needs=NeedState(
            energy=0.7,
            arousal=0.1,
            grooming_urge=0.99,
        ),
    )

    assert plan.mode is not BehaviorMode.GROOMING


def test_over_budget_grooming_blocks_even_urgent_grooming():
    ledger = ActivityLedger()
    ledger.record(ended_at=999.0, mode=BehaviorMode.GROOMING, duration_s=8.0)
    ledger.record(ended_at=1000.0, mode=BehaviorMode.RESTING, duration_s=92.0)
    planner = BehaviorPlanner(Random(3), ledger=ledger)

    plan = planner.choose(
        now=1000.0,
        local_hour=14.0,
        pose="sit_neutral",
        needs=NeedState(
            energy=0.7,
            arousal=0.1,
            grooming_urge=0.99,
        ),
    )

    assert plan.mode is not BehaviorMode.GROOMING


def test_observed_micro_actions_vary_without_consecutive_repetition():
    planner = BehaviorPlanner(Random(12))
    micro_clips = {"idle_blink", "idle_ear_twitch", "idle_tail_tip"}
    observed = []

    for index in range(40):
        plan = planner.choose(
            now=1000.0 + index * 30.0,
            local_hour=7.0,
            pose="stand_neutral",
            needs=NeedState(energy=0.7, arousal=0.55),
        )
        observed.extend(
            step.clip for step in plan.steps if step.clip in micro_clips
        )

    assert len(set(observed)) >= 2
    assert all(
        left != right for left, right in zip(observed, observed[1:])
    )


def test_behavior_plan_is_frozen_and_planner_preserves_empty_ledger_identity():
    ledger = ActivityLedger()
    planner = BehaviorPlanner(Random(1), ledger=ledger)
    plan = planner.choose(
        now=1000.0,
        local_hour=14.0,
        pose="stand_neutral",
        needs=NeedState(energy=0.08),
    )

    assert planner.ledger is ledger
    assert isinstance(plan.steps, tuple)
    with pytest.raises(FrozenInstanceError):
        plan.steps = ()


def test_behavior_plan_rejects_mode_that_is_not_a_behavior_mode():
    with pytest.raises(TypeError, match="mode must be a BehaviorMode"):
        BehaviorPlan("RESTING", ())


def test_behavior_plan_snapshots_external_steps_as_an_immutable_tuple():
    external_steps = [PlanStep("walk")]

    plan = BehaviorPlan(BehaviorMode.LOCOMOTING, external_steps)
    external_steps.append(PlanStep("idle_blink"))

    assert plan.steps == (PlanStep("walk"),)
    assert isinstance(plan.steps, tuple)


@pytest.mark.parametrize("invalid_step", ["walk", object()])
def test_behavior_plan_rejects_non_plan_step_elements(invalid_step):
    with pytest.raises(TypeError, match="steps must contain only PlanStep"):
        BehaviorPlan(BehaviorMode.LOCOMOTING, [invalid_step])


@pytest.mark.parametrize(
    "grooming_cooldown_s",
    [-1.0, float("nan"), float("inf"), float("-inf")],
)
def test_planner_rejects_negative_or_nonfinite_grooming_cooldown(
    grooming_cooldown_s,
):
    with pytest.raises(
        ValueError,
        match="grooming_cooldown_s must be finite and nonnegative",
    ):
        BehaviorPlanner(
            Random(1), grooming_cooldown_s=grooming_cooldown_s
        )


@pytest.mark.parametrize("field", ["now", "local_hour"])
@pytest.mark.parametrize(
    "value", [float("nan"), float("inf"), float("-inf")]
)
def test_choose_rejects_nonfinite_public_numeric_inputs(field, value):
    arguments = {
        "now": 1000.0,
        "local_hour": 14.0,
        "pose": "stand_neutral",
        "needs": NeedState(disturbance=0.9),
    }
    arguments[field] = value

    with pytest.raises(ValueError, match=f"{field} must be finite"):
        BehaviorPlanner(Random(1)).choose(**arguments)


def test_locomotion_plan_retains_walk_step_for_later_window_execution():
    plan = BehaviorPlanner(Random(31)).choose(
        now=1000.0,
        local_hour=7.0,
        pose="stand_neutral",
        needs=NeedState(energy=0.9, arousal=0.0),
    )

    assert plan.mode is BehaviorMode.LOCOMOTING
    assert len(plan.steps) == 1
    assert plan.steps[0].clip == "walk"
    assert 2 <= plan.steps[0].repeats <= 8
