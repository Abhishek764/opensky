$ErrorActionPreference = 'Stop'
$python = Get-Command python -ErrorAction SilentlyContinue
if (-not $python) { $python = Get-Command py -ErrorAction SilentlyContinue }
if (-not $python) { throw 'Python 3.10 or newer is required. Install Python, then run this setup again.' }
$script = Join-Path $PSScriptRoot 'scripts/setup.py'
if ($python.Name -match '^py(\.exe)?$') { & $python.Source -3 $script } else { & $python.Source $script }
if ($LASTEXITCODE -ne 0) { throw "OpenSky setup failed with exit code $LASTEXITCODE" }
