# DaJuZi Windows Installer Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build and verify one per-user `DaJuZi-Setup-0.1.0.exe` that creates a desktop shortcut, enables startup by default, supports a right-click startup toggle, and runs without Python installed.

**Architecture:** Keep read-only bundled assets separate from writable per-user state. PyInstaller produces a windowed `onedir` application; Inno Setup compresses it into one installer and owns shortcuts, uninstall, and initial HKCU startup registration. A small tested runtime module lets the installed application query and toggle only its own startup value.

**Tech Stack:** Python 3.12, PyQt5, pytest/pytest-qt, PyInstaller 6.x, Inno Setup 6, PowerShell 5.1, Windows HKCU registry.

**Repository note:** This project is not a Git repository. Do not initialize Git. Every task ends with a fresh verification checkpoint instead of a commit.

**Approved design:** `docs/superpowers/specs/2026-08-02-windows-installer-design.md`

---

## File Map

- Create `src/dajuzhi/runtime_paths.py`: source/frozen asset and writable data-root selection.
- Create `src/dajuzhi/autostart.py`: guarded HKCU Run registration.
- Modify `src/dajuzhi/app.py`: compose runtime paths and startup registration.
- Modify `src/dajuzhi/window.py`: checkable `Start with Windows` context action.
- Create `tests/test_runtime_paths.py`: source, frozen, override, and LOCALAPPDATA contracts.
- Create `tests/test_autostart.py`: query/enable/disable and source-mode safety.
- Modify `tests/test_app.py`: packaged composition and override regression.
- Modify `tests/test_window.py`: menu checked state and toggle behavior.
- Create `packaging/launcher.py`: absolute-import PyInstaller entry point.
- Create `packaging/dajuzhi.spec`: clean runtime-only PyInstaller manifest.
- Create `packaging/dajuzhi.iss`: per-user Inno Setup definition.
- Create `tools/create_app_icon.py`: deterministic accepted-sprite to ICO conversion.
- Create `tests/test_create_app_icon.py`: icon sizes and content contract.
- Create `build-installer.ps1`: full build and verification pipeline.
- Create `verify-installer.ps1`: install, shortcut, registry, file-set, smoke, and window checks.
- Modify `.gitignore`: ignore build and installer outputs.
- Modify `README.md`: installer build, install, startup, and SmartScreen notes.

---

### Task 1: Frozen Runtime and Writable Data Paths

**Files:**
- Create: `src/dajuzhi/runtime_paths.py`
- Create: `tests/test_runtime_paths.py`
- Modify: `src/dajuzhi/app.py`
- Modify: `tests/test_app.py`

- [ ] **Step 1: Write failing path tests**

Create `tests/test_runtime_paths.py` with these contracts:

```python
from pathlib import Path

from dajuzhi.runtime_paths import RuntimePaths


def test_source_mode_uses_project_assets_and_project_data(tmp_path):
    paths = RuntimePaths.resolve(
        source_project_root=tmp_path,
        frozen=False,
        bundle_root=None,
        local_app_data=tmp_path / "local",
    )
    assert paths.asset_root == tmp_path
    assert paths.data_root == tmp_path / "data"


def test_frozen_mode_reads_bundle_and_writes_local_app_data(tmp_path):
    bundle = tmp_path / "bundle"
    local = tmp_path / "local"
    paths = RuntimePaths.resolve(
        source_project_root=tmp_path / "source",
        frozen=True,
        bundle_root=bundle,
        local_app_data=local,
    )
    assert paths.asset_root == bundle
    assert paths.data_root == local / "DaJuZi"


def test_explicit_project_override_keeps_legacy_combined_roots(tmp_path):
    paths = RuntimePaths.resolve(
        source_project_root=tmp_path / "source",
        frozen=True,
        bundle_root=tmp_path / "bundle",
        local_app_data=tmp_path / "local",
        project_override=tmp_path / "override",
    )
    assert paths.asset_root == tmp_path / "override"
    assert paths.data_root == tmp_path / "override" / "data"
```

