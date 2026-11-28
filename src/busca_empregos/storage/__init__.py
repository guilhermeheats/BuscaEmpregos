"""Camada de persistência SQLite criptografada com SQLCipher."""

from busca_empregos.storage.crypto import (
    DatabaseKeyRequiredError,
    InvalidDatabaseKeyError,
    is_plaintext_sqlite,
)
from busca_empregos.storage.database import Database

__all__ = [
    "Database",
    "DatabaseKeyRequiredError",
    "InvalidDatabaseKeyError",
    "is_plaintext_sqlite",
]
