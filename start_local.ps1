$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$pythonExe = Join-Path $root '.venv\Scripts\python.exe'
$startPy = Join-Path $root 'Start.py'

if (-not (Test-Path $pythonExe)) {
    Write-Output "Missing python: $pythonExe"
    exit 1
}

$procs = @(Get-CimInstance Win32_Process -Filter "Name = 'python.exe' OR Name = 'pythonw.exe'" |
    Where-Object { $_.CommandLine -and $_.CommandLine -like '*xianyu-super-butler*Start.py*' })

if ($procs.Count -gt 0) {
    Write-Output "Butler already running, skip to avoid duplicate login: pid=$($procs[0].ProcessId)"
    exit 0
}

Set-Location $root
& $pythonExe $startPy
