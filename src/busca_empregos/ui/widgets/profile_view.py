"""Tela de perfil do candidato, upload de currículo PDF e respostas de triagem."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from busca_empregos.models import CandidateProfile, RemoteType
from busca_empregos.services.matcher import extract_resume_text, score_jobs
from busca_empregos.storage.database import Database


class ProfileView(QWidget):
    """Gerencia dados pessoais, currículo PDF, skills e perguntas de triagem."""

    status_message = Signal(str)
    profile_saved = Signal()

    def __init__(self, db: Database, parent=None) -> None:
        super().__init__(parent)
        self.db = db
        self._build_ui()
        self.load_profile()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        root = QVBoxLayout(container)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(12)

        # Dados pessoais e links
        personal_box = QGroupBox("Dados Pessoais & Links (usados no preenchimento automático)")
        form = QFormLayout(personal_box)

        self.full_name_edit = QLineEdit()
        self.email_edit = QLineEdit()
        self.phone_edit = QLineEdit()
        self.city_edit = QLineEdit()
        self.city_edit.setPlaceholderText("Ex: São Paulo, SP")
        self.linkedin_edit = QLineEdit()
        self.github_edit = QLineEdit()
        self.portfolio_edit = QLineEdit()
        self.headline_edit = QLineEdit()
        self.headline_edit.setPlaceholderText("Ex: Desenvolvedor Python / Backend Sênior")
        self.salary_edit = QLineEdit()
        self.salary_edit.setPlaceholderText("Ex: R$ 12.000 CLT ou USD 4.000")

        self.work_pref_combo = QComboBox()
        for rt in (RemoteType.REMOTE, RemoteType.HYBRID, RemoteType.ONSITE):
            self.work_pref_combo.addItem(rt.label_pt, rt)

        self.target_roles_edit = QLineEdit()
        self.target_roles_edit.setPlaceholderText("Separados por vírgula: Python Developer, Backend Engineer")
        self.skills_edit = QLineEdit()
        self.skills_edit.setPlaceholderText("Separadas por vírgula: Python, FastAPI, PostgreSQL, Docker, React")

        self.summary_edit = QTextEdit()
        self.summary_edit.setMaximumHeight(90)
        self.summary_edit.setPlaceholderText("Resumo profissional curto para a carta de apresentação...")

        form.addRow("Nome Completo:", self.full_name_edit)
        form.addRow("E-mail:", self.email_edit)
        form.addRow("Telefone / WhatsApp:", self.phone_edit)
        form.addRow("Cidade / Estado:", self.city_edit)
        form.addRow("LinkedIn URL:", self.linkedin_edit)
        form.addRow("GitHub URL:", self.github_edit)
        form.addRow("Portfólio / Site:", self.portfolio_edit)
        form.addRow("Título / Headline:", self.headline_edit)
        form.addRow("Preferência:", self.work_pref_combo)
        form.addRow("Pretensão Salarial:", self.salary_edit)
        form.addRow("Cargos-alvo:", self.target_roles_edit)
        form.addRow("Skills:", self.skills_edit)
        form.addRow("Resumo:", self.summary_edit)
        root.addWidget(personal_box)

        # Currículo PDF
        resume_box = QGroupBox("Currículo (PDF para upload automático e cálculo de match)")
        resume_layout = QVBoxLayout(resume_box)
        file_row = QHBoxLayout()
        self.resume_path_edit = QLineEdit()
        self.resume_path_edit.setReadOnly(True)
        btn_pick = QPushButton("Selecionar PDF...")
        btn_pick.clicked.connect(self._pick_resume)
        file_row.addWidget(self.resume_path_edit, 1)
        file_row.addWidget(btn_pick)
        resume_layout.addLayout(file_row)

        self.resume_text_edit = QTextEdit()
        self.resume_text_edit.setMaximumHeight(120)
        self.resume_text_edit.setPlaceholderText("Texto extraído do currículo PDF...")
        resume_layout.addWidget(self.resume_text_edit)
        root.addWidget(resume_box)

        # Respostas de triagem
        qa_box = QGroupBox("Respostas Padrão para Perguntas de Triagem")
        qa_layout = QVBoxLayout(qa_box)
        self.qa_table = QTableWidget(0, 2)
        self.qa_table.setHorizontalHeaderLabels(["Palavra-chave da Pergunta", "Resposta Padrão"])
        self.qa_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.qa_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.qa_table.setMinimumHeight(140)
        qa_layout.addWidget(self.qa_table)

        qa_btns = QHBoxLayout()
        btn_add_qa = QPushButton("+ Adicionar Resposta")
        btn_add_qa.clicked.connect(self._add_qa_row)
        btn_del_qa = QPushButton("Remover Selecionada")
        btn_del_qa.clicked.connect(self._remove_qa_row)
        qa_btns.addWidget(btn_add_qa)
        qa_btns.addWidget(btn_del_qa)
        qa_btns.addStretch(1)
        qa_layout.addLayout(qa_btns)
        root.addWidget(qa_box)

        # Template da carta
        cover_box = QGroupBox(
            "Template de Carta de Apresentação ({company}, {title}, {headline}, {matched_skills}, {summary}, {full_name}, {contact_line})"
        )
        cover_layout = QVBoxLayout(cover_box)
        self.cover_template_edit = QTextEdit()
        self.cover_template_edit.setMinimumHeight(110)
        cover_layout.addWidget(self.cover_template_edit)
        root.addWidget(cover_box)

        save_row = QHBoxLayout()
        save_row.addStretch(1)
        btn_save = QPushButton("Salvar Perfil & Recalcular Match")
        btn_save.setObjectName("PrimaryButton")
        btn_save.clicked.connect(self.save_profile)
        save_row.addWidget(btn_save)
        root.addLayout(save_row)

        scroll.setWidget(container)
        outer.addWidget(scroll)

    def load_profile(self) -> None:
        p = self.db.get_profile()
        self.full_name_edit.setText(p.full_name)
        self.email_edit.setText(p.email)
        self.phone_edit.setText(p.phone)
        self.city_edit.setText(p.city_state)
        self.linkedin_edit.setText(p.linkedin_url)
        self.github_edit.setText(p.github_url)
        self.portfolio_edit.setText(p.portfolio_url)
        self.headline_edit.setText(p.headline)
        self.salary_edit.setText(p.expected_salary)
        idx = self.work_pref_combo.findData(p.work_preference)
        self.work_pref_combo.setCurrentIndex(max(0, idx))
        self.target_roles_edit.setText(", ".join(p.target_roles))
        self.skills_edit.setText(", ".join(p.skills))
        self.summary_edit.setPlainText(p.summary)
        self.resume_path_edit.setText(p.resume_path)
        self.resume_text_edit.setPlainText(p.resume_text)
        self.cover_template_edit.setPlainText(p.cover_letter_template)

        self.qa_table.setRowCount(0)
        for k, v in p.screening_answers.items():
            row = self.qa_table.rowCount()
            self.qa_table.insertRow(row)
            self.qa_table.setItem(row, 0, QTableWidgetItem(k))
            self.qa_table.setItem(row, 1, QTableWidgetItem(v))

    def save_profile(self) -> None:
        answers: dict[str, str] = {}
        for row in range(self.qa_table.rowCount()):
            k_item = self.qa_table.item(row, 0)
            v_item = self.qa_table.item(row, 1)
            k = k_item.text().strip() if k_item else ""
            v = v_item.text().strip() if v_item else ""
            if k:
                answers[k] = v

        profile = CandidateProfile(
            full_name=self.full_name_edit.text().strip(),
            email=self.email_edit.text().strip(),
            phone=self.phone_edit.text().strip(),
            city_state=self.city_edit.text().strip(),
            linkedin_url=self.linkedin_edit.text().strip(),
            github_url=self.github_edit.text().strip(),
            portfolio_url=self.portfolio_edit.text().strip(),
            headline=self.headline_edit.text().strip(),
            work_preference=RemoteType(
                self.work_pref_combo.currentData() or RemoteType.REMOTE
            ),
            expected_salary=self.salary_edit.text().strip(),
            target_roles=[
                r.strip() for r in self.target_roles_edit.text().split(",") if r.strip()
            ],
            skills=[s.strip() for s in self.skills_edit.text().split(",") if s.strip()],
            summary=self.summary_edit.toPlainText().strip(),
            resume_path=self.resume_path_edit.text().strip(),
            resume_text=self.resume_text_edit.toPlainText().strip(),
            screening_answers=answers,
            cover_letter_template=self.cover_template_edit.toPlainText().strip(),
        )
        self.db.save_profile(profile)

        # Recalcula match de todas as vagas salvas no banco
        existing_jobs = self.db.list_jobs(limit=1000)
        if existing_jobs:
            rescored = score_jobs(existing_jobs, profile)
            self.db.update_job_scores(rescored)

        self.profile_saved.emit()
        self.status_message.emit("Perfil salvo e compatibilidade das vagas recalculada.")

    def _pick_resume(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Selecionar Currículo em PDF", "", "PDF (*.pdf)"
        )
        if not path:
            return
        self.resume_path_edit.setText(path)
        try:
            text = extract_resume_text(path)
            self.resume_text_edit.setPlainText(text)
            self.status_message.emit("Currículo PDF carregado e texto extraído com sucesso.")
        except Exception as exc:
            QMessageBox.warning(self, "Erro ao ler PDF", str(exc))

    def _add_qa_row(self) -> None:
        row = self.qa_table.rowCount()
        self.qa_table.insertRow(row)
        self.qa_table.setItem(row, 0, QTableWidgetItem("nova_pergunta"))
        self.qa_table.setItem(row, 1, QTableWidgetItem(""))

    def _remove_qa_row(self) -> None:
        row = self.qa_table.currentRow()
        if row >= 0:
            self.qa_table.removeRow(row)
