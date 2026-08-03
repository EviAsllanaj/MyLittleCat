# 大橘子 DaJuZi

[![Release](https://img.shields.io/github/v/release/tong666-bit/DaJuZi)](https://github.com/tong666-bit/DaJuZi/releases/latest)
[![Downloads](https://img.shields.io/github/downloads/tong666-bit/DaJuZi/total)](https://github.com/tong666-bit/DaJuZi/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Platform](https://img.shields.io/badge/platform-Windows%2010%2F11-blue)](https://github.com/tong666-bit/DaJuZi/releases)

一个 **Windows 桌面猫咪** 宠物：透明背景、无边框、始终置顶，不占任务栏。

大橘子会在任务栏上方走动、坐下、睡觉、伸懒腰，注意鼠标并偶尔扑过去。

<p align="center">
  <a href="https://github.com/tong666-bit/DaJuZi/releases/latest">
    <img src="https://img.shields.io/badge/⬇%20Download%20Installer-DaJuZi--Setup--0.1.0.exe-brightgreen?style=for-the-badge" alt="Download installer" />
  </a>
</p>

## 一键安装（推荐）

1. 打开 [Releases](https://github.com/tong666-bit/DaJuZi/releases/latest)
2. 下载 **`DaJuZi-Setup-0.1.0.exe`**
3. 双击安装（**不需要管理员权限，不需要 Python**）
4. 若 Windows SmartScreen 提示「Windows 已保护你的电脑」：点 **更多信息** → **仍要运行**  
   （安装包目前未做代码签名，这是正常现象）
5. 桌面会出现 **DaJuZi** 快捷方式

### 操作

| 操作 | 效果 |
|------|------|
| 按住左键拖动 | 拎起大橘子 |
| 松开左键 | 落回任务栏上方，轻微反弹 |
| 在猫身上缓慢移动鼠标约 1 秒 | 抚摸（提高心情） |
| 右键菜单 | 暂停/继续、重置位置、**Start with Windows**、退出 |

卸载：Windows「已安装的应用」中卸载 DaJuZi。会移除程序与快捷方式，保留 `%LOCALAPPDATA%\DaJuZi` 中的设置与日志。

## Features

- Transparent always-on-top desktop pet (no taskbar button)
- 11 animation states / 58 frames (walk, run, sit, sleep, pounce, pet, …)
- Drag physics, petting, mood persistence
- Per-user installer, desktop shortcut, optional autostart
- Right-click **Start with Windows** toggle

## 从源码运行（开发）

### 前置条件

- Windows 10/11（64 位）
- Python 3.12+
- PowerShell 5.1+

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\install.ps1
.\run.ps1
```

### 构建安装包

```powershell
.\build-installer.ps1
.\verify-installer.ps1 -InstallerPath .\dist\installer\DaJuZi-Setup-0.1.0.exe
```

产物：`dist/installer/DaJuZi-Setup-0.1.0.exe`

### 测试

```powershell
$env:QT_QPA_PLATFORM = "offscreen"
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m dajuzhi --smoke-test
```

## 目录结构

```text
assets/frames   # 运行时动画帧（透明 PNG）
assets/source   # 精灵表与生成提示词
src/dajuzhi     # 状态机、物理、交互、PyQt5 窗口
packaging/      # PyInstaller / Inno Setup
tests/          # pytest
```

## License

[MIT](LICENSE)

---

如果大橘子让你开心，欢迎点个 ⭐ Star！
