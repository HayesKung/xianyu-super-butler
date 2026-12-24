$procs = @(Get-CimInstance Win32_Process -Filter "Name = 'python.exe' OR Name = 'pythonw.exe'" |
    Where-Object { $_.CommandLine -and $_.CommandLine -like '*xianyu-super-butler*Start.py*' })
if ($procs.Count -eq 0) {
    Write-Output 'Butler is not running.'
} else {
    foreach ($p in $procs) {
        Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
        Write-Output "Stopped pid=$($p.ProcessId)"
    }
}
