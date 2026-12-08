<#
.SYNOPSIS
  YamRail Blind Quarantine Daemon — Manual Pilot Launcher (v0.3.4)
  Starts the 4-box watch daemon manually in the current terminal (no auto-startup registration).
#>
[CmdletBinding()]
param(
    [string]$RootDir = (Join-Path $env:USERPROFILE "BanDog_Pilot"),
    [string]$PythonExe = "python",
    [double]$IdleSec = 180,
    [double]$MaxCpu = 35.0,
    [string]$QuietHours = "20:00-07:00",
    [double]$PollSec = 2.0
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$WorkspaceDir = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$env:PYTHONPATH = Join-Path $WorkspaceDir "src"

Write-Host "[YamRail Pilot] Starting Blind Quarantine Daemon (Ctrl+C for graceful shutdown)..."
& $PythonExe -B -m yr_quarantine.daemon `
    --root $RootDir `
    --mode watch `
    --idle-sec $IdleSec `
    --max-cpu $MaxCpu `
    --quiet-hours $QuietHours `
    --poll-sec $PollSec
