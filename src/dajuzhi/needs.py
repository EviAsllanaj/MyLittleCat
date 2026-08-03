from dataclasses import dataclass, replace
from math import exp, isfinite
from typing import Literal


NeedMode = Literal[
    "RESTING",
    "OBSERVING",
    "GROOMING",
    "LOCOMOTING",
    "INTERACTING",
    "DRAGGED",
]
_SUPPORTED_MODES = frozenset(
    {"RESTING", "OBSERVING", "GROOMING", "LOCOMOTING", "INTERACTING", "DRAGGED"}
)
_NEED_FIELDS = (
    "energy",
    "arousal",
    "grooming_urge",
    "social_interest",
    "disturbance",
)


def _clamp(value: float) -> float:
    return max(0.0, min(1.0, value))


def circadian_activity_multiplier(hour: float) -> float:
    hour %= 24.0

    def distance_to(peak: float) -> float:
        distance = abs(hour - peak)
        return min(distance, 24.0 - distance)

    morning = exp(-(distance_to(7.0) / 2.0) ** 2)
    evening = exp(-(distance_to(21.0) / 2.2) ** 2)
    return 0.72 + 0.43 * max(morning, evening)


@dataclass(frozen=True)
class NeedState:
    energy: float = 0.70
    arousal: float = 0.20
    grooming_urge: float = 0.45
    social_interest: float = 0.65
    disturbance: float = 0.0

    def __post_init__(self) -> None:
        for field_name in _NEED_FIELDS:
            value = getattr(self, field_name)
            if not isfinite(value):
                raise ValueError(f"{field_name} must be finite")
            object.__setattr__(self, field_name, _clamp(value))

    def step(
        self,
        delta_s: float,
        mode: NeedMode,
        cursor_impulse: float = 0.0,
        positive_contact: float = 0.0,
        dragged: bool = False,
        rate_scale: float = 1.0,
    ) -> "NeedState":
        if mode not in _SUPPORTED_MODES:
            raise ValueError(f"unsupported need mode: {mode!r}")
        if not isfinite(rate_scale) or rate_scale < 0.0:
            raise ValueError("rate_scale must be finite and nonnegative")

        delta_s = max(0.0, min(120.0, delta_s))
        scaled_delta_s = delta_s * rate_scale
        cursor_impulse = max(0.0, cursor_impulse)
        positive_contact = max(0.0, positive_contact)
        resting = mode == "RESTING"
        locomoting = mode == "LOCOMOTING"
        grooming = mode == "GROOMING"

        energy_rate = 0.000070 if resting else -0.000025
        if locomoting:
            energy_rate -= 0.000180

        arousal_rate = -0.00020 if resting else -0.00007
        arousal = self.arousal + arousal_rate * scaled_delta_s
        arousal += 0.35 * cursor_impulse

        disturbance = self.disturbance - 0.010 * scaled_delta_s
        disturbance += 0.55 * cursor_impulse

        grooming_rate = 0.000035
        if locomoting:
            grooming_rate += 0.00010
        if grooming:
            grooming_rate -= 0.0018

        social_interest = self.social_interest + 0.08 * positive_contact
        if dragged:
            social_interest -= 0.06
            arousal += 0.25
            disturbance += 0.40

        return replace(
            self,
            energy=_clamp(self.energy + energy_rate * scaled_delta_s),
            arousal=_clamp(arousal),
            grooming_urge=_clamp(
                self.grooming_urge + grooming_rate * scaled_delta_s
            ),
            social_interest=_clamp(social_interest),
            disturbance=_clamp(disturbance),
        )

    def after_grooming_region(self, seconds: float) -> "NeedState":
        seconds = max(0.0, seconds)
        return replace(
            self,
            grooming_urge=_clamp(self.grooming_urge - 0.006 * seconds),
            arousal=_clamp(self.arousal - 0.001 * seconds),
        )
