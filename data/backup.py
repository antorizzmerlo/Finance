"""Backup e ripristino sicuro del database SQLite."""

from datetime import datetime
from pathlib import Path
import sqlite3

from core.errors import ValidationError


class BackupService:
    def __init__(self, connection: sqlite3.Connection, database_path: Path) -> None:
        self.connection = connection
        self.database_path = database_path

    def create_backup(self, destination_directory: Path) -> Path:
        destination_directory.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        destination = destination_directory / f"gestionale_backup_{timestamp}.db"
        target = sqlite3.connect(destination)
        try:
            self.connection.backup(target)
        finally:
            target.close()
        return destination

    def validate_backup(self, source: Path) -> None:
        if not source.exists() or source.suffix.lower() != ".db":
            raise ValidationError("Il file di backup non e valido.")
        try:
            conn = sqlite3.connect(f"file:{source}?mode=ro", uri=True)
            result = conn.execute("PRAGMA integrity_check").fetchone()
            required = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        except sqlite3.DatabaseError as exc:
            raise ValidationError("Il backup non e un database SQLite leggibile.") from exc
        finally:
            if 'conn' in locals():
                conn.close()
        if not result or result[0] != "ok" or not {"accounts", "transactions", "schema_migrations"}.issubset(required):
            raise ValidationError("Il backup e danneggiato o non appartiene al gestionale.")

    def restore_backup(self, source: Path) -> Path:
        """Valida e ripristina; crea prima una copia di sicurezza recuperabile."""

        self.validate_backup(source)
        safety = self.database_path.with_name(
            f"{self.database_path.stem}_prima_ripristino_{datetime.now():%Y%m%d_%H%M%S}.db"
        )
        safety_target = sqlite3.connect(safety)
        try:
            self.connection.backup(safety_target)
        finally:
            safety_target.close()

        source_connection = sqlite3.connect(f"file:{source}?mode=ro", uri=True)
        try:
            source_connection.backup(self.connection)
            self.connection.commit()
        finally:
            source_connection.close()
        return safety
