# DaJuZi Ethological Behavior Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace DaJuZi's flat randomized action selector with a needs-driven domestic-cat behavior engine, multi-region grooming sessions, pose-compatible animation transitions, and twelve audited animation families.

**Architecture:** Pure Python modules own needs, rolling activity budgets, grooming plans, and pose-aware clip queues. The PyQt5 window becomes an adapter that supplies monotonic time and user events, renders the active clip, and moves the native window. Manifest version 2 is activated atomically only after every new sprite and pose contract passes audit; version 1 remains the fallback until that point.

**Tech Stack:** Python 3.12, dataclasses, enum, collections.deque, PyQt5, Pillow, pytest, pytest-qt, gpt-image-2 Director workflow.

**Repository note:** `DaJuZi` is not currently a Git repository. Do not initialize Git during execution without explicit user approval. Each task ends with a fresh verification checkpoint instead of a commit.

**Approved design:** `docs/superpowers/specs/2026-08-02-ethological-behavior-design.md`

---

## File Map

### New pure behavior modules

- `src/dajuzhi/needs.py`: need evolution and circadian multiplier.
- `src/dajuzhi/behavior.py`: modes, rolling activity ledger, utilities, grooming plan construction, interruption policy.
- `src/dajuzhi/animation_controller.py`: pose contracts, clip queue, variable frame timing, safe interruption.
- `tests/test_needs.py`: deterministic need evolution.
- `tests/test_behavior.py`: budgets, planner, grooming sessions, cooldowns.
- `tests/test_animation_controller.py`: pose routing and frame timing.
- `tests/test_ethology_simulation.py`: fixed-seed 24-hour budget simulation.
- `tools/simulate_behavior.py`: production/debug simulation CLI.
- `tools/generate_ethology_sprites.py`: gated generation of twelve sprite families.

### Modified runtime modules

- `src/dajuzhi/config.py`: ethology constants and production/debug profiles.
- `src/dajuzhi/assets.py`: manifest-v2 pose-contract loading and v1 fallback.
- `src/dajuzhi/settings.py`: schema-v2 migration and need persistence.
- `src/dajuzhi/window.py`: behavior/animation adapters and event impulses.
- `src/dajuzhi/app.py`: compose v2 modules and select complete manifest.
- `assets/manifest-v2.json`: activated only after all v2 frames exist.
- `README.md`: behavior model, debug simulation, and controls.

---

### Task 1: Need State and Circadian Modifier

**Files:**
- Create: `src/dajuzhi/needs.py`
- Create: `tests/test_needs.py`
- Modify: `src/dajuzhi/config.py`

- [ ] **Step 1: Add calm-profile constants**

Append these exact constants to `src/dajuzhi/config.py`:

```python
NEED_TICK_S = 1.0
BEHAVIOR_RECONSIDER_MIN_S = 12.0
BEHAVIOR_RECONSIDER_MAX_S = 45.0
GROOMING_ELIGIBLE_THRESHOLD = 0.66
GROOMING_COOLDOWN_S = 8 * 60.0
MICRO_ACTION_MIN_GAP_S = 5.0
MICRO_ACTION_MAX_GAP_S = 25.0

PRODUCTION_PROFILE = {
    "time_scale": 1.0,
    "grooming_hold_scale": 1.0,
    "need_rate_scale": 1.0,
}

DEBUG_PROFILE = {
    "time_scale": 20.0,
    "grooming_hold_scale": 0.15,
    "need_rate_scale": 20.0,
}
```

- [ ] **Step 2: Write the failing need tests**

Create `tests/test_needs.py`:

```python
import pytest

from dajuzhi.needs import NeedState, circadian_activity_multiplier


def test_rest_recovers_energy_and_reduces_arousal():
    state = NeedState(energy=0.40, arousal=0.60, grooming_urge=0.30)
    updated = state.step(60.0, mode="RESTING")
    assert updated.energy > state.energy
    assert updated.arousal < state.arousal
    assert updated.grooming_urge > state.grooming_urge


def test_locomotion_spends_energy_and_raises_grooming_urge():
    state = NeedState(energy=0.80, arousal=0.30, grooming_urge=0.20)
    updated = state.step(60.0, mode="LOCOMOTING")
    assert updated.energy < state.energy
    assert updated.grooming_urge > state.grooming_urge


def test_cursor_impulse_is_clamped_and_decays():
    state = NeedState(arousal=0.95, disturbance=0.90)
    excited = state.step(1.0, mode="OBSERVING", cursor_impulse=1.0)
    calm = excited.step(30.0, mode="RESTING")
    assert excited.arousal == 1.0
    assert excited.disturbance == 1.0
    assert calm.disturbance < excited.disturbance


@pytest.mark.parametrize(
    ("hour", "minimum"), [(7.0, 1.05), (21.0, 1.05), (14.0, 0.75)]
)
def test_circadian_activity_has_morning_and_evening_peaks(hour, minimum):
    value = circadian_activity_multiplier(hour)
    assert value >= minimum if hour in {7.0, 21.0} else value <= minimum
```

- [ ] **Step 3: Verify the tests fail for the missing module**

Run:

```powershell
.\.venv\Scripts\python.exe -m pytest tests\test_needs.py -v
```

Expected: collection fails with `ModuleNotFoundError: dajuzhi.needs`.

- [ ] **Step 4: Implement the immutable need model**

Create `src/dajuzhi/needs.py`:

```python
from __future__ import annotations

import math
from dataclasses import dataclass, replace


def _clamp(value: float) -> float:
    return max(0.0, min(1.0, value))


def circadian_activity_multiplier(hour: float) -> float:
    hour = hour % 24.0
    morning = math.exp(-((hour - 7.0) / 2.0) ** 2)
    evening = math.exp(-((hour - 21.0) / 2.2) ** 2)
    return 0.72 + 0.43 * max(morning, evening)


@dataclass(frozen=True)
class NeedState:
    energy: float = 0.70
    arousal: float = 0.20
    grooming_urge: float = 0.45
    social_interest: float = 0.65
    disturbance: float = 0.0

    def step(
        self,
        delta_s: float,
        mode: str,
        cursor_impulse: float = 0.0,
        positive_contact: float = 0.0,
        dragged: bool = False,
        rate_scale: float = 1.0,
    ) -> "NeedState":
        dt = max(0.0, min(delta_s, 120.0)) * rate_scale
        resting = mode == "RESTING"
        moving = mode == "LOCOMOTING"
        grooming = mode == "GROOMING"
        energy = self.energy + (0.000070 if resting else -0.000025) * dt
        if moving:
            energy -= 0.000180 * dt
        arousal = self.arousal - (0.00020 if resting else 0.00007) * dt
        arousal += 0.35 * max(0.0, cursor_impulse)
        disturbance = self.disturbance - 0.010 * dt
        disturbance += 0.55 * max(0.0, cursor_impulse)
        grooming_urge = self.grooming_urge + 0.000035 * dt
        if moving:
            grooming_urge += 0.00010 * dt
        if grooming:
            grooming_urge -= 0.0018 * dt
        social = self.social_interest + 0.08 * max(0.0, positive_contact)
        if dragged:
            social -= 0.06
            arousal += 0.25
            disturbance += 0.40
        return replace(
            self,
            energy=_clamp(energy),
            arousal=_clamp(arousal),
            grooming_urge=_clamp(grooming_urge),
            social_interest=_clamp(social),
            disturbance=_clamp(disturbance),
        )

    def after_grooming_region(self, seconds: float) -> "NeedState":
        return replace(
            self,
            grooming_urge=_clamp(self.grooming_urge - 0.006 * seconds),
            arousal=_clamp(self.arousal - 0.001 * seconds),
        )
```

- [ ] **Step 5: Verify Task 1 and existing tests**

Run:

```powershell
.\.venv\Scripts\python.exe -m pytest tests\test_needs.py tests\test_config.py -q
```

Expected: all selected tests pass.

---

### Task 2: Behavior Modes and Rolling Activity Ledger

**Files:**
- Create: `src/dajuzhi/behavior.py`
- Create: `tests/test_behavior.py`

