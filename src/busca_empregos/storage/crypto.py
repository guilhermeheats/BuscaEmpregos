"""Utilitários de criptografia SQLCipher, migração de banco e integração com Keyring."""

from __future__ import annotations

import os
import secrets
from pathlib import Path

import keyring
import sqlcipher3.dbapi2 as sqlcipher

SQLITE_HEADER = b"SQLite format 3\x00"
KEYRING_SERVICE = "BuscaEmpregos"
KEYRING_USERNAME = "sqlite_master_key"
ENV_DB_KEY = "BUSCA_EMPREGOS_DB_KEY"


class DatabaseKeyRequiredError(RuntimeError):
    """Lançada quando o banco em disco é aberto sem chave de criptografia."""


class InvalidDatabaseKeyError(RuntimeError):
    """Lançada quando a chave fornecida não consegue descriptografar o banco."""


def quote_sql_literal(value: str) -> str:
    """Escapa com segurança uma string literal para uso em PRAGMA/ATTACH SQL."""
    if "\x00" in value:
        raise ValueError("A chave não pode conter bytes nulos.")
    return "'" + value.replace("'", "''") + "'"


def is_plaintext_sqlite(db_path: Path) -> bool:
    """Retorna True se o arquivo existir e estiver em formato SQLite sem criptografia."""
    if not db_path.is_file() or db_path.stat().st_size < len(SQLITE_HEADER):
        return False
    with db_path.open("rb") as fh:
        return fh.read(len(SQLITE_HEADER)) == SQLITE_HEADER


def migrate_plaintext_to_encrypted(db_path: Path, key: str) -> None:
    """Converte um arquivo SQLite em texto puro para SQLCipher AES-256 atomicamente."""
    if not key:
        raise DatabaseKeyRequiredError("Informe uma chave válida para criptografar o banco.")

    temp_enc = db_path.with_name(f".{db_path.name}.encrypting")
    if temp_enc.exists():
        temp_enc.unlink()

    src_conn = sqlcipher.connect(str(db_path))
    try:
        src_conn.execute(
            f"ATTACH DATABASE {quote_sql_literal(str(temp_enc))} "
            f"AS encrypted KEY {quote_sql_literal(key)}"
        )
        src_conn.execute("SELECT sqlcipher_export('encrypted')")
        src_conn.execute("DETACH DATABASE encrypted")
    finally:
        src_conn.close()

    # Verifica abertura antes de substituir o original
    verify_conn = sqlcipher.connect(str(temp_enc))
    try:
        verify_conn.execute(f"PRAGMA key = {quote_sql_literal(key)}")
        verify_conn.execute("SELECT count(*) FROM sqlite_master").fetchone()
    finally:
        verify_conn.close()

    os.replace(temp_enc, db_path)
    for sidecar_suffix in ("-wal", "-shm", "-journal"):
        sidecar = Path(f"{db_path}{sidecar_suffix}")
        if sidecar.exists():
            sidecar.unlink()


def generate_secure_key() -> str:
    """Gera chave aleatória de alta entropia (256 bits) para armazenamento no Keyring."""
    return secrets.token_urlsafe(32)


def get_keyring_key() -> str | None:
    """Recupera a chave salva no Keyring do sistema, ou None se indisponível/ausente."""
    try:
        return keyring.get_password(KEYRING_SERVICE, KEYRING_USERNAME)
    except Exception:
        return None


def save_keyring_key(key: str) -> bool:
    """Persiste a chave no Keyring do sistema operacional."""
    try:
        keyring.set_password(KEYRING_SERVICE, KEYRING_USERNAME, key)
        return True
    except Exception:
        return False


def delete_keyring_key() -> bool:
    """Remove a chave salva no Keyring do sistema."""
    try:
        if keyring.get_password(KEYRING_SERVICE, KEYRING_USERNAME) is not None:
            keyring.delete_password(KEYRING_SERVICE, KEYRING_USERNAME)
        return True
    except Exception:
        return False


def is_keyring_available() -> bool:
    """Verifica se há um backend funcional do Keyring do sistema operacional."""
    try:
        backend = keyring.get_keyring()
        return backend.priority > 0
    except Exception:
        return False