Append an app test that supplies `--project-root` and still gets the legacy
manifest/settings paths.

- [ ] **Step 2: Verify RED**

Run:

```powershell
.\.venv\Scripts\python.exe -m pytest tests\test_runtime_paths.py tests\test_app.py -q
```

Expected: collection fails because `dajuzhi.runtime_paths` does not exist.

- [ ] **Step 3: Implement `RuntimePaths`**

Create an immutable `RuntimePaths(asset_root: Path, data_root: Path)` with a
`resolve()` classmethod. Validate all supplied roots are path-like. In default
runtime composition, determine frozen state from `getattr(sys, "frozen", False)`,
bundle root from `sys._MEIPASS`, and writable root from `LOCALAPPDATA`; raise a
clear `RuntimeError` if a frozen process has neither `LOCALAPPDATA` nor a valid
home fallback.

Modify `app.py` so `--project-root` defaults to `None`. Resolve paths once, then
load settings/logs from `paths.data_root` and manifest/frames from
`paths.asset_root / "assets"`. Keep `default_project_root()` for source mode.

- [ ] **Step 4: Verify Task 1**

Run:

```powershell
.\.venv\Scripts\python.exe -m pytest tests\test_runtime_paths.py tests\test_app.py -q
$env:QT_QPA_PLATFORM='offscreen'
.\.venv\Scripts\python.exe -m pytest -q
```

Expected: focused and full suites pass.

---

### Task 2: Guarded Windows Startup Registration

**Files:**
- Create: `src/dajuzhi/autostart.py`
- Create: `tests/test_autostart.py`

- [ ] **Step 1: Write failing registry tests**

Use an injected in-memory registry adapter. Cover:

```python
def test_frozen_registration_writes_exact_quoted_executable(fake_registry, tmp_path):
    executable = tmp_path / "Da Ju Zi" / "DaJuZi.exe"
    registration = StartupRegistration(
        executable=executable,
        frozen=True,
        registry=fake_registry,
    )
    registration.enable()
    assert fake_registry.value("DaJuZi") == f'"{executable}"'
    assert registration.is_enabled() is True


def test_disable_removes_only_dajuzhi_value(fake_registry, tmp_path):
    fake_registry.set_other("KeepMe", "other.exe")
    registration = StartupRegistration(tmp_path / "DaJuZi.exe", True, fake_registry)
    registration.enable()
    registration.disable()
    assert registration.is_enabled() is False
    assert fake_registry.value("KeepMe") == "other.exe"


def test_source_mode_cannot_mutate_real_startup(fake_registry, tmp_path):
    registration = StartupRegistration(tmp_path / "python.exe", False, fake_registry)
    assert registration.is_supported is False
    with pytest.raises(RuntimeError, match="frozen"):
        registration.enable()
```

Also cover a stale value pointing to another executable: `is_enabled()` is
false and `enable()` replaces only the DaJuZi value.

- [ ] **Step 2: Verify RED**

Run:

```powershell
.\.venv\Scripts\python.exe -m pytest tests\test_autostart.py -q
```

Expected: import failure for `dajuzhi.autostart`.

- [ ] **Step 3: Implement the startup module**

Define constants:

```python
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "DaJuZi"
```

`StartupRegistration` accepts an executable path, frozen flag, and a narrow
registry adapter. The production adapter uses `winreg.HKEY_CURRENT_USER`,
`KEY_READ | KEY_WRITE`, `REG_SZ`, and closes every opened key. Commands contain
only a correctly quoted absolute executable path. `disable()` ignores a missing
DaJuZi value but propagates other registry failures.

- [ ] **Step 4: Verify Task 2**

Run:

```powershell
.\.venv\Scripts\python.exe -m pytest tests\test_autostart.py -q
```

Expected: all startup tests pass without changing the real registry.

---

### Task 3: Context-Menu Startup Toggle

