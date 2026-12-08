<#
.SYNOPSIS
  YamRail Blind Quarantine Daemon — Pilot Blind Status Check (v0.3.4)
#>
[CmdletBinding()]
param(
    [string]$RootDir = (Join-Path $env:USERPROFILE "BanDog_Pilot"),
    [string]$PythonExe = "python",
    [string]$QuietHours = "20:00-07:00"
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$WorkspaceDir = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$env:PYTHONPATH = Join-Path $WorkspaceDir "src"

& $PythonExe -B -m yr_quarantine.daemon `
    --root $RootDir `
    --status `
    --quiet-hours $QuietHours
