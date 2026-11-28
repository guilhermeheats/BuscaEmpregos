"""Testes do motor de match, mapeamento de campos e os três fluxos de candidatura."""

from __future__ import annotations

import functools
import http.server
import threading
from pathlib import Path

from busca_empregos.automation.apply_engine import ApplyEngine
from busca_empregos.automation.form_filler import resolve_field_value
from busca_empregos.models import (
    ApplicationMode,
    ApplicationStatus,
    AppSettings,
    CandidateProfile,
    JobPosting,
    RemoteType,
)
from busca_empregos.services.matcher import generate_cover_letter, score_jobs
from busca_empregos.storage.database import Database


def _serve_directory(directory: Path):
    handler = functools.partial(
        http.server.SimpleHTTPRequestHandler, directory=str(directory)
    )
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    port = httpd.server_address[1]
    return httpd, f"http://127.0.0.1:{port}"


def _sample_profile(tmp_path: Path) -> CandidateProfile:
    cv = tmp_path / "curriculo.pdf"
    cv.write_bytes(b"%PDF-1.4 dummy resume")
    return CandidateProfile(
        full_name="Guilherme Teste",
        email="guilherme@example.com",
        phone="+55 11 99999-0000",
        city_state="São Paulo, SP",
        linkedin_url="https://linkedin.com/in/guilherme",
        github_url="https://github.com/guilherme",
        headline="Engenheiro Python",
        summary="Experiência com Python, FastAPI e Playwright.",
        skills=["Python", "FastAPI", "PostgreSQL", "Docker"],
        target_roles=["Python Developer", "Backend Engineer"],
        work_preference=RemoteType.REMOTE,
        expected_salary="R$ 14.000",
        resume_path=str(cv),
    )


def test_matching_and_cover_letter(tmp_path: Path) -> None:
    profile = _sample_profile(tmp_path)
    j_high = JobPosting(
        external_id="a",
        source="remotive",
        title="Backend Engineer (Python)",
        company="InovaTech",
        remote_type=RemoteType.REMOTE,
        url="https://example.com/a",
        description="Buscamos Python, FastAPI, PostgreSQL e Kubernetes.",
        tags=["Python", "FastAPI"],
    )
    j_low = JobPosting(
        external_id="b",
        source="gupy",
        title="Analista Java",
        company="OutraCo",
        remote_type=RemoteType.ONSITE,
        url="https://example.com/b",
        description="Java Spring Oracle presencial.",
    )
    ranked = score_jobs([j_low, j_high], profile)
    assert ranked[0].external_id == "a"
    assert ranked[0].match_score > ranked[1].match_score
    assert "Python" in ranked[0].matched_skills
    assert "kubernetes" in ranked[0].missing_skills

    letter = generate_cover_letter(ranked[0], profile)
    assert "InovaTech" in letter
    assert "Guilherme Teste" in letter


def test_field_descriptor_resolution(tmp_path: Path) -> None:
    profile = _sample_profile(tmp_path)
    answers = {"disponibilidade_inicio": "Imediata"}
    assert resolve_field_value("Nome completo *", profile, "Carta", answers) == (
        "full_name",
        "Guilherme Teste",
    )
    assert resolve_field_value("E-mail", profile, "Carta", answers) == (
        "email",
        "guilherme@example.com",
    )
    assert resolve_field_value("WhatsApp / Telefone", profile, "Carta", answers) == (
        "phone",
        "+55 11 99999-0000",
    )
    assert resolve_field_value("Qual sua disponibilidade?", profile, "Carta", answers) == (
        "disponibilidade_inicio",
        "Imediata",
    )


def test_all_three_apply_flows_with_playwright(tmp_path: Path) -> None:
    site_dir = tmp_path / "site"
    site_dir.mkdir()

    (site_dir / "clean_form.html").write_text(
        """
        <!doctype html>
        <html><body>
          <h1 id="status">Formulario</h1>
          <form onsubmit="event.preventDefault(); document.getElementById('status').innerText='ENVIADO';">
            <label for="name">Nome Completo *</label>
            <input id="name" name="name" required />
            <label for="email">E-mail *</label>
            <input id="email" name="email" type="email" required />
            <label for="phone">Telefone</label>
            <input id="phone" name="phone" />
            <label for="cv">Currículo</label>
            <input id="cv" name="resume" type="file" />
            <label for="cover">Carta de Apresentação</label>
            <textarea id="cover" name="cover"></textarea>
            <button type="submit">Enviar candidatura</button>
          </form>
        </body></html>
        """,
        encoding="utf-8",
    )

    (site_dir / "captcha_form.html").write_text(
        """
        <!doctype html>
        <html><body>
          <form>
            <label for="email">E-mail *</label>
            <input id="email" name="email" required />
            <div class="g-recaptcha"></div>
            <button type="submit">Enviar</button>
          </form>
        </body></html>
        """,
        encoding="utf-8",
    )

    httpd, base_url = _serve_directory(site_dir)
    db = Database(tmp_path / "apply.db", key="test-secret")
    engine = ApplyEngine(db)
    profile = _sample_profile(tmp_path)
    settings = AppSettings(
        browser_profile_dir=str(tmp_path / "pw_profile"),
    )

    try:
        jobs = db.upsert_jobs(
            [
                JobPosting(
                    external_id="m1",
                    source="test",
                    title="Dev Manual",
                    company="ManualCo",
                    url=f"{base_url}/clean_form.html",
                ),
                JobPosting(
                    external_id="a1",
                    source="test",
                    title="Dev Assistido",
                    company="AssistCo",
                    url=f"{base_url}/clean_form.html",
                ),
                JobPosting(
                    external_id="au1",
                    source="test",
                    title="Dev Auto",
                    company="AutoCo",
                    url=f"{base_url}/clean_form.html",
                ),
                JobPosting(
                    external_id="cap1",
                    source="test",
                    title="Dev Captcha",
                    company="CapCo",
                    url=f"{base_url}/captcha_form.html",
                ),
            ]
        )

        # Fluxo 1: Preparar & Rastrear (Manual)
        out1 = engine.prepare_manual(jobs[0], profile, settings, open_browser=False)
        assert out1.status == ApplicationStatus.PREPARING
        assert out1.mode_executed == ApplicationMode.MANUAL_PREP
        assert "ManualCo" in out1.cover_letter

        # Fluxo 2: Candidatura Assistida (preenche e aguarda confirmação)
        out2 = engine.run_assisted(jobs[1], profile, settings)
        assert out2.needs_user_confirmation is True
        assert out2.mode_executed == ApplicationMode.ASSISTED
        assert "full_name" in out2.filled_fields
        assert "email" in out2.filled_fields
        confirmed = engine.confirm_assisted_submission(jobs[1].id)  # type: ignore[arg-type]
        assert confirmed.status == ApplicationStatus.APPLIED

        # Fluxo 3a: Automação Direta em formulário compatível
        out3 = engine.run_auto(jobs[2], profile, settings)
        assert out3.completed is True
        assert out3.status == ApplicationStatus.APPLIED
        assert out3.mode_executed == ApplicationMode.AUTO

        # Fluxo 3b: Automação Direta com CAPTCHA -> fallback automático para Assistida
        out4 = engine.run_auto(jobs[3], profile, settings)
        assert out4.completed is False
        assert out4.needs_user_confirmation is True
        assert out4.mode_executed == ApplicationMode.ASSISTED
        assert out4.blocker == "captcha"
        engine.close_active_session()
    finally:
        engine.close_active_session()
        db.close()
        httpd.shutdown()
