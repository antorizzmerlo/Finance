# Crea l'installer Windows dopo avere costruito l'EXE.
$ErrorActionPreference = "Stop"

& .\scripts\build_exe.ps1

$iscc = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
if (-Not (Test-Path $iscc)) {
    Write-Host "Inno Setup 6 non trovato. Installalo da https://jrsoftware.org/isinfo.php"
    exit 1
}

& $iscc .\installer.iss
Write-Host "Installer creato in installer_output\GestionaleFinanziarioV3_Setup_1.0.0.exe"
