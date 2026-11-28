"""Janela principal com navegação lateral e barra de status."""

from __future__ import annotations

from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from busca_empregos.automation.apply_engine import ApplyEngine
from busca_empregos.storage.database import Database
from busca_empregos.ui.widgets.jobs_view import JobsView
from busca_empregos.ui.widgets.kanban_view import KanbanView
from busca_empregos.ui.widgets.profile_view import ProfileView
from busca_empregos.ui.widgets.settings_view import SettingsView
from busca_empregos.ui.widgets.sources_view import SourcesView


class MainWindow(QMainWindow):
    """Shell principal da aplicação desktop BuscaEmpregos."""

    def __init__(self, db: Database | None = None) -> None:
        super().__init__()
        self.db = db or Database()
        self.apply_engine = ApplyEngine(self.db)

        self.setWindowTitle("BuscaEmpregos — Desktop Job Hunter")
        self.resize(1340, 840)

        central = QWidget()
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Sidebar
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(220)
        side_layout = QVBoxLayout(sidebar)
        side_layout.setContentsMargins(14, 16, 14, 16)
        side_layout.setSpacing(6)

        brand = QLabel("BuscaEmpregos")
        brand.setObjectName("AppBrand")
        subtitle = QLabel("Desktop • Sem Node • Python/Qt")
        subtitle.setObjectName("AppSubtitle")
        side_layout.addWidget(brand)
        side_layout.addWidget(subtitle)

        self.stack = QStackedWidget()
        self.jobs_view = JobsView(self.db, self.apply_engine, self)
        self.kanban_view = KanbanView(self.db, self)
        self.profile_view = ProfileView(self.db, self)
        self.sources_view = SourcesView(self.db, self.apply_engine, self)
        self.settings_view = SettingsView(self.db, self)

        pages = [
            ("Vagas & Busca", self.jobs_view),
            ("Kanban", self.kanban_view),
            ("Perfil & Currículo", self.profile_view),
            ("Fontes & Sessões", self.sources_view),
            ("Configurações", self.settings_view),
        ]

        self._nav_buttons: list[QPushButton] = []
        for idx, (label, widget) in enumerate(pages):
            self.stack.addWidget(widget)
            btn = QPushButton(label)
            btn.setObjectName("NavButton")
            btn.clicked.connect(lambda _=False, i=idx: self.switch_page(i))
            side_layout.addWidget(btn)
            self._nav_buttons.append(btn)

        side_layout.addStretch(1)
        root.addWidget(sidebar)
        root.addWidget(self.stack, 1)

        # Conexões entre views
        self.jobs_view.status_message.connect(self.statusBar().showMessage)
        self.jobs_view.applications_changed.connect(self.kanban_view.refresh)
        self.jobs_view.search_diagnostics.connect(self.sources_view.update_diagnostics)

        self.kanban_view.status_message.connect(self.statusBar().showMessage)
        self.kanban_view.applications_changed.connect(self.jobs_view.refresh_from_db)

        self.profile_view.status_message.connect(self.statusBar().showMessage)
        self.profile_view.profile_saved.connect(self.jobs_view.refresh_from_db)

        self.sources_view.status_message.connect(self.statusBar().showMessage)
        self.settings_view.status_message.connect(self.statusBar().showMessage)

        self.switch_page(0)
        self.statusBar().showMessage("Pronto. Configure seu perfil ou clique em 'Buscar Online'.")

    def switch_page(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        for idx, btn in enumerate(self._nav_buttons):
            btn.setProperty("active", idx == index)
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        if index == 1:
            self.kanban_view.refresh()

    def closeEvent(self, event: QCloseEvent) -> None:
        self.apply_engine.close_active_session()
        self.db.close()
        super().closeEvent(event)
