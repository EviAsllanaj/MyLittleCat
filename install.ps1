$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

if ([System.Environment]::OSVersion.Platform -ne [System.PlatformID]::Win32NT) {
    throw "DaJuZi requires Windows."
}

$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$VenvRoot = Join-Path $ProjectRoot ".venv"
$Python = Join-Path $VenvRoot "Scripts\python.exe"
$Requirements = Join-Path $ProjectRoot "requirements-lock.txt"

function Find-CompatiblePython {
    $Candidates = @(
        @{ Name = "py"; Arguments = @("-3.12") },
        @{ Name = "py"; Arguments = @() },
        @{ Name = "python"; Arguments = @() }
    )

    foreach ($Candidate in $Candidates) {
        $Command = Get-Command -Name $Candidate.Name -CommandType Application -ErrorAction SilentlyContinue |
            Select-Object -First 1
        if ($null -eq $Command) {
            continue
        }

        try {
            & $Command.Source @($Candidate.Arguments) -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 12) else 1)"
            if ($LASTEXITCODE -eq 0) {
                return @{
                    Command = $Command.Source
                    Arguments = $Candidate.Arguments
                }
            }
        }
        catch {
            continue
        }
    }

    throw "Python 3.12 or newer was not found. Install 64-bit Python for Windows, then enable the py launcher or add python.exe to PATH."
}

function Invoke-CheckedCommand {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Command,

        [Parameter(Mandatory = $true)]
        [string[]]$Arguments
    )

    & $Command @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "Command failed with exit code ${LASTEXITCODE}: $Command $($Arguments -join ' ')"
    }
}

if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) {
    $Launcher = Find-CompatiblePython
    $VenvArguments = @($Launcher.Arguments) + @("-m", "venv", $VenvRoot)
    Invoke-CheckedCommand -Command $Launcher.Command -Arguments $VenvArguments
}

Invoke-CheckedCommand -Command $Python -Arguments @(
    "-c",
    "import sys; raise SystemExit(0 if sys.version_info >= (3, 12) else 1)"
)

# Install the fully pinned third-party environment before the local package.
Invoke-CheckedCommand -Command $Python -Arguments @(
    "-m", "pip", "install",
    "--requirement", $Requirements
)

# Dependencies are already supplied by requirements-lock.txt.
Invoke-CheckedCommand -Command $Python -Arguments @(
    "-m", "pip", "install",
    "--no-deps",
    "--editable", $ProjectRoot
)

Write-Host "DaJuZi installed. Start it with .\run.ps1"
