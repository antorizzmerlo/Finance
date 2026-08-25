"""Gestione SQLite e migrazioni."""

from pathlib import Path
import sqlite3
from typing import Iterable


class Database:
    """Crea connessioni SQLite e applica le migrazioni SQL versionate."""

    def __init__(self, db_path: Path, migrations_path: Path) -> None:
        self.db_path = db_path
        self.migrations_path = migrations_path

    def connect(self) -> sqlite3.Connection:
        """Apre una connessione SQLite configurata per righe leggibili."""

        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def apply_migrations(self) -> None:
        """Applica solo le migrazioni non ancora registrate."""

        self.db_path.parent.mkdir(parents=True, exist_ok=True)

        with self.connect() as conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS schema_migrations "
                "(version TEXT PRIMARY KEY, applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)"
            )

            applied = {
                row["version"]
                for row in conn.execute("SELECT version FROM schema_migrations").fetchall()
            }

            for migration in self._migration_files():
                version = migration.name
                if version in applied:
                    continue

                conn.executescript(migration.read_text(encoding="utf-8"))
                conn.execute("INSERT INTO schema_migrations(version) VALUES (?)", (version,))

    def _migration_files(self) -> Iterable[Path]:
        """Restituisce i file SQL in ordine alfabetico."""

        return sorted(self.migrations_path.glob("*.sql"))

