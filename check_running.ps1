$procs = @(Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe'" |
    Where-Object { $_.CommandLine -and $_.CommandLine -like '*xianyu-super-butler*Start.py*' })
if ($procs.Count -gt 0) { exit 1 }
exit 0
