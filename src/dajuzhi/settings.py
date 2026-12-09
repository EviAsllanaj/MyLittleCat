from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass(frozen=True)
class PetSettings:
    mood: int = 70
    x: int | None = None
    y: int | None = None
    activity: int = 100
    speed: int = 100
    animation_speed: int = 100
    size: int = 100
    chase: bool = True
    naps: bool = True
    roaming: str = "entire_screen"
    smart_sleep: bool = True
    idle_seconds: int = 30


class SettingsStore:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def load(self) -> PetSettings:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (FileNotFoundError, OSError, json.JSONDecodeError, TypeError):
            return PetSettings()
        if not isinstance(raw, dict):
            return PetSettings()

        mood = raw.get("mood", 70)
        mood = max(0, min(100, mood)) if isinstance(mood, int) else 70
        x = raw.get("x") if isinstance(raw.get("x"), int) else None
        y = raw.get("y") if isinstance(raw.get("y"), int) else None
        def bounded(key, low, high):
            value = raw.get(key, 100)
            return max(low, min(high, value)) if type(value) is int else 100

        return PetSettings(mood=mood, x=x, y=y,
            activity=bounded("activity", 25, 200),
            speed=bounded("speed", 25, 200),
            animation_speed=bounded("animation_speed", 50, 200),
            size=bounded("size", 50, 150),
            chase=raw.get("chase", True) is not False,
            naps=raw.get("naps", True) is not False,
            smart_sleep=raw.get("smart_sleep", True) is not False,
            idle_seconds=max(10, min(600, raw.get("idle_seconds", 30))) if type(raw.get("idle_seconds", 30)) is int else 30,
            roaming=raw.get("roaming") if raw.get("roaming") in ("taskbar", "edges", "entire_screen") else "entire_screen")

    def save(self, settings: PetSettings) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(self.path.suffix + ".tmp")
        temporary.write_text(
            json.dumps(asdict(settings), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        temporary.replace(self.path)
