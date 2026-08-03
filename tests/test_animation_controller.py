from dataclasses import FrozenInstanceError

import pytest

from dajuzhi.animation_controller import (
    AnimationController,
    ClipContract,
    ClipRequest,
)


def contracts():
    return {
        "stand_to_sit": ClipContract(
            "stand_to_sit",
            "stand_neutral",
            "sit_neutral",
            (100, 100),
            (1,),
        ),
        "idle_sit": ClipContract(
            "idle_sit", "sit_neutral", "sit_neutral", (250,), (0,)
        ),
        "groom_pause": ClipContract(
            "groom_pause", "groom_pose", "groom_pose", (120, 400), (1,)
        ),
    }


def test_rejects_incompatible_pose_queue():
    controller = AnimationController(contracts(), initial_pose="stand_neutral")

    with pytest.raises(ValueError, match="pose mismatch"):
        controller.enqueue((ClipRequest("idle_sit"),))


def test_variable_frame_durations_are_honored():
    controller = AnimationController(contracts(), initial_pose="stand_neutral")
    controller.enqueue((ClipRequest("stand_to_sit"),))

    assert controller.tick(99).frame_index == 0
    assert controller.tick(1).frame_index == 1


def test_soft_interrupt_waits_for_safe_exit_frame():
    controller = AnimationController(contracts(), initial_pose="groom_pose")
    controller.enqueue((ClipRequest("groom_pause"),))
    controller.request_interrupt(hard=False)

    assert controller.tick(100).interrupted is False
    assert controller.tick(20).interrupted is True


def test_hard_interrupt_clears_queue_immediately():
    controller = AnimationController(contracts(), initial_pose="groom_pose")
    controller.enqueue((ClipRequest("groom_pause", repeats=4),))

    controller.request_interrupt(hard=True)

    assert controller.current is None
    assert controller.queue == ()
    assert controller.pose == "groom_pose"


def test_hold_keeps_last_frame_before_finishing_clip():
    controller = AnimationController(contracts(), initial_pose="stand_neutral")
    controller.enqueue((ClipRequest("stand_to_sit", hold_ms=500),))
    controller.tick(100)
    controller.tick(100)

    assert controller.current.name == "stand_to_sit"
    assert controller.tick(499).clip == "stand_to_sit"
    assert controller.tick(1).clip is None
    assert controller.pose == "sit_neutral"


def test_invalid_later_request_does_not_partially_mutate_queue():
    controller = AnimationController(contracts(), initial_pose="stand_neutral")

    with pytest.raises(ValueError, match="pose mismatch"):
        controller.enqueue(
            (ClipRequest("stand_to_sit"), ClipRequest("stand_to_sit"))
        )

    assert controller.current is None
    assert controller.queue == ()
    assert controller.pose == "stand_neutral"

    controller.enqueue(
        (ClipRequest("stand_to_sit"), ClipRequest("idle_sit"))
    )
    snapshot = controller.queue
    assert snapshot == (ClipRequest("idle_sit"),)
    with pytest.raises(AttributeError):
        snapshot.append(ClipRequest("idle_sit"))


def test_large_delta_spans_frames_repeats_hold_and_following_clip():
    controller = AnimationController(contracts(), initial_pose="stand_neutral")
    controller.enqueue(
        (
            ClipRequest("stand_to_sit", repeats=2, hold_ms=50),
            ClipRequest("idle_sit"),
        )
    )

    state = controller.tick(699)

    assert state.clip == "idle_sit"
    assert state.frame_index == 0
    assert controller.pose == "sit_neutral"
    assert controller.tick(1).clip is None


def test_public_contracts_reject_invalid_values_and_are_frozen():
    contract = ClipContract("idle", "sit", "sit", [100], [0])
    request = ClipRequest("idle")

    assert contract.frame_durations_ms == (100,)
    assert contract.safe_exit_frames == (0,)
    with pytest.raises(FrozenInstanceError):
        request.repeats = 2

    invalid_contracts = (
        ("", "sit", "sit", (100,), (0,)),
        ("idle", "", "sit", (100,), (0,)),
        ("idle", "sit", "", (100,), (0,)),
        ("idle", "sit", "sit", (), ()),
        ("idle", "sit", "sit", (0,), (0,)),
        ("idle", "sit", "sit", (100,), (1,)),
    )
    for arguments in invalid_contracts:
        with pytest.raises((TypeError, ValueError)):
            ClipContract(*arguments)

    for arguments in (("", 1, 0), ("idle", 0, 0), ("idle", 1, -1)):
        with pytest.raises((TypeError, ValueError)):
            ClipRequest(*arguments)


def test_controller_rejects_invalid_public_inputs_without_mutation():
    contract_map = contracts()
    controller = AnimationController(contract_map, initial_pose="stand_neutral")
    contract_map.clear()

    controller.enqueue((ClipRequest("stand_to_sit"),))
    before = (controller.current, controller.queue, controller.pose)

    with pytest.raises(ValueError, match="unknown clip"):
        controller.enqueue((ClipRequest("missing"),))
    with pytest.raises((TypeError, ValueError), match="delta_ms"):
        controller.tick(-1)
    with pytest.raises((TypeError, ValueError), match="delta_ms"):
        controller.tick(1.5)

    assert (controller.current, controller.queue, controller.pose) == before

    with pytest.raises(ValueError, match="does not match"):
        AnimationController(
            {"alias": ClipContract("idle", "sit", "sit", (100,), (0,))},
            initial_pose="sit",
        )
