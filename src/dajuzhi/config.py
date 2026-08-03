from dataclasses import dataclass
from types import MappingProxyType


WINDOW_WIDTH = 200
WINDOW_HEIGHT = 200
SPRITE_SIZE = 128
ANIMATION_TICK_MS = 100
MOTION_TICK_MS = 16
CURSOR_CHECK_MS = 500
WALK_SPEED_PX_S = 20.0
RUN_SPEED_PX_S = 50.0
AUTONOMY_DECISION_MIN_MS = 20_000
AUTONOMY_DECISION_MAX_MS = 60_000
CURSOR_CURIOSITY_BASE_CHANCE = 0.05
DRAG_THRESHOLD_PX = 5.0
PETTING_DURATION_S = 1.0
PETTING_MAX_SPEED_PX_S = 50.0


@dataclass(frozen=True)
class AnimationSpec:
    frame_count: int
    frame_interval_ms: int = ANIMATION_TICK_MS
    loop: bool = True
    max_loops: int | None = None


ANIMATIONS = MappingProxyType(
    {
        "idle_stand": AnimationSpec(4),
        "idle_sit": AnimationSpec(4),
        "walk": AnimationSpec(8),
        "run": AnimationSpec(6),
        "sleep": AnimationSpec(4, frame_interval_ms=300),
        "pet_happy": AnimationSpec(6),
        "drag": AnimationSpec(4),
        "curious": AnimationSpec(4, loop=False),
        "pounce": AnimationSpec(6, loop=False),
        "rub": AnimationSpec(6, max_loops=3),
        "stretch": AnimationSpec(6, loop=False),
    }
)

PERSONALITY = MappingProxyType(
    {
        "curiosity": 0.8,
        "affection": 0.7,
        "playfulness": 0.6,
        "laziness": 0.3,
    }
)

NEED_TICK_S = 1.0
BEHAVIOR_RECONSIDER_MIN_S = 12.0
BEHAVIOR_RECONSIDER_MAX_S = 45.0
GROOMING_ELIGIBLE_THRESHOLD = 0.66
GROOMING_COOLDOWN_S = 8 * 60.0
MICRO_ACTION_MIN_GAP_S = 5.0
MICRO_ACTION_MAX_GAP_S = 25.0
PRODUCTION_PROFILE = MappingProxyType(
    {
        "time_scale": 1.0,
        "grooming_hold_scale": 1.0,
        "need_rate_scale": 1.0,
    }
)
DEBUG_PROFILE = MappingProxyType(
    {
        "time_scale": 20.0,
        "grooming_hold_scale": 0.15,
        "need_rate_scale": 20.0,
    }
)
