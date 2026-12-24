$ErrorActionPreference = "Stop"
$home_ = Join-Path $env:LOCALAPPDATA "SayNote"

function Find-Python {
    foreach ($name in "py", "python") {
        if (Get-Command $name -ErrorAction SilentlyContinue) {
            $exe = & $name -c "import sys, tkinter; print(sys.executable if sys.version_info >= (3, 10) else '')"
            if ($LASTEXITCODE -eq 0 -and $exe) { return $exe }
        }
    }
}

$python = Find-Python
if (-not $python) {
    Write-Host "Installing Python..."
    winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "User") + ";" + [Environment]::GetEnvironmentVariable("Path", "Machine")
    $python = Find-Python
    if (-not $python) { throw "Install Python 3.10 or newer from python.org, then run this again." }
}

# Stop a running copy so its files can be replaced.
Get-CimInstance Win32_Process -Filter "Name like 'python%'" |
    Where-Object { $_.CommandLine -like "*$home_*" } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }

Write-Host "Copying files..."
New-Item -ItemType Directory -Force (Join-Path $home_ "app") | Out-Null
Copy-Item (Join-Path $PSScriptRoot "app\*") (Join-Path $home_ "app") -Force

Write-Host "Setting up (about a minute)..."
$venv = Join-Path $home_ "venv"
if (-not (Test-Path "$venv\Scripts\python.exe")) { & $python -m venv $venv }
& "$venv\Scripts\python.exe" -m pip install --quiet --disable-pip-version-check numpy sounddevice
if ($LASTEXITCODE -ne 0) { throw "Could not download the audio libraries. Check your internet connection." }

$pythonw = "$venv\Scripts\pythonw.exe"
$shell = New-Object -ComObject WScript.Shell
$programs = [Environment]::GetFolderPath("Programs")
foreach ($link in @(
        @{ Path = "$programs\Say Note.lnk"; Script = "ui.py" },
        @{ Path = "$([Environment]::GetFolderPath('Startup'))\Say Note.lnk"; Script = "saynote.py" })) {
    $s = $shell.CreateShortcut($link.Path)
    $s.TargetPath = $pythonw
    $s.Arguments = "`"$home_\app\$($link.Script)`""
    $s.WorkingDirectory = "$home_\app"
    $s.Save()
}

& "$venv\Scripts\python.exe" -c "import sys; sys.path.insert(0, sys.argv[1]); import settings as s; sys.exit(0 if s.engine() and s.model(s.load()) else 1)" "$home_\app"
if ($LASTEXITCODE -ne 0) {
    Write-Warning "Install OpenWhispr (https://openwhispr.com) and download a local Whisper model in it. Say Note uses that model."
}

Start-Process $pythonw "`"$home_\app\ui.py`"" -WorkingDirectory "$home_\app"
Write-Host "Done. Say Note is in your Start menu."
