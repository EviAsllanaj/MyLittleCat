#Requires -Version 5.1
$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

if ([System.Environment]::OSVersion.Platform -ne [System.PlatformID]::Win32NT) {
    throw "MyLittleCat installer builds require Windows."
}

$ProjectRoot = (Resolve-Path -LiteralPath (Split-Path -Parent $MyInvocation.MyCommand.Path)).Path
Set-Location -LiteralPath $ProjectRoot

# UTF-8 for native tools that may emit non-ASCII paths/messages.
try {
    [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
    $OutputEncoding = [Console]::OutputEncoding
}
catch {
    # Best-effort only.
}

$VenvPython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
$InstallerName = "MyLittleCat-Setup-0.1.0.exe"
$ShaName = "$InstallerName.sha256"
$IconSource = Join-Path $ProjectRoot "assets\frames\idle_sit\idle_sit_01.png"
$IconOutput = Join-Path $ProjectRoot "packaging\dajuzhi.ico"
$SpecPath = Join-Path $ProjectRoot "packaging\dajuzhi.spec"
$IssPath = Join-Path $ProjectRoot "packaging\dajuzhi.iss"
$PyInstallerWork = Join-Path $ProjectRoot "build\pyinstaller"
$DistApp = Join-Path $ProjectRoot "dist\MyLittleCat"
$DistInstaller = Join-Path $ProjectRoot "dist\installer"
$InstallerPath = Join-Path $DistInstaller $InstallerName
$ShaPath = Join-Path $DistInstaller $ShaName

function Write-Step([string]$Message) {
    Write-Host ""
    Write-Host "==> $Message" -ForegroundColor Cyan
}

function Invoke-Checked {
    param(
        [Parameter(Mandatory = $true)]
        [scriptblock]$ScriptBlock,
        [string]$FailureMessage = "Command failed."
    )
    & $ScriptBlock
    if ($null -ne $LASTEXITCODE -and $LASTEXITCODE -ne 0) {
        throw "$FailureMessage (exit code $LASTEXITCODE)"
    }
}

function Assert-UnderProject([string]$Path) {
    $resolved = [System.IO.Path]::GetFullPath($Path)
    $root = [System.IO.Path]::GetFullPath($ProjectRoot).TrimEnd('\') + '\'
    if (-not $resolved.StartsWith($root, [System.StringComparison]::OrdinalIgnoreCase) -and
        -not ($resolved.TrimEnd('\').Equals($root.TrimEnd('\'), [System.StringComparison]::OrdinalIgnoreCase))) {
        throw "Refusing to touch path outside project: $resolved"
    }
    return $resolved
}

function Remove-ProjectDirectory([string]$Path) {
    $resolved = Assert-UnderProject $Path
    if (Test-Path -LiteralPath $resolved) {
        Remove-Item -LiteralPath $resolved -Recurse -Force
    }
}

function Find-Iscc {
    $fromPath = Get-Command -Name "ISCC.exe" -CommandType Application -ErrorAction SilentlyContinue |
        Select-Object -First 1
    if ($null -ne $fromPath) {
        return $fromPath.Source
    }

    $candidates = @(
        (Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 6\ISCC.exe"),
        "C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
        "C:\Program Files\Inno Setup 6\ISCC.exe"
    )
    foreach ($candidate in $candidates) {
        if (Test-Path -LiteralPath $candidate -PathType Leaf) {
            return $candidate
        }
    }
    return $null
}

function Install-IsccFromGitHub {
    $dest = Join-Path $env:TEMP "innosetup-6-setup-dajuzhi.exe"
    $urls = @(
        "https://github.com/jrsoftware/issrc/releases/download/is-6_4_3/innosetup-6.4.3.exe",
        "https://jrsoftware.org/download.php/is.exe"
    )
    $downloaded = $false
    foreach ($url in $urls) {
        try {
            Write-Host "Downloading Inno Setup from $url"
            Invoke-WebRequest -Uri $url -OutFile $dest -UseBasicParsing -MaximumRedirection 5
            if ((Get-Item -LiteralPath $dest).Length -gt 1MB) {
                $downloaded = $true
                break
            }
        }
        catch {
            Write-Host "Download failed: $_"
        }
    }
    if (-not $downloaded) {
        throw "Could not download Inno Setup 6 installer."
    }
    $proc = Start-Process -FilePath $dest -ArgumentList @(
        "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/SP-", "/CURRENTUSER"
    ) -Wait -PassThru
    if ($null -ne $proc.ExitCode -and $proc.ExitCode -ne 0) {
        throw "Inno Setup installer failed with exit code $($proc.ExitCode)"
    }
}

function Ensure-Iscc {
    $iscc = Find-Iscc
    if ($null -ne $iscc) {
        return $iscc
    }

    Write-Step "Inno Setup not found; trying winget (user scope)"
    $winget = Get-Command -Name "winget" -CommandType Application -ErrorAction SilentlyContinue |
        Select-Object -First 1
    if ($null -ne $winget) {
        try {
            & $winget.Source install --id JRSoftware.InnoSetup --exact --scope user --silent `
                --accept-package-agreements --accept-source-agreements
        }
        catch {
            Write-Host "winget install raised: $_"
        }
        $iscc = Find-Iscc
        if ($null -ne $iscc) {
            return $iscc
        }
        Write-Host "winget did not provide ISCC.exe; falling back to direct download."
    }
    else {
        Write-Host "winget unavailable; falling back to direct download."
    }

    Install-IsccFromGitHub
    $iscc = Find-Iscc
    if ($null -eq $iscc) {
        throw "ISCC.exe still not found after install. Install Inno Setup 6 manually, then re-run."
    }
    return $iscc
}

function Assert-RequiredProjectFiles {
    $required = @(
        $VenvPython,
        $SpecPath,
        $IssPath,
        $IconSource,
        (Join-Path $ProjectRoot "assets\manifest.json"),
        (Join-Path $ProjectRoot "packaging\launcher.py"),
        (Join-Path $ProjectRoot "tools\create_app_icon.py")
    )
    foreach ($path in $required) {
        if (-not (Test-Path -LiteralPath $path)) {
            throw "Required project file missing: $path"
        }
    }
    if (-not (Test-Path -LiteralPath (Join-Path $ProjectRoot "assets\frames") -PathType Container)) {
        throw "Runtime frames directory missing."
    }
}

Write-Step "Preflight checks"
Assert-RequiredProjectFiles

Write-Step "Full test suite"
$env:QT_QPA_PLATFORM = "offscreen"
Invoke-Checked -FailureMessage "pytest failed" -ScriptBlock {
    & $VenvPython -m pytest -q
}

Write-Step "compileall"
Invoke-Checked -FailureMessage "compileall failed" -ScriptBlock {
    & $VenvPython -m compileall -q src tools packaging
}

Write-Step "Create application icon"
Invoke-Checked -FailureMessage "icon creation failed" -ScriptBlock {
    & $VenvPython (Join-Path $ProjectRoot "tools\create_app_icon.py") `
        --source $IconSource `
        --output $IconOutput
}
if (-not (Test-Path -LiteralPath $IconOutput -PathType Leaf)) {
    throw "Icon was not written: $IconOutput"
}

Write-Step "Ensure PyInstaller in venv"
Invoke-Checked -FailureMessage "PyInstaller install failed" -ScriptBlock {
    & $VenvPython -m pip install "pyinstaller>=6.12,<7"
}

Write-Step "Locate Inno Setup compiler"
$Iscc = Ensure-Iscc
Write-Host "Using ISCC: $Iscc"

Write-Step "Clean previous build outputs"
Remove-ProjectDirectory $PyInstallerWork
Remove-ProjectDirectory $DistApp
Remove-ProjectDirectory $DistInstaller
New-Item -ItemType Directory -Path $PyInstallerWork -Force | Out-Null
New-Item -ItemType Directory -Path $DistInstaller -Force | Out-Null

Write-Step "PyInstaller onedir build"
Invoke-Checked -FailureMessage "PyInstaller failed" -ScriptBlock {
    & $VenvPython -m PyInstaller --clean --noconfirm `
        --workpath $PyInstallerWork `
        --distpath (Join-Path $ProjectRoot "dist") `
        $SpecPath
}

$FrozenExe = Join-Path $DistApp "MyLittleCat.exe"
if (-not (Test-Path -LiteralPath $FrozenExe -PathType Leaf)) {
    throw "Frozen executable missing: $FrozenExe"
}

Write-Step "Frozen smoke test"
$smoke = Start-Process -FilePath $FrozenExe -ArgumentList "--smoke-test" -Wait -PassThru -NoNewWindow
if ($smoke.ExitCode -ne 0) {
    throw "Frozen smoke test failed: $($smoke.ExitCode)"
}
Write-Host "Frozen smoke test OK"

Write-Step "Audit packaged file set"
$Manifest = Join-Path $DistApp "_internal\assets\manifest.json"
if (-not (Test-Path -LiteralPath $Manifest -PathType Leaf)) {
    # Some PyInstaller layouts place datas next to the exe.
    $AltManifest = Join-Path $DistApp "assets\manifest.json"
    if (Test-Path -LiteralPath $AltManifest -PathType Leaf) {
        $Manifest = $AltManifest
    }
    else {
        throw "Packaged manifest.json missing under dist\MyLittleCat"
    }
}
Write-Host "Found packaged manifest: $Manifest"

$distPrefix = $DistApp.TrimEnd('\') + '\'
$forbidden = Get-ChildItem -LiteralPath $DistApp -Recurse -File -ErrorAction SilentlyContinue |
    Where-Object {
        $rel = $_.FullName
        if ($rel.StartsWith($distPrefix, [System.StringComparison]::OrdinalIgnoreCase)) {
            $rel = $rel.Substring($distPrefix.Length)
        }
        # Only reject project development material, not third-party paths that
        # happen to contain a "source" or "data" directory name (e.g. Qt QML).
        return (
            $rel -match '^(tests|qa|docs|data|\.media-jobs)(\\|$)' -or
            $rel -match '(^|\\)assets\\source(\\|$)' -or
            $rel -match '(^|\\)_internal\\assets\\source(\\|$)' -or
            $rel -match '(^|\\)_internal\\(tests|qa|docs|\.media-jobs)(\\|$)'
        )
    }
if ($forbidden) {
    throw "Forbidden packaged files: $($forbidden.FullName -join ', ')"
}
Write-Host "Package file-set audit OK"

Write-Step "Compile Inno Setup installer"
Invoke-Checked -FailureMessage "ISCC failed" -ScriptBlock {
    & $Iscc $IssPath
}
if (-not (Test-Path -LiteralPath $InstallerPath -PathType Leaf)) {
    throw "Installer missing after compile: $InstallerPath"
}

Write-Step "Write SHA-256 sidecar"
$hash = (Get-FileHash -LiteralPath $InstallerPath -Algorithm SHA256).Hash.ToLowerInvariant()
$shaLine = "{0}  {1}" -f $hash, $InstallerName
Set-Content -LiteralPath $ShaPath -Value $shaLine -Encoding ascii -NoNewline
# Ensure trailing newline for common checksum tools.
Add-Content -LiteralPath $ShaPath -Value "" -Encoding ascii

$size = (Get-Item -LiteralPath $InstallerPath).Length
Write-Host ""
Write-Host "Build complete." -ForegroundColor Green
Write-Host "Installer: $InstallerPath"
Write-Host "Size:      $size bytes"
Write-Host "SHA-256:   $hash"
Write-Host "Checksum:  $ShaPath"
