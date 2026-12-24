# Builds dist\NoteCrow.exe
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
if (-not (Test-Path build\venv)) { python -m venv build\venv }
$py = "build\venv\Scripts\python.exe"
& $py -m pip install --quiet --disable-pip-version-check numpy sounddevice pystray pillow pyinstaller
& $py app\icon.py build\icon.ico
& $py -m PyInstaller --noconfirm --clean --onefile --noconsole --name NoteCrow --icon "$PSScriptRoot\build\icon.ico" `
    --add-data "$PSScriptRoot\app\ui.html;." --add-data "$PSScriptRoot\app\crow.png;." --paths app --specpath build --workpath build\work app\app.py
if ($LASTEXITCODE -ne 0) { throw "Build failed" }
Write-Host "Built dist\NoteCrow.exe"
