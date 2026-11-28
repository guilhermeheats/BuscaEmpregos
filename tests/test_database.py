"""Testes da camada de persistência SQLite."""

from pathlib import Path

from busca_empregos.models import (
    ApplicationMode,
    ApplicationRecord,
    ApplicationStatus,
    AppSettings,
    CandidateProfile,
    JobPosting,
    RemoteType,
)
from busca_empregos.storage.database import Database


def _sample_job(ext: str = "1", source: str = "remotive", score: int = 80) -> JobPosting:
    return JobPosting(
        external_id=ext,
        source=source,
        title=f"Python Backend {ext}",
        company="Acme Corp",
        location="Remoto - Brasil",
        remote_type=RemoteType.REMOTE,
        url=f"https://example.com/jobs/{ext}",
        description="Python FastAPI PostgreSQL Docker",
        tags=["Python", "FastAPI"],
        match_score=score,
    )


def test_upsert_and_filter_jobs(tmp_path: Path) -> None:
    db = Database(tmp_path / "test.db", key="test-secret")
    try:
        saved = db.upsert_jobs(
            [
                _sample_job("1", "remotive", 85),
                _sample_job("2", "gupy", 40),
                _sample_job("1", "remotive", 92),  # deve atualizar sem duplicar
            ]
        )
        assert len(saved) == 3

        all_jobs = db.list_jobs()
        assert len(all_jobs) == 2
        assert all_jobs[0].match_score == 92

        filtered = db.list_jobs(source="gupy", min_score=30)
        assert len(filtered) == 1
        assert filtered[0].external_id == "2"
    finally:
        db.close()


def test_applications_kanban_and_csv_export(tmp_path: Path) -> None:
    db = Database(tmp_path / "test.db", key="test-secret")
    try:
        job = db.upsert_jobs([_sample_job("10")])[0]
        assert job.id is not None

        rec = db.upsert_application(
            ApplicationRecord(
                job_id=job.id,
                status=ApplicationStatus.PREPARING,
                mode=ApplicationMode.ASSISTED,
                cover_letter="Olá equipe!",
                last_log="Preenchido para revisão.",
            )
        )
        assert rec.id is not None
        assert rec.status == ApplicationStatus.PREPARING

        moved = db.update_application_status(
            job.id, ApplicationStatus.APPLIED, log_message="Enviado!"
        )
        assert moved is not None
        assert moved.status == ApplicationStatus.APPLIED
        assert moved.applied_at != ""

        logs = db.list_application_logs(rec.id)
        assert len(logs) == 2

        csv_path = db.export_applications_csv(tmp_path / "out.csv")
        content = csv_path.read_text(encoding="utf-8")
        assert "Python Backend 10" in content
        assert "applied" in content
    finally:
        db.close()


def test_profile_and_settings_roundtrip(tmp_path: Path) -> None:
    db = Database(tmp_path / "test.db", key="test-secret")
    try:
        profile = CandidateProfile(
            full_name="Maria Silva",
            email="maria@example.com",
            skills=["Python", "SQL"],
            work_preference=RemoteType.HYBRID,
        )
        db.save_profile(profile)
        loaded_p = db.get_profile()
        assert loaded_p.full_name == "Maria Silva"
        assert loaded_p.work_preference == RemoteType.HYBRID

        settings = AppSettings(
            enabled_connectors=["remotive", "gupy"],
            default_apply_mode=ApplicationMode.AUTO,
        )
        db.save_settings(settings)
        loaded_s = db.get_settings()
        assert loaded_s.enabled_connectors == ["remotive", "gupy"]
        assert loaded_s.default_apply_mode == ApplicationMode.AUTO
    finally:
        db.close()
