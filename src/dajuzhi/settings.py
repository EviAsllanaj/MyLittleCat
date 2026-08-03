from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass(frozen=True)
class PetSettings:
    mood: int = 70
    x: int | None = None
    y: int | None = None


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
        return PetSettings(mood=mood, x=x, y=y)

    def save(self, settings: PetSettings) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(self.path.suffix + ".tmp")
        temporary.write_text(
            json.dumps(asdict(settings), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        temporary.replace(self.path)
