#Requires -Version 5.1
param(
    [Parameter(Mandatory = $true)]
    [string]$InstallerPath,

    [switch]$LeaveInstalled
)

$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

if ([System.Environment]::OSVersion.Platform -ne [System.PlatformID]::Win32NT) {
    throw "Installer verification requires Windows."
}

$ProjectRoot = (Resolve-Path -LiteralPath (Split-Path -Parent $MyInvocation.MyCommand.Path)).Path
$InstallerResolved = (Resolve-Path -LiteralPath $InstallerPath).Path

function Write-Step([string]$Message) {
    Write-Host ""
    Write-Host "==> $Message" -ForegroundColor Cyan
}

function Assert-UnderProject([string]$Path) {
    $resolved = [System.IO.Path]::GetFullPath($Path)
    $root = [System.IO.Path]::GetFullPath($ProjectRoot).TrimEnd('\') + '\'
    if (-not $resolved.StartsWith($root, [System.StringComparison]::OrdinalIgnoreCase) -and
        -not ($resolved.TrimEnd('\').Equals($root.TrimEnd('\'), [System.StringComparison]::OrdinalIgnoreCase))) {
        throw "Installer path must be under the project directory: $resolved"
    }
    return $resolved
}

function Get-ShortcutTarget([string]$LnkPath) {
    if (-not (Test-Path -LiteralPath $LnkPath -PathType Leaf)) {
        throw "Shortcut missing: $LnkPath"
    }
    $shell = New-Object -ComObject WScript.Shell
    try {
        $shortcut = $shell.CreateShortcut($LnkPath)
        return $shortcut.TargetPath
    }
    finally {
        [System.Runtime.InteropServices.Marshal]::ReleaseComObject($shell) | Out-Null
    }
}

function Stop-MyLittleCatProcesses {
    $installDir = Join-Path $env:LOCALAPPDATA "Programs\MyLittleCat"
    $projectNorm = $ProjectRoot.TrimEnd('\')
    $installNorm = $installDir.TrimEnd('\')

    Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
        Where-Object { $_.Name -match '^(MyLittleCat|pythonw?)\.exe$' } |
        ForEach-Object {
            $cmd = $_.CommandLine
            if ([string]::IsNullOrWhiteSpace($cmd)) {
                return
            }
            $matchesTarget =
                ($cmd -like "*$installNorm*") -or
                ($cmd -like "*$projectNorm*") -or
                ($cmd -match 'MyLittleCat\.exe')
            if ($matchesTarget) {
                Write-Host "Stopping PID $($_.ProcessId): $($_.Name)"
                Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
            }
        }
    Start-Sleep -Seconds 1
}

function Get-RunValue {
    $path = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run"
    try {
        return (Get-ItemProperty -LiteralPath $path -Name "MyLittleCat" -ErrorAction Stop).MyLittleCat
    }
    catch {
        return $null
    }
}

function Test-TopLevelVisibleWindow([int]$ProcessId) {
    $code = @"
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Text;

public static class WindowProbe {
    public delegate bool EnumProc(IntPtr hWnd, IntPtr lParam);

    [DllImport("user32.dll")]
    public static extern bool EnumWindows(EnumProc lpEnumFunc, IntPtr lParam);

    [DllImport("user32.dll")]
    public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint lpdwProcessId);

    [DllImport("user32.dll")]
    public static extern bool IsWindowVisible(IntPtr hWnd);

    [DllImport("user32.dll")]
    public static extern bool GetWindowRect(IntPtr hWnd, out RECT lpRect);

    [DllImport("user32.dll")]
    public static extern bool IsHungAppWindow(IntPtr hWnd);

    [StructLayout(LayoutKind.Sequential)]
    public struct RECT {
        public int Left;
        public int Top;
        public int Right;
        public int Bottom;
    }

    public static int CountVisibleResponsive(int pid) {
        int count = 0;
        EnumWindows((hWnd, lParam) => {
            uint windowPid;
            GetWindowThreadProcessId(hWnd, out windowPid);
            if ((int)windowPid != pid) return true;
            if (!IsWindowVisible(hWnd)) return true;
            RECT rect;
            if (!GetWindowRect(hWnd, out rect)) return true;
            int width = rect.Right - rect.Left;
            int height = rect.Bottom - rect.Top;
            if (width <= 0 || height <= 0) return true;
            if (IsHungAppWindow(hWnd)) return true;
            count++;
            return true;
        }, IntPtr.Zero);
        return count;
    }
}
"@
    if (-not ("WindowProbe" -as [type])) {
        Add-Type -TypeDefinition $code -Language CSharp
    }
    return [WindowProbe]::CountVisibleResponsive($ProcessId)
}

Assert-UnderProject $InstallerResolved | Out-Null
if (-not (Test-Path -LiteralPath $InstallerResolved -PathType Leaf)) {
    throw "Installer not found: $InstallerResolved"
}

$InstallDir = Join-Path $env:LOCALAPPDATA "Programs\MyLittleCat"
$InstalledExe = Join-Path $InstallDir "MyLittleCat.exe"
$DesktopLnk = Join-Path ([Environment]::GetFolderPath("Desktop")) "MyLittleCat.lnk"
$StartMenuLnk = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\MyLittleCat\MyLittleCat.lnk"
$UserDataDir = Join-Path $env:LOCALAPPDATA "MyLittleCat"
$QuotedExe = '"{0}"' -f $InstalledExe

Write-Step "Stop existing MyLittleCat processes owned by this install/source"
Stop-MyLittleCatProcesses

Write-Step "Silent per-user install"
$installArgs = @("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/SP-")
$install = Start-Process -FilePath $InstallerResolved -ArgumentList $installArgs -Wait -PassThru
if ($install.ExitCode -ne 0) {
    throw "Installer failed with exit code $($install.ExitCode)"
}

if (-not (Test-Path -LiteralPath $InstalledExe -PathType Leaf)) {
    throw "Installed executable missing: $InstalledExe"
}
Write-Host "Installed EXE OK: $InstalledExe"

Write-Step "Verify shortcuts"
$desktopTarget = Get-ShortcutTarget $DesktopLnk
$startTarget = Get-ShortcutTarget $StartMenuLnk
if ($desktopTarget -ne $InstalledExe) {
    throw "Desktop shortcut target mismatch: $desktopTarget"
}
if ($startTarget -ne $InstalledExe) {
    throw "Start menu shortcut target mismatch: $startTarget"
}
Write-Host "Shortcuts OK"

Write-Step "Verify HKCU Run startup value"
$runValue = Get-RunValue
if ($null -ne $runValue) {
    throw "Startup must be disabled by default, got: $runValue"
}
Write-Host "Startup registry OK: $runValue"

Write-Step "Assert installed file set excludes development material"
$installPrefix = $InstallDir.TrimEnd('\') + '\'
$forbidden = Get-ChildItem -LiteralPath $InstallDir -Recurse -File -ErrorAction SilentlyContinue |
    Where-Object {
        if ($_.Name -match '^(dajuzhi\.log|settings\.json)$') {
            return $true
        }
        $rel = $_.FullName
        if ($rel.StartsWith($installPrefix, [System.StringComparison]::OrdinalIgnoreCase)) {
            $rel = $rel.Substring($installPrefix.Length)
        }
        return (
            $rel -match '^(tests|qa|docs|data|\.media-jobs)(\\|$)' -or
            $rel -match '(^|\\)assets\\source(\\|$)' -or
            $rel -match '(^|\\)_internal\\assets\\source(\\|$)' -or
            $rel -match '(^|\\)_internal\\(tests|qa|docs|\.media-jobs)(\\|$)'
        )
    }
if ($forbidden) {
    throw "Forbidden installed files: $($forbidden.FullName -join ', ')"
}
Write-Host "Installed file-set OK"

Write-Step "Installed smoke test"
$smoke = Start-Process -FilePath $InstalledExe -ArgumentList "--smoke-test" -Wait -PassThru -NoNewWindow
if ($smoke.ExitCode -ne 0) {
    throw "Installed smoke test failed: $($smoke.ExitCode)"
}
Write-Host "Installed smoke test OK"

Write-Step "Launch live window probe"
$proc = Start-Process -FilePath $InstalledExe -PassThru
$deadline = (Get-Date).AddSeconds(20)
$windowCount = 0
$targetPid = $proc.Id
while ((Get-Date) -lt $deadline) {
    Start-Sleep -Milliseconds 500
    if ($proc.HasExited) {
        throw "Installed MyLittleCat exited early with code $($proc.ExitCode)"
    }
    $windowCount = Test-TopLevelVisibleWindow -ProcessId $targetPid
    if ($windowCount -ge 1) {
        break
    }
    # Follow a child process if the launcher re-spawned (rare for onedir).
    $children = Get-CimInstance Win32_Process -Filter "ParentProcessId = $targetPid" -ErrorAction SilentlyContinue
    foreach ($child in $children) {
        $childCount = Test-TopLevelVisibleWindow -ProcessId $child.ProcessId
        if ($childCount -ge 1) {
            $windowCount = $childCount
            $targetPid = $child.ProcessId
            break
        }
    }
    if ($windowCount -ge 1) {
        break
    }
}
if ($windowCount -lt 1) {
    Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue
    throw "No visible responsive MyLittleCat window found within timeout."
}
Write-Host "Visible window OK (pid=$targetPid, windows=$windowCount)"

if (-not $LeaveInstalled) {
    Write-Step "Silent uninstall"
    Stop-MyLittleCatProcesses
    $unins = Get-ChildItem -LiteralPath $InstallDir -Filter "unins*.exe" -ErrorAction SilentlyContinue |
        Select-Object -First 1
    if ($null -eq $unins) {
        throw "Uninstaller not found under $InstallDir"
    }
    $uninstall = Start-Process -FilePath $unins.FullName -ArgumentList @("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART") -Wait -PassThru
    if ($uninstall.ExitCode -ne 0) {
        throw "Uninstaller failed with exit code $($uninstall.ExitCode)"
    }
    Start-Sleep -Seconds 1

    if (Test-Path -LiteralPath $InstalledExe) {
        throw "Program files remain after uninstall: $InstalledExe"
    }
    if (Test-Path -LiteralPath $DesktopLnk) {
        throw "Desktop shortcut remains after uninstall"
    }
    if (Test-Path -LiteralPath $StartMenuLnk) {
        throw "Start menu shortcut remains after uninstall"
    }
    $runAfter = Get-RunValue
    if ($null -ne $runAfter) {
        throw "Run value remains after uninstall: $runAfter"
    }
    # User data directory may or may not exist; it must not be deleted by us if present.
    Write-Host "Uninstall cleanup OK (user data dir preserved if present: $UserDataDir)"
}
else {
    Write-Host "LeaveInstalled set: pet remains running (pid=$targetPid)"
}

Write-Host ""
Write-Host "Installer verification passed." -ForegroundColor Green
