# One-step install for Windows. In PowerShell, from this folder:
#   powershell -ExecutionPolicy Bypass -File install.ps1
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$py = $null
foreach ($c in @("py -3", "python", "python3")) {
  try {
    $parts = $c.Split(" ")
    & $parts[0] $parts[1..9] -c "import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)" 2>$null
    if ($LASTEXITCODE -eq 0) { $py = $parts; break }
  } catch {}
}
if (-not $py) {
  Write-Host "Python 3.9 or newer is needed. Install it from https://www.python.org/downloads/ (tick 'Add python.exe to PATH'), then run this again."
  exit 1
}
if (-not (Test-Path .venv)) { & $py[0] $py[1..9] -m venv .venv }
& .venv\Scripts\python.exe -m pip install --quiet --upgrade pip
& .venv\Scripts\python.exe -m pip install --quiet -r requirements.txt
Write-Host "Installed."
& .venv\Scripts\python.exe -m sidekick setup
