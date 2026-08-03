from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from types import MappingProxyType
from typing import Mapping


def _require_nonempty_text(value: object, field_name: str) -> None:
    if not isinstance(value, str):
        raise TypeError(f"{field_name} must be a string")
    if not value.strip():
        raise ValueError(f"{field_name} must be nonempty")


def _require_integer(value: object, field_name: str, minimum: int) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{field_name} must be an integer")
    if value < minimum:
        qualifier = "positive" if minimum == 1 else "nonnegative"
        raise ValueError(f"{field_name} must be {qualifier}")


@dataclass(frozen=True)
class ClipContract:
    name: str
    entry_pose: str
    exit_pose: str
    frame_durations_ms: tuple[int, ...]
    safe_exit_frames: tuple[int, ...]

    def __post_init__(self) -> None:
        _require_nonempty_text(self.name, "name")
        _require_nonempty_text(self.entry_pose, "entry_pose")
        _require_nonempty_text(self.exit_pose, "exit_pose")

        try:
            durations = tuple(self.frame_durations_ms)
        except TypeError as error:
            raise TypeError("frame_durations_ms must be iterable") from error
        if not durations:
            raise ValueError("frame_durations_ms must be nonempty")
        for duration in durations:
            _require_integer(duration, "frame duration", 1)

        try:
            safe_frames = tuple(self.safe_exit_frames)
        except TypeError as error:
            raise TypeError("safe_exit_frames must be iterable") from error
        for frame_index in safe_frames:
            _require_integer(frame_index, "safe exit frame", 0)
            if frame_index >= len(durations):
                raise ValueError("safe exit frame must be in range")

        object.__setattr__(self, "frame_durations_ms", durations)
        object.__setattr__(self, "safe_exit_frames", safe_frames)


@dataclass(frozen=True)
class ClipRequest:
    name: str
    repeats: int = 1
    hold_ms: int = 0

    def __post_init__(self) -> None:
        _require_nonempty_text(self.name, "name")
        _require_integer(self.repeats, "repeats", 1)
        _require_integer(self.hold_ms, "hold_ms", 0)


@dataclass(frozen=True)
class FrameState:
    clip: str | None
    frame_index: int
    pose: str
    interrupted: bool = False


class AnimationController:
    def __init__(
        self,
        contracts: Mapping[str, ClipContract],
        initial_pose: str,
    ) -> None:
        _require_nonempty_text(initial_pose, "initial_pose")
        if not isinstance(contracts, Mapping):
            raise TypeError("contracts must be a mapping")

        copied_contracts: dict[str, ClipContract] = {}
        for name, contract in contracts.items():
            _require_nonempty_text(name, "contract key")
            if not isinstance(contract, ClipContract):
                raise TypeError("contracts must contain ClipContract values")
            if name != contract.name:
                raise ValueError(
                    f"contract key {name!r} does not match {contract.name!r}"
                )
            copied_contracts[name] = contract

        self.contracts: Mapping[str, ClipContract] = MappingProxyType(
            copied_contracts
        )
        self.pose = initial_pose
        self._queue: deque[ClipRequest] = deque()
        self.current: ClipRequest | None = None
        self.frame_index = 0
        self.elapsed_ms = 0
        self.repeats_done = 0
        self.soft_interrupt = False
        self.hold_remaining_ms = 0

    @property
    def queue(self) -> tuple[ClipRequest, ...]:
        return tuple(self._queue)

    def enqueue(self, requests: tuple[ClipRequest, ...]) -> None:
        try:
            candidates = tuple(requests)
        except TypeError as error:
            raise TypeError("requests must be iterable") from error

        pose = self.pose
        if self.current is not None:
            pose = self.contracts[self.current.name].exit_pose
        for queued_request in self._queue:
            pose = self.contracts[queued_request.name].exit_pose

        for request in candidates:
            if not isinstance(request, ClipRequest):
                raise TypeError("requests must contain ClipRequest values")
            contract = self.contracts.get(request.name)
            if contract is None:
                raise ValueError(f"unknown clip: {request.name!r}")
            if contract.entry_pose != pose:
                raise ValueError(
                    f"pose mismatch: {pose} cannot enter "
                    f"{contract.entry_pose} for {request.name}"
                )
            pose = contract.exit_pose

        self._queue.extend(candidates)
        self._start_next()

    def _start_next(self) -> None:
        if self.current is None and self._queue:
            self.current = self._queue.popleft()
            self.frame_index = 0
            self.elapsed_ms = 0
            self.repeats_done = 0
            self.hold_remaining_ms = 0

    def _finish_current(self, contract: ClipContract) -> None:
        self.pose = contract.exit_pose
        self.current = None
        self.frame_index = 0
        self.elapsed_ms = 0
        self.hold_remaining_ms = 0
        self._start_next()

    def request_interrupt(self, hard: bool) -> None:
        if not isinstance(hard, bool):
            raise TypeError("hard must be a bool")
        if hard:
            self._queue.clear()
            self.current = None
            self.frame_index = 0
            self.elapsed_ms = 0
            self.hold_remaining_ms = 0
            self.soft_interrupt = False
        else:
            self.soft_interrupt = True

    def _interrupt_if_safe(self, contract: ClipContract) -> bool:
        if not self.soft_interrupt:
            return False
        if self.frame_index not in contract.safe_exit_frames:
            return False

        self.pose = contract.exit_pose
        self._queue.clear()
        self.current = None
        self.frame_index = 0
        self.elapsed_ms = 0
        self.hold_remaining_ms = 0
        self.soft_interrupt = False
        return True

    def _advance_frame(self, contract: ClipContract) -> None:
        if self.frame_index + 1 < len(contract.frame_durations_ms):
            self.frame_index += 1
            return

        self.repeats_done += 1
        if self.current is not None and self.repeats_done < self.current.repeats:
            self.frame_index = 0
            return
        if self.current is not None and self.current.hold_ms > 0:
            self.hold_remaining_ms = self.current.hold_ms
            return
        self._finish_current(contract)

    def tick(self, delta_ms: int) -> FrameState:
        _require_integer(delta_ms, "delta_ms", 0)
        remaining_ms = delta_ms
        interrupted = False

        while self.current is not None:
            contract = self.contracts[self.current.name]
            if self._interrupt_if_safe(contract):
                interrupted = True
                break

            if self.hold_remaining_ms > 0:
                consumed = min(remaining_ms, self.hold_remaining_ms)
                self.hold_remaining_ms -= consumed
                remaining_ms -= consumed
                if self.hold_remaining_ms == 0:
                    self._finish_current(contract)
                if remaining_ms == 0:
                    break
                continue

            duration_remaining = (
                contract.frame_durations_ms[self.frame_index]
                - self.elapsed_ms
            )
            if remaining_ms < duration_remaining:
                self.elapsed_ms += remaining_ms
                break

            remaining_ms -= duration_remaining
            self.elapsed_ms = 0
            self._advance_frame(contract)
            if self.current is not None:
                next_contract = self.contracts[self.current.name]
                if self._interrupt_if_safe(next_contract):
                    interrupted = True
                    break
            if remaining_ms == 0:
                break

        if self.current is None:
            return FrameState(None, 0, self.pose, interrupted)
        return FrameState(
            self.current.name,
            self.frame_index,
            self.pose,
            interrupted,
        )
