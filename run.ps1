$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$Python = Join-Path $ProjectRoot ".venv\Scripts\pythonw.exe"

if (-not (Test-Path -LiteralPath $Python)) {
    throw "DaJuZi is not installed. Run install.ps1 first."
}

Start-Process -FilePath $Python -ArgumentList @("-m", "dajuzhi") -WorkingDirectory $ProjectRoot
