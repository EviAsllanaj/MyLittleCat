# DaJuZi Ethological Behavior Redesign

**Date:** 2026-08-02  
**Status:** Approved concept; written specification awaiting final user review  
**Product:** DaJuZi Windows desktop pet

## 1. Purpose

Replace the current flat, periodically randomized animation selector with a needs-driven domestic-cat behavior model. The redesigned pet should spend most of its time calmly resting or observing, perform brief irregular micro-movements, groom multiple body regions in coherent sessions, and move between poses through explicit bridge animations.

The goal is behavioral credibility rather than a larger number of visible effects.

## 2. Evidence Base

The design is based on the following findings:

- Smit et al. (2024) measured 28 privately owned cats with accelerometers. Cats spent about 86% of their time lying, sitting, or standing; grooming accounted for 5.5% overall. Daily behavior showed two activity peaks. Source: [How Lazy Are Pet Cats Really?](https://pmc.ncbi.nlm.nih.gov/articles/PMC11053832/)
- Smit et al. (2025) observed active walking/trotting during roughly 1.56–2.47% of recorded time and grooming during roughly 4.04–6.83%, with strong individual and environmental variation. Source: [Longitudinal Study on Season, Weather and Domestic Cat Behaviour](https://pmc.ncbi.nlm.nih.gov/articles/PMC11898201/)
- Guillon et al. (2026) describe grooming as several short bouts accounting for about 4% of the activity budget. Ninety-five percent of observed grooming bouts covered two to seven body regions, with large individual variation. Source: [Exploring Normal to Abnormal Variations of Grooming Behaviours in Cats](https://pubmed.ncbi.nlm.nih.gov/42504124/)
- Trulson (1976) treats grooming as an integrated appetitive/consummatory sequence rather than an isolated repetitive motion. Source: [Biological Bases for Grooming Behaviors in the Cat](https://doi.org/10.1016/0091-3057(76)90250-1)

These findings rule out a scheduler that selects a conspicuous action every few seconds. Calm poses must dominate, grooming must be session-based, and locomotion must be rare and contextual.

## 3. Scope

### Included

- Needs-driven high-level behavior selection.
- Calm time budgets based on measured domestic-cat behavior.
- Multi-region grooming sessions.
- Separate, irregular micro-behaviors: blink, ear twitch, tail-tip movement.
- Explicit pose-transition animations.
- Per-frame timing and safe interruption points.
- Gradual response to cursor proximity and petting.
- Deterministic simulation and integration tests.
- New generated sprite assets using the three supplied DaJuZi reference photos.

### Excluded

- Eating, drinking, littering, vocalization, prey capture, illness, mating, and aggression.
- Network-dependent weather or location inputs.
- A rigid real-time 24-hour schedule.
- Cross-fading between incompatible poses, which creates a translucent double-cat artifact.
- Continuous procedural deformation of the generated artwork.

## 4. Behavioral Architecture

### 4.1 Needs

The behavior engine maintains normalized values from 0.0 to 1.0:

| Need | Meaning | Natural evolution |
|---|---|---|
| `energy` | Available physical energy | Falls during locomotion/play; recovers while sitting, lying, and sleeping |
| `arousal` | Alertness and readiness to react | Rises gradually near cursor activity or after dragging; decays during calm periods |
| `grooming_urge` | Motivation for self-maintenance | Rises slowly while awake and after waking, petting, or active movement; falls during grooming |
| `social_interest` | Willingness to attend to the user | Changes slowly; rises after calm positive interaction; falls after repeated dragging |
| `disturbance` | Short-lived interruption pressure | Rises immediately after fast cursor motion or dragging; decays within seconds |

No hidden need directly forces an animation. Needs contribute to utilities, while pose compatibility, cooldowns, activity budgets, and current context act as guards.

### 4.2 High-Level Modes

| Mode | Typical share | Role |
|---|---:|---|
| `RESTING` | 55–70% | Lying, sleeping, or sitting quietly |
| `OBSERVING` | 15–25% | Standing/sitting alert, looking, sparse micro-movements |
| `GROOMING` | 4–7% | Structured multi-region maintenance bouts |
| `LOCOMOTING` | 2–5% | Walking; running only for a strong contextual reason |
| `INTERACTING` | Contextual | Petting, rubbing, brief curiosity or play |
| `DRAGGED` | User controlled | Immediate override while held and during landing |

The shares are rolling targets, not fixed quotas. A rolling activity ledger covers the previous 30 minutes. If locomotion or interaction already exceeds its upper target, its utility is strongly suppressed until the ledger returns to range.

### 4.3 Decision Cadence

- Needs update once per second using an injected monotonic clock.
- High-level reconsideration occurs every 12–45 seconds while calm, not on a visible periodic rhythm.
- Micro-behaviors are scheduled independently with refractory periods.
- Completing a bridge animation does not trigger a new random decision; it continues the already selected behavior plan.
- Morning and evening receive a small activity multiplier, reflecting the measured bimodal daily pattern. This multiplier never overrides low energy or the rolling activity cap.

## 5. Behavior Plans Instead of Single States

The selector produces a short plan, for example:

```text
stand_to_sit -> idle_sit -> sit_to_groom -> groom_paw_face
-> groom_pause -> groom_chest -> groom_flank -> groom_settle -> idle_sit
```

A plan records:

- entry pose and required facing;
- ordered animation clips;
- allowed repeat counts;
- minimum and maximum holds;
- safe interruption frames;
- completion effect on needs;
- fallback pose if an asset is unavailable.

The queue is owned by the behavior controller, not by the Qt window. The window only advances the active clip and reports completion or interruption events.

## 6. Grooming Model

### 6.1 Triggering

Grooming becomes eligible when:

- the cat is sitting or can safely transition to sitting;
- `grooming_urge` crosses a soft threshold;
- disturbance and arousal are low;
- no grooming session has completed during its cooldown;
- grooming remains below the rolling upper activity target.

The threshold contains small seeded variation, so sessions are not clock-like.

### 6.2 Session Construction

Each session selects two to seven body regions, matching the observed normal range. Region choice is weighted but not fixed:

1. front paw and face;
2. chest and foreleg;
3. shoulder/flank;
4. inner or outer hind leg;
5. tail/base of tail.

Paw/face grooming often occurs together. Other regions can be visited in either direction, with occasional return to a previous adjacent region. A region contains two to five lick strokes rather than a perfectly repeating loop.

### 6.3 Natural Pauses

Between regions the cat can:

- freeze for 0.4–1.8 seconds;
- lift its head and look;
- rotate one ear;
- resume grooming;
- end the session and settle.

Grooming lasts approximately 20–90 seconds in production. A debug mode can accelerate needs and shorten holds for verification without changing production constants.

### 6.4 Interruption

- Slow nearby cursor motion: grooming pauses; the cat looks up before deciding whether to resume.
- Petting: transition through `groom_pause` into the existing positive interaction if social interest is sufficient.
- Fast cursor motion: raise arousal and end the session through `groom_settle`.
- Dragging: immediate hard override; the first rendered drag frame replaces the current frame because pointer control has priority over pose continuity.

## 7. Calm Micro-Behavior

The current breathing loop visibly changes the whole silhouette on a fixed cycle. It will be replaced by a stable base pose plus sparse one-shot clips:

- `idle_blink`: asymmetric timing with a long open-eye hold;
- `idle_ear_twitch`: one ear rotates, holds briefly, and returns;
- `idle_tail_tip`: only the tail tip changes position;
- existing slow breathing is retained only if frame-to-frame silhouette displacement remains subpixel after display scaling.

Rules:

- only one micro-clip runs at a time;
- the same clip cannot repeat consecutively;
- intervals vary by type and current arousal;
- no micro-clip can start during a bridge animation;
- micro-clips do not reset the high-level mode timer.

## 8. Animation Continuity Contract

Every animation entry in manifest version 2 declares:

```json
{
  "entry_pose": "sit_neutral",
  "exit_pose": "sit_neutral",
  "frame_durations_ms": [140, 90, 80, 150],
  "safe_exit_frames": [0, 3],
  "ground_anchor": [64, 124],
  "facing": "right"
}
```

Continuity rules:

- clips connect only when `exit_pose` equals the next `entry_pose`;
- the controller waits for a safe exit frame unless the event is a hard override;
- ground anchor, displayed scale, and facing remain unchanged across the transition;
- locomotion accelerates and decelerates over 250–450 ms instead of starting at full speed;
- one-shot clips may hold a frame for variable time rather than cycling at a uniform 100 ms;
- no cross-fade is used between animal drawings.

## 9. New Sprite Assets

The redesign requires twelve new animation groups:

| Asset | Frames | Purpose |
|---|---:|---|
| `idle_blink` | 4 | Sparse natural blink |
| `idle_ear_twitch` | 4 | Independent ear response |
| `idle_tail_tip` | 4 | Minimal tail-tip motion |
| `stand_to_sit` | 6 | Stable standing-to-sitting bridge |
| `sit_to_stand` | 6 | Anatomically distinct rising bridge |
| `groom_paw_face` | 10 | Lick paw and wipe face |
| `groom_chest` | 8 | Short repeated chest licks |
| `groom_flank` | 8 | Torso twist and flank grooming |
| `groom_hindleg` | 8 | Raised hind leg, inner/outer leg grooming |
| `groom_tail` | 8 | Tail/base grooming |
| `groom_pause` | 4 | Head lift and environmental check |
| `groom_settle` | 6 | Return to neutral sitting |

Asset requirements:

- use DaJuZi reference photographs and the accepted generated identity as references;
- 128×128 RGBA final frames;
- at least two transparent pixels on all four frame edges;
- identical scale, ground anchor, palette, and line treatment within a behavior family;
- generation may use multiple smaller sheets where a single grid risks clipping;
- later grooming groups use the first accepted grooming sheet as their style/identity reference;
- strict audit rejects blank, duplicate, clipped, misnamed, wrong-sized, or incompatible-anchor frames.

Existing animations remain available until all version-2 assets and transition contracts pass. Production will not mix a partially generated version-2 family with version-1 grooming assets.

## 10. Interaction Flow

Cursor distance no longer performs a repeated Bernoulli trial every 500 ms. Instead:

- cursor motion contributes gradually to `arousal`;
- a stationary cursor decays toward irrelevance;
- a sudden movement creates a short disturbance impulse;
- curiosity becomes eligible only after sustained moderate stimulation;
- reaction has a cooldown and must pass through a compatible look/turn pose;
- running remains rare and requires high arousal plus a meaningful travel distance.

Petting remains responsive but is pose-aware. The cat first enters a compatible head-up pose when currently grooming or sleeping.

## 11. Data Flow and Boundaries

```text
Monotonic clock + cursor samples + user events
                    |
                    v
             NeedState update
                    |
                    v
      Activity ledger + behavior planner
                    |
                    v
       BehaviorPlan / clip queue
                    |
                    v
      Animation controller + pose contract
                    |
                    v
              PyQt window render
```

Module boundaries:

- `needs.py`: pure need evolution and circadian modifier;
- `behavior.py`: activity ledger, utilities, grooming-session builder, interruption policy;
- `animation_controller.py`: clip queue, pose compatibility, frame timing, safe interruption;
- `window.py`: Qt timers, cursor events, rendering, and window movement only;
- `assets.py`: manifest-v2 loading and asset audit;
- `settings.py`: mood plus optional persisted need snapshot and schema migration.

## 12. Persistence and Migration

- Settings schema increments to version 2.
- Mood is preserved.
- Energy, grooming urge, and social interest are saved on clean exit.
- Stale or corrupt values are clamped; missing fields receive natural non-extreme defaults.
- On first migration, grooming urge is randomized in the middle range using the session seed so the first session does not always begin at the same time.
- If manifest version 2 is incomplete, startup reports the exact missing assets and continues using the complete version-1 manifest rather than mixing versions.

## 13. Error Handling

- An impossible pose transition is logged and replaced with a route through the nearest neutral standing or sitting pose.
- A missing bridge clip prevents the affected plan from being selected.
- A corrupt clip fails manifest-v2 activation before the visible window opens.
- A grooming plan interrupted during asset loading returns to `idle_sit`.
- Runtime errors continue to be written to `data/dajuzhi.log` under `pythonw.exe`.

## 14. Testing Strategy

### Unit Tests

- need evolution with injected time;
- energy recovery and arousal decay;
- rolling activity-budget suppression;
- grooming sessions contain two to seven regions;
- region sequences respect adjacency and repeat limits;
- fixed seeds produce deterministic plans;
- cooldowns prevent visible periodic repetition;
- pose contracts allow valid connections and reject invalid ones;
- frame duration and safe-exit behavior;
- soft interruption versus hard drag override.

### Simulation Tests

Run fixed-seed 24-hour virtual simulations without Qt:

- inactive modes remain within 75–90%;
- grooming remains within 3–8%;
- locomotion remains within 1–6%;
- no single micro-animation repeats back-to-back;
- grooming sessions cover two to seven regions;
- all modes are reachable but no active mode becomes a rapid oscillation.

### Asset Tests

- exact counts, names, dimensions, RGBA, uniqueness, and four-edge margins;
- consistent ground-anchor tolerance within each family;
- entry/exit pose metadata coverage;
- contact-sheet human review before manifest-v2 activation.

### Integration and Live Tests

- 5-minute observation remains predominantly calm;
- base pose does not translate during micro-actions;
- grooming plan plays through several regions without abrupt pose jumps;
- cursor disturbance pauses grooming before changing mode;
- dragging interrupts immediately and lands correctly;
- window remains frameless, topmost, alpha-masked, and responsive;
- production and accelerated debug modes use the same planner logic.

## 15. Acceptance Criteria

The redesign is complete only when:

1. all version-2 behavior and asset tests pass;
2. a 24-hour fixed-seed simulation meets the activity-budget ranges;
3. grooming sessions cover two to seven regions and contain irregular pauses;
4. every non-drag transition follows a compatible pose route;
5. twelve new animation groups pass visual and automated audits;
6. five minutes of live observation shows no whole-body periodic wobble;
7. grooming can be observed in accelerated debug mode and occurs naturally in production mode;
8. the final visible Windows process loads manifest version 2 and remains responsive;
9. an independent review reports no Critical or Important issues.

## 16. Implementation Order

1. Build and test the pure needs, activity-ledger, and planner modules.
2. Build and test the pose-aware animation controller using synthetic clip metadata.
3. Add manifest version 2 and settings migration while retaining version-1 fallback.
4. Generate bridge and grooming sprite families in small audited batches.
5. Integrate Qt timers, cursor impulses, and gradual motion.
6. Run simulation, asset, offscreen Qt, and visible Windows validation.

