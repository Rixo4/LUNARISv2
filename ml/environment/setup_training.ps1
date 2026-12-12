# LUNARIS Stage 02A — Reproducible AI Training Environment Setup (Windows PowerShell)
# Creates an isolated .venv-train without modifying the Stage 01 .venv environment.
param(
    [string]$PythonExe = "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe",
    [string]$VenvDir = ".venv-train"
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path $PythonExe)) {
    throw "Python 3.11 executable not found at $PythonExe"
}

if (-not (Test-Path $VenvDir)) {
    & $PythonExe -m venv $VenvDir
}

$VenvPython = Join-Path $VenvDir "Scripts\python.exe"
& $VenvPython -m pip install --upgrade pip
& $VenvPython -m pip install --extra-index-url https://download.pytorch.org/whl/cu128 -r ml/environment/requirements.txt
& $VenvPython ml/environment/verify_environment.py
