$home_ = Join-Path $env:LOCALAPPDATA "SayNote"
Get-CimInstance Win32_Process -Filter "Name like 'python%' or Name like 'whisper-server%'" |
    Where-Object { $_.CommandLine -like "*$home_*" -or $_.CommandLine -like "*--port 8190*" } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Remove-Item "$([Environment]::GetFolderPath('Programs'))\Say Note.lnk", "$([Environment]::GetFolderPath('Startup'))\Say Note.lnk" -ErrorAction SilentlyContinue
Start-Sleep 1
if (Test-Path $home_) { Remove-Item $home_ -Recurse -Force }
Write-Host "Say Note removed. Your notes and settings were kept."