- [ ] **Step 1: Write failing ledger tests**

Create `tests/test_behavior.py` with the initial ledger contract:

```python
import random

from dajuzhi.behavior import ActivityLedger, BehaviorMode


def test_ledger_discards_samples_outside_rolling_window():
    ledger = ActivityLedger(window_s=100.0)
    ledger.record(0.0, BehaviorMode.LOCOMOTING, 20.0)
    ledger.record(90.0, BehaviorMode.RESTING, 20.0)
    shares = ledger.shares(now=120.0)
    assert shares[BehaviorMode.LOCOMOTING] == 0.0
    assert shares[BehaviorMode.RESTING] == 1.0


def test_locomotion_is_suppressed_after_exceeding_budget():
    ledger = ActivityLedger(window_s=1800.0)
    ledger.record(0.0, BehaviorMode.LOCOMOTING, 180.0)
    ledger.record(180.0, BehaviorMode.RESTING, 1620.0)
    assert ledger.budget_factor(BehaviorMode.LOCOMOTING, 1800.0) == 0.05


def test_empty_ledger_prefers_calm_modes():
    ledger = ActivityLedger(window_s=1800.0)
    assert ledger.budget_factor(BehaviorMode.RESTING, 0.0) == 1.0
    assert ledger.budget_factor(BehaviorMode.LOCOMOTING, 0.0) == 1.0
```

- [ ] **Step 2: Verify red**

Run:

```powershell
.\.venv\Scripts\python.exe -m pytest tests\test_behavior.py -v
```

Expected: collection fails because `dajuzhi.behavior` does not exist.

- [ ] **Step 3: Implement modes and ledger**

Create the first part of `src/dajuzhi/behavior.py`:

```python
from __future__ import annotations

import random
from collections import deque
from dataclasses import dataclass, field
from enum import Enum

from .needs import NeedState, circadian_activity_multiplier


class BehaviorMode(str, Enum):
    RESTING = "RESTING"
    OBSERVING = "OBSERVING"
    GROOMING = "GROOMING"
    LOCOMOTING = "LOCOMOTING"
    INTERACTING = "INTERACTING"
    DRAGGED = "DRAGGED"


TARGET_RANGES = {
    BehaviorMode.RESTING: (0.55, 0.70),
    BehaviorMode.OBSERVING: (0.15, 0.25),
    BehaviorMode.GROOMING: (0.04, 0.07),
    BehaviorMode.LOCOMOTING: (0.02, 0.05),
    BehaviorMode.INTERACTING: (0.00, 0.08),
    BehaviorMode.DRAGGED: (0.00, 0.01),
}


@dataclass(frozen=True)
class ActivitySample:
    ended_at: float
    mode: BehaviorMode
    duration_s: float


@dataclass
class ActivityLedger:
    window_s: float = 1800.0
    samples: deque[ActivitySample] = field(default_factory=deque)

    def record(self, ended_at: float, mode: BehaviorMode, duration_s: float) -> None:
        self.samples.append(ActivitySample(ended_at, mode, max(0.0, duration_s)))
        self._trim(ended_at)

    def _trim(self, now: float) -> None:
        cutoff = now - self.window_s
        while self.samples and self.samples[0].ended_at <= cutoff:
            self.samples.popleft()

    def shares(self, now: float) -> dict[BehaviorMode, float]:
        self._trim(now)
        totals = {mode: 0.0 for mode in BehaviorMode}
        for sample in self.samples:
            totals[sample.mode] += sample.duration_s
        denominator = sum(totals.values())
        if denominator <= 0:
            return totals
        return {mode: value / denominator for mode, value in totals.items()}

    def budget_factor(self, mode: BehaviorMode, now: float) -> float:
        share = self.shares(now)[mode]
        _, maximum = TARGET_RANGES[mode]
        if share <= maximum:
            return 1.0
        return 0.05 if mode in {BehaviorMode.LOCOMOTING, BehaviorMode.INTERACTING} else 0.25
```

- [ ] **Step 4: Verify ledger green**

Run:

```powershell
.\.venv\Scripts\python.exe -m pytest tests\test_behavior.py -q
```

Expected: three tests pass.

---

### Task 3: Grooming Session Builder

**Files:**
- Modify: `src/dajuzhi/behavior.py`
- Modify: `tests/test_behavior.py`

- [ ] **Step 1: Add failing grooming tests**

Append to `tests/test_behavior.py`:

```python
from dajuzhi.behavior import GroomRegion, GroomingSessionBuilder


def test_grooming_session_contains_two_to_seven_regions():
    builder = GroomingSessionBuilder(random.Random(7))
    for _ in range(100):
        plan = builder.build()
        assert 2 <= len(plan.regions) <= 7


def test_grooming_session_contains_irregular_pauses():
    plan = GroomingSessionBuilder(random.Random(4)).build()
    clips = [step.clip for step in plan.steps]
    assert clips[0] == "sit_to_groom"
    assert clips[-1] == "groom_settle"
    assert "groom_pause" in clips


def test_adjacent_region_repeat_is_limited():
    builder = GroomingSessionBuilder(random.Random(2))
    for _ in range(50):
        plan = builder.build()
        assert all(a != b for a, b in zip(plan.regions, plan.regions[1:]))


def test_paw_and_face_share_one_clip_family():
    builder = GroomingSessionBuilder(random.Random(9))
    assert builder.clip_for(GroomRegion.PAW_FACE) == "groom_paw_face"
```

- [ ] **Step 2: Verify red for missing grooming types**

Run:

```powershell
.\.venv\Scripts\python.exe -m pytest tests\test_behavior.py -v
```

Expected: import fails for `GroomRegion` and `GroomingSessionBuilder`.

- [ ] **Step 3: Add grooming dataclasses and builder**

Append to `src/dajuzhi/behavior.py`:

```python
class GroomRegion(str, Enum):
    PAW_FACE = "PAW_FACE"
    CHEST = "CHEST"
    FLANK = "FLANK"
    HINDLEG = "HINDLEG"
    TAIL = "TAIL"


REGION_ADJACENCY = {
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


@dataclass(frozen=True)
class PlanStep:
    clip: str
    repeats: int = 1
    hold_s: float = 0.0


@dataclass(frozen=True)
class GroomingPlan:
    regions: tuple[GroomRegion, ...]
    steps: tuple[PlanStep, ...]


class GroomingSessionBuilder:
    def __init__(self, rng: random.Random) -> None:
        self.rng = rng

    @staticmethod
    def clip_for(region: GroomRegion) -> str:
        return {
            GroomRegion.PAW_FACE: "groom_paw_face",
            GroomRegion.CHEST: "groom_chest",
            GroomRegion.FLANK: "groom_flank",
            GroomRegion.HINDLEG: "groom_hindleg",
            GroomRegion.TAIL: "groom_tail",
        }[region]

    def build(self) -> GroomingPlan:
        count = self.rng.randint(2, 7)
        current = self.rng.choice(tuple(GroomRegion))
        regions = [current]
        while len(regions) < count:
            choices = [item for item in REGION_ADJACENCY[current] if item != current]
            current = self.rng.choice(choices)
            regions.append(current)
        steps: list[PlanStep] = [PlanStep("sit_to_groom")]
        for index, region in enumerate(regions):
            steps.append(PlanStep(self.clip_for(region), repeats=self.rng.randint(2, 5)))
            if index < len(regions) - 1:
                steps.append(
                    PlanStep("groom_pause", hold_s=self.rng.uniform(0.4, 1.8))
                )
        steps.append(PlanStep("groom_settle"))
        return GroomingPlan(tuple(regions), tuple(steps))
```

- [ ] **Step 4: Verify grooming tests**

Run:

```powershell
.\.venv\Scripts\python.exe -m pytest tests\test_behavior.py -q
```

Expected: all ledger and grooming tests pass.

---

### Task 4: Needs-Driven Behavior Planner

**Files:**
- Modify: `src/dajuzhi/behavior.py`
- Modify: `tests/test_behavior.py`

