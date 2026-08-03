from __future__ import annotations

import json
import argparse
import os
import subprocess
import sys
import urllib.parse
from dataclasses import dataclass
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "assets" / "source"
FRAMES = ROOT / "assets" / "frames"
USER_REQUEST = "\u5f00\u59cb\u6267\u884c"

REFERENCE_1 = "https://youlebucket.oss-ap-southeast-1.aliyuncs.com/material/88e67a9c-f4b4-43ca-890e-c9eb80cbda69/20260801/aabefddc33779c88_1.webp"
REFERENCE_2 = "https://youlebucket.oss-ap-southeast-1.aliyuncs.com/material/88e67a9c-f4b4-43ca-890e-c9eb80cbda69/20260801/92f0e50acf25fc23_2.webp"
REFERENCE_3 = "https://youlebucket.oss-ap-southeast-1.aliyuncs.com/material/88e67a9c-f4b4-43ca-890e-c9eb80cbda69/20260801/9a5087d0b1e3fbcc_3.webp"

STATES = {
    "idle_stand": (4, 2, 2, REFERENCE_2, "Four sequential loop frames in exact right-facing side profile: neutral standing; torso subtly lowered for breathing; neutral with ears slightly rotated; tail gently swung to the other side."),
    "idle_sit": (4, 2, 2, REFERENCE_2, "Four sequential loop frames: dignified three-quarter sitting pose with front paws together and tail curled to the side. Frame 1 eyes open; frame 2 slow half blink; frame 3 eyes closed; frame 4 eyes open with the tail tip shifted."),
    "walk": (8, 2, 4, REFERENCE_3, "Eight sequential loop frames in exact right-facing side profile, a biomechanically correct feline walk cycle. Opposite legs alternate, body rises and falls subtly, tail swings naturally. Each frame advances the gait with no repeated pose."),
    "run": (6, 2, 3, REFERENCE_3, "Six sequential loop frames in exact right-facing side profile, a correct feline gallop cycle with clear contracted airborne phase, extended airborne phase, landing, compression, and push-off. Tail streams behind."),
    "sleep": (4, 2, 2, REFERENCE_2, "Four sequential slow loop frames, curled into a compact sleeping circle from a slightly elevated side view, tail covering the nose. Frames 1 and 2 gently expand for inhale; frames 3 and 4 contract for exhale."),
    "pet_happy": (6, 2, 3, REFERENCE_2, "Six sequential loop frames in three-quarter view: eyes soften and squint, head lifts, then rubs upward into an implied hand, relaxed body lowers slightly, tail upright with curved tip, ending content with half-closed eyes. No human hand visible."),
    "drag": (4, 2, 2, REFERENCE_1, "Four sequential loop frames, frontal view seen slightly from below as the cat hangs in midair. All four legs dangle naturally, huge round surprised eyes make an expressive 'huh?' face, tail hangs and sways. Frame 2 limbs shift, frame 3 head tilts, frame 4 limbs sway opposite."),
    "curious": (4, 2, 2, REFERENCE_2, "Four sequential non-loop frames in three-quarter front view: ears turn forward, head reaches slightly forward, body leans toward an unseen cursor, then head tilts inquisitively. Eyes remain wide, round, and focused."),
    "pounce": (6, 2, 3, REFERENCE_3, "Six sequential non-loop frames in three-quarter side view: crouch with rump raised, rump wiggle left, wiggle right, leap forward with one forepaw extended, paw strikes down, then recover to standing. Correct cat anatomy and energetic motion."),
    "rub": (6, 2, 3, REFERENCE_2, "Six sequential loop frames in side view: head tilts sideways, cheek touches an implied vertical surface, face rubs forward, reaches the furthest point, lifts, and returns. Tail remains upright; no surface drawn."),
    "stretch": (6, 2, 3, REFERENCE_3, "Six sequential non-loop frames in right-facing side profile: rise, extend forelegs forward, lower chest while rump lifts high in a classic cat stretch, hold, retract, and return to normal standing."),
}

