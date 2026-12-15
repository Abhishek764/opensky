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

python -m PyInstaller --noconfirm --clean --windowed `
  --name OpenSky `
  --icon packaging/opensky.ico `
  --add-data "src/opensky/assets;opensky/assets" `
  --collect-submodules pynput `
  --collect-submodules keyring `
  --collect-submodules opensky `
  --collect-all faster_whisper `
  --collect-all ctranslate2 `
  --collect-all onnxruntime `
  --collect-all sounddevice `
  --collect-data _sounddevice_data `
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