- [ ] **Step 1: Add failing planner tests**

Append to `tests/test_behavior.py`:

```python
from dajuzhi.behavior import BehaviorPlanner
from dajuzhi.needs import NeedState


def test_high_grooming_urge_selects_grooming_from_sit():
    planner = BehaviorPlanner(random.Random(3))
    plan = planner.choose(
        now=1000.0,
        local_hour=14.0,
        pose="sit_neutral",
        needs=NeedState(energy=0.7, arousal=0.1, grooming_urge=0.95),
    )
    assert plan.mode == BehaviorMode.GROOMING
    assert plan.steps[0].clip == "sit_to_groom"


def test_high_disturbance_prefers_observing_not_grooming():
    planner = BehaviorPlanner(random.Random(3))
    plan = planner.choose(
        now=1000.0,
        local_hour=14.0,
        pose="sit_neutral",
        needs=NeedState(arousal=0.8, disturbance=0.9, grooming_urge=0.95),
    )
    assert plan.mode == BehaviorMode.OBSERVING


def test_exhausted_cat_does_not_choose_locomotion():
    planner = BehaviorPlanner(random.Random(8))
    for _ in range(50):
        plan = planner.choose(
            now=1000.0,
            local_hour=7.0,
            pose="stand_neutral",
            needs=NeedState(energy=0.08, arousal=0.4),
        )
        assert plan.mode != BehaviorMode.LOCOMOTING


def test_grooming_cooldown_blocks_back_to_back_session():
    planner = BehaviorPlanner(random.Random(3))
    planner.last_grooming_ended_at = 900.0
    plan = planner.choose(
        now=1000.0,
        local_hour=14.0,
        pose="sit_neutral",
        needs=NeedState(grooming_urge=0.99, arousal=0.1),
    )
    assert plan.mode != BehaviorMode.GROOMING


def test_micro_actions_never_repeat_consecutively():
    planner = BehaviorPlanner(random.Random(12))
    observed = []
    for index in range(40):
        plan = planner.choose(
            now=1000.0 + index * 30.0,
            local_hour=14.0,
            pose="stand_neutral",
            needs=NeedState(energy=0.7, arousal=0.55),
        )
        if plan.mode == BehaviorMode.OBSERVING:
            observed.append(plan.steps[-1].clip)
    assert len(observed) >= 2
    assert all(a != b for a, b in zip(observed, observed[1:]))
```

- [ ] **Step 2: Verify red for missing planner**

Run:

```powershell
.\.venv\Scripts\python.exe -m pytest tests\test_behavior.py -v
```

Expected: import fails for `BehaviorPlanner`.

- [ ] **Step 3: Implement planner utilities and plans**

Append to `src/dajuzhi/behavior.py`:

```python
@dataclass(frozen=True)
class BehaviorPlan:
    mode: BehaviorMode
    steps: tuple[PlanStep, ...]


class BehaviorPlanner:
    def __init__(
        self,
        rng: random.Random,
        ledger: ActivityLedger | None = None,
        grooming_cooldown_s: float = 480.0,
    ) -> None:
        self.rng = rng
        self.ledger = ledger or ActivityLedger()
        self.grooming_builder = GroomingSessionBuilder(rng)
        self.grooming_cooldown_s = grooming_cooldown_s
        self.last_grooming_ended_at = float("-inf")
        self.last_micro_clip: str | None = None

    def _grooming_allowed(self, now: float, pose: str, needs: NeedState) -> bool:
        return (
            pose == "sit_neutral"
            and needs.grooming_urge >= 0.66
            and needs.arousal <= 0.45
            and needs.disturbance <= 0.25
            and now - self.last_grooming_ended_at >= self.grooming_cooldown_s
            and self.ledger.budget_factor(BehaviorMode.GROOMING, now) > 0.20
        )

    def choose(
        self,
        now: float,
        local_hour: float,
        pose: str,
        needs: NeedState,
    ) -> BehaviorPlan:
        if needs.disturbance >= 0.65 or needs.arousal >= 0.75:
            steps = [] if pose == "stand_neutral" else [PlanStep("sit_to_stand")]
            steps.append(PlanStep("idle_ear_twitch"))
            self.last_micro_clip = "idle_ear_twitch"
            return BehaviorPlan(BehaviorMode.OBSERVING, tuple(steps))
        if self._grooming_allowed(now, pose, needs):
            session = self.grooming_builder.build()
            return BehaviorPlan(BehaviorMode.GROOMING, session.steps)
        if needs.energy <= 0.20:
            steps = [] if pose == "sit_neutral" else [PlanStep("stand_to_sit")]
            steps.append(PlanStep("idle_sit_still", hold_s=45.0))
            return BehaviorPlan(BehaviorMode.RESTING, tuple(steps))
        activity = circadian_activity_multiplier(local_hour)
        walk_utility = (
            0.08
            * needs.energy
            * activity
            * self.ledger.budget_factor(BehaviorMode.LOCOMOTING, now)
        )
        observe_utility = 0.22 + 0.25 * needs.arousal
        rest_utility = 0.62 + 0.35 * (1.0 - needs.energy)
        roll = self.rng.random() * (walk_utility + observe_utility + rest_utility)
        if roll < walk_utility:
            steps = [] if pose == "stand_neutral" else [PlanStep("sit_to_stand")]
            steps.append(PlanStep("walk", repeats=self.rng.randint(2, 8)))
            return BehaviorPlan(
                BehaviorMode.LOCOMOTING,
                tuple(steps),
            )
        if roll < walk_utility + observe_utility:
            candidates = [
                clip
                for clip in ("idle_blink", "idle_ear_twitch", "idle_tail_tip")
                if clip != self.last_micro_clip
            ]
            clip = self.rng.choice(candidates)
            self.last_micro_clip = clip
            steps = [] if pose == "stand_neutral" else [PlanStep("sit_to_stand")]
            steps.append(PlanStep(clip))
            return BehaviorPlan(BehaviorMode.OBSERVING, tuple(steps))
        hold = self.rng.uniform(20.0, 90.0)
        steps = [] if pose == "sit_neutral" else [PlanStep("stand_to_sit")]
        steps.append(PlanStep("idle_sit_still", hold_s=hold))
        return BehaviorPlan(BehaviorMode.RESTING, tuple(steps))
```

- [ ] **Step 4: Verify planner and full pure tests**

Run:

```powershell
.\.venv\Scripts\python.exe -m pytest tests\test_needs.py tests\test_behavior.py -q
```

Expected: all pure behavior tests pass without Qt.

---

### Task 5: Pose-Aware Animation Controller

**Files:**
- Create: `src/dajuzhi/animation_controller.py`
- Create: `tests/test_animation_controller.py`

- [ ] **Step 1: Write failing controller tests**

Create `tests/test_animation_controller.py`:

```python
import pytest

from dajuzhi.animation_controller import AnimationController, ClipContract, ClipRequest


def contracts():
    return {
        "stand_to_sit": ClipContract(
            "stand_to_sit", "stand_neutral", "sit_neutral", (100, 100), (1,)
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


def test_hold_keeps_last_frame_before_finishing_clip():
    controller = AnimationController(contracts(), initial_pose="stand_neutral")
    controller.enqueue((ClipRequest("stand_to_sit", hold_ms=500),))
    controller.tick(100)
    controller.tick(100)
    assert controller.current.name == "stand_to_sit"
    assert controller.tick(499).clip == "stand_to_sit"
    assert controller.tick(1).clip is None
    assert controller.pose == "sit_neutral"
```

- [ ] **Step 2: Verify red**

Run:

```powershell
.\.venv\Scripts\python.exe -m pytest tests\test_animation_controller.py -v
```

Expected: missing module failure.

- [ ] **Step 3: Implement the controller**

Create `src/dajuzhi/animation_controller.py`:

