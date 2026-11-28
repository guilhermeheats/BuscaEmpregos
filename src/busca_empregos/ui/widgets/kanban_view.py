"""Quadro Kanban de acompanhamento de candidaturas."""

from __future__ import annotations

import webbrowser

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from busca_empregos.models import ApplicationRecord, ApplicationStatus
from busca_empregos.storage.database import Database

KANBAN_ORDER = [
    ApplicationStatus.SAVED,
    ApplicationStatus.PREPARING,
    ApplicationStatus.APPLIED,
    ApplicationStatus.INTERVIEW,
    ApplicationStatus.OFFER,
    ApplicationStatus.REJECTED,
]


class ApplicationDetailDialog(QDialog):
    """Modal para editar notas, status e carta de uma candidatura no Kanban."""

    def __init__(self, record: ApplicationRecord, db: Database, parent=None) -> None:
        super().__init__(parent)
        self.record = record
        self.db = db
        self.setWindowTitle(f"{record.job_title} — {record.company}")
        self.resize(580, 520)

        layout = QVBoxLayout(self)
        header = QLabel(
            f"<b>{record.job_title}</b><br>{record.company} • Modo: {record.mode.label_pt} • Match: {record.match_score}%"
        )
        layout.addWidget(header)

        row = QHBoxLayout()
        row.addWidget(QLabel("Estágio:"))
        self.status_combo = QComboBox()
        for st in KANBAN_ORDER:
            self.status_combo.addItem(st.label_pt, st)
        self.status_combo.setCurrentIndex(KANBAN_ORDER.index(record.status))
        row.addWidget(self.status_combo, 1)
        layout.addLayout(row)

        layout.addWidget(QLabel("Notas pessoais:"))
        self.notes_edit = QTextEdit(record.notes)
        self.notes_edit.setMaximumHeight(95)
        layout.addWidget(self.notes_edit)

        layout.addWidget(QLabel("Carta / Rascunho:"))
        self.cover_edit = QTextEdit(record.cover_letter)
        layout.addWidget(self.cover_edit, 1)

        if record.last_log:
            log_lbl = QLabel(f"Último evento: {record.last_log}")
            log_lbl.setWordWrap(True)
            log_lbl.setStyleSheet("color: #94a3b8; font-size: 11px;")
            layout.addWidget(log_lbl)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _save(self) -> None:
        self.record.status = ApplicationStatus(self.status_combo.currentData())
        self.record.notes = self.notes_edit.toPlainText().strip()
        self.record.cover_letter = self.cover_edit.toPlainText().strip()
        self.record.last_log = f"Atualizado via Kanban para '{self.record.status.label_pt}'."
        self.db.upsert_application(self.record)
        self.accept()


