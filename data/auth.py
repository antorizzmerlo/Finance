"""Profili locali con credenziali robuste e database finanziari isolati."""

from dataclasses import dataclass
import hashlib
import hmac
from pathlib import Path
import secrets
import sqlite3
import uuid

from core.errors import ValidationError


ITERATIONS = 310_000


@dataclass(frozen=True)
class LocalUser:
    id: int
    username: str
    database_path: Path


class AuthService:
    def __init__(self, profiles_path: Path, data_directory: Path) -> None:
        self.profiles_path = profiles_path
        self.data_directory = data_directory
        self.data_directory.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS local_users(
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL COLLATE NOCASE UNIQUE,
                    password_hash BLOB NOT NULL,
                    salt BLOB NOT NULL,
                    database_filename TEXT NOT NULL UNIQUE,
                    active INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )

    def has_users(self) -> bool:
        with self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) FROM local_users WHERE active=1").fetchone()
        return bool(row and row[0])

    def create_user(self, username: str, password: str) -> LocalUser:
        username = username.strip()
        self._validate(username, password)
        salt = secrets.token_bytes(32)
        password_hash = self._hash(password, salt)
        filename = "gestionale_v3.db" if not self.has_users() else f"gestionale_v3_{uuid.uuid4().hex}.db"
        try:
            with self._connect() as conn:
                cursor = conn.execute(
                    "INSERT INTO local_users(username, password_hash, salt, database_filename) VALUES (?, ?, ?, ?)",
                    (username, password_hash, salt, filename),
                )
        except sqlite3.IntegrityError as exc:
            raise ValidationError("Esiste gia un profilo con questo nome.") from exc
        return LocalUser(int(cursor.lastrowid), username, self.data_directory / filename)

    def authenticate(self, username: str, password: str) -> LocalUser:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM local_users WHERE username=? AND active=1", (username.strip(),)
            ).fetchone()
        if row is None or not hmac.compare_digest(row["password_hash"], self._hash(password, row["salt"])):
            raise ValidationError("Nome profilo o password non corretti.")
        return LocalUser(int(row["id"]), row["username"], self.data_directory / row["database_filename"])

    def list_usernames(self) -> list[str]:
        with self._connect() as conn:
            rows = conn.execute("SELECT username FROM local_users WHERE active=1 ORDER BY username").fetchall()
        return [str(row[0]) for row in rows]

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.profiles_path)
        conn.row_factory = sqlite3.Row
        return conn

    @staticmethod
    def _hash(password: str, salt: bytes) -> bytes:
        return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, ITERATIONS)

    @staticmethod
    def _validate(username: str, password: str) -> None:
        if len(username) < 3:
            raise ValidationError("Il nome profilo deve avere almeno 3 caratteri.")
        if len(password) < 8 or not any(ch.isalpha() for ch in password) or not any(ch.isdigit() for ch in password):
            raise ValidationError("La password deve avere almeno 8 caratteri, una lettera e un numero.")