COMMON = """Create one production-ready {columns}-column by {rows}-row sprite sheet for a Windows desktop pet. Preserve the reference cat's identity across every cell: the same young slim Chinese domestic orange-and-white cat named DaJuZi, natural feline proportions, white base coat, pale orange crown and ears, asymmetric pale orange nose markings, small pink nose, large round amber-green eyes, upright pointed ears, and orange-white ringed tail. Semi-realistic warm animal illustration, soft dark-brown linework, detailed soft fur, not chibi, no deformation. State: {state}. {action} Use a strict equal grid in reading order, exactly one complete cat per cell, identical scale and ground alignment, no overlap, no panel borders, no captions, no text, no symbols. HARD CELL-SAFETY RULE: keep the entire cat, including all ears, paws, whiskers and tail tip, inside the central 70 percent of its own cell. Leave at least 12 percent perfectly empty solid-green gutter on the left, right, top and bottom of every cell. No body part may touch or cross any cell boundary or canvas edge. Make the cat smaller if needed. All poses default to facing right unless the state description explicitly requires a frontal angle. Every cell background must be perfectly flat solid #00ff00, without shadows, gradients, texture, floor plane, reflections, or lighting variation. Do not use #00ff00 on the cat. Crisp separated silhouette, no cast shadow, no contact shadow, no watermark. Poses must be distinct while cat identity, illustration technique, scale, and camera angle remain consistent."""


@dataclass(frozen=True)
class ToolPaths:
    resolver: Path
    director: Path
    remove_key: Path


@dataclass(frozen=True)
class GenerationSegment:
    count: int
    columns: int
    rows: int
    reference: str | None
    action: str
    start_index: int = 1
    label: str | None = None


@dataclass(frozen=True)
class SegmentResult:
    paths: list[Path]
    source_url: str | None


def resolve_tool_paths(skill_root: str | os.PathLike[str] | None = None) -> ToolPaths:
    raw_root = skill_root or os.environ.get("IMAGEGEN_SKILL_ROOT")
    if not raw_root:
        raise ValueError(
            "IMAGEGEN_SKILL_ROOT is not set. Point it at the imagegen skill "
            "directory, or pass --skill-root."
        )

    root = Path(raw_root).expanduser().resolve()
    if not root.is_dir():
        raise ValueError(f"IMAGEGEN_SKILL_ROOT is not a directory: {root}")

    tools = ToolPaths(
        resolver=root / "scripts" / "resolve_prompt_preset.py",
        director=root / "scripts" / "generate_openai_image.py",
        remove_key=root / "scripts" / "remove_chroma_key.py",
    )
    missing = [str(path) for path in tools.__dict__.values() if not path.is_file()]
    if missing:
        raise ValueError(
            "IMAGEGEN_SKILL_ROOT is missing required scripts: " + ", ".join(missing)
        )
    return tools


def generation_segments(state: str) -> tuple[GenerationSegment, ...]:
    if state not in STATES:
        raise ValueError(f"Unknown state: {state}")
    if state == "pounce":
        return (
            GenerationSegment(
                count=4,
                columns=2,
                rows=2,
                reference=REFERENCE_3,
                action=(
                    "Frames 1 through 4 of a six-frame non-loop sequence in "
                    "three-quarter side view: crouch with rump raised, rump wiggle "
                    "left, wiggle right, then leap forward with one forepaw extended."
                ),
                start_index=1,
                label="frames-01-04",
            ),
            GenerationSegment(
                count=2,
                columns=2,
                rows=1,
                reference=None,
                action=(
                    "Frames 5 and 6 of the same six-frame non-loop pounce sequence "
                    "in three-quarter side view: the extended paw strikes down, then "
                    "the cat recovers to standing. Match frames 1 through 4 exactly "
                    "in identity, scale, camera angle, and illustration technique."
                ),
                start_index=5,
                label="frames-05-06",
            ),
        )

    count, columns, rows, reference, action = STATES[state]
    return (
        GenerationSegment(
            count=count,
            columns=columns,
            rows=rows,
            reference=reference,
            action=action,
        ),
    )


