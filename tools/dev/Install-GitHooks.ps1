<#
.SYNOPSIS
    Configure Git to use the repository-managed hooks under tools/dev/git-hooks.
.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\tools\dev\Install-GitHooks.ps1
#>
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
Push-Location $RepoRoot
try {
    git config core.hooksPath tools/dev/git-hooks
    $Configured = git config --get core.hooksPath
    Write-Host "Git core.hooksPath set to: $Configured" -ForegroundColor Green
}
finally {
    Pop-Location
}
