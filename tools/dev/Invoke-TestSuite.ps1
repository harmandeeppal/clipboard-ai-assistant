<#
.SYNOPSIS
    Run the full offline verification suite for Clipboard AI Assistant.
.DESCRIPTION
    Executes ruff lint, ruff format check, pytest, and the offline --demo mode
    using the project-local virtual environment (.venv).
.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\tools\dev\Invoke-TestSuite.ps1
#>
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$PythonExe = Join-Path $RepoRoot '.venv\Scripts\python.exe'
if (-not (Test-Path $PythonExe)) {
    throw "Project virtual environment not found at '$PythonExe'. Create it with: python -m venv .venv && .venv\Scripts\python.exe -m pip install -e '.[dev]'"
}

Push-Location $RepoRoot
try {
    Write-Host '==> Running ruff check...' -ForegroundColor Cyan
    & $PythonExe -m ruff check .
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    Write-Host '==> Running ruff format --check...' -ForegroundColor Cyan
    & $PythonExe -m ruff format --check .
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    Write-Host '==> Running mypy src...' -ForegroundColor Cyan
    & $PythonExe -m mypy src
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    Write-Host '==> Running pytest...' -ForegroundColor Cyan
    & $PythonExe -m pytest -v
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    Write-Host '==> Running offline demo...' -ForegroundColor Cyan
    & $PythonExe -m clipboard_ai --demo
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    Write-Host ''
    Write-Host 'NOT RUN: tools/dev/smoke_live_audio.py (requires physical microphone and rotated cloud credentials).' -ForegroundColor Yellow
    Write-Host 'All automated checks passed.' -ForegroundColor Green
}
finally {
    Pop-Location
}
