# Build the engine the desktop app runs: dist\opensky-engine\opensky-engine.exe (no Qt).
#   powershell -ExecutionPolicy Bypass -File packaging\build_engine.ps1
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

python -m pip install -e . pyinstaller

python -m PyInstaller --noconfirm --clean --console `
  --name opensky-engine `
  --distpath "$root\dist" `
  --workpath "$root\build\engine" `
  --specpath "$root\build\engine" `
  --icon "$root\packaging\opensky.ico" `
  --collect-submodules pynput `
  --collect-submodules keyring `
  --collect-submodules opensky `
  --hidden-import pyscreeze --hidden-import pygetwindow --hidden-import pymsgbox --hidden-import pytweening `
  --exclude-module tkinter `
  --exclude-module PySide6 `
  --exclude-module opensky.ui `
  "$root\packaging\launcher.py"
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }

Write-Host "Engine: dist\opensky-engine\opensky-engine.exe"
