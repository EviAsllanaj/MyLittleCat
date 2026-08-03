from __future__ import annotations

import math
from dataclasses import dataclass


Point = tuple[float, float]


def cursor_distance(first: Point, second: Point) -> float:
    return math.dist(first, second)


@dataclass
class DragTracker:
    threshold: float = 5.0
    origin: Point | None = None
    dragging: bool = False

    def press(self, position: Point) -> None:
        self.origin = position
        self.dragging = False

    def move(self, position: Point) -> bool:
        if self.origin is None:
            return False
        if not self.dragging and cursor_distance(self.origin, position) > self.threshold:
            self.dragging = True
        return self.dragging

    def release(self) -> bool:
        was_dragging = self.dragging
        self.origin = None
        self.dragging = False
        return was_dragging


@dataclass
class PettingTracker:
    required_duration: float = 1.0
    max_speed: float = 50.0
    entered_at: float | None = None
    last_time: float | None = None
    last_position: Point | None = None
    triggered: bool = False

    def enter(self, timestamp: float, position: Point) -> None:
        self.entered_at = timestamp
        self.last_time = timestamp
        self.last_position = position
        self.triggered = False

    def move(self, timestamp: float, position: Point) -> bool:
        if self.entered_at is None or self.last_time is None or self.last_position is None:
            self.enter(timestamp, position)
            return False

        elapsed = timestamp - self.last_time
        speed = cursor_distance(self.last_position, position) / elapsed if elapsed > 0 else 0.0
        self.last_time = timestamp
        self.last_position = position

        if speed > self.max_speed:
            self.entered_at = timestamp
            self.triggered = False
            return False

        if timestamp - self.entered_at >= self.required_duration:
            self.triggered = True
        return self.triggered

    def leave(self) -> None:
        self.entered_at = None
        self.last_time = None
        self.last_position = None
        self.triggered = False
