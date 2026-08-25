# Crea un database dimostrativo pieno.
#
# Uso:
# .\scripts\create_demo_db.ps1
# .\scripts\create_demo_db.ps1 -Activate

param(
    [switch]$Activate
)

$ErrorActionPreference = "Stop"

if (-Not (Test-Path ".\.venv\Scripts\Activate.ps1")) {
    Write-Host "Ambiente .venv non trovato. Esegui prima .\scripts\setup_env.ps1"
    exit 1
}

& .\.venv\Scripts\Activate.ps1

if ($Activate) {
    python .\scripts\seed_demo_db.py --activate
} else {
    python .\scripts\seed_demo_db.py
}
