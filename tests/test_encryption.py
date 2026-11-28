"""Testes de criptografia SQLCipher, migração de banco em texto puro, rekey e UI de desbloqueio."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from busca_empregos.models import CandidateProfile, JobPosting
from busca_empregos.storage.crypto import (
    DatabaseKeyRequiredError,
    InvalidDatabaseKeyError,
    is_plaintext_sqlite,
)
from busca_empregos.storage.database import Database
from busca_empregos.ui.widgets.unlock_dialog import UnlockDatabaseDialog


def test_database_requires_key_and_encrypts_file_on_disk(tmp_path: Path) -> None:
    db_file = tmp_path / "encrypted.db"

    with pytest.raises(DatabaseKeyRequiredError):
        Database(db_file)

    db = Database(db_file, key="segredo-super-forte")
    try:
        assert db.is_encrypted() is True
        db.save_profile(
            CandidateProfile(
                full_name="Usuário Confidencial",
                email="confidencial@example.com",
            )
        )
        db.upsert_jobs(
            [
                JobPosting(
                    external_id="enc-1",
                    source="gupy",
                    title="Engenheiro de Segurança",
                    company="CofreTech",
                    url="https://example.com/enc-1",
                )
            ]
        )
    finally:
        db.close()

    raw = db_file.read_bytes()
    assert not raw.startswith(b"SQLite format 3\x00")
    assert b"confidencial@example.com" not in raw
    assert b"CofreTech" not in raw

    with pytest.raises(InvalidDatabaseKeyError):
        Database(db_file, key="senha-errada")

    reopened = Database(db_file, key="segredo-super-forte")
    try:
        assert reopened.get_profile().full_name == "Usuário Confidencial"
        assert len(reopened.list_jobs()) == 1
    finally:
        reopened.close()


def test_rekey_changes_password(tmp_path: Path) -> None:
    db_file = tmp_path / "rekey.db"
    db = Database(db_file, key="senha-antiga")
    db.save_profile(CandidateProfile(full_name="Maria Rekey"))
    db.rekey("senha-nova-123")
    db.close()

    with pytest.raises(InvalidDatabaseKeyError):
        Database(db_file, key="senha-antiga")

    db2 = Database(db_file, key="senha-nova-123")
    try:
        assert db2.get_profile().full_name == "Maria Rekey"
    finally:
        db2.close()


def test_plaintext_sqlite_auto_migration_to_sqlcipher(tmp_path: Path) -> None:
    db_file = tmp_path / "legacy_plain.db"
    plain_conn = sqlite3.connect(str(db_file))
    plain_conn.executescript(
        """
        CREATE TABLE jobs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            external_id TEXT NOT NULL,
            source TEXT NOT NULL,
            title TEXT NOT NULL,
            company TEXT NOT NULL,
            location TEXT NOT NULL DEFAULT '',
            remote_type TEXT NOT NULL DEFAULT 'unknown',
            salary_text TEXT NOT NULL DEFAULT '',
            url TEXT NOT NULL,
            apply_url TEXT NOT NULL DEFAULT '',
            description TEXT NOT NULL DEFAULT '',
            tags_json TEXT NOT NULL DEFAULT '[]',
            posted_at TEXT NOT NULL DEFAULT '',
            fetched_at TEXT NOT NULL,
            match_score INTEGER NOT NULL DEFAULT 0,
            matched_skills_json TEXT NOT NULL DEFAULT '[]',
            missing_skills_json TEXT NOT NULL DEFAULT '[]',
            raw_json TEXT NOT NULL DEFAULT '{}',
            UNIQUE(source, external_id)
        );
        INSERT INTO jobs (external_id, source, title, company, url, fetched_at)
        VALUES ('leg-1', 'remotive', 'Legacy Python Role', 'OldCorp', 'https://example.com', '2026-11-01');
        """
    )
    plain_conn.commit()
    plain_conn.close()

    assert is_plaintext_sqlite(db_file) is True

    migrated = Database(db_file, key="chave-migracao")
    try:
        assert migrated.is_encrypted() is True
        jobs = migrated.list_jobs()
        assert len(jobs) == 1
        assert jobs[0].title == "Legacy Python Role"
    finally:
        migrated.close()

    assert is_plaintext_sqlite(db_file) is False
    assert b"Legacy Python Role" not in db_file.read_bytes()


def test_unlock_dialog_setup_and_wrong_password(qtbot, tmp_path: Path) -> None:
    db_file = tmp_path / "dialog.db"
    dlg = UnlockDatabaseDialog(db_file)
    qtbot.addWidget(dlg)
    dlg.save_keyring_cb.setChecked(False)
    dlg.password_edit.setText("minha-senha-123")
    dlg.confirm_edit.setText("minha-senha-123")
    dlg._try_unlock()
    assert dlg.opened_db is not None
    dlg.opened_db.close()

    # Tenta abrir com senha errada e depois com senha certa
    dlg2 = UnlockDatabaseDialog(db_file)
    qtbot.addWidget(dlg2)
    dlg2.save_keyring_cb.setChecked(False)
    dlg2.password_edit.setText("errada")
    dlg2._try_unlock()
    assert dlg2.opened_db is None
    assert "incorreta" in dlg2.error_label.text().lower()

    dlg2.password_edit.setText("minha-senha-123")
    dlg2._try_unlock()
    assert dlg2.opened_db is not None
    dlg2.opened_db.close()
