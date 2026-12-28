<#
.SYNOPSIS
    End-to-end verification for the packaged PyInstaller bundle and Inno Setup installer.
.DESCRIPTION
    Verifies required bundled assets, runs --demo and --check-config on the windowless
    executable, confirms the real WebView2 GUI window launches cleanly under an isolated
    APPDATA directory, runs a silent Inno Setup install, verifies the installed app
    launches its GUI window, and runs a clean silent uninstall.
#>

[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$BundleExe,

    [Parameter(Mandatory = $true)]
    [string]$InstallerExe
)

$ErrorActionPreference = "Stop"

function Assert-FileExists {
    param([string]$Path, [string]$Label)
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) {
        throw "Missing required file ($Label): $Path"
    }
    Write-Host "[PASS] Exists: $Label"
}

function Invoke-GuiExeExitCheck {
    param([string]$ExePath, [string]$Arguments, [string]$Label)
    $proc = Start-Process -FilePath $ExePath -ArgumentList $Arguments -Wait -PassThru
    if ($proc.ExitCode -ne 0) {
        throw "$Label failed with exit code $($proc.ExitCode)."
    }
    Write-Host "[PASS] $Label exited 0"
}

function Assert-GuiWindowLaunches {
    param([string]$ExePath, [string]$Label, [int]$TimeoutSeconds = 25)
    $tempAppData = Join-Path ([System.IO.Path]::GetTempPath()) ("clipboard_ai_appdata_" + [guid]::NewGuid().ToString("N"))
    New-Item -ItemType Directory -Path $tempAppData -Force | Out-Null
    $prevAppData = $env:APPDATA
    $proc = $null
    try {
        $env:APPDATA = $tempAppData
        $proc = Start-Process -FilePath $ExePath -PassThru
        $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
        $windowFound = $false
        while ((Get-Date) -lt $deadline) {
            Start-Sleep -Milliseconds 400
            $proc.Refresh()
            if ($proc.HasExited) {
                throw "$Label exited prematurely with code $($proc.ExitCode) before showing its GUI window."
            }
            if ($proc.MainWindowHandle -ne [IntPtr]::Zero -and $proc.MainWindowTitle -like "*Clipboard AI Assistant*") {
                $windowFound = $true
                break
            }
        }
        if (-not $windowFound) {
            throw "$Label stayed running but did not show a 'Clipboard AI Assistant' window within ${TimeoutSeconds}s (HWND=$($proc.MainWindowHandle), Title='$($proc.MainWindowTitle)')."
        }
        Write-Host "[PASS] $Label launched GUI window (HWND=$($proc.MainWindowHandle), Title='$($proc.MainWindowTitle)')"
    }
    finally {
        $env:APPDATA = $prevAppData
        if ($null -ne $proc) {
            try {
                $proc.Refresh()
                if (-not $proc.HasExited) {
                    Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue
                    $proc.WaitForExit(5000) | Out-Null
                }
            }
            catch {
                # Process already exited.
            }
        }
        Remove-Item -LiteralPath $tempAppData -Recurse -Force -ErrorAction SilentlyContinue
    }
}

$resolvedBundleExe = (Resolve-Path -LiteralPath $BundleExe).Path
$resolvedInstallerExe = (Resolve-Path -LiteralPath $InstallerExe).Path
$bundleDir = Split-Path -Parent $resolvedBundleExe

Write-Host "==> Verifying PyInstaller portable bundle..."
Assert-FileExists -Path $resolvedBundleExe -Label "Bundle EXE"
Assert-FileExists -Path (Join-Path $bundleDir "_internal\config\default_config.json") -Label "Bundled default_config.json"
Assert-FileExists -Path (Join-Path $bundleDir "_internal\clipboard_ai\ui\web\settings.html") -Label "Bundled settings.html"
Assert-FileExists -Path (Join-Path $bundleDir "_internal\clipboard_ai\ui\web\command_bar.html") -Label "Bundled command_bar.html"
Assert-FileExists -Path (Join-Path $bundleDir "_internal\clipboard_ai\ui\web\hud.html") -Label "Bundled hud.html"
Assert-FileExists -Path (Join-Path $bundleDir "_internal\clipboard_ai\ui\web\app_icon.ico") -Label "Bundled app_icon.ico"
Assert-FileExists -Path (Join-Path $bundleDir "_internal\webview\lib\Microsoft.Web.WebView2.WinForms.dll") -Label "WebView2 WinForms DLL"
Assert-FileExists -Path (Join-Path $bundleDir "_internal\pythonnet\runtime\Python.Runtime.dll") -Label "Python.Runtime.dll"

Invoke-GuiExeExitCheck -ExePath $resolvedBundleExe -Arguments "--demo" -Label "Bundle --demo"
Invoke-GuiExeExitCheck -ExePath $resolvedBundleExe -Arguments "--check-config" -Label "Bundle --check-config"
Assert-GuiWindowLaunches -ExePath $resolvedBundleExe -Label "Portable Bundle"

$installDir = Join-Path ([System.IO.Path]::GetTempPath()) ("clipboard_ai_install_" + [guid]::NewGuid().ToString("N"))
try {
    Write-Host "==> Verifying Inno Setup silent install..."
    Assert-FileExists -Path $resolvedInstallerExe -Label "Installer EXE"
    $installArgs = "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /DIR=`"$installDir`""
    $installProc = Start-Process -FilePath $resolvedInstallerExe -ArgumentList $installArgs -Wait -PassThru
    if ($installProc.ExitCode -ne 0) {
        throw "Silent install failed with exit code $($installProc.ExitCode)."
    }
    Write-Host "[PASS] Silent install exited 0"

    $installedExe = Join-Path $installDir "ClipboardAIAssistant.exe"
    $uninstallerExe = Join-Path $installDir "unins000.exe"
    Assert-FileExists -Path $installedExe -Label "Installed EXE"
    Assert-FileExists -Path (Join-Path $installDir "_internal\clipboard_ai\ui\web\settings.html") -Label "Installed settings.html"
    Assert-FileExists -Path $uninstallerExe -Label "Uninstaller EXE"

    Invoke-GuiExeExitCheck -ExePath $installedExe -Arguments "--demo" -Label "Installed --demo"
    Assert-GuiWindowLaunches -ExePath $installedExe -Label "Installed App"

    Write-Host "==> Verifying Inno Setup silent uninstall..."
    $uninstallProc = Start-Process -FilePath $uninstallerExe -ArgumentList "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART" -Wait -PassThru
    if ($uninstallProc.ExitCode -ne 0) {
        throw "Silent uninstall failed with exit code $($uninstallProc.ExitCode)."
    }
    if (Test-Path -LiteralPath $installedExe) {
        throw "Installed executable still exists after silent uninstall: $installedExe"
    }
    Write-Host "[PASS] Silent uninstall removed installed executable"
}
finally {
    Remove-Item -LiteralPath $installDir -Recurse -Force -ErrorAction SilentlyContinue
}

Write-Host "All packaged Windows bundle and installer E2E checks passed."
