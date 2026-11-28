"""Tela de configuração de conectores (APIs públicas, boards e portais BR) e sessões de login."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from busca_empregos.automation.apply_engine import ApplyEngine
from busca_empregos.connectors.registry import list_connector_metadata
from busca_empregos.models import ConnectorResult
from busca_empregos.storage.database import Database


class SourcesView(QWidget):
    """Permite ativar fontes de vagas, editar boards/repositórios e abrir sessão para login."""

    status_message = Signal(str)

    def __init__(self, db: Database, apply_engine: ApplyEngine, parent=None) -> None:
        super().__init__(parent)
        self.db = db
        self.apply_engine = apply_engine
        self._connector_checks: dict[str, QCheckBox] = {}
        self._build_ui()
        self.load_settings()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        root = QVBoxLayout(container)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(12)

        # Conectores disponíveis
        conn_box = QGroupBox("Conectores Habilitados na Busca Online")
        conn_layout = QVBoxLayout(conn_box)
        for meta in list_connector_metadata():
            name = str(meta["name"])
            label = str(meta["display_name"])
            if meta["requires_browser"]:
                label += " — requer login/sessão no navegador para melhores resultados"
            cb = QCheckBox(label)
            self._connector_checks[name] = cb
            conn_layout.addWidget(cb)
        root.addWidget(conn_box)

        # Parâmetros de boards e repositórios
        boards_box = QGroupBox("Boards ATS & Repositórios Brasileiros")
        boards_form = QFormLayout(boards_box)
        self.greenhouse_edit = QLineEdit()
        self.greenhouse_edit.setPlaceholderText("Slugs separados por vírgula: gitlab, brex, nubank")
        self.lever_edit = QLineEdit()
        self.lever_edit.setPlaceholderText("Slugs separados por vírgula: palantir, spotify")
        self.github_edit = QLineEdit()
        self.github_edit.setPlaceholderText("Repos: backend-br/vagas, frontendbr/vagas")

        boards_form.addRow("Greenhouse Boards:", self.greenhouse_edit)
        boards_form.addRow("Lever Boards:", self.lever_edit)
        boards_form.addRow("GitHub Vagas BR:", self.github_edit)
        root.addWidget(boards_box)

        # Sessão de navegador para portais com login
        session_box = QGroupBox("Sessão Persistente para Portais Brasileiros (Login Manual Seguro)")
        session_layout = QVBoxLayout(session_box)
        info = QLabel(
            "Para buscar no LinkedIn/Indeed ou se candidatar na Gupy mantendo sua conta logada, "
            "abra o navegador persistente abaixo, faça login manualmente (e resolva qualquer 2FA/CAPTCHA) "
            "e depois feche a sessão. A aplicação reutiliza os cookies salvos."
        )
        info.setWordWrap(True)
        info.setStyleSheet("color: #94a3b8;")
        session_layout.addWidget(info)

        btn_row = QHBoxLayout()
        for label, url in (
            ("Abrir LinkedIn", "https://www.linkedin.com/login"),
            ("Abrir Gupy", "https://portal.gupy.io"),
            ("Abrir Indeed BR", "https://br.indeed.com/account/login"),
        ):
            btn = QPushButton(label)
            btn.clicked.connect(lambda _=False, u=url: self._open_login(u))
            btn_row.addWidget(btn)

        btn_close = QPushButton("Fechar Navegador")
        btn_close.clicked.connect(self._close_login)
        btn_row.addWidget(btn_close)
        btn_row.addStretch(1)
        session_layout.addLayout(btn_row)
        root.addWidget(session_box)

        # Diagnóstico da última busca
        diag_box = QGroupBox("Diagnóstico da Última Busca por Fonte")
        diag_layout = QVBoxLayout(diag_box)
        self.diag_table = QTableWidget(0, 3)
        self.diag_table.setHorizontalHeaderLabels(["Fonte", "Vagas", "Status / Aviso"])
        self.diag_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.diag_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.diag_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.diag_table.setMinimumHeight(150)
        diag_layout.addWidget(self.diag_table)
        root.addWidget(diag_box)

        save_row = QHBoxLayout()
        save_row.addStretch(1)
        btn_save = QPushButton("Salvar Fontes")
        btn_save.setObjectName("PrimaryButton")
        btn_save.clicked.connect(self.save_settings)
        save_row.addWidget(btn_save)
        root.addLayout(save_row)

        scroll.setWidget(container)
        outer.addWidget(scroll)

    def load_settings(self) -> None:
        s = self.db.get_settings()
        enabled = set(s.enabled_connectors)
        for name, cb in self._connector_checks.items():
            cb.setChecked(name in enabled)
        self.greenhouse_edit.setText(", ".join(s.greenhouse_boards))
        self.lever_edit.setText(", ".join(s.lever_boards))
        self.github_edit.setText(", ".join(s.github_repos))

    def save_settings(self) -> None:
        s = self.db.get_settings()
        s.enabled_connectors = [
            name for name, cb in self._connector_checks.items() if cb.isChecked()
        ]
        s.greenhouse_boards = [
            x.strip() for x in self.greenhouse_edit.text().split(",") if x.strip()
        ]
        s.lever_boards = [
            x.strip() for x in self.lever_edit.text().split(",") if x.strip()
        ]
        s.github_repos = [
            x.strip() for x in self.github_edit.text().split(",") if x.strip()
        ]
        self.db.save_settings(s)
        self.status_message.emit("Fontes e conectores salvos.")

    def update_diagnostics(self, results: list[ConnectorResult]) -> None:
        self.diag_table.setRowCount(len(results))
        for idx, res in enumerate(results):
            status = "OK" if not res.error else res.error
            self.diag_table.setItem(idx, 0, QTableWidgetItem(res.source))
            self.diag_table.setItem(idx, 1, QTableWidgetItem(str(len(res.jobs))))
            self.diag_table.setItem(idx, 2, QTableWidgetItem(status))

    def _open_login(self, url: str) -> None:
        settings = self.db.get_settings()
        try:
            self.apply_engine.open_login_browser(settings, url)
            self.status_message.emit(
                f"Navegador aberto em {url}. Faça login e depois clique em 'Fechar Navegador'."
            )
        except Exception as exc:
            self.status_message.emit(f"Falha ao abrir navegador: {exc}")

    def _close_login(self) -> None:
        self.apply_engine.close_active_session()
        self.status_message.emit("Sessão de navegador encerrada e cookies preservados.")
