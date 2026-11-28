"""Testes de interface desktop PySide6 usando pytest-qt."""

from __future__ import annotations

from pathlib import Path

from busca_empregos.models import JobPosting, RemoteType
from busca_empregos.storage.database import Database
from busca_empregos.ui.main_window import MainWindow


def test_main_window_navigation_and_views(qtbot, tmp_path: Path) -> None:
    db = Database(tmp_path / "ui.db", key="test-secret")
    db.upsert_jobs(
        [
            JobPosting(
                external_id="ui-1",
                source="gupy",
                title="Desenvolvedor Python Pleno",
                company="Empresa UI",
                location="Remoto",
                remote_type=RemoteType.REMOTE,
                url="https://example.com/vaga/ui-1",
                description="Python PySide6 SQLite",
                match_score=88,
                matched_skills=["Python"],
            )
        ]
    )

    win = MainWindow(db=db)
    qtbot.addWidget(win)
    win.show()

    # Lista de vagas populada
    assert win.jobs_view.jobs_table.rowCount() == 1
    win.jobs_view.jobs_table.selectRow(0)
    assert "Desenvolvedor Python Pleno" in win.jobs_view.detail_title.text()
    assert win.jobs_view.btn_prepare_manual.isEnabled()
    assert win.jobs_view.btn_assisted.isEnabled()
    assert win.jobs_view.btn_auto.isEnabled()

    # Salvar vaga no Kanban e trocar de aba
    win.jobs_view._save_to_kanban()
    win.switch_page(1)
    apps = db.list_applications()
    assert len(apps) == 1
    assert "1 vaga(s)" in win.kanban_view.summary_label.text()

    # Aba de Perfil -> salvar perfil e recalcular match
    win.switch_page(2)
    win.profile_view.full_name_edit.setText("Ana Dev")
    win.profile_view.email_edit.setText("ana@dev.br")
    win.profile_view.skills_edit.setText("Python, SQLite")
    win.profile_view.save_profile()
    assert db.get_profile().full_name == "Ana Dev"

    # Abas Fontes e Configurações
    win.switch_page(3)
    win.sources_view.save_settings()
    win.switch_page(4)
    win.settings_view.save_settings()

    win.close()