```python
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Mapping


@dataclass(frozen=True)
class ClipContract:
    name: str
    entry_pose: str
    exit_pose: str
    frame_durations_ms: tuple[int, ...]
    safe_exit_frames: tuple[int, ...]


@dataclass(frozen=True)
class ClipRequest:
    name: str
    repeats: int = 1
    hold_ms: int = 0


@dataclass(frozen=True)
class FrameState:
    clip: str | None
    frame_index: int
    pose: str
    interrupted: bool = False


class AnimationController:
    def __init__(self, contracts: Mapping[str, ClipContract], initial_pose: str) -> None:
        self.contracts = dict(contracts)
        self.pose = initial_pose
        self.queue: deque[ClipRequest] = deque()
        self.current: ClipRequest | None = None
        self.frame_index = 0
        self.elapsed_ms = 0
        self.repeats_done = 0
        self.soft_interrupt = False
        self.hold_remaining_ms = 0

    def enqueue(self, requests: tuple[ClipRequest, ...]) -> None:
        pose = self.pose if self.current is None else self.contracts[self.current.name].exit_pose
        for request in requests:
            contract = self.contracts[request.name]
            if contract.entry_pose != pose:
                raise ValueError(
                    f"pose mismatch: {pose} cannot enter {contract.entry_pose} for {request.name}"
                )
            pose = contract.exit_pose
            self.queue.append(request)
        self._start_next()

    def _start_next(self) -> None:
        if self.current is None and self.queue:
            self.current = self.queue.popleft()
            self.frame_index = 0
            self.elapsed_ms = 0
            self.repeats_done = 0
            self.hold_remaining_ms = 0

    def _finish_current(self, contract: ClipContract) -> None:
        self.pose = contract.exit_pose
        self.current = None
        self.hold_remaining_ms = 0
        self._start_next()

    def request_interrupt(self, hard: bool) -> None:
        if hard:
            self.queue.clear()
            self.current = None
            self.soft_interrupt = False
        else:
            self.soft_interrupt = True

    def tick(self, delta_ms: int) -> FrameState:
        if self.current is None:
            return FrameState(None, 0, self.pose)
        contract = self.contracts[self.current.name]
        if self.hold_remaining_ms > 0:
            self.hold_remaining_ms = max(0, self.hold_remaining_ms - max(0, delta_ms))
            if self.hold_remaining_ms == 0:
                self._finish_current(contract)
            return FrameState(
                None if self.current is None else self.current.name,
                self.frame_index,
                self.pose,
            )
        self.elapsed_ms += max(0, delta_ms)
        duration = contract.frame_durations_ms[self.frame_index]
        interrupted = False
        if self.elapsed_ms >= duration:
            self.elapsed_ms -= duration
            if self.soft_interrupt and self.frame_index in contract.safe_exit_frames:
                self.queue.clear()
                self.current = None
                self.soft_interrupt = False
                interrupted = True
            elif self.frame_index + 1 < len(contract.frame_durations_ms):
                self.frame_index += 1
            else:
                self.repeats_done += 1
                if self.repeats_done < max(1, self.current.repeats):
                    self.frame_index = 0
                elif self.current.hold_ms > 0:
                    self.hold_remaining_ms = self.current.hold_ms
                else:
                    self._finish_current(contract)
        return FrameState(
            None if self.current is None else self.current.name,
            self.frame_index,
            self.pose,
            interrupted,
        )
```

- [ ] **Step 4: Verify controller tests**

Run:

```powershell
.\.venv\Scripts\python.exe -m pytest tests\test_animation_controller.py -q
```

Expected: five tests pass.

---

### Task 6: Manifest Version 2 and Atomic Fallback

**Files:**
- Modify: `src/dajuzhi/assets.py`
- Create: `tests/test_manifest_v2.py`
- Create: `assets/manifest-v2.json`

- [ ] **Step 1: Write failing manifest-v2 tests**

Create `tests/test_manifest_v2.py`:

```python
import json

import pytest

from dajuzhi.assets import AssetValidationError, load_clip_contracts, select_manifest


def write_manifest(path, states):
    path.write_text(
        json.dumps({"version": 2, "frame_size": 128, "states": states}),
        encoding="utf-8",
    )


def test_manifest_v2_requires_pose_contract(tmp_path):
    path = tmp_path / "manifest-v2.json"
    write_manifest(path, {"idle_blink": {"frames": 4}})
    with pytest.raises(AssetValidationError, match="entry_pose"):
        load_clip_contracts(path)


def test_manifest_v2_rejects_frame_duration_count_mismatch(tmp_path):
    path = tmp_path / "manifest-v2.json"
    write_manifest(
        path,
        {
            "idle_blink": {
                "frames": 4,
                "entry_pose": "stand_neutral",
                "exit_pose": "stand_neutral",
                "frame_durations_ms": [100, 100],
                "safe_exit_frames": [0, 3],
                "ground_anchor": [64, 124],
            }
        },
    )
    with pytest.raises(AssetValidationError, match="frame_durations_ms"):
        load_clip_contracts(path)


def test_incomplete_v2_falls_back_to_v1(tmp_path):
    v1 = tmp_path / "manifest.json"
    v2 = tmp_path / "manifest-v2.json"
    v1.write_text('{"version": 1, "states": {}}', encoding="utf-8")
    v2.write_text('{"version": 2, "states": {}}', encoding="utf-8")
    assert select_manifest(v1, v2, expected_v2_states={"idle_blink"}) == v1


def test_v2_with_missing_frame_files_falls_back_to_v1(tmp_path):
    v1 = tmp_path / "manifest.json"
    v2 = tmp_path / "manifest-v2.json"
    v1.write_text('{"version": 1, "states": {}}', encoding="utf-8")
    write_manifest(
        v2,
        {
            "idle_blink": {
                "frames": 1,
                "entry_pose": "stand_neutral",
                "exit_pose": "stand_neutral",
                "frame_durations_ms": [100],
                "safe_exit_frames": [0],
                "ground_anchor": [64, 124],
            }
        },
    )
    assert select_manifest(v1, v2, expected_v2_states={"idle_blink"}) == v1
```

- [ ] **Step 2: Verify red**

Run:

```powershell
.\.venv\Scripts\python.exe -m pytest tests\test_manifest_v2.py -v
```

Expected: import failures for the new loader functions.

- [ ] **Step 3: Add strict contract parsing to `assets.py`**

Add these functions after `_positive_integer` in `src/dajuzhi/assets.py`:

```python
from .animation_controller import ClipContract


def load_clip_contracts(path: str | Path) -> dict[str, ClipContract]:
    manifest = _load_manifest(Path(path))
    if manifest.get("version") != 2:
        raise AssetValidationError("manifest version must be 2")
    states = manifest.get("states")
    if not isinstance(states, dict) or not states:
        raise AssetValidationError("manifest v2 states must be non-empty")
    contracts: dict[str, ClipContract] = {}
    for name, entry in states.items():
        required = ("entry_pose", "exit_pose", "frame_durations_ms", "safe_exit_frames", "ground_anchor")
        missing = [field for field in required if field not in entry]
        if missing:
            raise AssetValidationError(f"{name}: missing {', '.join(missing)}")
        count = _positive_integer(entry.get("frames"), f"{name}.frames")
        durations = tuple(entry["frame_durations_ms"])
        if len(durations) != count or any(not isinstance(value, int) or value <= 0 for value in durations):
            raise AssetValidationError(f"{name}: invalid frame_durations_ms")
        safe = tuple(entry["safe_exit_frames"])
        if any(not isinstance(value, int) or value < 0 or value >= count for value in safe):
            raise AssetValidationError(f"{name}: invalid safe_exit_frames")
        anchor = entry["ground_anchor"]
        if not isinstance(anchor, list) or len(anchor) != 2:
            raise AssetValidationError(f"{name}: invalid ground_anchor")
        contracts[name] = ClipContract(
            name,
            entry["entry_pose"],
            entry["exit_pose"],
            durations,
            safe,
        )
    return contracts


def select_manifest(
    v1_path: str | Path,
    v2_path: str | Path,
    expected_v2_states: set[str],
) -> Path:
    v1 = Path(v1_path)
    v2 = Path(v2_path)
    if not v2.is_file():
        return v1
    try:
        contracts = load_clip_contracts(v2)
    except AssetValidationError:
        return v1
    if set(contracts) != expected_v2_states:
        return v1
    manifest = _load_manifest(v2)
    frame_root = v2.parent / "v2" / "frames"
    expected_paths: list[Path] = []
    for state, entry in manifest["states"].items():
        count = entry["frames"]
        expected_paths.extend(
            frame_root / state / f"{state}_{index:02d}.png"
            for index in range(1, count + 1)
        )
    if any(not path.is_file() for path in expected_paths):
        return v1
    audit = asset_pipeline.audit_frames(expected_paths, expected_size=manifest["frame_size"])
    if any(audit.values()):
        return v1
    return v2
```

