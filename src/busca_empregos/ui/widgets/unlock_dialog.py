"""Diálogo de criação/desbloqueio do banco SQLite criptografado (SQLCipher)."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
)

from busca_empregos.storage.crypto import (
    InvalidDatabaseKeyError,
    generate_secure_key,
    is_keyring_available,
    is_plaintext_sqlite,
    save_keyring_key,
)
from busca_empregos.storage.database import Database


class UnlockDatabaseDialog(QDialog):
    """Solicita ou cria a senha mestra para abrir o banco SQLCipher."""

    def __init__(self, db_path: Path, parent=None) -> None:
        super().__init__(parent)
        self.db_path = db_path
        self.opened_db: Database | None = None
        self._is_setup = (not db_path.exists()) or is_plaintext_sqlite(db_path)
        self._keyring_ok = is_keyring_available()

        self.setWindowTitle("BuscaEmpregos — Banco Criptografado")
        self.setMinimumWidth(440)

        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        title = QLabel(
            "Configurar Criptografia do Banco (SQLCipher)"
            if self._is_setup
            else "Desbloquear Banco de Dados"
        )
        title.setStyleSheet("font-size: 16px; font-weight: 700; color: #f8fafc;")
        layout.addWidget(title)

        if not db_path.exists():
            desc_text = (
                "Seu banco SQLite local será criado com criptografia AES-256 (SQLCipher). "
                "Defina uma senha mestra ou gere uma chave automática salva no Keyring do sistema."
            )
        elif is_plaintext_sqlite(db_path):
            desc_text = (
                "Foi detectado um banco SQLite existente sem criptografia. "
                "Ao definir uma senha, seus dados serão migrados automaticamente para SQLCipher."
            )
        else:
            desc_text = (
                "Digite sua senha mestra para descriptografar suas vagas, perfil e candidaturas."
            )

        desc = QLabel(desc_text)
        desc.setWordWrap(True)
        desc.setStyleSheet("color: #94a3b8;")
        layout.addWidget(desc)

        self.password_edit = QLineEdit()
        self.password_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.password_edit.setPlaceholderText("Senha mestra (mínimo 4 caracteres)")
        self.password_edit.returnPressed.connect(self._try_unlock)
        layout.addWidget(self.password_edit)

        self.confirm_edit = QLineEdit()
        self.confirm_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.confirm_edit.setPlaceholderText("Confirme a senha mestra")
        self.confirm_edit.returnPressed.connect(self._try_unlock)
        self.confirm_edit.setVisible(self._is_setup)
        layout.addWidget(self.confirm_edit)

        self.save_keyring_cb = QCheckBox(
            "Salvar chave no Keyring do sistema (abrir automaticamente)"
        )
        self.save_keyring_cb.setChecked(self._keyring_ok)
        self.save_keyring_cb.setEnabled(self._keyring_ok)
        layout.addWidget(self.save_keyring_cb)

        self.error_label = QLabel("")
        self.error_label.setWordWrap(True)
        self.error_label.setStyleSheet("color: #f87171;")
        self.error_label.setVisible(False)
        layout.addWidget(self.error_label)

        btn_row = QHBoxLayout()
        if self._is_setup and self._keyring_ok:
            btn_auto = QPushButton("Usar Chave Automática (Keyring)")
            btn_auto.clicked.connect(self._use_auto_keyring_key)
            btn_row.addWidget(btn_auto)

        btn_row.addStretch(1)
        btn_cancel = QPushButton("Cancelar")
        btn_cancel.clicked.connect(self.reject)
        self.btn_unlock = QPushButton(
            "Criptografar e Abrir" if self._is_setup else "Desbloquear"
        )
        self.btn_unlock.setObjectName("PrimaryButton")
        self.btn_unlock.clicked.connect(self._try_unlock)
        btn_row.addWidget(btn_cancel)
        btn_row.addWidget(self.btn_unlock)
        layout.addLayout(btn_row)

    def _show_error(self, msg: str) -> None:
        self.error_label.setText(msg)
        self.error_label.setVisible(True)

    def _use_auto_keyring_key(self) -> None:
        key = generate_secure_key()
        try:
            db = Database(self.db_path, key=key)
        except Exception as exc:
            self._show_error(f"Falha ao criar banco criptografado: {exc}")
            return
        save_keyring_key(key)
        self.opened_db = db
        self.accept()

    def _try_unlock(self) -> None:
        pwd = self.password_edit.text()
        if len(pwd) < 4:
            self._show_error("A senha precisa ter pelo menos 4 caracteres.")
            return
        if self._is_setup and pwd != self.confirm_edit.text():
            self._show_error("As senhas digitadas não coincidem.")
            return

        try:
            db = Database(self.db_path, key=pwd)
        except InvalidDatabaseKeyError:
            self._show_error("Senha incorreta. Tente novamente.")
            self.password_edit.selectAll()
            self.password_edit.setFocus()
            return
        except Exception as exc:
            self._show_error(f"Erro ao abrir banco criptografado: {exc}")
            return

        if self.save_keyring_cb.isChecked():
            save_keyring_key(pwd)
        self.opened_db = db
        self.accept()
