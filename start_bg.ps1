$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$pythonExe = Join-Path $root '.venv\Scripts\python.exe'
$startPy = Join-Path $root 'Start.py'

if (-not (Test-Path $pythonExe)) {
    Write-Output "Missing python: $pythonExe"
    exit 1
}

Start-Process -FilePath $pythonExe -ArgumentList "`"$startPy`"" -WorkingDirectory $root -WindowStyle Hidden | Out-Null