- [ ] **Step 4: Verify manifest tests and legacy audit**

Run:

```powershell
.\.venv\Scripts\python.exe -m pytest tests\test_manifest_v2.py tests\test_assets.py -q
.\.venv\Scripts\python.exe -m dajuzhi.assets --audit .\assets\manifest.json
```

Expected: tests pass and legacy audit still prints `11 states, 58 frames`.

---

### Task 7: Settings Schema Version 2

**Files:**
- Modify: `src/dajuzhi/settings.py`
- Modify: `tests/test_settings.py`

- [ ] **Step 1: Add failing migration tests**

Append to `tests/test_settings.py`:

```python
def test_v1_settings_migrate_to_natural_need_defaults(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text('{"mood": 80, "x": 10, "y": 20}', encoding="utf-8")
    loaded = SettingsStore(path, seed=7).load()
    assert loaded.schema_version == 2
    assert loaded.mood == 80
    assert 0.30 <= loaded.grooming_urge <= 0.60
    assert 0.45 <= loaded.energy <= 0.80


def test_v2_need_values_are_clamped(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(
        '{"schema_version":2,"mood":70,"energy":9,"arousal":-3,'
        '"grooming_urge":0.7,"social_interest":0.5}',
        encoding="utf-8",
    )
    loaded = SettingsStore(path, seed=1).load()
    assert loaded.energy == 1.0
    assert loaded.arousal == 0.0
```

- [ ] **Step 2: Verify red**

Run:

```powershell
.\.venv\Scripts\python.exe -m pytest tests\test_settings.py -v
```

Expected: constructor/schema attribute failures.

- [ ] **Step 3: Extend `PetSettings` and deterministic migration**

Replace the dataclass and store constructor in `src/dajuzhi/settings.py` with:

```python
import random


def _unit(value: object, default: float) -> float:
    if not isinstance(value, (int, float)):
        return default
    return max(0.0, min(1.0, float(value)))


@dataclass(frozen=True)
class PetSettings:
    schema_version: int = 2
    mood: int = 70
    x: int | None = None
    y: int | None = None
    energy: float = 0.65
    arousal: float = 0.20
    grooming_urge: float = 0.45
    social_interest: float = 0.65


class SettingsStore:
    def __init__(self, path: str | Path, seed: int = 0) -> None:
        self.path = Path(path)
        self.rng = random.Random(seed)
```

Replace the successful dictionary branch in `load()` with:

```python
        mood = raw.get("mood", 70)
        mood = max(0, min(100, mood)) if isinstance(mood, int) else 70
        x = raw.get("x") if isinstance(raw.get("x"), int) else None
        y = raw.get("y") if isinstance(raw.get("y"), int) else None
        version = raw.get("schema_version", 1)
        if version == 1:
            return PetSettings(
                mood=mood,
                x=x,
                y=y,
                energy=self.rng.uniform(0.45, 0.80),
                grooming_urge=self.rng.uniform(0.30, 0.60),
            )
        return PetSettings(
            mood=mood,
            x=x,
            y=y,
            energy=_unit(raw.get("energy"), 0.65),
            arousal=_unit(raw.get("arousal"), 0.20),
            grooming_urge=_unit(raw.get("grooming_urge"), 0.45),
            social_interest=_unit(raw.get("social_interest"), 0.65),
        )
```

- [ ] **Step 4: Update persistence call sites and old assertions**

Update existing tests to construct `PetSettings` with keyword arguments so schema version remains explicit. Replace the `app.py` shutdown save call with:

```python
        current_needs = getattr(window, "needs", NeedState())
        store.save(
            PetSettings(
                mood=machine.mood,
                x=window.x(),
                y=window.y(),
                energy=current_needs.energy,
                arousal=current_needs.arousal,
                grooming_urge=current_needs.grooming_urge,
                social_interest=current_needs.social_interest,
            )
        )
```

Import `NeedState` in `app.py`. Run:

```powershell
.\.venv\Scripts\python.exe -m pytest tests\test_settings.py -q
```

Expected: all settings tests pass.

---

### Task 8: Window Adapter Integration

**Files:**
- Modify: `src/dajuzhi/window.py`
- Modify: `src/dajuzhi/app.py`
- Modify: `run.ps1`
- Create: `tests/test_ethology_window.py`

- [ ] **Step 1: Write failing Qt adapter tests**

Create `tests/test_ethology_window.py`:

```python
from pathlib import Path

from PyQt5.QtCore import QRect

from dajuzhi.animation_controller import AnimationController, ClipContract
from dajuzhi.assets import AnimationLibrary
from dajuzhi.behavior import ActivityLedger, BehaviorPlanner
from dajuzhi.needs import NeedState
from dajuzhi.window import DesktopPetWindow


ASSETS = Path(__file__).parents[1] / "assets" / "frames"


def make_ethology_window(qtbot):
    library = AnimationLibrary(ASSETS)
    contracts = {
        "idle_stand": ClipContract(
            "idle_stand", "stand_neutral", "stand_neutral", (100, 100, 100, 100), (0, 3)
        )
    }
    controller = AnimationController(contracts, "stand_neutral")
    window = DesktopPetWindow(
        library,
        planner=BehaviorPlanner(__import__("random").Random(1), ActivityLedger()),
        needs=NeedState(),
        animation_controller=controller,
        geometry_provider=lambda: QRect(0, 0, 1920, 1040),
    )
    qtbot.addWidget(window)
    return window


def test_need_tick_does_not_force_visible_action(qtbot):
    window = make_ethology_window(qtbot)
    before = window.animation_controller.current
    window.tick_needs(delta_s=1.0)
    assert window.animation_controller.current == before


def test_cursor_motion_raises_arousal_gradually(qtbot):
    window = make_ethology_window(qtbot)
    before = window.needs.arousal
    window.register_cursor_impulse(0.2)
    window.tick_needs(delta_s=1.0)
    assert before < window.needs.arousal < 0.5


def test_drag_hard_interrupts_animation_queue(qtbot):
    window = make_ethology_window(qtbot)
    window.animation_controller.enqueue(())
    window.start_drag_override()
    assert window.animation_controller.current is None


def test_completed_grooming_plan_updates_ledger_and_need(qtbot):
    window = make_ethology_window(qtbot)
    mode = __import__("dajuzhi.behavior", fromlist=["BehaviorMode"]).BehaviorMode.GROOMING
    window.active_behavior_mode = mode
    window.behavior_started_at = 100.0
    window.needs = __import__("dajuzhi.needs", fromlist=["NeedState"]).NeedState(grooming_urge=0.9)
    window.finish_behavior_plan(now=140.0)
    assert window.planner.ledger.shares(140.0)[mode] > 0
    assert window.needs.grooming_urge < 0.9
```

- [ ] **Step 2: Verify red for the new constructor contract**

Run:

```powershell
$env:QT_QPA_PLATFORM='offscreen'
.\.venv\Scripts\python.exe -m pytest tests\test_ethology_window.py -v
```

Expected: constructor rejects the new keyword arguments.

- [ ] **Step 3: Refactor `DesktopPetWindow` composition without removing v1 fallback**

Change the constructor signature in `src/dajuzhi/window.py` to:

```python
    def __init__(
        self,
        library: AnimationLibrary,
        machine: PetStateMachine | None = None,
        planner: BehaviorPlanner | None = None,
        needs: NeedState | None = None,
        animation_controller: AnimationController | None = None,
        geometry_provider: Callable[[], QRect] | None = None,
        drag_geometry_provider: Callable[[QPoint], QRect] | None = None,
        debug_profile: dict[str, float] | None = None,
    ) -> None:
```

