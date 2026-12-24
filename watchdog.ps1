$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
& (Join-Path $root 'check_running.ps1')
if ($LASTEXITCODE -ne 0) {
    & (Join-Path $root 'start_bg.ps1')
}
