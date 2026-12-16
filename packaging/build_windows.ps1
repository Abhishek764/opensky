# Build OpenSky.exe (PyInstaller) and the OpenSky-Setup installer (Inno Setup).
#   powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$version = (python -c "import sys; sys.path.insert(0, 'src'); import opensky; print(opensky.__version__)").Trim()
Write-Host "Building OpenSky $version"

python -m pip install --upgrade pip
python -m pip install -e ".[voice]" pyinstaller
python scripts/make_icons.py

# Generate the UI Automation bindings now, so the build carries them and the app never writes them.
python -c "from comtypes.client import GetModule; GetModule('UIAutomationCore.dll')"
python -m PyInstaller --noconfirm --clean --windowed `
  --name OpenSky `
  --icon packaging/opensky.ico `
  --add-data "src/opensky/assets;opensky/assets" `
  --collect-submodules pynput `
  --collect-submodules keyring `
  --collect-submodules comtypes `
  --collect-submodules opensky `
  --hidden-import pyscreeze --hidden-import pygetwindow --hidden-import pymsgbox --hidden-import pytweening `
  --exclude-module tkinter `
  packaging/launcher.py

$iscc = Get-Command iscc -ErrorAction SilentlyContinue
if (-not $iscc) {
  $candidate = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
  if (Test-Path $candidate) { $iscc = $candidate } else { $iscc = $null }
}
if ($iscc) {
  & $iscc "/DAppVersion=$version" packaging/opensky.iss
  Write-Host "Installer: dist\OpenSky-$version-Setup.exe"
} else {
  Write-Host "Inno Setup not found; skipped the installer. App folder: dist\OpenSky"
}
