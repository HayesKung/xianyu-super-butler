$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
# 直接在 watchdog 内做进程检测，避免子脚本 exit code 在计划任务上下文中传递失真导致重复拉起
$procs = @(Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe'" |
    Where-Object { $_.CommandLine -and $_.CommandLine -like '*xianyu-super-butler*Start.py*' })
if ($procs.Count -eq 0) {
    & (Join-Path $root 'start_bg.ps1')
}
exit 0
