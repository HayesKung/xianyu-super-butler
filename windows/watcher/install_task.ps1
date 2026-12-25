# ASCII-only comments (Windows PowerShell 5.1 parses UTF-8 without BOM as local codepage).
# Installs the read-only Xianyu watcher scheduled task:
#   07:00-23:00 every 5 minutes, 23:00-07:00 every 30 minutes.
# Failures are written to data\watcher.log only; no popups.
param([switch]$Uninstall, [switch]$AutoLoop)

$ErrorActionPreference = 'Stop'
$taskName = 'XianyuWatcherReadOnly'
$data = Join-Path (Split-Path -Parent (Split-Path -Parent $PSScriptRoot)) 'data'
if (-not (Test-Path $data)) { New-Item -ItemType Directory -Path $data | Out-Null }
$log = Join-Path $data 'watcher.log'

function Write-Log([string]$msg) {
    ("{0} | install_task | {1}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $msg) | Out-File -FilePath $log -Append -Encoding utf8
}

if ($Uninstall) {
    try {
        Unregister-ScheduledTask -TaskName $taskName -Confirm:$false -ErrorAction Stop
        Write-Log "TASK_REMOVED $taskName"
    } catch {
        Write-Log "TASK_REMOVE_FAILED $($_.Exception.Message)"
    }
    exit 0
}

try {
    $script = Join-Path $PSScriptRoot 'watcher.ps1'
    # Use '-PythonArgs auto-loop' (without --) because powershell.exe -File drops '--auto-loop'.
    $extra = if ($AutoLoop) { ' -PythonArgs auto-loop' } else { '' }
    $action = New-ScheduledTaskAction -Execute 'powershell.exe' `
        -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$script`"$extra"

    # 1-minute day cadence closes the 5-minute unread window where a buyer message
    # and a human reply can both happen between two polls. Night stays 30 minutes.
    $day = New-ScheduledTaskTrigger -Daily -At '07:00'
    $day.Repetition = (New-ScheduledTaskTrigger -Once -At '07:00' `
        -RepetitionInterval (New-TimeSpan -Minutes 1) `
        -RepetitionDuration (New-TimeSpan -Hours 16)).Repetition

    $night = New-ScheduledTaskTrigger -Daily -At '23:00'
    $night.Repetition = (New-ScheduledTaskTrigger -Once -At '23:00' `
        -RepetitionInterval (New-TimeSpan -Minutes 30) `
        -RepetitionDuration (New-TimeSpan -Hours 8)).Repetition

    $minutes = if ($AutoLoop) { 10 } else { 5 }
    $settings = New-ScheduledTaskSettingsSet -Hidden `
        -MultipleInstances IgnoreNew `
        -StartWhenAvailable `
        -AllowStartIfOnBatteries `
        -DontStopIfGoingOnBatteries `
        -ExecutionTimeLimit (New-TimeSpan -Minutes $minutes)

    Register-ScheduledTask -TaskName $taskName `
        -Action $action `
        -Trigger @($day, $night) `
        -Settings $settings `
        -Description 'Read-only Xianyu unread watcher over Chrome DevTools Protocol' `
        -Force | Out-Null

    Write-Log "TASK_INSTALLED $taskName (07:00-23:00/1m, 23:00-07:00/30m, AutoLoop=$AutoLoop)"
    exit 0
} catch {
    Write-Log "TASK_INSTALL_FAILED $($_.Exception.Message)"
    exit 1
}