class KanbanView(QWidget):
    """Exibe e gerencia candidaturas organizadas em colunas Kanban."""

    status_message = Signal(str)
    applications_changed = Signal()

    def __init__(self, db: Database, parent=None) -> None:
        super().__init__(parent)
        self.db = db
        self._column_layouts: dict[ApplicationStatus, QVBoxLayout] = {}
        self._column_titles: dict[ApplicationStatus, QLabel] = {}
        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(12)

        top_bar = QHBoxLayout()
        self.summary_label = QLabel("Pipeline de Candidaturas")
        self.summary_label.setStyleSheet("font-size: 16px; font-weight: 700;")

        btn_refresh = QPushButton("Atualizar")
        btn_refresh.clicked.connect(self.refresh)
        btn_export = QPushButton("Exportar CSV")
        btn_export.setObjectName("PrimaryButton")
        btn_export.clicked.connect(self._export_csv)

        top_bar.addWidget(self.summary_label, 1)
        top_bar.addWidget(btn_refresh)
        top_bar.addWidget(btn_export)
        root.addLayout(top_bar)

        columns_row = QHBoxLayout()
        columns_row.setSpacing(10)

        for st in KANBAN_ORDER:
            col_frame = QFrame()
            col_frame.setObjectName("Card")
            col_layout = QVBoxLayout(col_frame)
            col_layout.setContentsMargins(8, 8, 8, 8)
            col_layout.setSpacing(8)

            title = QLabel(st.label_pt)
            title.setStyleSheet("font-weight: 700; font-size: 13px; color: #93c5fd;")
            col_layout.addWidget(title)
            self._column_titles[st] = title

            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            inner = QWidget()
            cards_layout = QVBoxLayout(inner)
            cards_layout.setContentsMargins(0, 0, 0, 0)
            cards_layout.setSpacing(8)
            cards_layout.addStretch(1)
            scroll.setWidget(inner)
            col_layout.addWidget(scroll, 1)

            self._column_layouts[st] = cards_layout
            columns_row.addWidget(col_frame, 1)

        root.addLayout(columns_row, 1)

    def refresh(self) -> None:
        for st, layout in self._column_layouts.items():
            while layout.count() > 1:
                item = layout.takeAt(0)
                if item.widget():
                    item.widget().deleteLater()

        apps = self.db.list_applications()
        grouped: dict[ApplicationStatus, list[ApplicationRecord]] = {
            st: [] for st in KANBAN_ORDER
        }
        for app in apps:
            grouped[app.status].append(app)

        for st in KANBAN_ORDER:
            items = grouped[st]
            self._column_titles[st].setText(f"{st.label_pt} ({len(items)})")
            layout = self._column_layouts[st]
            for rec in items:
                layout.insertWidget(layout.count() - 1, self._make_card(rec))

        self.summary_label.setText(f"Pipeline de Candidaturas — {len(apps)} vaga(s)")

    def _make_card(self, rec: ApplicationRecord) -> QFrame:
        card = QFrame()
        card.setStyleSheet(
            "QFrame { background-color: #1e293b; border: 1px solid #334155; border-radius: 8px; padding: 6px; }"
        )
        vbox = QVBoxLayout(card)
        vbox.setContentsMargins(8, 8, 8, 8)
        vbox.setSpacing(6)

        title = QLabel(f"<b>{rec.job_title}</b>")
        title.setWordWrap(True)
        meta = QLabel(f"{rec.company} • {rec.match_score}% • {rec.mode.label_pt.split(' ')[0]}")
        meta.setWordWrap(True)
        meta.setStyleSheet("color: #94a3b8; font-size: 11px;")

        vbox.addWidget(title)
        vbox.addWidget(meta)

        if rec.notes:
            notes_lbl = QLabel(rec.notes[:90] + ("..." if len(rec.notes) > 90 else ""))
            notes_lbl.setWordWrap(True)
            notes_lbl.setStyleSheet("color: #cbd5e1; font-size: 11px;")
            vbox.addWidget(notes_lbl)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(4)

        idx = KANBAN_ORDER.index(rec.status)
        if idx > 0:
            prev_st = KANBAN_ORDER[idx - 1]
            b_prev = QPushButton("←")
            b_prev.setToolTip(f"Mover para {prev_st.label_pt}")
            b_prev.setMaximumWidth(32)
            b_prev.clicked.connect(lambda _=False, j=rec.job_id, s=prev_st: self._move(j, s))
            btn_row.addWidget(b_prev)

        if idx < len(KANBAN_ORDER) - 1:
            next_st = KANBAN_ORDER[idx + 1]
            b_next = QPushButton("→")
            b_next.setToolTip(f"Mover para {next_st.label_pt}")
            b_next.setMaximumWidth(32)
            b_next.clicked.connect(lambda _=False, j=rec.job_id, s=next_st: self._move(j, s))
            btn_row.addWidget(b_next)

        b_edit = QPushButton("Editar")
        b_edit.clicked.connect(lambda _=False, r=rec: self._edit_record(r))
        b_open = QPushButton("Link")
        b_open.clicked.connect(lambda _=False, u=rec.apply_url or rec.job_url: webbrowser.open(u))
        b_del = QPushButton("×")
        b_del.setToolTip("Remover do Kanban")
        b_del.setMaximumWidth(28)
        b_del.clicked.connect(lambda _=False, j=rec.job_id: self._delete(j))

        btn_row.addWidget(b_edit)
        btn_row.addWidget(b_open)
        btn_row.addWidget(b_del)
        vbox.addLayout(btn_row)
        return card

    def _move(self, job_id: int, target: ApplicationStatus) -> None:
        self.db.update_application_status(
            job_id, target, log_message=f"Movido no Kanban para '{target.label_pt}'."
        )
        self.refresh()
        self.applications_changed.emit()
        self.status_message.emit(f"Candidatura movida para '{target.label_pt}'.")

    def _edit_record(self, rec: ApplicationRecord) -> None:
        dlg = ApplicationDetailDialog(rec, self.db, self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.refresh()
            self.applications_changed.emit()
            self.status_message.emit("Candidatura atualizada.")

    def _delete(self, job_id: int) -> None:
        self.db.delete_application(job_id)
        self.refresh()
        self.applications_changed.emit()
        self.status_message.emit("Candidatura removida do Kanban.")

    def _export_csv(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Exportar Candidaturas CSV", "candidaturas.csv", "CSV (*.csv)"
        )
        if not path:
            return
        try:
            out = self.db.export_applications_csv(path)
            self.status_message.emit(f"CSV exportado em: {out}")
        except Exception as exc:
            QMessageBox.warning(self, "Erro ao exportar", str(exc))