**Files:**
- Modify: `src/dajuzhi/window.py`
- Modify: `src/dajuzhi/app.py`
- Modify: `tests/test_window.py`

- [ ] **Step 1: Write failing menu tests**

Add a fake registration with `is_supported`, `is_enabled()`, `enable()`, and
`disable()`. Extend `make_window()` to accept it. Test:

```python
def test_context_menu_reflects_and_toggles_startup(qtbot):
    startup = FakeStartupRegistration(enabled=True)
    window = make_window(qtbot, startup_registration=startup)
    menu, actions = window.build_context_menu()
    assert actions.startup.isCheckable()
    assert actions.startup.isChecked()
    window.set_startup_enabled(False)
    assert startup.enabled is False


def test_source_mode_hides_unsupported_startup_action(qtbot):
    startup = FakeStartupRegistration(supported=False)
    window = make_window(qtbot, startup_registration=startup)
    _, actions = window.build_context_menu()
    assert actions.startup.isVisible() is False
```

- [ ] **Step 2: Verify RED**

Run:

```powershell
$env:QT_QPA_PLATFORM='offscreen'
.\.venv\Scripts\python.exe -m pytest tests\test_window.py -q
```

Expected: constructor/build-menu contract failures.

- [ ] **Step 3: Implement the menu seam**

Add optional `startup_registration` to `DesktopPetWindow`. Introduce a small
`ContextActions` frozen value object so tests can inspect actions without
calling blocking `QMenu.exec_()`. `build_context_menu()` creates the current
pause/reset/exit actions plus a checkable `Start with Windows` action. Hide it
when unsupported. `set_startup_enabled(enabled)` calls enable/disable and logs
or displays a concise error without changing the checked state on failure.

In `app.py`, construct `StartupRegistration(Path(sys.executable), frozen)` and
pass it to the window. Do not mutate startup during ordinary app startup; the
installer owns the initial default.

- [ ] **Step 4: Verify Task 3**

Run:

```powershell
$env:QT_QPA_PLATFORM='offscreen'
.\.venv\Scripts\python.exe -m pytest tests\test_window.py tests\test_app.py tests\test_autostart.py -q
```

Expected: old controls and new startup toggle tests pass.

---

### Task 4: Deterministic Application Icon

**Files:**
- Create: `tools/create_app_icon.py`
- Create: `tests/test_create_app_icon.py`
- Create during build: `packaging/dajuzhi.ico`

- [ ] **Step 1: Write the failing icon test**

```python
from PIL import Image
from tools.create_app_icon import create_icon


def test_create_icon_writes_multisize_windows_icon(tmp_path):
    source = Path("assets/frames/idle_sit/idle_sit_01.png")
    destination = tmp_path / "dajuzhi.ico"
    create_icon(source, destination)
    with Image.open(destination) as icon:
        assert icon.format == "ICO"
        assert (256, 256) in icon.info["sizes"]
        assert (32, 32) in icon.info["sizes"]
```

- [ ] **Step 2: Verify RED**

Run:

```powershell
.\.venv\Scripts\python.exe -m pytest tests\test_create_app_icon.py -q
```

Expected: import failure for `tools.create_app_icon`.

- [ ] **Step 3: Implement icon conversion**

Load the accepted PNG as RGBA, place it without cropping on a transparent
square canvas, resize with LANCZOS, and save ICO sizes `(16, 24, 32, 48, 64,
128, 256)`. Validate the source is a readable image and create the destination
parent. Expose a CLI with `--source` and `--output`.

- [ ] **Step 4: Verify Task 4**

Run:

```powershell
.\.venv\Scripts\python.exe -m pytest tests\test_create_app_icon.py -q
.\.venv\Scripts\python.exe .\tools\create_app_icon.py --source .\assets\frames\idle_sit\idle_sit_01.png --output .\packaging\dajuzhi.ico
```

Expected: test passes and `packaging/dajuzhi.ico` opens as a multi-size ICO.

