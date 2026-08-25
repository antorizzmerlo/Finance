# Crea l'eseguibile Windows con PyInstaller.
#
# Nota importante:
# Distribuisci la cartella dist\GestionaleFinanziarioV3 intera.
# Non distribuire solo il file .exe, perche PySide6 richiede file di supporto.

$ErrorActionPreference = "Stop"

if (-Not (Test-Path ".\.venv\Scripts\Activate.ps1")) {
    Write-Host "Ambiente .venv non trovato. Esegui prima .\scripts\setup_env.ps1"
    exit 1
}

& .\.venv\Scripts\Activate.ps1

Write-Host "Pulisco eventuali build precedenti..."
if (Test-Path "build") { Remove-Item -Recurse -Force "build" }
if (Test-Path "dist") { Remove-Item -Recurse -Force "dist" }

Write-Host "Eseguo i test prima della build..."
python -m pytest

Write-Host "Creo eseguibile..."
python -m PyInstaller `
    --noconfirm `
    --clean `
    --windowed `
    --name GestionaleFinanziarioV3 `
    --collect-all PySide6 `
    --add-data "data\migrations;data\migrations" `
    main.py

Write-Host "Build completata: dist\GestionaleFinanziarioV3\GestionaleFinanziarioV3.exe"
