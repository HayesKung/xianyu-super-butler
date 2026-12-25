param([string[]]$PythonArgs)
$ErrorActionPreference = 'Stop'
# ASCII-only comments (Windows PowerShell 5.1 parses UTF-8 without BOM as local codepage).
$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$python = Join-Path $root '.venv\Scripts\python.exe'
$script = Join-Path $PSScriptRoot 'watcher.py'
$data = Join-Path $root 'data'
$log = Join-Path $data 'watcher.log'
if (-not (Test-Path $data)) { New-Item -ItemType Directory -Path $data | Out-Null }
try {
    $out = & $python $script @PythonArgs 2>&1
    if ($out) { $out | Out-File -FilePath $log -Append -Encoding utf8 }
} catch {
    ("{0} | watcher | FATAL {1}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $_.Exception.Message) | Out-File -FilePath $log -Append -Encoding utf8
}
exit 0
