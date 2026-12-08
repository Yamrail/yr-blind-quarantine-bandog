<#
.SYNOPSIS
  YamRail Blind Quarantine Daemon v0.3.4 — User-Level Background Task Installer / Uninstaller
  (For manual human execution ONLY. Never executed automatically by agents.)

.DESCRIPTION
  Registers or removes a user-scoped Windows Scheduled Task (AtLogOn, lowest privilege,
  no elevation required) that runs `python -B -m yr_quarantine.daemon --mode watch`
  with idle-aware Stage 2 scheduling and IDLE_PRIORITY_CLASS.

.EXAMPLE
  # Register user background daemon:
  .\scripts\install_user_background_task.ps1 -Action Install -RootDir "C:\YamRail\QuarantineBoxes" -QuietHours "20:00-07:00"

  # Remove user background daemon:
  .\scripts\install_user_background_task.ps1 -Action Uninstall
#>

[CmdletBinding()]
param(
    [ValidateSet("Install", "Uninstall", "Status")]
    [string]$Action = "Status",

    [string]$TaskName = "YamRail_BlindQuarantine_Daemon_User",

    [string]$RootDir = "$env:LOCALAPPDATA\YamRail\QuarantineBoxes",

    [string]$PythonExe = "python.exe",

    [double]$IdleSec = 180,

    [double]$MaxCpu = 35.0,

    [string]$QuietHours = "20:00-07:00",

    [double]$PollSec = 2.0,

    [switch]$EnableStage2
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$WorkspaceDir = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$SrcDir = Join-Path $WorkspaceDir "src"

if ($Action -eq "Status") {
    $task = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    if ($null -eq $task) {
        Write-Output "Task '$TaskName' is NOT installed."
    } else {
        Write-Output "Task '$TaskName' State=$($task.State)"
    }
    exit 0
}

if ($Action -eq "Uninstall") {
    $existing = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    if ($null -ne $existing) {
        Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
        Write-Output "Removed user task '$TaskName'."
    } else {
        Write-Output "Task '$TaskName' was not registered."
    }
    exit 0
}

if ($Action -eq "Install") {
    $argsList = @(
        "-B",
        "-m", "yr_quarantine.daemon",
        "--root", "`"$RootDir`"",
        "--mode", "watch",
        "--idle-sec", "$IdleSec",
        "--max-cpu", "$MaxCpu",
        "--poll-sec", "$PollSec"
    )
    if (-not [string]::IsNullOrWhiteSpace($QuietHours)) {
        $argsList += @("--quiet-hours", "`"$QuietHours`"")
    }
    if ($EnableStage2) {
        $argsList += @("--enable-stage2")
    }
    $argString = $argsList -join " "

    # Wrap in PowerShell to set PYTHONPATH cleanly without modifying global user env
    $psCmd = "`$env:PYTHONPATH='$SrcDir'; & '$PythonExe' $argString"
    $taskAction = New-ScheduledTaskAction `
        -Execute "powershell.exe" `
        -Argument "-NoProfile -WindowStyle Hidden -Command `"$psCmd`"" `
        -WorkingDirectory $WorkspaceDir

    $trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
    $principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited
    $settings = New-ScheduledTaskSettingsSet `
        -AllowStartIfOnBatteries `
        -DontStopIfGoingOnBatteries `
        -StartWhenAvailable `
        -MultipleInstances IgnoreNew `
        -RestartCount 3 `
        -RestartInterval (New-TimeSpan -Minutes 1) `
        -ExecutionTimeLimit (New-TimeSpan -Days 0)

    $desc = if ($EnableStage2) {
        "YamRail Blind Quarantine Daemon v0.3.4 (Stage 1 + idle-aware Stage 2 opt-in)"
    } else {
        "YamRail Blind Quarantine Daemon v0.3.4 (Stage 1 deterministic fail-closed default)"
    }
    Register-ScheduledTask `
        -TaskName $TaskName `
        -Action $taskAction `
        -Trigger $trigger `
        -Principal $principal `
        -Settings $settings `
        -Description $desc `
        -Force | Out-Null

    Write-Output "Installed user-level task '$TaskName' (RunLevel=Limited, RootDir=$RootDir)."
}
