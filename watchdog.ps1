$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
# Direct process check inside watchdog; avoids child-script exit-code propagation issues in scheduled tasks.
$procs = @(Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe'" |
    Where-Object { $_.CommandLine -and $_.CommandLine -like '*xianyu-super-butler*Start.py*' })
if ($procs.Count -eq 0) {
    & (Join-Path $root 'start_bg.ps1')
}
exit 0