Initialize v2 fields after the current tracker construction:

```python
        self.planner = planner
        self.needs = needs or NeedState()
        self.animation_controller = animation_controller
        self.debug_profile = debug_profile or PRODUCTION_PROFILE
        self.cursor_impulse = 0.0
        self.active_behavior_mode = BehaviorMode.RESTING
        self.behavior_started_at = time.monotonic()
        self.need_timer = QTimer(self)
        self.need_timer.timeout.connect(lambda: self.tick_needs(NEED_TICK_S))
        self.behavior_timer = QTimer(self)
        self.behavior_timer.setSingleShot(True)
        self.behavior_timer.timeout.connect(self.plan_next_behavior)
```

Add these methods:

```python
    def register_cursor_impulse(self, impulse: float) -> None:
        self.cursor_impulse = min(1.0, self.cursor_impulse + max(0.0, impulse))

    def tick_needs(self, delta_s: float) -> None:
        if self.planner is None:
            return
        mode = getattr(self, "active_behavior_mode", BehaviorMode.RESTING).value
        self.needs = self.needs.step(
            delta_s,
            mode,
            cursor_impulse=self.cursor_impulse,
            rate_scale=self.debug_profile["need_rate_scale"],
        )
        self.cursor_impulse *= 0.35

    def start_drag_override(self) -> None:
        if self.animation_controller is not None:
            self.animation_controller.request_interrupt(hard=True)

    def plan_next_behavior(self) -> None:
        if self.planner is None or self.animation_controller is None:
            return
        now = time.monotonic()
        hour = __import__("datetime").datetime.now().hour
        plan = self.planner.choose(now, float(hour), self.animation_controller.pose, self.needs)
        self.active_behavior_mode = plan.mode
        self.behavior_started_at = now
        requests = tuple(
            ClipRequest(step.clip, step.repeats, round(step.hold_s * 1000))
            for step in plan.steps
        )
        self.animation_controller.enqueue(requests)
        delay_s = self.machine.rng.uniform(12.0, 45.0) / self.debug_profile["time_scale"]
        self.behavior_timer.start(round(delay_s * 1000))

    def finish_behavior_plan(self, now: float | None = None) -> None:
        if self.planner is None:
            return
        ended_at = time.monotonic() if now is None else now
        duration = max(0.0, ended_at - self.behavior_started_at)
        completed_mode = self.active_behavior_mode
        self.planner.ledger.record(ended_at, completed_mode, duration)
        if completed_mode == BehaviorMode.GROOMING:
            self.planner.last_grooming_ended_at = ended_at
            self.needs = self.needs.after_grooming_region(duration)
        self.behavior_started_at = ended_at
        self.active_behavior_mode = BehaviorMode.RESTING
```

Start `need_timer` and `behavior_timer` only when all v2 collaborators exist. Include them in `closeEvent()` timer shutdown. Keep the current `PetStateMachine` path active when v2 is unavailable.

When the animation controller changes from a non-empty queue to empty, call `finish_behavior_plan()` exactly once. A hard drag interruption records the elapsed mode before switching to `DRAGGED`; it does not apply grooming completion credit.

- [ ] **Step 4: Convert cursor and drag event sources**

In `mouseMoveEvent`, before the current branches, calculate cursor speed and call `register_cursor_impulse(min(1.0, speed_px_s / 800.0))`. In the first frame of dragging call `start_drag_override()` before switching to the drag sprite. Do not delete the tested v1 behavior until manifest-v2 activation.

- [ ] **Step 5: Compose v2 collaborators in `app.py` behind manifest selection**

After selecting a complete v2 manifest:

```python
        contracts = load_clip_contracts(selected_manifest)
        controller = AnimationController(contracts, initial_pose="stand_neutral")
        needs = NeedState(
            energy=settings.energy,
            arousal=settings.arousal,
            grooming_urge=settings.grooming_urge,
            social_interest=settings.social_interest,
        )
        planner = BehaviorPlanner(random.Random())
        window = DesktopPetWindow(
            library,
            planner=planner,
            needs=needs,
            animation_controller=controller,
            debug_profile=DEBUG_PROFILE if args.debug_behavior else PRODUCTION_PROFILE,
        )
```

Add `--debug-behavior` to `build_parser()` with `action="store_true"`.

Update `run.ps1` so the debug flag is discoverable and forwarded:

```powershell
param([switch]$DebugBehavior)
$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$Python = Join-Path $ProjectRoot ".venv\Scripts\pythonw.exe"
if (-not (Test-Path -LiteralPath $Python)) {
    throw "DaJuZi is not installed. Run install.ps1 first."
}
$Arguments = @("-m", "dajuzhi")
if ($DebugBehavior) { $Arguments += "--debug-behavior" }
Start-Process -FilePath $Python -ArgumentList $Arguments -WorkingDirectory $ProjectRoot
```

- [ ] **Step 6: Verify old and new Qt paths**

Run:

```powershell
$env:QT_QPA_PLATFORM='offscreen'
.\.venv\Scripts\python.exe -m pytest tests\test_window.py tests\test_ethology_window.py tests\test_app.py -q
```

Expected: all v1 regression tests and new adapter tests pass.

---

### Task 9: Fixed-Seed Simulation and Debug CLI

**Files:**
- Create: `tools/simulate_behavior.py`
- Create: `tests/test_ethology_simulation.py`

- [ ] **Step 1: Write failing 24-hour simulation test**

Create `tests/test_ethology_simulation.py`:

```python
from tools.simulate_behavior import simulate


def test_fixed_seed_day_matches_cat_activity_budget():
    report = simulate(hours=24.0, seed=42, step_s=5.0)
    assert 0.75 <= report["inactive_share"] <= 0.90
    assert 0.03 <= report["grooming_share"] <= 0.08
    assert 0.01 <= report["locomotion_share"] <= 0.06
    assert 2 <= report["grooming_regions_min"]
    assert report["grooming_regions_max"] <= 7
    assert report["consecutive_micro_repeats"] == 0


def test_debug_profile_uses_same_planner_and_more_sessions():
    production = simulate(hours=1.0, seed=7, step_s=5.0, debug=False)
    debug = simulate(hours=1.0, seed=7, step_s=5.0, debug=True)
    assert debug["grooming_sessions"] > production["grooming_sessions"]
```

- [ ] **Step 2: Verify red**

Run:

```powershell
.\.venv\Scripts\python.exe -m pytest tests\test_ethology_simulation.py -v
```

Expected: import failure for `tools.simulate_behavior`.

- [ ] **Step 3: Implement simulation CLI**

Create `tools/simulate_behavior.py`:

