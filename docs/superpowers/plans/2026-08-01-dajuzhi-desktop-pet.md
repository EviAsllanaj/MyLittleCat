# DaJuZi Desktop Pet Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a Windows desktop pet named DaJuZi with a transparent always-on-top PyQt5 window, animated cat states, autonomous behavior, drag-and-drop physics, petting detection, cursor curiosity, and persistent mood.

**Architecture:** Keep behavior and physics in Qt-free Python modules so they can be tested deterministically. The PyQt5 adapter owns the transparent window, timers, cursor polling, rendering, and settings persistence. Animation files are discovered through a validated manifest, with a bundled placeholder used only when a generated frame is missing.

**Tech Stack:** Python 3.12+, PyQt5, Pillow, pytest, pytest-qt, gpt-image-2 image generation workflow, Windows PowerShell.

---

### Task 1: Project Metadata and Configuration

**Files:**
- Create: `pyproject.toml`
- Create: `src/dajuzhi/__init__.py`
- Create: `src/dajuzhi/config.py`
- Test: `tests/test_config.py`

- [ ] **Step 1: Write failing configuration tests**

Test that all eleven animation states exist, frame counts match the approved specification, frame intervals are positive, and personality values remain in the range 0..1.

- [ ] **Step 2: Verify the tests fail**

Run: `python -m pytest tests/test_config.py -v`

Expected: collection fails because `dajuzhi.config` does not exist.

- [ ] **Step 3: Add the minimal package metadata and immutable configuration types**

Define `AnimationSpec`, `Personality`, `ANIMATIONS`, window dimensions, movement speeds, and interaction thresholds. Add PyQt5, Pillow, pytest, and pytest-qt dependencies.

- [ ] **Step 4: Verify configuration tests pass**

Run: `python -m pytest tests/test_config.py -v`

Expected: all configuration tests pass.

### Task 2: Deterministic State Machine

**Files:**
- Create: `src/dajuzhi/state_machine.py`
- Test: `tests/test_state_machine.py`

- [ ] **Step 1: Write failing state-machine tests**

Cover global drag interruption, drag release, petting entry/exit, sleep-to-stretch, one-shot animation completion, weighted idle decisions, personality modifiers, mood clamping, and mood-dependent probability changes. Inject `random.Random` so tests do not depend on wall-clock randomness.

- [ ] **Step 2: Verify the tests fail for missing behavior**

Run: `python -m pytest tests/test_state_machine.py -v`

Expected: collection fails because `dajuzhi.state_machine` does not exist.

- [ ] **Step 3: Implement `PetStateMachine`**

Expose `state`, `mood`, `transition()`, `decide()`, `animation_finished()`, `drag_started()`, `drag_released()`, `pet_started()`, `pet_ended()`, and `decay_mood()`. Keep all transition choices free of Qt dependencies.

- [ ] **Step 4: Verify state-machine tests pass**

Run: `python -m pytest tests/test_state_machine.py -v`

Expected: all state-machine tests pass.

### Task 3: Movement and Drop Physics

**Files:**
- Create: `src/dajuzhi/physics.py`
- Test: `tests/test_physics.py`

- [ ] **Step 1: Write failing physics tests**

Cover walk/run step size, target arrival without overshoot, screen-edge clamping, facing direction, gravity acceleration, ground collision, one ten-pixel bounce, and stable landing.

- [ ] **Step 2: Verify the tests fail**

Run: `python -m pytest tests/test_physics.py -v`

Expected: collection fails because `dajuzhi.physics` does not exist.

- [ ] **Step 3: Implement pure motion helpers**

Define `MovementController` and `DropPhysics` with explicit viewport bounds and frame-delta inputs. Return new coordinates instead of moving a QWidget directly.

- [ ] **Step 4: Verify physics tests pass**

Run: `python -m pytest tests/test_physics.py -v`

Expected: all physics tests pass.

### Task 4: Interaction Classification

**Files:**
- Create: `src/dajuzhi/interactions.py`
- Test: `tests/test_interactions.py`

- [ ] **Step 1: Write failing interaction tests**

Cover the five-pixel drag threshold, slow cursor movement sustained for one second, fast movement rejection, hover reset on leave, and cursor distance bands of 150..300 pixels.

- [ ] **Step 2: Verify the tests fail**

Run: `python -m pytest tests/test_interactions.py -v`

Expected: collection fails because `dajuzhi.interactions` does not exist.

- [ ] **Step 3: Implement pure classifiers**

Define `DragTracker`, `PettingTracker`, and `cursor_distance()`. Use injected timestamps so tests are deterministic.

- [ ] **Step 4: Verify interaction tests pass**

Run: `python -m pytest tests/test_interactions.py -v`

Expected: all interaction tests pass.

### Task 5: Animation Manifest and Asset Loader

**Files:**
- Create: `src/dajuzhi/assets.py`
- Create: `assets/manifest.json`
- Test: `tests/test_assets.py`

- [ ] **Step 1: Write failing loader tests**

Cover filename ordering, exact frame-count validation, missing-file reporting, transparent image loading, and horizontal mirroring.

- [ ] **Step 2: Verify the tests fail**

Run: `python -m pytest tests/test_assets.py -v`

Expected: collection fails because `dajuzhi.assets` does not exist.

- [ ] **Step 3: Implement `AnimationLibrary`**

Read the JSON manifest, validate every declared frame, load QPixmaps lazily, cache scaled frames, and mirror only at render time so disk assets remain right-facing.

