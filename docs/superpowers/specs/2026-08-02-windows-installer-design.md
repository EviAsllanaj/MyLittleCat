# DaJuZi Windows Installer Design

## Goal

Produce one shareable `DaJuZi-Setup.exe` that installs DaJuZi for the current
Windows user. The recipient must not need Python, PyQt5, Pillow, PowerShell, or
administrator access.

The installer creates a desktop shortcut, a Start menu shortcut, an uninstall
entry, and an enabled-by-default per-user startup entry. The application's
right-click menu exposes a checked `Start with Windows` action so the user can
disable or restore startup without reopening the installer.

## Deliverable

The release artifact is:

```text
dist/installer/DaJuZi-Setup-0.1.0.exe
```

It is an unsigned installer. Windows SmartScreen may warn on first launch; the
build does not attempt to bypass or suppress that security warning.

## Packaging Architecture

PyInstaller builds a windowed `onedir` application. Inno Setup wraps that
directory into one installer executable.

`onedir` is preferred over PyInstaller `onefile` because it starts faster,
does not unpack itself into a temporary directory on every launch, and tends
to produce fewer antivirus false positives. The user still receives only one
file because Inno Setup compresses the directory into `DaJuZi-Setup.exe`.

The application executable is named `DaJuZi.exe`. PyInstaller includes only:

- the `dajuzhi` runtime package and third-party runtime dependencies;
- `assets/manifest.json`;
- `assets/frames/**`;
- a cat icon derived from an accepted runtime sprite.

The package excludes tests, QA output, source media, generation prompts,
`.media-jobs`, logs, settings, caches, virtual environments, and development
documents.

## Runtime Paths

Source-tree execution and frozen execution use separate read-only and writable
roots.

- In a source checkout, runtime assets continue to resolve from the project
  root so existing development commands remain compatible.
- In a frozen build, runtime assets resolve from PyInstaller's bundle root.
- Writable settings and logs resolve to `%LOCALAPPDATA%\DaJuZi` in a frozen
  build.
- The existing `--project-root` option remains a test/development override and
  keeps its current combined asset/data-root behavior.

No packaged process writes into its installation directory.

## Installer Behavior

Inno Setup uses a stable application ID and these settings:

- per-user installation with `PrivilegesRequired=lowest`;
- default directory `%LOCALAPPDATA%\Programs\DaJuZi`;
- desktop shortcut enabled by default;
- Start menu shortcut and uninstall entry;
- default startup registration under
  `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`;
- launch DaJuZi after a normal interactive installation;
- remove installed files, shortcuts, and the startup registration on uninstall;
- preserve `%LOCALAPPDATA%\DaJuZi` user settings and logs on uninstall.

Reinstalling the same version is idempotent and replaces program files without
creating duplicate shortcuts or startup entries.

## Startup Toggle

A small Windows-only runtime module owns the startup registry contract. It can:

- report whether the current executable is registered;
- register the current frozen executable with a correctly quoted command;
- remove only DaJuZi's own registry value.

The context-menu action is checkable and reflects the registry state whenever
the menu opens. Toggling it updates the registry immediately. Source-tree
development does not enable startup accidentally; registry mutation is allowed
only for a frozen executable or an explicitly injected test executable path.

## Build Workflow

`build-installer.ps1` performs a clean, repeatable build:

1. verifies Windows, project files, assets, and the existing test environment;
2. installs or locates build-only PyInstaller and Inno Setup tooling;
3. runs the full automated test suite and asset smoke test;
4. creates the icon and clean PyInstaller `onedir` output;
5. runs the frozen executable's `--smoke-test` and checks exit code zero;
6. compiles the Inno Setup installer;
7. records SHA-256 and file size beside the installer.

Build output and intermediate directories are excluded from source/package
discovery. The script fails closed if a required runtime asset is missing or if
any verification command returns nonzero.

## Verification

Automated verification covers:

- source and frozen resource-root selection;
- frozen writable data-root selection;
- startup registry query/register/remove behavior with injected registry and
  executable-path seams;
- context-menu checked state and toggle behavior;
- the existing full application regression suite;
- PyInstaller build success and frozen `--smoke-test` exit code;
- installer creation, SHA-256 generation, and expected embedded file list.

Live Windows QA installs the final package, verifies the desktop shortcut and
startup registry entry, launches the installed executable, confirms one
visible responsive pet window, toggles startup off and on from the context
menu, and runs the uninstaller in a controlled pass to verify cleanup. The
final handoff reinstalls and launches the packaged application so the desktop
shortcut is ready for use.

## Acceptance Criteria

- A friend can install DaJuZi by double-clicking one `.exe` without Python or
  administrator access.
- The desktop shortcut starts one visible, responsive desktop pet.
- Startup is enabled after installation and can be disabled from the pet's
  right-click menu.
- Uninstall removes program files, shortcuts, and startup registration while
  leaving user settings/logs intact.
- No development-only or media-generation files are present in the installed
  directory.
- All automated tests, frozen smoke tests, installer checks, and live-window
  probes pass before delivery.
