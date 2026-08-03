from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class MovementController:
    min_x: float
    max_x: float

    def step(self, current_x: float, target_x: float, speed: float) -> tuple[float, int, bool]:
        facing = 1 if target_x >= current_x else -1
        target = min(self.max_x, max(self.min_x, target_x))
        if current_x == target:
            return current_x, facing, True

        distance = target - current_x
        if abs(distance) <= speed:
            return target, facing, True

        next_x = current_x + (speed if distance > 0 else -speed)
        next_x = min(self.max_x, max(self.min_x, next_x))
        return next_x, facing, next_x == target


@dataclass
class DropPhysics:
    ground_y: float
    gravity: float = 2.0
    bounce_height: float = 10.0
    active: bool = False
    y: float = 0.0
    velocity: float = 0.0
    bounced: bool = False

    def start(self, y: float) -> None:
        self.y = min(y, self.ground_y)
        self.velocity = 0.0
        self.bounced = False
        self.active = self.y < self.ground_y

    def step(self) -> tuple[float, bool]:
        if not self.active:
            return self.ground_y, True

        self.velocity += self.gravity
        self.y += self.velocity
        if self.y < self.ground_y:
            return self.y, False

        if not self.bounced and self.bounce_height > 0:
            self.bounced = True
            self.y = self.ground_y - self.bounce_height
            self.velocity = -2 * self.gravity
            return self.y, False

        self.y = self.ground_y
        self.velocity = 0.0
        self.active = False
        return self.y, True