- [ ] **Step 4: Verify loader tests pass**

Run: `python -m pytest tests/test_assets.py -v`

Expected: all loader tests pass.

### Task 6: Transparent PyQt5 Desktop Window

**Files:**
- Create: `src/dajuzhi/window.py`
- Test: `tests/test_window.py`

- [ ] **Step 1: Write failing Qt tests**

With `QT_QPA_PLATFORM=offscreen`, assert a 200x200 frameless translucent tool window, always-on-top flag, bottom-center initial placement, timer wiring, drag movement, and release into falling mode.

- [ ] **Step 2: Verify the tests fail**

Run: `$env:QT_QPA_PLATFORM='offscreen'; python -m pytest tests/test_window.py -v`

Expected: collection fails because `dajuzhi.window` does not exist.

- [ ] **Step 3: Implement `DesktopPetWindow`**

Use a QLabel for frames, a 100 ms animation timer, a 16 ms motion timer, a 500 ms cursor timer, and a randomized 5..15 second decision timer. Handle mouse events, ground calculation from `availableGeometry()`, mirrored rendering, drop physics, and visible context-menu commands for pause, reset position, and exit.

- [ ] **Step 4: Verify Qt tests pass**

Run: `$env:QT_QPA_PLATFORM='offscreen'; python -m pytest tests/test_window.py -v`

Expected: all window tests pass.

### Task 7: Settings, Entry Point, and Graceful Failure

**Files:**
- Create: `src/dajuzhi/settings.py`
- Create: `src/dajuzhi/app.py`
- Create: `src/dajuzhi/__main__.py`
- Test: `tests/test_settings.py`
- Test: `tests/test_app.py`

- [ ] **Step 1: Write failing persistence and startup tests**

Cover mood and last position round trips, corrupt settings fallback, missing asset error messages, single QApplication creation, and clean timer shutdown.

- [ ] **Step 2: Verify the tests fail**

Run: `python -m pytest tests/test_settings.py tests/test_app.py -v`

Expected: collection fails for missing modules.

- [ ] **Step 3: Implement settings and application composition**

Store JSON under the project-local `data` directory, use atomic replace for writes, configure logging, construct the library/state/window objects, and return a nonzero exit code with a clear dialog when assets cannot load.

- [ ] **Step 4: Verify startup tests pass**

Run: `$env:QT_QPA_PLATFORM='offscreen'; python -m pytest tests/test_settings.py tests/test_app.py -v`

Expected: all startup tests pass.

### Task 8: Generate Eleven Approved Sprite Sheets

**Files:**
- Create: `assets/source/<state>.png`
- Create: `assets/frames/<state>/<state>_NN.png`
- Create: `outputs/prompts/<state>.txt`

- [ ] **Step 1: Resolve the prompt preset separately for every state**

Use the exact user request as the resolver input and preserve the three supplied reference-photo roles. Each live request receives its own check file and request ID.

- [ ] **Step 2: Generate one sprite sheet per state**

Use gpt-image-2 with the relevant public reference image, a 1:1 output, a flat chroma-key background, exact grid dimensions, consistent cat identity, right-facing orientation, and the approved per-frame pose description.

- [ ] **Step 3: Remove chroma key and split frames**

Use the bundled chroma-key helper for transparency, then split on equal grid cells and normalize each frame to 128x128 RGBA without redrawing the generated art.

- [ ] **Step 4: Validate generated assets**

Run an asset audit that checks dimensions, alpha channel, non-empty foreground pixels, exact counts, unique frame hashes, and naming. Regenerate only terminally failed or invalid states with a fresh preset check.

### Task 9: Packaging and User Documentation

**Files:**
- Create: `README.md`
- Create: `run.ps1`
- Create: `install.ps1`
- Create: `requirements-lock.txt`

- [ ] **Step 1: Write launch smoke test**

Verify `python -m dajuzhi --smoke-test` loads configuration and all assets, creates the Qt window offscreen, advances frames, and exits without entering the event loop indefinitely.

- [ ] **Step 2: Add PowerShell install and launch scripts**

Create a local `.venv`, install the locked dependencies, and launch with `python -m dajuzhi`. Scripts must resolve their own directory and work from any current directory.

- [ ] **Step 3: Document setup and controls**

Document Windows prerequisites, install, start, drag, pet, pause, reset, exit, data location, and troubleshooting for missing WebP/Qt platform plugins.

### Task 10: Final Verification

- [ ] **Step 1: Run full automated suite**

Run: `$env:QT_QPA_PLATFORM='offscreen'; python -m pytest -q`

Expected: zero failures and zero errors.

- [ ] **Step 2: Run asset audit**

Run: `python -m dajuzhi.assets --audit assets/manifest.json`

Expected: eleven states, all declared frames present, all images 128x128 RGBA, no blank frames.

- [ ] **Step 3: Run the packaged smoke test**

Run: `$env:QT_QPA_PLATFORM='offscreen'; .\.venv\Scripts\python.exe -m dajuzhi --smoke-test`

Expected: exit code 0 and a summary naming all eleven loaded animations.

- [ ] **Step 4: Run a visible Windows session**

Launch `run.ps1`, confirm the background is transparent, no taskbar button appears, the cat remains on top, animation advances, dragging follows the cursor, release falls and bounces once, slow hovering triggers petting, and the context menu exits cleanly.

