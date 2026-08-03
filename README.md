# DaJuZi (大橘子)

### A free Windows desktop cat that lives on your taskbar

[![Release](https://img.shields.io/github/v/release/tong666-bit/DaJuZi?display_name=tag)](https://github.com/tong666-bit/DaJuZi/releases/latest)
[![Downloads](https://img.shields.io/github/downloads/tong666-bit/DaJuZi/total)](https://github.com/tong666-bit/DaJuZi/releases)
[![Stars](https://img.shields.io/github/stars/tong666-bit/DaJuZi?style=social)](https://github.com/tong666-bit/DaJuZi/stargazers)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Platform](https://img.shields.io/badge/Windows-10%20%7C%2011-0078D6?logo=windows&logoColor=white)](https://github.com/tong666-bit/DaJuZi/releases)
[![Python](https://img.shields.io/badge/Python-3.12+-3776AB?logo=python&logoColor=white)](https://www.python.org/)

**DaJuZi** is a tiny always-on-top desktop companion for Windows.  
Transparent background. No taskbar button. Walks, sits, sleeps, stretches — and sometimes pounces toward your cursor.

**No admin rights. No Python install. One setup.exe.**

<p align="center">
  <img src="docs/images/preview-banner.png" alt="DaJuZi walk cycle" width="680" />
</p>

<p align="center">
  <a href="https://github.com/tong666-bit/DaJuZi/releases/latest">
    <img src="https://img.shields.io/badge/⬇%20Download%20for%20Windows-DaJuZi--Setup--0.1.0.exe-22c55e?style=for-the-badge" alt="Download installer" />
  </a>
  &nbsp;
  <a href="https://github.com/tong666-bit/DaJuZi/stargazers">
    <img src="https://img.shields.io/badge/⭐%20Star%20this%20repo-It%20helps%20a%20lot-fbbf24?style=for-the-badge" alt="Star this repository" />
  </a>
</p>

<p align="center">
  <a href="https://github.com/tong666-bit/DaJuZi/releases/latest"><b>Download installer</b></a>
  ·
  <a href="#quick-install">Install guide</a>
  ·
  <a href="#controls">Controls</a>
  ·
  <a href="#中文">中文说明</a>
  ·
  <a href="docs/PROMO.md">Share text</a>
</p>

---

## Why people star this

| | |
|---|---|
| **Zero setup pain** | Double-click installer. No Python, no admin, no config files. |
| **Actually cute** | 11 animation states / 58 hand-tuned frames (not a static tray icon). |
| **Stays out of the way** | Transparent, frameless, always on top, **no taskbar entry**. |
| **Feels alive** | Walks the desktop edge, reacts to the cursor, can be dragged & petted. |
| **Open source** | MIT — read it, fork it, ship your own cat. |

If DaJuZi made you smile for even 5 seconds, a **⭐ star** is the nicest way to say thanks — it also helps more people find the project.

---

## Features

- **Transparent always-on-top pet** — sits above normal windows, never steals a taskbar slot
- **Rich motion set** — idle stand/sit, walk, run, sleep, stretch, curious, pounce, rub, pet-happy, drag
- **Real interaction**
  - Drag to pick up (soft drop + bounce)
  - Slow mouse motion on the cat ≈ petting (mood goes up)
  - Right-click menu: pause, reset, **Start with Windows**, exit
- **Remembers you** — mood + last position saved under `%LOCALAPPDATA%\DaJuZi`
- **Friendly Windows packaging** — desktop shortcut, Start menu entry, optional autostart, clean uninstall

<p align="center">
  <img src="docs/images/preview-grid.png" alt="DaJuZi animation states grid" width="540" />
</p>

---

## Quick install

1. Open **[Releases → latest](https://github.com/tong666-bit/DaJuZi/releases/latest)**
2. Download **`DaJuZi-Setup-0.1.0.exe`**
3. Run it (current user only — **no administrator required**)
4. If **Windows SmartScreen** appears:  
   **More info** → **Run anyway**  
   *(The build is unsigned. That warning is expected for a new open-source app.)*
5. Launch from the **DaJuZi** desktop shortcut

Uninstall anytime from **Settings → Apps**.  
Program files and shortcuts are removed; your settings/logs under `%LOCALAPPDATA%\DaJuZi` are kept.

---

## Controls

| Action | Result |
|--------|--------|
| Hold left button & drag | Pick up DaJuZi |
| Release | Soft landing above the taskbar |
| Slow mouse motion on the cat (~1s) | Pet → happier mood |
| Right-click | Pause / resume, reset position, toggle **Start with Windows**, exit |

---

## Build from source (developers)

**Requirements:** Windows 10/11 x64 · Python 3.12+ · PowerShell 5.1+

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\install.ps1
.\run.ps1
```

### Build the installer

```powershell
.\build-installer.ps1
.\verify-installer.ps1 -InstallerPath .\dist\installer\DaJuZi-Setup-0.1.0.exe
```

Output: `dist/installer/DaJuZi-Setup-0.1.0.exe`

### Tests

```powershell
$env:QT_QPA_PLATFORM = "offscreen"
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m dajuzhi --smoke-test
```

### Regenerate README preview images

```powershell
.\.venv\Scripts\python.exe .\tools\make_preview_images.py
```

---

## Project layout

```text
assets/frames   # Runtime animation frames (transparent PNG)
assets/source   # Sprite sheets & generation prompts
src/dajuzhi     # State machine, physics, interactions, PyQt5 window
packaging/      # PyInstaller + Inno Setup
docs/images     # README previews
tests/          # pytest suite
```

**Stack:** Python 3.12 · PyQt5 · Pillow · PyInstaller · Inno Setup

---

## Contributing & feedback

Ideas, bug reports, and animation feedback are very welcome:

- [Open an issue](https://github.com/tong666-bit/DaJuZi/issues)
- Pull requests for polish, packaging, or i18n are appreciated

Useful reports: SmartScreen / antivirus false positives, multi-monitor quirks, animation timing.

---

## License

[MIT](LICENSE) — free to use, modify, and share.

---

## 中文

**大橘子** 是一个 Windows 桌面猫咪：透明背景、无边框、始终置顶，不占任务栏。会在任务栏上方走动、坐下、睡觉、伸懒腰，注意鼠标并偶尔扑过去。

### 安装

1. 打开 [Releases](https://github.com/tong666-bit/DaJuZi/releases/latest)
2. 下载 **`DaJuZi-Setup-0.1.0.exe`**
3. 双击安装（**不需要管理员、不需要 Python**）
4. SmartScreen 提示时：**更多信息 → 仍要运行**（未代码签名，正常）
5. 用桌面快捷方式启动

### 操作

| 操作 | 效果 |
|------|------|
| 按住左键拖动 | 拎起大橘子 |
| 松开 | 落回任务栏上方 |
| 在猫身上缓慢移动约 1 秒 | 抚摸（心情↑） |
| 右键 | 暂停 / 重置 / 开机自启 / 退出 |

### 从源码运行

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\install.ps1
.\run.ps1
```

宣传文案（发帖可直接复制）：[docs/PROMO.md](docs/PROMO.md)

---

<p align="center">
  <b>If this little orange cat made your desktop warmer — please star the repo.</b><br/>
  <a href="https://github.com/tong666-bit/DaJuZi">⭐ github.com/tong666-bit/DaJuZi</a>
</p>