def run_json(command: list[str]) -> dict:
    completed = subprocess.run(
        command,
        cwd=ROOT,
        env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"},
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
    )
    output = [line for line in completed.stdout.splitlines() if line.strip()]
    if not output:
        raise RuntimeError(completed.stderr or f"No JSON output from {command[1]}")
    try:
        result = json.loads(output[-1])
    except json.JSONDecodeError as exc:
        raise RuntimeError(completed.stdout + completed.stderr) from exc
    if completed.returncode and not result.get("pending"):
        raise RuntimeError(json.dumps(result, ensure_ascii=False))
    return result


def complete_director_request(command: list[str]) -> dict:
    result = run_json(command)
    while result.get("pending") and result.get("task_id"):
        result = run_json(command)
    return result


def _expected_frame_paths(state: str, segment: GenerationSegment) -> list[Path]:
    return [
        FRAMES / state / f"{state}_{index:02d}.png"
        for index in range(segment.start_index, segment.start_index + segment.count)
    ]


def _segment_stem(state: str, segment: GenerationSegment) -> str:
    stem = f"{state}-sheet-v2"
    if segment.label:
        stem = f"{stem}-{segment.label}"
    return stem


def _valid_source_url(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    candidate = value.strip()
    parsed = urllib.parse.urlparse(candidate)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return None
    return candidate


def _metadata_source_url(payload: object) -> str | None:
    if not isinstance(payload, dict):
        return None
    source_url = _valid_source_url(payload.get("source_url"))
    if source_url:
        return source_url
    source_urls = payload.get("source_urls")
    if not isinstance(source_urls, list):
        return None
    for value in source_urls:
        source_url = _valid_source_url(value)
        if source_url:
            return source_url
    return None


def latest_segment_source_url(state: str, segment: GenerationSegment) -> str:
    stem = _segment_stem(state, segment)
    patterns = [f"{stem}-*.json"]
    if state == "pounce" and segment.start_index == 1:
        patterns.append("pounce-segment-a-v3-*.json")
    metadata_paths = sorted(
        {path for pattern in patterns for path in SOURCE.glob(pattern)},
        reverse=True,
    )
    for metadata_path in metadata_paths:
        try:
            payload = json.loads(metadata_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            continue
        source_url = _metadata_source_url(payload)
        if source_url:
            return source_url
    raise RuntimeError(
        f"Cannot continue {state} after skipping frames {segment.start_index}-"
        f"{segment.start_index + segment.count - 1}: no valid source_url was "
        f"found in saved metadata matching {SOURCE / f'{stem}-*.json'}. "
        "Refusing to fall back to the original photo reference."
    )


def generate_segment(
    state: str,
    segment: GenerationSegment,
    tools: ToolPaths,
    *,
    reference_override: str | None = None,
    require_source_url: bool = False,
) -> SegmentResult:
    from dajuzhi.asset_pipeline import audit_frames, split_sprite_sheet

    existing = _expected_frame_paths(state, segment)
    if all(path.is_file() for path in existing) and not any(
        audit_frames(existing).values()
    ):
        first = segment.start_index
        last = first + segment.count - 1
        print(
            f"SKIP {state} frames {first}-{last}: audited frames already exist",
            flush=True,
        )
        source_url = (
            latest_segment_source_url(state, segment) if require_source_url else None
        )
        return SegmentResult(existing, source_url)

    check = run_json(
        [
            sys.executable,
            str(tools.resolver),
            "--request",
            USER_REQUEST,
            "--output-dir",
            str(SOURCE),
        ]
    )
    prompt = COMMON.format(
        state=state,
        columns=segment.columns,
        rows=segment.rows,
        action=segment.action,
    )
    stem = _segment_stem(state, segment)
    reference = reference_override if reference_override is not None else segment.reference
    if not _valid_source_url(reference):
        raise RuntimeError(
            f"No valid reference URL is available for {state} frames "
            f"{segment.start_index}-{segment.start_index + segment.count - 1}"
        )
    command = [
        sys.executable,
        str(tools.director),
        "--prompt", prompt,
        "--user-request", USER_REQUEST,
        "--preset-check-file", check["check_file"],
        "--prompt-output", str(SOURCE / f"{stem}-prompt.txt"),
        "--output-dir", str(SOURCE),
        "--basename", stem,
        "--model", "gpt-image-2",
        "--quality", "high",
        "--size", "1024x1024",
        "--output-format", "png",
        "--image-url", reference,
        "--timeout", "600",
    ]
    result = complete_director_request(command)
    if not result.get("ok"):
        raise RuntimeError(json.dumps(result, ensure_ascii=False))

    generated = ROOT / Path(result["saved"][0])
    transparent = SOURCE / f"{stem}-transparent.png"
    subprocess.run(
        [
            sys.executable,
            str(tools.remove_key),
            "--input", str(generated),
            "--out", str(transparent),
            "--auto-key", "border",
            "--soft-matte",
            "--transparent-threshold", "12",
            "--opaque-threshold", "220",
            "--despill",
        ],
        cwd=ROOT,
        check=True,
    )
    paths = split_sprite_sheet(
        transparent,
        FRAMES / state,
        state,
        segment.columns,
        segment.rows,
        segment.count,
        start_index=segment.start_index,
    )
    errors = {name: issues for name, issues in audit_frames(paths).items() if issues}
    if errors:
        raise RuntimeError(f"Asset audit failed for {state}: {errors}")
    print(
        f"DONE {state} frames {segment.start_index}-"
        f"{segment.start_index + segment.count - 1}: {len(paths)} frames "
        f"from request {check['request_id']}",
        flush=True,
    )
    source_url = _valid_source_url(result.get("source_url"))
    if require_source_url and not source_url:
        raise RuntimeError(
            f"Director succeeded for {state} frames {segment.start_index}-"
            f"{segment.start_index + segment.count - 1}, but returned no valid "
            "source_url for the next segment"
        )
    return SegmentResult(paths, source_url)


def generate_state(state: str, tools: ToolPaths) -> None:
    from dajuzhi.asset_pipeline import audit_frames

    paths: list[Path] = []
    segments = generation_segments(state)
    if state == "pounce":
        first = generate_segment(
            state, segments[0], tools, require_source_url=True
        )
        paths.extend(first.paths)
        second = generate_segment(
            state,
            segments[1],
            tools,
            reference_override=first.source_url,
        )
        paths.extend(second.paths)
    else:
        for segment in segments:
            result = generate_segment(state, segment, tools)
            paths.extend(result.paths)

    errors = {name: issues for name, issues in audit_frames(paths).items() if issues}
    if errors:
        raise RuntimeError(f"Combined asset audit failed for {state}: {errors}")
    expected_count = STATES[state][0]
    if len(paths) != expected_count:
        raise RuntimeError(
            f"Expected {expected_count} frames for {state}, got {len(paths)}"
        )


def select_states(
    positional: list[str], option_groups: list[str] | None = None
) -> list[str]:
    raw_groups = [*positional, *(option_groups or [])]
    tokens = [
        token.strip().lower()
        for group in raw_groups
        for token in group.split(",")
        if token.strip()
    ]
    if not tokens or tokens == ["all"]:
        return list(STATES)
    if "all" in tokens:
        raise ValueError("Use 'all' by itself, without individual state names")

    unknown = sorted(set(tokens) - set(STATES))
    if unknown:
        raise ValueError(
            "Unknown state(s): "
            + ", ".join(unknown)
            + ". Available states: "
            + ", ".join(STATES)
        )
    return list(dict.fromkeys(tokens))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate DaJuZi sprite sheets")
    parser.add_argument(
        "states",
        nargs="*",
        metavar="STATE",
        help="States to generate (space- or comma-separated); omit for all states",
    )
    parser.add_argument(
        "--states",
        dest="state_groups",
        action="append",
        metavar="STATE[,STATE...]",
        help="Select states explicitly; may be repeated",
    )
    parser.add_argument(
        "--list-states",
        action="store_true",
        help="List all supported states and exit without generating",
    )
    parser.add_argument(
        "--skill-root",
        metavar="PATH",
        help="Imagegen skill root (defaults to IMAGEGEN_SKILL_ROOT)",
    )
    args = parser.parse_args(argv)

    if args.list_states:
        print("\n".join(STATES))
        return 0

    try:
        selected = select_states(args.states, args.state_groups)
        tools = resolve_tool_paths(args.skill_root)
    except ValueError as exc:
        parser.error(str(exc))

    SOURCE.mkdir(parents=True, exist_ok=True)
    for state in selected:
        generate_state(state, tools)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
