from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Mapping

from .config import ANIMATIONS, PERSONALITY


@dataclass
class PetStateMachine:
    state: str = "idle_stand"
    mood: int = 70
    rng: random.Random = field(default_factory=random.Random, repr=False)

    def __post_init__(self) -> None:
        self._validate_state(self.state)
        self.mood = self._clamp_mood(self.mood)

    @staticmethod
    def _clamp_mood(value: int) -> int:
        return max(0, min(100, int(value)))

    @staticmethod
    def _validate_state(state: str) -> None:
        if state not in ANIMATIONS:
            raise ValueError(f"Unknown animation state: {state}")

    def transition(self, state: str) -> str:
        self._validate_state(state)
        self.state = state
        return state

    def adjust_mood(self, delta: int) -> int:
        self.mood = self._clamp_mood(self.mood + delta)
        return self.mood

    def decay_mood(self, amount: int = 3) -> int:
        return self.adjust_mood(-abs(amount))

    def drag_started(self) -> str:
        self.adjust_mood(-2)
        return self.transition("drag")

    def drag_released(self) -> str:
        return self.transition("idle_stand")

    def pet_started(self) -> str:
        self.adjust_mood(5)
        return self.transition("pet_happy")

    def pet_ended(self) -> str:
        return self.transition("idle_stand")

    def animation_finished(self) -> str:
        if self.state == "sleep":
            return self.transition("stretch")
        if self.state in {"stretch", "pounce", "rub"}:
            return self.transition("idle_stand")
        if self.state == "curious":
            pounce_weight = 0.3 * PERSONALITY["playfulness"]
            next_state = self.rng.choices(
                ["pounce", "walk"],
                [pounce_weight, 1.0 - pounce_weight],
            )[0]
            return self.transition(next_state)
        return self.state

    def decision_weights(self, state: str | None = None) -> Mapping[str, float]:
        current = state or self.state
        if current == "idle_stand":
            affection_factor = 1.5 if self.mood >= 80 else 0.5 if self.mood < 50 else 1.0
            return {
                "walk": 45.0,
                "run": 20.0,
                "idle_sit": 5.0,
                "idle_stand": 5.0,
                "stretch": 10.0,
                "rub": 15.0 * PERSONALITY["affection"] * affection_factor,
            }
        if current == "idle_sit":
            sleep_factor = 0.4 if self.mood >= 80 else 1.5 if self.mood < 50 else 1.0
            return {
                "idle_stand": 60.0,
                "sleep": 40.0 * PERSONALITY["laziness"] * sleep_factor,
            }
        if current == "walk":
            return {"idle_stand": 70.0, "idle_sit": 30.0}
        return {current: 1.0}

    def decide(self) -> str:
        weights = self.decision_weights()
        next_state = self.rng.choices(list(weights), list(weights.values()))[0]
        return self.transition(next_state)

    def destination_reached(self) -> str:
        if self.state not in {"walk", "run"}:
            return self.state
        weights = self.decision_weights("walk")
        next_state = self.rng.choices(list(weights), list(weights.values()))[0]
        return self.transition(next_state)
