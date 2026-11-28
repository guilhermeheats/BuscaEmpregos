"""Tela de configurações gerais, navegador e integração opcional com LLM."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from busca_empregos.models import ApplicationMode
from busca_empregos.storage.crypto import (
    delete_keyring_key,
    get_keyring_key,
    is_keyring_available,
    save_keyring_key,
)
from busca_empregos.storage.database import Database


class SettingsView(QWidget):
    """Gerencia preferências de automação, navegador e LLM opcional."""

    status_message = Signal(str)

    def __init__(self, db: Database, parent=None) -> None:
        super().__init__(parent)
        self.db = db
        self._build_ui()
        self.load_settings()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(12)

        apply_box = QGroupBox("Preferências de Candidatura & Navegador")
        form = QFormLayout(apply_box)

        self.default_mode_combo = QComboBox()
        for mode in (
            ApplicationMode.MANUAL_PREP,
            ApplicationMode.ASSISTED,
            ApplicationMode.AUTO,
        ):
            self.default_mode_combo.addItem(mode.label_pt, mode)

        self.browser_exec_edit = QLineEdit()
        self.browser_exec_edit.setPlaceholderText("/usr/bin/chromium")
        self.browser_profile_edit = QLineEdit()
        self.headless_search_cb = QCheckBox(
            "Executar buscas de portais Playwright (LinkedIn/Indeed) em modo headless"
        )

        form.addRow("Fluxo padrão:", self.default_mode_combo)
        form.addRow("Executável Chromium:", self.browser_exec_edit)
        form.addRow("Diretório do perfil:", self.browser_profile_edit)
        form.addRow("", self.headless_search_cb)
        root.addWidget(apply_box)

        llm_box = QGroupBox("IA / LLM Opcional (Compatível com OpenAI ou Ollama local)")
        llm_layout = QVBoxLayout(llm_box)
        hint = QLabel(
            "Deixe em branco para funcionar 100% offline usando templates locais. "
            "Se preencher (ex: http://localhost:11434/v1 com Ollama), as cartas de apresentação serão refinadas automaticamente."
        )
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #94a3b8;")
        llm_layout.addWidget(hint)

        llm_form = QFormLayout()
        self.llm_url_edit = QLineEdit()
        self.llm_url_edit.setPlaceholderText("Ex: http://localhost:11434/v1 ou https://api.openai.com/v1")
        self.llm_key_edit = QLineEdit()
        self.llm_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.llm_key_edit.setPlaceholderText("Opcional para Ollama local")
        self.llm_model_edit = QLineEdit()
        self.llm_model_edit.setPlaceholderText("Ex: llama3.1, qwen2.5, gpt-4o-mini")

        llm_form.addRow("Base URL:", self.llm_url_edit)
        llm_form.addRow("API Key:", self.llm_key_edit)
        llm_form.addRow("Modelo:", self.llm_model_edit)
        llm_layout.addLayout(llm_form)
        root.addWidget(llm_box)

        # Segurança e criptografia SQLCipher
        sec_box = QGroupBox("Segurança & Criptografia SQLite (SQLCipher AES-256)")
        sec_layout = QVBoxLayout(sec_box)
        enc_status = (
            "Ativa — Banco criptografado em disco (SQLCipher)"
            if self.db.is_encrypted()
            else "Banco em memória"
        )
        self.enc_status_label = QLabel(f"Status: {enc_status}")
        self.enc_status_label.setStyleSheet("color: #34d399; font-weight: 600;")
        sec_layout.addWidget(self.enc_status_label)

        sec_form = QFormLayout()
        self.new_db_key_edit = QLineEdit()
        self.new_db_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.new_db_key_edit.setPlaceholderText("Nova senha mestra (mínimo 4 caracteres)")
        self.confirm_db_key_edit = QLineEdit()
        self.confirm_db_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.confirm_db_key_edit.setPlaceholderText("Confirmar nova senha mestra")
        sec_form.addRow("Nova senha do banco:", self.new_db_key_edit)
        sec_form.addRow("Confirmar senha:", self.confirm_db_key_edit)
        sec_layout.addLayout(sec_form)

        sec_btns = QHBoxLayout()
        self.btn_rekey = QPushButton("Alterar Senha do Banco")
        self.btn_rekey.clicked.connect(self._rekey_database)
        self.btn_forget_keyring = QPushButton("Remover Senha do Keyring")
        self.btn_forget_keyring.clicked.connect(self._forget_keyring_key)
        self.btn_forget_keyring.setEnabled(is_keyring_available())
        sec_btns.addWidget(self.btn_rekey)
        sec_btns.addWidget(self.btn_forget_keyring)
        sec_btns.addStretch(1)
        sec_layout.addLayout(sec_btns)
        root.addWidget(sec_box)

        save_row = QHBoxLayout()
        save_row.addStretch(1)
        btn_save = QPushButton("Salvar Configurações")
        btn_save.setObjectName("PrimaryButton")
        btn_save.clicked.connect(self.save_settings)
        save_row.addWidget(btn_save)
        root.addLayout(save_row)
        root.addStretch(1)

    def load_settings(self) -> None:
        s = self.db.get_settings()
        idx = self.default_mode_combo.findData(s.default_apply_mode)
        self.default_mode_combo.setCurrentIndex(max(0, idx))
        self.browser_exec_edit.setText(s.browser_executable)
        self.browser_profile_edit.setText(s.browser_profile_dir)
        self.headless_search_cb.setChecked(s.headless_search)
        self.llm_url_edit.setText(s.llm_base_url)
        self.llm_key_edit.setText(s.llm_api_key)
        self.llm_model_edit.setText(s.llm_model)

    def save_settings(self) -> None:
        s = self.db.get_settings()
        s.default_apply_mode = ApplicationMode(
            self.default_mode_combo.currentData() or ApplicationMode.ASSISTED
        )
        s.browser_executable = self.browser_exec_edit.text().strip()
        s.browser_profile_dir = self.browser_profile_edit.text().strip()
        s.headless_search = self.headless_search_cb.isChecked()
        s.llm_base_url = self.llm_url_edit.text().strip()
        s.llm_api_key = self.llm_key_edit.text().strip()
        s.llm_model = self.llm_model_edit.text().strip()
        self.db.save_settings(s)
        self.status_message.emit("Configurações salvas com sucesso.")

    def _rekey_database(self) -> None:
        new_key = self.new_db_key_edit.text()
        confirm = self.confirm_db_key_edit.text()
        if len(new_key) < 4:
            QMessageBox.warning(
                self, "Senha inválida", "A nova senha deve ter pelo menos 4 caracteres."
            )
            return
        if new_key != confirm:
            QMessageBox.warning(
                self, "Senhas diferentes", "A confirmação não coincide com a nova senha."
            )
            return
        try:
            self.db.rekey(new_key)
        except Exception as exc:
            QMessageBox.warning(self, "Erro ao recriptografar", str(exc))
            return

        if get_keyring_key() is not None:
            save_keyring_key(new_key)
        self.new_db_key_edit.clear()
        self.confirm_db_key_edit.clear()
        self.status_message.emit("Senha de criptografia do SQLite atualizada com sucesso.")

    def _forget_keyring_key(self) -> None:
        delete_keyring_key()
        self.status_message.emit(
            "Chave removida do Keyring. A senha será solicitada na próxima inicialização."
        )