```python
from __future__ import annotations

import argparse
import json
import random

from dajuzhi.behavior import ActivityLedger, BehaviorMode, BehaviorPlanner
from dajuzhi.needs import NeedState


def simulate(hours: float, seed: int, step_s: float, debug: bool = False) -> dict:
    rng = random.Random(seed)
    ledger = ActivityLedger(window_s=1800.0)
    planner = BehaviorPlanner(
        rng,
        ledger,
        grooming_cooldown_s=60.0 if debug else 480.0,
    )
    needs = NeedState(grooming_urge=0.60 if debug else 0.45)
    now = 0.0
    totals = {mode: 0.0 for mode in BehaviorMode}
    grooming_counts: list[int] = []
    last_micro = None
    consecutive_micro = 0
    pose = "sit_neutral"
    while now < hours * 3600.0:
        plan = planner.choose(now, (now / 3600.0) % 24.0, pose, needs)
        duration = step_s
        if plan.mode == BehaviorMode.GROOMING:
            regions = [step for step in plan.steps if step.clip.startswith("groom_") and step.clip not in {"groom_pause", "groom_settle"}]
            grooming_counts.append(len(regions))
            duration = min(90.0, max(20.0, len(regions) * 10.0))
            planner.last_grooming_ended_at = now + duration
            needs = needs.after_grooming_region(duration)
            pose = "sit_neutral"
        elif plan.mode == BehaviorMode.OBSERVING:
            micro = plan.steps[0].clip
            if micro == last_micro:
                consecutive_micro += 1
            last_micro = micro
        elif plan.mode == BehaviorMode.LOCOMOTING:
            pose = "stand_neutral"
        else:
            pose = "sit_neutral"
        totals[plan.mode] += duration
        ledger.record(now + duration, plan.mode, duration)
        needs = needs.step(
            duration,
            plan.mode.value,
            rate_scale=20.0 if debug else 1.0,
        )
        now += duration
    denominator = sum(totals.values())
    inactive = totals[BehaviorMode.RESTING] + totals[BehaviorMode.OBSERVING]
    return {
        "inactive_share": inactive / denominator,
        "grooming_share": totals[BehaviorMode.GROOMING] / denominator,
        "locomotion_share": totals[BehaviorMode.LOCOMOTING] / denominator,
        "grooming_sessions": len(grooming_counts),
        "grooming_regions_min": min(grooming_counts, default=2),
        "grooming_regions_max": max(grooming_counts, default=2),
        "consecutive_micro_repeats": consecutive_micro,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--hours", type=float, default=24.0)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--step", type=float, default=5.0)
    parser.add_argument("--debug", action="store_true")
    args = parser.parse_args()
    print(json.dumps(simulate(args.hours, args.seed, args.step, args.debug), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 4: Calibrate only documented constants**

Run the fixed-seed test. If shares miss approved ranges, adjust only the explicit utilities/rates in `needs.py` and `behavior.py`; do not weaken the test ranges. Record the final fixed-seed report in `qa/ethology-simulation.json`.

- [ ] **Step 5: Verify simulation**

Run:

```powershell
.\.venv\Scripts\python.exe -m pytest tests\test_ethology_simulation.py -q
.\.venv\Scripts\python.exe .\tools\simulate_behavior.py --hours 24 --seed 42
```

Expected: tests pass and JSON values fall within the acceptance ranges.

---

### Task 10: Generate Micro-Behavior and Bridge Assets

**Files:**
- Create: `tools/generate_ethology_sprites.py`
- Create: `assets/v2/source/*`
- Create: `assets/v2/frames/idle_stand_still/idle_stand_still_01.png`
- Create: `assets/v2/frames/idle_sit_still/idle_sit_still_01.png`
- Create: `assets/v2/frames/{idle_blink,idle_ear_twitch,idle_tail_tip,stand_to_sit,sit_to_stand}/*`

- [ ] **Step 1: Extract stable base poses without redrawing**

Copy the already accepted neutral first frames into v2 with new state names:

```powershell
New-Item -ItemType Directory -Force '.\assets\v2\frames\idle_stand_still' | Out-Null
New-Item -ItemType Directory -Force '.\assets\v2\frames\idle_sit_still' | Out-Null
Copy-Item '.\assets\frames\idle_stand\idle_stand_01.png' '.\assets\v2\frames\idle_stand_still\idle_stand_still_01.png'
Copy-Item '.\assets\frames\idle_sit\idle_sit_01.png' '.\assets\v2\frames\idle_sit_still\idle_sit_still_01.png'
```

Audit both frames for 128×128 RGBA, four-edge margins, and distinct hashes. These single-frame clips provide stable non-looping base poses; they are not new generated bitmap substitutes.

- [ ] **Step 2: Create the gated generation table**

Implement `tools/generate_ethology_sprites.py` by reusing the resolver/Director/chroma-key/audit functions from `tools/generate_sprites.py`. The exact first batch is:

```python
BATCH_ONE = {
    "idle_blink": (4, 2, 2, "stand_neutral", "stand_neutral", [900, 80, 70, 160]),
    "idle_ear_twitch": (4, 2, 2, "stand_neutral", "stand_neutral", [180, 120, 160, 300]),
    "idle_tail_tip": (4, 2, 2, "stand_neutral", "stand_neutral", [260, 180, 220, 420]),
    "stand_to_sit": (6, 2, 3, "stand_neutral", "sit_neutral", [120, 110, 100, 110, 130, 220]),
    "sit_to_stand": (6, 2, 3, "sit_neutral", "stand_neutral", [140, 120, 100, 110, 130, 220]),
}
```

For every output, the script must:

1. run `resolve_prompt_preset.py --request "确认：按需求驱动真实猫行为改造大橘子桌宠"`;
2. run `generate_openai_image.py` with `gpt-image-2`, exact request, check file, supplied DaJuZi reference URL, chroma background, and a versioned basename;
3. never resubmit pending-without-task-ID;
4. remove chroma with the bundled helper;
5. split with a grid whose cells are at least as wide as they are tall for side-profile clips;
6. audit all four edges, alpha, dimensions, duplicates, counts, and names;
7. save the Director prompt under `assets/v2/source/<state>-prompt.txt`.

- [ ] **Step 3: Use these exact prompt bodies**

Store these state-specific instructions in the generation table:

```text
idle_blink: same completely still right-facing stand; only eyelids change from open to half closed to closed and open; ears, tail, paws, body and ground anchor do not move.
idle_ear_twitch: same completely still stand; only one ear rotates backward briefly and returns; no body sway, no blink, no tail motion.
idle_tail_tip: same completely still stand; only the final quarter of the tail bends a few degrees and returns; paws and torso remain pixel-aligned.
stand_to_sit: six sequential anatomical phases from neutral stand to neutral sit; rear legs fold, pelvis lowers, front paws settle together; no teleporting limbs.
sit_to_stand: six sequential anatomical phases from neutral sit to stand; weight shifts forward, rear legs extend, then all paws settle; do not reverse the previous drawings mechanically.
```

Common prompt invariants: exact DaJuZi identity, same semi-realistic style, strict frame grid, 15% green gutter, no shadow/text/panel line, right-facing default, and identical `[64,124]` ground anchor.

- [ ] **Step 4: Generate one state at a time**

Run each state separately so a failure stops only that asset:

```powershell
$env:PYTHONIOENCODING='utf-8'
$env:PYTHONUTF8='1'
$OutputEncoding = [Console]::OutputEncoding = [Console]::InputEncoding = [System.Text.UTF8Encoding]::new($false)
.\.venv\Scripts\python.exe .\tools\generate_ethology_sprites.py --state idle_blink
.\.venv\Scripts\python.exe .\tools\generate_ethology_sprites.py --state idle_ear_twitch
.\.venv\Scripts\python.exe .\tools\generate_ethology_sprites.py --state idle_tail_tip
.\.venv\Scripts\python.exe .\tools\generate_ethology_sprites.py --state stand_to_sit
.\.venv\Scripts\python.exe .\tools\generate_ethology_sprites.py --state sit_to_stand
```

Expected: each command prints its request ID, `preset_id` or `none`, frame count, audit result, and saved prompt path.

- [ ] **Step 5: Verify the first batch**

Run the asset audit in staging mode and generate a contact sheet for review:

```powershell
.\.venv\Scripts\python.exe .\tools\generate_ethology_sprites.py --audit-batch-one
```

Expected: seven groups, 26 frames including the two derived stable poses, with no clipping/duplicate/anchor errors. Do not activate manifest v2 yet.

---

### Task 11: Generate Grooming Assets with Identity Chaining

**Files:**
- Modify: `tools/generate_ethology_sprites.py`
- Create: `assets/v2/frames/{groom_paw_face,groom_chest,groom_flank,groom_hindleg,groom_tail,groom_pause,groom_settle}/*`

- [ ] **Step 1: Add the grooming batch**

Add this exact table:

```python
BATCH_TWO = {
    "groom_paw_face": (10, "sit_neutral", "groom_pose"),
    "groom_chest": (8, "groom_pose", "groom_pose"),
    "groom_flank": (8, "groom_pose", "groom_pose"),
    "groom_hindleg": (8, "groom_pose", "groom_pose"),
    "groom_tail": (8, "groom_pose", "groom_pose"),
    "groom_pause": (4, "groom_pose", "groom_pose"),
    "groom_settle": (6, "groom_pose", "sit_neutral"),
}
```

- [ ] **Step 2: Generate the authoritative grooming identity sheet**

Generate `groom_paw_face` first in multiple smaller sheets rather than one 10-cell grid:

- frames 1–4: sit, lean, lick front paw twice;
- frames 5–8: raise wet paw and wipe cheek/ear;
- frames 9–10: lower paw into stable grooming pose.

Every segment uses the previous accepted segment Director `source_url` as its sole identity/style reference. If the URL cannot be recovered from metadata, stop instead of falling back to the original photo.

- [ ] **Step 3: Chain all remaining grooming groups**

Use the accepted `groom_paw_face` source sheet as the primary reference for all six remaining grooming groups. The exact action descriptions are:

```text
groom_chest: head bends down; tongue contacts upper chest in three short strokes; head lifts slightly between strokes.
groom_flank: seated torso bends laterally toward the near flank; three tongue contacts; rear paws remain grounded.
groom_hindleg: one hind leg lifts naturally; head reaches inner then outer hind leg; balance remains anatomically plausible.
groom_tail: tail is brought near the mouth; cat licks from base toward mid-tail; no biting or exaggerated curl.
groom_pause: tongue stops; head lifts; eyes and one ear orient toward the environment; body stays in grooming pose.
groom_settle: hind leg/tail returns to ground; spine straightens; paws return to neutral sitting anchor.
```

- [ ] **Step 4: Audit every generated group before continuing**

Run:

```powershell
.\.venv\Scripts\python.exe .\tools\generate_ethology_sprites.py --audit-batch-two
```

Expected: seven groups, 52 frames, all contracts and four-edge margins valid. Save contact sheets under `qa/ethology-assets/`; do not reference temporary files from the app.

---

### Task 12: Build and Activate Manifest Version 2

**Files:**
- Create: `assets/manifest-v2.json`
- Modify: `src/dajuzhi/app.py`
- Modify: `README.md`
- Test: `tests/test_manifest_v2.py`

- [ ] **Step 1: Generate manifest-v2 from audited metadata**

Copy the nine retained legacy families into the atomic v2 frame root before writing the manifest:

```powershell
foreach ($state in @('walk','run','sleep','pet_happy','drag','curious','pounce','rub','stretch')) {
    $destination = Join-Path '.\assets\v2\frames' $state
    New-Item -ItemType Directory -Force $destination | Out-Null
    Copy-Item ".\assets\frames\$state\*.png" $destination -Force
}
```

The generation tool must write all twelve generated entries, two derived still entries, and nine copied legacy locomotion/interaction entries. Each entry includes exact frame count, entry/exit pose, per-frame durations, safe exits, `[64,124]` ground anchor, and the `assets/v2/frames` relative path. Keeping all v2 frames under one root lets activation remain atomic and avoids resolving two incompatible asset trees at runtime.

Required pose routes:

```text
stand_neutral -> stand_to_sit -> sit_neutral
sit_neutral -> sit_to_stand -> stand_neutral
sit_neutral -> groom_paw_face -> groom_pose
groom_pose -> groom_chest/flank/hindleg/tail/pause -> groom_pose
groom_pose -> groom_settle -> sit_neutral
```

- [ ] **Step 2: Add complete-manifest activation test**

Append to `tests/test_manifest_v2.py`:

```python
from pathlib import Path

from dajuzhi.assets import REQUIRED_V2_STATES


def test_project_manifest_v2_is_complete():
    project_root = Path(__file__).parents[1]
    path = project_root / "assets" / "manifest-v2.json"
    contracts = load_clip_contracts(path)
    assert set(contracts) == REQUIRED_V2_STATES
```

Define the exact set in `assets.py`:

```python
REQUIRED_V2_STATES = {
    "idle_stand_still",
    "idle_sit_still",
    "idle_blink",
    "idle_ear_twitch",
    "idle_tail_tip",
    "stand_to_sit",
    "sit_to_stand",
    "groom_paw_face",
    "groom_chest",
    "groom_flank",
    "groom_hindleg",
    "groom_tail",
    "groom_pause",
    "groom_settle",
    "walk",
    "run",
    "sleep",
    "pet_happy",
    "drag",
    "curious",
    "pounce",
    "rub",
    "stretch",
}
```

Every retained legacy clip must receive manifest-v2 pose metadata. Locomotion and standing interactions use `stand_neutral`; sleeping keeps `sleep_pose`; sitting interaction clips route through `sit_neutral`. The v2 manifest must not contain the animated v1 `idle_stand` or `idle_sit` loops because the derived still clips replace them.

- [ ] **Step 3: Switch `app.py` through `select_manifest` only**

The app must call:

```python
selected_manifest = select_manifest(
    project_root / "assets" / "manifest.json",
    project_root / "assets" / "manifest-v2.json",
    REQUIRED_V2_STATES,
)
```

If v2 is selected, construct the new planner/controller path. If v1 is selected, construct the current tested state-machine path unchanged.

Select the matching frame root explicitly:

```python
frame_root = (
    project_root / "assets" / "v2" / "frames"
    if selected_manifest.name == "manifest-v2.json"
    else project_root / "assets" / "frames"
)
library = AnimationLibrary(frame_root, manifest_path=selected_manifest)
```

- [ ] **Step 4: Run the full asset and startup gates**

Run:

```powershell
.\.venv\Scripts\python.exe -m dajuzhi.assets --audit .\assets\manifest-v2.json
$env:QT_QPA_PLATFORM='offscreen'
.\.venv\Scripts\python.exe -m dajuzhi --smoke-test
```

Expected: v2 audit reports the full state/frame count and smoke output explicitly says `manifest v2`.

---

### Task 13: Final Regression, Simulation, Review, and Live Windows QA

**Files:**
- Modify: `README.md`
- Create: `qa/ethology-simulation.json`
- Create: `qa/ethology-live-window.json`
- Create: `qa/ethology-assets/contact-sheet-*.png`

- [ ] **Step 1: Update documentation**

Document:

- needs-driven behavior instead of periodic randomness;
- why grooming is infrequent in production;
- `--debug-behavior` for accelerated observation;
- right-click pause/reset/exit controls;
- manifest-v1 fallback behavior;
- log and settings schema-v2 locations.

- [ ] **Step 2: Run all automated tests fresh**

Run:

```powershell
$env:QT_QPA_PLATFORM='offscreen'
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m compileall -q src tools
.\.venv\Scripts\python.exe -m dajuzhi.assets --audit .\assets\manifest-v2.json
.\.venv\Scripts\python.exe .\tools\simulate_behavior.py --hours 24 --seed 42
.\.venv\Scripts\python.exe -m dajuzhi --smoke-test
```

Expected: zero failures, no compile errors, manifest-v2 audit success, simulation within approved ranges, and smoke reports v2.

- [ ] **Step 3: Run accelerated grooming observation**

Launch:

```powershell
.\run.ps1 -DebugBehavior
```

Observe at least one complete two-to-seven-region grooming plan. Verify stable ground anchor, irregular pauses, pose-compatible transitions, and immediate drag interruption. Stop the debug process before production launch.

- [ ] **Step 4: Run five-minute production observation**

Launch normal `run.ps1`. Record:

- no whole-body periodic wobble;
- mostly stable sitting/standing/lying poses;
- sparse non-repeating blink/ear/tail micro-actions;
- no rapid action oscillation;
- logical position remains stable during non-locomotion clips;
- live process remains frameless, topmost, layered, alpha-masked, and responsive.

Write the measurements and native window probe results to `qa/ethology-live-window.json`.

- [ ] **Step 5: Request independent code and asset review**

The reviewer must inspect the design requirements, simulation report, frame contact sheets, transition metadata, and live QA. Fix all Critical and Important findings, then rerun Step 2.

- [ ] **Step 6: Leave only the production process running**

Close the previous v1/debug process, launch the final normal DaJuZi process, verify one healthy visible window, and report the actual PID plus final project paths.
