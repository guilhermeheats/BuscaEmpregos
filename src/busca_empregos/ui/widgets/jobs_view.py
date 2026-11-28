"""Tela principal de busca, filtragem, detalhamento e candidatura de vagas."""

from __future__ import annotations

import webbrowser
from typing import Callable

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from busca_empregos.automation.apply_engine import ApplyEngine, ApplyOutcome
from busca_empregos.connectors.registry import run_search_sync
from busca_empregos.models import (
    ApplicationMode,
    ApplicationRecord,
    ApplicationStatus,
    ConnectorResult,
    JobPosting,
    RemoteType,
    SearchQuery,
)
from busca_empregos.services.matcher import generate_cover_letter, score_jobs
from busca_empregos.storage.database import Database
from busca_empregos.ui.workers import TaskWorker


class JobsView(QWidget):
    """Lista vagas, exibe detalhes/match e executa os três fluxos de candidatura."""

    status_message = Signal(str)
    applications_changed = Signal()
    search_diagnostics = Signal(list)

    def __init__(self, db: Database, apply_engine: ApplyEngine, parent=None) -> None:
        super().__init__(parent)
        self.db = db
        self.apply_engine = apply_engine
        self._jobs: list[JobPosting] = []
        self._selected_job: JobPosting | None = None
        self._workers: list[TaskWorker] = []

        self._build_ui()
        self.refresh_from_db()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(12)

        # Barra de busca e filtros
        filter_card = QFrame()
        filter_card.setObjectName("Card")
        filter_layout = QHBoxLayout(filter_card)
        filter_layout.setSpacing(8)

        self.keywords_input = QLineEdit()
        self.keywords_input.setPlaceholderText("Palavras-chave (ex: Python, React, Backend, Dados)...")
        self.keywords_input.returnPressed.connect(self.start_remote_search)
        self.keywords_input.textChanged.connect(self.refresh_from_db)

        self.location_input = QLineEdit()
        self.location_input.setPlaceholderText("Local (ex: Brasil, São Paulo, Remoto)")
        self.location_input.setMaximumWidth(210)
        self.location_input.textChanged.connect(self.refresh_from_db)

        self.remote_only_cb = QCheckBox("Apenas Remoto")
        self.remote_only_cb.stateChanged.connect(self.refresh_from_db)

        self.source_combo = QComboBox()
        self.source_combo.addItem("Todas as fontes", "all")
        self.source_combo.currentIndexChanged.connect(self.refresh_from_db)

        self.min_score_spin = QSpinBox()
        self.min_score_spin.setRange(0, 100)
        self.min_score_spin.setPrefix("Match ≥ ")
        self.min_score_spin.setSuffix("%")
        self.min_score_spin.valueChanged.connect(self.refresh_from_db)

        self.search_btn = QPushButton("Buscar Online")
        self.search_btn.setObjectName("PrimaryButton")
        self.search_btn.clicked.connect(self.start_remote_search)

        self.clear_btn = QPushButton("Limpar Lista")
        self.clear_btn.clicked.connect(self._clear_unsaved_jobs)

        filter_layout.addWidget(self.keywords_input, 3)
        filter_layout.addWidget(self.location_input, 2)
        filter_layout.addWidget(self.remote_only_cb)
        filter_layout.addWidget(self.source_combo)
        filter_layout.addWidget(self.min_score_spin)
        filter_layout.addWidget(self.search_btn)
        filter_layout.addWidget(self.clear_btn)
        root.addWidget(filter_card)

        # Conteúdo dividido: Tabela de vagas (esquerda) + Detalhes/Candidatura (direita)
        splitter = QSplitter(Qt.Orientation.Horizontal)

        self.jobs_table = QTableWidget(0, 6)
        self.jobs_table.setHorizontalHeaderLabels(
            ["Match", "Vaga", "Empresa", "Modalidade", "Fonte", "Kanban"]
        )
        self.jobs_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.jobs_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.jobs_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.jobs_table.setAlternatingRowColors(True)
        self.jobs_table.verticalHeader().setVisible(False)
        header = self.jobs_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        self.jobs_table.itemSelectionChanged.connect(self._on_selection_changed)
        splitter.addWidget(self.jobs_table)

        # Painel de detalhes
        detail_panel = QFrame()
        detail_panel.setObjectName("Card")
        detail_layout = QVBoxLayout(detail_panel)
        detail_layout.setSpacing(10)

        self.detail_title = QLabel("Selecione uma vaga na lista")
        self.detail_title.setWordWrap(True)
        self.detail_title.setStyleSheet("font-size: 16px; font-weight: 700; color: #f8fafc;")

        self.detail_meta = QLabel("Use 'Buscar Online' para coletar vagas das APIs e portais.")
        self.detail_meta.setWordWrap(True)
        self.detail_meta.setStyleSheet("color: #94a3b8;")

        self.detail_skills = QLabel("")
        self.detail_skills.setWordWrap(True)

        # Banner de confirmação para sessão assistida ativa
        self.confirm_banner = QFrame()
        self.confirm_banner.setObjectName("BannerWarning")
        self.confirm_banner.setVisible(False)
        banner_layout = QHBoxLayout(self.confirm_banner)
        self.banner_label = QLabel(
            "Navegador aberto com formulário preenchido. Revise/resolva CAPTCHA se houver e confirme:"
        )
        self.banner_label.setWordWrap(True)
        self.btn_confirm_sent = QPushButton("Confirmar Envio")
        self.btn_confirm_sent.setObjectName("SuccessButton")
        self.btn_confirm_sent.clicked.connect(self._confirm_assisted)
        self.btn_cancel_session = QPushButton("Fechar Navegador")
        self.btn_cancel_session.clicked.connect(self._cancel_assisted_session)
        banner_layout.addWidget(self.banner_label, 1)
        banner_layout.addWidget(self.btn_confirm_sent)
        banner_layout.addWidget(self.btn_cancel_session)

        # Botões dos 3 fluxos de candidatura + ações rápidas
        actions_row1 = QHBoxLayout()
        self.btn_prepare_manual = QPushButton("1. Preparar (Manual)")
        self.btn_prepare_manual.setToolTip(
            "Gera carta/respostas, abre o link no navegador e salva na coluna 'Preparando' do Kanban."
        )
        self.btn_prepare_manual.clicked.connect(lambda: self._trigger_apply(ApplicationMode.MANUAL_PREP))

        self.btn_assisted = QPushButton("2. Candidatura Assistida")
        self.btn_assisted.setObjectName("PrimaryButton")
        self.btn_assisted.setToolTip(
            "Abre o Chromium persistente, preenche campos e currículo automaticamente e aguarda sua revisão antes de enviar."
        )
        self.btn_assisted.clicked.connect(lambda: self._trigger_apply(ApplicationMode.ASSISTED))

        self.btn_auto = QPushButton("3. Automação Direta")
        self.btn_auto.setObjectName("SuccessButton")
        self.btn_auto.setToolTip(
            "Preenche e envia automaticamente em formulários compatíveis sem bloqueios; faz fallback para Assistida se encontrar CAPTCHA, login ou perguntas desconhecidas."
        )
        self.btn_auto.clicked.connect(lambda: self._trigger_apply(ApplicationMode.AUTO))

        actions_row1.addWidget(self.btn_prepare_manual)
        actions_row1.addWidget(self.btn_assisted)
        actions_row1.addWidget(self.btn_auto)

        actions_row2 = QHBoxLayout()
        self.btn_save_only = QPushButton("Salvar no Kanban")
        self.btn_save_only.clicked.connect(self._save_to_kanban)
        self.btn_open_url = QPushButton("Abrir Link da Vaga")
        self.btn_open_url.clicked.connect(self._open_selected_url)
        self.btn_copy_cover = QPushButton("Copiar Carta")
        self.btn_copy_cover.clicked.connect(self._copy_cover_letter)
        actions_row2.addWidget(self.btn_save_only)
        actions_row2.addWidget(self.btn_open_url)
        actions_row2.addWidget(self.btn_copy_cover)

        # Abas de descrição e material preparado
        detail_tabs = QTabWidget()
        self.description_edit = QTextEdit()
        self.description_edit.setReadOnly(True)
        self.cover_letter_edit = QTextEdit()
        self.cover_letter_edit.setPlaceholderText(
            "A carta de apresentação adaptada para a vaga selecionada aparecerá aqui..."
        )
        detail_tabs.addTab(self.description_edit, "Descrição da Vaga")
        detail_tabs.addTab(self.cover_letter_edit, "Carta & Preparação")

        detail_layout.addWidget(self.detail_title)
        detail_layout.addWidget(self.detail_meta)
        detail_layout.addWidget(self.detail_skills)
        detail_layout.addWidget(self.confirm_banner)
        detail_layout.addLayout(actions_row1)
        detail_layout.addLayout(actions_row2)
        detail_layout.addWidget(detail_tabs, 1)

        splitter.addWidget(detail_panel)
        splitter.setSizes([640, 520])
        root.addWidget(splitter, 1)
        self._set_action_buttons_enabled(False)

    # ------------------------------------------------------------------
    # Atualização e busca
    # ------------------------------------------------------------------
    def refresh_from_db(self) -> None:
        selected_id = self._selected_job.id if self._selected_job else None
        current_source = self.source_combo.currentData() or "all"

        sources = self.db.list_sources()
        self.source_combo.blockSignals(True)
        self.source_combo.clear()
        self.source_combo.addItem("Todas as fontes", "all")
        for src in sources:
            self.source_combo.addItem(src, src)
        idx = self.source_combo.findData(current_source)
        self.source_combo.setCurrentIndex(max(0, idx))
        self.source_combo.blockSignals(False)

        remote_filter = (
            RemoteType.REMOTE.value if self.remote_only_cb.isChecked() else "all"
        )
        self._jobs = self.db.list_jobs(
            search=self.keywords_input.text(),
            source=self.source_combo.currentData() or "all",
            remote_type=remote_filter,
            min_score=self.min_score_spin.value(),
        )
        apps_by_job = {a.job_id: a for a in self.db.list_applications()}

        self.jobs_table.setRowCount(len(self._jobs))
        row_to_select = -1
        for row_idx, job in enumerate(self._jobs):
            if job.id == selected_id:
                row_to_select = row_idx

            score_item = QTableWidgetItem(f"{job.match_score}%")
            score_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            if job.match_score >= 70:
                score_item.setForeground(QColor("#34d399"))
            elif job.match_score >= 40:
                score_item.setForeground(QColor("#fbbf24"))
            else:
                score_item.setForeground(QColor("#94a3b8"))

            app_rec = apps_by_job.get(job.id or -1)
            status_text = app_rec.status.label_pt if app_rec else "—"

            self.jobs_table.setItem(row_idx, 0, score_item)
            self.jobs_table.setItem(row_idx, 1, QTableWidgetItem(job.title))
            self.jobs_table.setItem(row_idx, 2, QTableWidgetItem(job.company))
            self.jobs_table.setItem(row_idx, 3, QTableWidgetItem(job.remote_type.label_pt))
            self.jobs_table.setItem(row_idx, 4, QTableWidgetItem(job.source))
            self.jobs_table.setItem(row_idx, 5, QTableWidgetItem(status_text))

        if row_to_select >= 0:
            self.jobs_table.selectRow(row_to_select)

    def start_remote_search(self) -> None:
        query = SearchQuery(
            keywords=self.keywords_input.text().strip(),
            location=self.location_input.text().strip(),
            remote_only=self.remote_only_cb.isChecked(),
            limit_per_source=25,
        )
        settings = self.db.get_settings()
        profile = self.db.get_profile()

        self.search_btn.setEnabled(False)
        self.search_btn.setText("Buscando...")
        self.status_message.emit("Buscando vagas nas APIs públicas e portais brasileiros...")

        def _job() -> tuple[list[JobPosting], list[ConnectorResult]]:
            jobs, results = run_search_sync(query, settings)
            scored = score_jobs(jobs, profile)
            return scored, results

        self._run_worker(_job, self._on_search_finished, self._on_search_failed)

    def _on_search_finished(self, payload: tuple[list[JobPosting], list[ConnectorResult]]) -> None:
        jobs, results = payload
        self.search_btn.setEnabled(True)
        self.search_btn.setText("Buscar Online")
        if jobs:
            self.db.upsert_jobs(jobs)
        self.refresh_from_db()
        self.search_diagnostics.emit(results)

        ok_sources = sum(1 for r in results if not r.error)
        warnings = [r for r in results if r.error]
        msg = f"Busca concluída: {len(jobs)} vagas coletadas em {ok_sources}/{len(results)} fontes."
        if warnings:
            msg += f" ({len(warnings)} fonte(s) com aviso — veja 'Fontes & Sessões')"
        self.status_message.emit(msg)

    def _on_search_failed(self, err: str) -> None:
        self.search_btn.setEnabled(True)
        self.search_btn.setText("Buscar Online")
        self.status_message.emit(f"Erro na busca: {err}")

    def _clear_unsaved_jobs(self) -> None:
        self.db.clear_jobs()
        self._selected_job = None
        self.refresh_from_db()
        self.status_message.emit("Vagas sem candidatura no Kanban removidas.")

    # ------------------------------------------------------------------
    # Seleção e fluxos de candidatura
    # ------------------------------------------------------------------
    def _on_selection_changed(self) -> None:
        rows = self.jobs_table.selectionModel().selectedRows()
        if not rows:
            self._selected_job = None
            self._set_action_buttons_enabled(False)
            return
        idx = rows[0].row()
        if idx < 0 or idx >= len(self._jobs):
            return
        job = self._jobs[idx]
        self._selected_job = job
        self._set_action_buttons_enabled(True)

        self.detail_title.setText(job.title)
        meta_parts = [
            job.company,
            job.location or job.remote_type.label_pt,
            job.remote_type.label_pt,
            f"Fonte: {job.source}",
        ]
        if job.salary_text:
            meta_parts.append(f"Salário: {job.salary_text}")
        self.detail_meta.setText("  •  ".join(meta_parts))

        matched = ", ".join(job.matched_skills) or "nenhuma skill mapeada ainda"
        missing = ", ".join(job.missing_skills) or "nenhuma lacuna detectada"
        self.detail_skills.setText(
            f"<b>Match {job.match_score}%</b> — "
            f"<span style='color:#34d399;'>Aderentes:</span> {matched} | "
            f"<span style='color:#fbbf24;'>Faltantes:</span> {missing}"
        )
        self.description_edit.setPlainText(
            job.description or "Sem descrição detalhada retornada pela fonte. Abra o link da vaga."
        )

        profile = self.db.get_profile()
        app_rec = self.db.get_application_by_job(job.id) if job.id else None
        if app_rec and app_rec.cover_letter:
            self.cover_letter_edit.setPlainText(app_rec.cover_letter)
        else:
            self.cover_letter_edit.setPlainText(generate_cover_letter(job, profile))

    def _set_action_buttons_enabled(self, enabled: bool) -> None:
        for btn in (
            self.btn_prepare_manual,
            self.btn_assisted,
            self.btn_auto,
            self.btn_save_only,
            self.btn_open_url,
            self.btn_copy_cover,
        ):
            btn.setEnabled(enabled)

    def _trigger_apply(self, mode: ApplicationMode) -> None:
        if not self._selected_job or self._selected_job.id is None:
            return
        job = self._selected_job
        profile = self.db.get_profile()
        settings = self.db.get_settings()

        if mode in (ApplicationMode.ASSISTED, ApplicationMode.AUTO) and (
            not profile.full_name.strip() or not profile.email.strip()
        ):
            QMessageBox.information(
                self,
                "Perfil incompleto",
                "Preencha pelo menos seu Nome Completo e E-mail na aba 'Perfil & Currículo' para preencher formulários automaticamente.",
            )
            return

        self._set_action_buttons_enabled(False)
        self.status_message.emit(f"Executando fluxo '{mode.label_pt}' para {job.title}...")

        def _task() -> ApplyOutcome:
            if mode == ApplicationMode.MANUAL_PREP:
                return self.apply_engine.prepare_manual(job, profile, settings)
            if mode == ApplicationMode.ASSISTED:
                return self.apply_engine.run_assisted(job, profile, settings)
            return self.apply_engine.run_auto(job, profile, settings)

        self._run_worker(_task, self._on_apply_finished, self._on_apply_failed)

    def _on_apply_finished(self, outcome: ApplyOutcome) -> None:
        self._set_action_buttons_enabled(True)
        if outcome.cover_letter:
            self.cover_letter_edit.setPlainText(outcome.cover_letter)
        self.confirm_banner.setVisible(outcome.needs_user_confirmation)
        if outcome.needs_user_confirmation:
            self.banner_label.setText(outcome.message)
        self.status_message.emit(outcome.message)
        self.refresh_from_db()
        self.applications_changed.emit()

    def _on_apply_failed(self, err: str) -> None:
        self._set_action_buttons_enabled(True)
        self.status_message.emit(f"Erro ao executar candidatura: {err}")
        QMessageBox.warning(self, "Erro na candidatura", err)

    def _confirm_assisted(self) -> None:
        job_id = self.apply_engine.active_job_id()
        if job_id is None and self._selected_job:
            job_id = self._selected_job.id
        if job_id is None:
            self.confirm_banner.setVisible(False)
            return

        outcome = self.apply_engine.confirm_assisted_submission(job_id)
        self.confirm_banner.setVisible(False)
        self.status_message.emit(outcome.message)
        self.refresh_from_db()
        self.applications_changed.emit()

    def _cancel_assisted_session(self) -> None:
        self.apply_engine.close_active_session()
        self.confirm_banner.setVisible(False)
        self.status_message.emit("Sessão de revisão fechada. Vaga mantida no Kanban.")

    def _save_to_kanban(self) -> None:
        if not self._selected_job or self._selected_job.id is None:
            return
        self.db.upsert_application(
            ApplicationRecord(
                job_id=self._selected_job.id,
                status=ApplicationStatus.SAVED,
                mode=ApplicationMode.MANUAL_PREP,
                cover_letter=self.cover_letter_edit.toPlainText(),
                last_log="Vaga salva no Kanban pelo usuário.",
            )
        )
        self.refresh_from_db()
        self.applications_changed.emit()
        self.status_message.emit("Vaga salva na coluna 'Salvas' do Kanban.")

    def _open_selected_url(self) -> None:
        if self._selected_job:
            webbrowser.open(self._selected_job.target_apply_url)

    def _copy_cover_letter(self) -> None:
        text = self.cover_letter_edit.toPlainText().strip()
        if text:
            QApplication.clipboard().setText(text)
            self.status_message.emit("Carta de apresentação copiada para a área de transferência.")

    def _run_worker(
        self,
        fn: Callable[[], object],
        on_ok: Callable[[object], None],
        on_err: Callable[[str], None],
    ) -> None:
        worker = TaskWorker(fn, self)
        self._workers.append(worker)

        def _cleanup() -> None:
            if worker in self._workers:
                self._workers.remove(worker)
            worker.deleteLater()

        worker.succeeded.connect(on_ok)
        worker.failed.connect(on_err)
        worker.finished.connect(_cleanup)
        worker.start()
