"""Configurazione centrale, valida in sviluppo e nell'eseguibile Windows."""

import os
from pathlib import Path
import sys


APP_NAME = "Gestionale Finanziario v3"
APP_VERSION = "1.0.0"

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _runtime_root() -> Path:
    bundled = getattr(sys, "_MEIPASS", None)
    return Path(bundled) if bundled else PROJECT_ROOT


def _data_directory() -> Path:
    override = os.environ.get("GESTIONALE_FINANZIARIO_DATA_DIR")
    if override:
        return Path(override).expanduser().resolve()
    if getattr(sys, "frozen", False):
        base = Path(os.environ.get("LOCALAPPDATA", Path.home()))
        return base / "GestionaleFinanziarioV3"
    return PROJECT_ROOT


DATA_DIRECTORY = _data_directory()
DATA_DIRECTORY.mkdir(parents=True, exist_ok=True)
DATABASE_PATH = DATA_DIRECTORY / "gestionale_v3.db"
PROFILES_PATH = DATA_DIRECTORY / "profili.db"
BACKUP_DIRECTORY = DATA_DIRECTORY / "backup"
EXPORT_DIRECTORY = DATA_DIRECTORY / "export"
MIGRATIONS_PATH = _runtime_root() / "data" / "migrations"
