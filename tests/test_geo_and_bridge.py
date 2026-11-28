"""Testes de geolocalização (km), salário, profissão, checklist e bridge Tauri."""

from __future__ import annotations

from pathlib import Path

from busca_empregos.bridge import BridgeSession
from busca_empregos.models import AppSettings, CandidateProfile, JobPosting, RemoteType
from busca_empregos.services.geo import (
    haversine_km,
    infer_profession,
    lookup_city_coords,
    parse_salary_brl,
)
from busca_empregos.services.matcher import evaluate_profile_readiness, score_jobs
from busca_empregos.storage.database import Database


def test_geo_salary_and_profession_helpers() -> None:
    sp = lookup_city_coords("São Paulo, SP")
    campinas = lookup_city_coords("Campinas - SP")
    rj = lookup_city_coords("Rio de Janeiro")
    assert sp is not None and campinas is not None and rj is not None

    dist_sp_campinas = haversine_km(sp[0], sp[1], campinas[0], campinas[1])
    dist_sp_rj = haversine_km(sp[0], sp[1], rj[0], rj[1])
    assert 70 < dist_sp_campinas < 110
    assert 330 < dist_sp_rj < 400

    assert infer_profession("Senior React Frontend Engineer", ["React"]) == "Frontend"
    assert infer_profession("Engenheiro de Dados Python", ["Spark", "SQL"]) == "Dados & IA"
    assert parse_salary_brl("R$ 12.500 CLT") == 12500
    assert parse_salary_brl("USD 60k - 80k") == 27500


def test_database_filters_by_tag_profession_salary_and_distance_km(tmp_path: Path) -> None:
    db = Database(tmp_path / "filters.db", key="secret")
    try:
        sp_lat, sp_lon = lookup_city_coords("São Paulo")  # type: ignore[misc]
        profile = CandidateProfile(
            full_name="Guilherme",
            email="g@example.com",
            phone="11999999999",
            city_state="São Paulo, SP",
            latitude=sp_lat,
            longitude=sp_lon,
            skills=["Python", "React"],
        )

        jobs = score_jobs(
            [
                JobPosting(
                    external_id="1",
                    source="gupy",
                    title="Backend Python Campinas",
                    company="NearCo",
                    location="Campinas, SP",
                    remote_type=RemoteType.HYBRID,
                    salary_text="R$ 10.000",
                    url="https://example.com/1",
                    tags=["Python", "FastAPI"],
                ),
                JobPosting(
                    external_id="2",
                    source="gupy",
                    title="Frontend React Rio",
                    company="FarCo",
                    location="Rio de Janeiro, RJ",
                    remote_type=RemoteType.ONSITE,
                    salary_text="R$ 7.000",
                    url="https://example.com/2",
                    tags=["React", "TypeScript"],
                ),
                JobPosting(
                    external_id="3",
                    source="remotive",
                    title="Full-Stack Python Remoto",
                    company="RemCo",
                    location="Remoto",
                    remote_type=RemoteType.REMOTE,
                    salary_text="R$ 15.000",
                    url="https://example.com/3",
                    tags=["Python", "React"],
                ),
            ],
            profile,
        )
        db.upsert_jobs(jobs)

        # Filtro por distância máxima 120 km (mantém Campinas ~86km e Remoto; exclui Rio ~357km)
        near = db.list_jobs(max_distance_km=120, user_lat=sp_lat, user_lon=sp_lon)
        assert {j.external_id for j in near} == {"1", "3"}

        # Filtro por tag + salário mínimo
        py_high = db.list_jobs(
            tag="Python", min_salary_brl=12000, include_unknown_salary=False
        )
        assert [j.external_id for j in py_high] == ["3"]

        # Filtro por profissão
        fe = db.list_jobs(profession="Frontend")
        assert [j.external_id for j in fe] == ["2"]

        # Contagem de tags
        tags = db.list_tag_counts()
        assert any(t["tag"] == "Python" and t["count"] == 2 for t in tags)
    finally:
        db.close()


def test_readiness_and_bridge_session(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr("busca_empregos.bridge.get_keyring_key", lambda: None)
    monkeypatch.setattr("busca_empregos.bridge.save_keyring_key", lambda _k: True)
    resume = tmp_path / "cv.pdf"
    resume.write_bytes(b"%PDF-1.4 dummy")

    empty_check = evaluate_profile_readiness(CandidateProfile(), AppSettings())
    assert empty_check.ready_to_apply is False
    assert empty_check.progress_percent < 50

    full_profile = CandidateProfile(
        full_name="Ana",
        email="ana@example.com",
        phone="11999990000",
        resume_path=str(resume),
        skills=["Python"],
        city_state="São Paulo, SP",
        expected_salary="R$ 9.000",
        linkedin_url="https://linkedin.com/in/ana",
    )
    ready_check = evaluate_profile_readiness(full_profile, AppSettings())
    assert ready_check.ready_to_apply is True
    assert ready_check.progress_percent == 100

    session = BridgeSession(db_path=tmp_path / "bridge.db")
    try:
        st0 = session.handle("db_status", {})
        assert st0["unlocked"] is False
        session.handle("unlock_db", {"password": "bridge-password", "save_keyring": False})
        state = session.handle("save_profile", {"profile": full_profile.model_dump()})
        assert state["readiness"]["ready_to_apply"] is True
        assert state["profile"]["latitude"] is not None
    finally:
        session.close()
