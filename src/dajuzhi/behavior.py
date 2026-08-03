from collections import deque
from dataclasses import dataclass, field
from enum import Enum
from math import isfinite
from random import Random
from types import MappingProxyType

from .needs import NeedState, circadian_activity_multiplier


class BehaviorMode(str, Enum):
    RESTING = "RESTING"
    OBSERVING = "OBSERVING"
    GROOMING = "GROOMING"
    LOCOMOTING = "LOCOMOTING"
    INTERACTING = "INTERACTING"
    DRAGGED = "DRAGGED"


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

_GROOM_CLIPS = MappingProxyType(
    {
        GroomRegion.PAW_FACE: "groom_paw_face",
        GroomRegion.CHEST: "groom_chest",
        GroomRegion.FLANK: "groom_flank",
        GroomRegion.HINDLEG: "groom_hindleg",
        GroomRegion.TAIL: "groom_tail",
    }
)


@dataclass(frozen=True)
class PlanStep:
    clip: str
    repeats: int = 1
    hold_s: float = 0.0


_MICRO_CLIPS = ("idle_ear_twitch", "idle_blink", "idle_tail_tip")


@dataclass(frozen=True)
class BehaviorPlan:
    mode: BehaviorMode
    steps: tuple[PlanStep, ...]

    def __post_init__(self) -> None:
        _require_behavior_mode(self.mode)
        steps = tuple(self.steps)
        if not all(isinstance(step, PlanStep) for step in steps):
            raise TypeError("steps must contain only PlanStep instances")
        object.__setattr__(self, "steps", steps)


@dataclass(frozen=True)
class GroomingPlan:
    regions: tuple[GroomRegion, ...]
    steps: tuple[PlanStep, ...]


class GroomingSessionBuilder:
    def __init__(self, rng: Random) -> None:
        self.rng = rng

    @staticmethod
    def clip_for(region: GroomRegion) -> str:
        return _GROOM_CLIPS[region]

    def build(self) -> GroomingPlan:
        region_count = self.rng.randint(2, 7)
        regions = [self.rng.choice(tuple(GroomRegion))]
        while len(regions) < region_count:
            regions.append(self.rng.choice(REGION_ADJACENCY[regions[-1]]))

        steps = [PlanStep("sit_to_groom")]
        for index, region in enumerate(regions):
            steps.append(
                PlanStep(
                    self.clip_for(region),
                    repeats=self.rng.randint(2, 5),
                )
            )
            if index < len(regions) - 1:
                steps.append(
                    PlanStep(
                        "groom_pause",
                        hold_s=self.rng.uniform(0.4, 1.8),
                    )
                )
        steps.append(PlanStep("groom_settle"))

        return GroomingPlan(regions=tuple(regions), steps=tuple(steps))


TARGET_RANGES = {
    BehaviorMode.RESTING: (0.55, 0.70),
    BehaviorMode.OBSERVING: (0.15, 0.25),
    BehaviorMode.GROOMING: (0.04, 0.07),
    BehaviorMode.LOCOMOTING: (0.02, 0.05),
    BehaviorMode.INTERACTING: (0.00, 0.08),
    BehaviorMode.DRAGGED: (0.00, 0.01),
}


def _require_behavior_mode(mode: object) -> None:
    if not isinstance(mode, BehaviorMode):
        raise TypeError("mode must be a BehaviorMode")


@dataclass(frozen=True)
class ActivitySample:
    ended_at: float
    mode: BehaviorMode
    duration_s: float


@dataclass
class ActivityLedger:
    """Track full samples by finite, nondecreasing end timestamps.

    A sample is attributed entirely to its ``ended_at`` timestamp. Its full
    duration counts while that timestamp is inside the rolling window, even
    when the activity itself started before the cutoff; durations are not
    split or prorated at the boundary.
    """

    window_s: float = 1800.0
    _samples: deque[ActivitySample] = field(
        default_factory=deque, init=False, repr=False
    )
    _last_ended_at: float | None = field(default=None, init=False, repr=False)

    def __post_init__(self) -> None:
        if not isfinite(self.window_s) or self.window_s <= 0.0:
            raise ValueError("window_s must be finite and greater than zero")

    @property
    def samples(self) -> tuple[ActivitySample, ...]:
        return tuple(self._samples)

    def record(
        self, ended_at: float, mode: BehaviorMode, duration_s: float
    ) -> None:
        if not isfinite(ended_at):
            raise ValueError("ended_at must be finite")
        _require_behavior_mode(mode)
        if not isfinite(duration_s):
            raise ValueError("duration_s must be finite")
        if self._last_ended_at is not None and ended_at < self._last_ended_at:
            raise ValueError("ended_at must be monotonically nondecreasing")

        self._samples.append(
            ActivitySample(
                ended_at=ended_at,
                mode=mode,
                duration_s=max(0.0, duration_s),
            )
        )
        self._last_ended_at = ended_at
        self._trim(ended_at)

    def _trim(self, now: float) -> None:
        cutoff = now - self.window_s
        while self._samples and self._samples[0].ended_at <= cutoff:
            self._samples.popleft()

    def shares(self, now: float) -> dict[BehaviorMode, float]:
        if not isfinite(now):
            raise ValueError("now must be finite")
        self._trim(now)
        totals = {mode: 0.0 for mode in BehaviorMode}
        maximum = max(
            (sample.duration_s for sample in self._samples), default=0.0
        )
        if maximum == 0.0:
            return totals

        for sample in self._samples:
            totals[sample.mode] += sample.duration_s / maximum

        recorded_duration = sum(totals.values())
        return {
            mode: duration / recorded_duration
            for mode, duration in totals.items()
        }

    def budget_factor(self, mode: BehaviorMode, now: float) -> float:
        _require_behavior_mode(mode)
        current_share = self.shares(now)[mode]
        if current_share <= TARGET_RANGES[mode][1]:
            return 1.0
        if mode in {BehaviorMode.LOCOMOTING, BehaviorMode.INTERACTING}:
            return 0.05
        return 0.25


