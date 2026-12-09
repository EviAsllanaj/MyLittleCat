# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller manifest for the MyLittleCat desktop pet (runtime-only bundle)."""

from pathlib import Path

block_cipher = None

project_root = Path(SPECPATH).resolve().parent
src_root = project_root / "src"
assets_root = project_root / "assets"
icon_path = project_root / "packaging" / "dajuzhi.ico"
launcher = project_root / "packaging" / "launcher.py"

# Only ship runtime animation assets. PyInstaller PyQt5 hooks pull required Qt
# binaries/plugins; do not collect the entire Qt QML tree.
datas = [
    (str(assets_root / "manifest.json"), "assets"),
    (str(assets_root / "frames"), "assets/frames"),
]

a = Analysis(
    [str(launcher)],
    pathex=[str(src_root)],
    binaries=[],
    datas=datas,
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="MyLittleCat",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(icon_path) if icon_path.is_file() else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="MyLittleCat",
)