---

### Task 5: PyInstaller Runtime-Only Bundle

**Files:**
- Create: `packaging/launcher.py`
- Create: `packaging/dajuzhi.spec`
- Modify: `.gitignore`

- [ ] **Step 1: Add the absolute-import launcher**

```python
from dajuzhi.app import main


if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 2: Define the spec**

`dajuzhi.spec` must analyze `packaging/launcher.py` with `pathex=["src"]`, use
`collect_data_files("PyQt5")` only when required by PyInstaller hooks, add
`assets/manifest.json` to `assets`, add the complete `assets/frames` tree to
`assets/frames`, set `console=False`, icon `packaging/dajuzhi.ico`, and build a
`COLLECT` directory named `DaJuZi`. Do not include `assets/source`, `data`,
`tests`, `qa`, `docs`, or `.media-jobs`.

- [ ] **Step 3: Build and verify frozen smoke**

Run:

```powershell
.\.venv\Scripts\python.exe -m pip install "pyinstaller>=6.12,<7"
.\.venv\Scripts\python.exe -m PyInstaller --clean --noconfirm .\packaging\dajuzhi.spec
$smoke = Start-Process -FilePath .\dist\DaJuZi\DaJuZi.exe -ArgumentList '--smoke-test' -Wait -PassThru
if ($smoke.ExitCode -ne 0) { throw "Frozen smoke test failed: $($smoke.ExitCode)" }
```

Expected: `dist/DaJuZi/DaJuZi.exe` exists and exits zero in smoke mode.

- [ ] **Step 4: Audit the frozen file set**

Verify runtime assets exist and forbidden development files do not:

```powershell
if (-not (Test-Path .\dist\DaJuZi\_internal\assets\manifest.json)) { throw 'manifest missing' }
$forbidden = Get-ChildItem .\dist\DaJuZi -Recurse -File | Where-Object {
    $_.FullName -match '\\(tests|qa|docs|source|\.media-jobs|data)\\'
}
if ($forbidden) { throw "Forbidden packaged files: $($forbidden.FullName -join ', ')" }
```

Expected: runtime assets present and no forbidden project material.

---

### Task 6: Inno Setup Definition and Build Pipeline

**Files:**
- Create: `packaging/dajuzhi.iss`
- Create: `build-installer.ps1`

- [ ] **Step 1: Write the installer definition**

Use `AppId={{6D9CB184-3511-4E3E-874D-D6A8FE241305}`, `AppVersion=0.1.0`,
`PrivilegesRequired=lowest`, `DefaultDirName={localappdata}\Programs\DaJuZi`,
`OutputDir=..\dist\installer`, and
`OutputBaseFilename=DaJuZi-Setup-0.1.0`. Recursively copy
`dist\DaJuZi\*` to `{app}`. Create user desktop and Start menu shortcuts.
Register HKCU Run value `DaJuZi` with data `"{app}\DaJuZi.exe"` and
`uninsdeletevalue`. Launch after interactive install with `postinstall nowait
skipifsilent`. Do not delete `%LOCALAPPDATA%\DaJuZi` on uninstall.

- [ ] **Step 2: Implement `build-installer.ps1`**

The script must:

1. set strict mode and fail on nonzero native exit codes;
2. run UTF-8 bootstrap before native tools;
3. run full pytest and compileall;
4. create the ICO;
5. install/locate PyInstaller in `.venv`;
6. locate `ISCC.exe` in PATH or standard user/program-files locations; when
   absent, use `winget install --id JRSoftware.InnoSetup --exact --scope user
   --silent --accept-package-agreements --accept-source-agreements`, then
   locate again and fail clearly if still absent;
7. clean only project-owned `build/pyinstaller`, `dist/DaJuZi`, and
   `dist/installer` after resolving and verifying each is under the project;
8. build PyInstaller, run frozen smoke, audit file set, compile Inno Setup;
9. write `DaJuZi-Setup-0.1.0.exe.sha256` containing lowercase SHA-256, two
   spaces, and filename.

- [ ] **Step 3: Run the complete build**

```powershell
.\build-installer.ps1
```

Expected: one installer and one SHA-256 file in `dist/installer`; every earlier
gate prints success and the script exits zero.

---

### Task 7: Install, Desktop, Startup, Uninstall, and Live QA

**Files:**
- Create: `verify-installer.ps1`
- Modify: `README.md`

- [ ] **Step 1: Implement controlled installer verification**

`verify-installer.ps1` accepts `-InstallerPath` and `-LeaveInstalled`. It must:

1. resolve and validate the installer under this project;
2. stop only running DaJuZi processes whose command line points to this source
   project or `%LOCALAPPDATA%\Programs\DaJuZi`;
3. silently install per-user with `/VERYSILENT /SUPPRESSMSGBOXES /NORESTART`;
4. verify `%LOCALAPPDATA%\Programs\DaJuZi\DaJuZi.exe`;
5. verify desktop and Start menu `.lnk` targets resolve to the installed EXE;
6. verify HKCU Run `DaJuZi` equals the quoted installed EXE;
7. assert installed files exclude tests, docs, QA, source media, logs, and job
   metadata;
8. run installed `--smoke-test` and require exit zero;
9. launch installed DaJuZi, follow launcher/child PIDs, enumerate top-level
   visible windows, and require one responsive nonzero-size window;
10. unless `-LeaveInstalled`, run the generated uninstaller silently and
    confirm program files, shortcuts, and Run value are gone while the user
    data directory remains.

- [ ] **Step 2: Document friend-facing usage**

README must state: send only `DaJuZi-Setup-0.1.0.exe`; double-click, accept a
possible SmartScreen `More info` prompt, install without admin rights, use the
desktop shortcut, right-click the cat to toggle startup or exit, and uninstall
from Windows Installed Apps.

- [ ] **Step 3: Run clean uninstall verification**

```powershell
.\verify-installer.ps1 -InstallerPath .\dist\installer\DaJuZi-Setup-0.1.0.exe
```

Expected: install/smoke/window/startup/shortcut checks pass, uninstall cleanup
passes, and the source checkout remains unchanged.

- [ ] **Step 4: Reinstall final handoff build**

```powershell
.\verify-installer.ps1 -InstallerPath .\dist\installer\DaJuZi-Setup-0.1.0.exe -LeaveInstalled
```

Expected: installed pet is running visibly, desktop shortcut exists, and HKCU
startup is enabled.

- [ ] **Step 5: Run final evidence gates**

```powershell
$env:QT_QPA_PLATFORM='offscreen'
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m compileall -q src tools packaging
Get-FileHash .\dist\installer\DaJuZi-Setup-0.1.0.exe -Algorithm SHA256
Get-Content .\dist\installer\DaJuZi-Setup-0.1.0.exe.sha256
```

Expected: zero test/compile failures and matching hashes.

---

### Task 8: Independent Release Review

**Files:**
- Review all Task 1-7 changes and final artifacts.

- [ ] **Step 1: Request spec compliance review**

Reviewer checks every approved-design requirement against code, scripts,
installer metadata, installed file set, shortcuts, Run value, uninstall state,
and visible-window evidence. Fix every missing or extra behavior and re-review.

- [ ] **Step 2: Request code and release quality review**

Reviewer checks path traversal/destructive-script safety, registry ownership,
quoting, source-mode nonmutation, package exclusions, reproducibility, and
test coverage. Fix all Critical and Important findings and re-review.

- [ ] **Step 3: Rerun final gates after review fixes**

Run Task 7 Step 5 plus one final `verify-installer.ps1 -LeaveInstalled` pass.
Report the final installer absolute path, size, SHA-256, installed executable,
desktop shortcut, visible runtime PID, unsigned SmartScreen caveat, and exact
verification counts.