class BehaviorPlanner:
    def __init__(
        self,
        rng: Random,
        ledger: ActivityLedger | None = None,
        grooming_cooldown_s: float = 480.0,
    ) -> None:
        if not isfinite(grooming_cooldown_s) or grooming_cooldown_s < 0.0:
            raise ValueError(
                "grooming_cooldown_s must be finite and nonnegative"
            )
        self.rng = rng
        self.ledger = ledger if ledger is not None else ActivityLedger()
        self.grooming_builder = GroomingSessionBuilder(rng)
        self.grooming_cooldown_s = grooming_cooldown_s
        self.last_grooming_ended_at = float("-inf")
        self.last_micro_clip: str | None = None

    def _choose_micro_clip(self) -> str:
        available = tuple(
            clip for clip in _MICRO_CLIPS if clip != self.last_micro_clip
        )
        clip = self.rng.choice(available)
        self.last_micro_clip = clip
        return clip

    def _grooming_allowed(
        self,
        now: float,
        pose: str,
        needs: NeedState,
    ) -> bool:
        return (
            pose == "sit_neutral"
            and needs.grooming_urge >= 0.66
            and needs.arousal <= 0.45
            and needs.disturbance <= 0.25
            and now - self.last_grooming_ended_at
            >= self.grooming_cooldown_s
            and self.ledger.budget_factor(BehaviorMode.GROOMING, now) == 1.0
        )

    def choose(
        self,
        now: float,
        local_hour: float,
        pose: str,
        needs: NeedState,
    ) -> BehaviorPlan:
        if not isfinite(now):
            raise ValueError("now must be finite")
        if not isfinite(local_hour):
            raise ValueError("local_hour must be finite")

        if needs.disturbance >= 0.65 or needs.arousal >= 0.75:
            clip = self._choose_micro_clip()
            steps = []
            if pose != "stand_neutral":
                steps.append(PlanStep("sit_to_stand"))
            steps.append(PlanStep(clip))
            return BehaviorPlan(BehaviorMode.OBSERVING, tuple(steps))

        if self._grooming_allowed(now, pose, needs):
            grooming = self.grooming_builder.build()
            return BehaviorPlan(BehaviorMode.GROOMING, grooming.steps)

        if needs.energy <= 0.20:
            steps = []
            if pose != "sit_neutral":
                steps.append(PlanStep("stand_to_sit"))
            steps.append(PlanStep("idle_sit_still", hold_s=45.0))
            return BehaviorPlan(BehaviorMode.RESTING, tuple(steps))

        activity = circadian_activity_multiplier(local_hour)
        weights = (
            0.08
            * needs.energy
            * activity
            * self.ledger.budget_factor(BehaviorMode.LOCOMOTING, now),
            0.22 + 0.25 * needs.arousal,
            0.62 + 0.35 * (1.0 - needs.energy),
        )
        mode = self.rng.choices(
            (
                BehaviorMode.LOCOMOTING,
                BehaviorMode.OBSERVING,
                BehaviorMode.RESTING,
            ),
            weights=weights,
            k=1,
        )[0]

        if mode is BehaviorMode.LOCOMOTING:
            steps = []
            if pose != "stand_neutral":
                steps.append(PlanStep("sit_to_stand"))
            steps.append(PlanStep("walk", repeats=self.rng.randint(2, 8)))
            return BehaviorPlan(mode, tuple(steps))

        if mode is BehaviorMode.OBSERVING:
            clip = self._choose_micro_clip()
            steps = []
            if pose != "stand_neutral":
                steps.append(PlanStep("sit_to_stand"))
            steps.append(PlanStep(clip))
            return BehaviorPlan(mode, tuple(steps))

        steps = []
        if pose != "sit_neutral":
            steps.append(PlanStep("stand_to_sit"))
        steps.append(
            PlanStep("idle_sit_still", hold_s=self.rng.uniform(20.0, 90.0))
        )
        return BehaviorPlan(mode, tuple(steps))
