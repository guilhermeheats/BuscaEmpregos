"""Motor de compatibilidade (match), leitura de currículo PDF e geração de carta."""

from __future__ import annotations

import re
from pathlib import Path

import httpx
from pypdf import PdfReader

from busca_empregos.models import (
    AppSettings,
    CandidateProfile,
    DEFAULT_COVER_LETTER_TEMPLATE,
    JobPosting,
    ReadinessCheck,
    ReadinessItem,
    RemoteType,
)
from busca_empregos.services.geo import (
    haversine_km,
    infer_profession,
    lookup_city_coords,
    parse_salary_brl,
)

COMMON_TECH_SKILLS = (
    "python",
    "django",
    "fastapi",
    "flask",
    "typescript",
    "javascript",
    "react",
    "next.js",
    "vue",
    "angular",
    "node",
    "java",
    "spring",
    "kotlin",
    "go",
    "golang",
    "rust",
    "c#",
    ".net",
    "php",
    "laravel",
    "ruby",
    "rails",
    "sql",
    "postgresql",
    "mysql",
    "mongodb",
    "redis",
    "docker",
    "kubernetes",
    "aws",
    "gcp",
    "azure",
    "terraform",
    "linux",
    "git",
    "ci/cd",
    "graphql",
    "rest",
    "kafka",
    "rabbitmq",
    "pyside",
    "qt",
    "playwright",
    "pandas",
    "spark",
    "airflow",
    "machine learning",
    "llm",
)


def extract_resume_text(pdf_path: str | Path) -> str:
    """Extrai texto de um currículo PDF local usando pypdf."""
    path = Path(pdf_path)
    if not path.is_file():
        return ""
    reader = PdfReader(str(path))
    chunks: list[str] = []
    for page in reader.pages:
        extracted = page.extract_text() or ""
        if extracted.strip():
            chunks.append(extracted.strip())
    return "\n\n".join(chunks).strip()


def _normalize_tokens(items: list[str]) -> list[str]:
    seen: set[str] = set()
    cleaned: list[str] = []
    for item in items:
        val = item.strip()
        low = val.lower()
        if val and low not in seen:
            seen.add(low)
            cleaned.append(val)
    return cleaned


def _contains_term(haystack: str, term: str) -> bool:
    escaped = re.escape(term.lower())
    pattern = rf"(?<![a-z0-9]){escaped}(?![a-z0-9])"
    return bool(re.search(pattern, haystack))


def score_job(job: JobPosting, profile: CandidateProfile) -> JobPosting:
    """Calcula pontuação de compatibilidade (0-100) entre vaga e perfil."""
    haystack = " ".join(
        [job.title, job.company, job.location, " ".join(job.tags), job.description]
    ).lower()

    profile_skills = _normalize_tokens(profile.skills)
    if not profile_skills and profile.resume_text:
        profile_skills = [
            skill for skill in COMMON_TECH_SKILLS if _contains_term(profile.resume_text.lower(), skill)
        ]

    matched: list[str] = []
    for skill in profile_skills:
        if _contains_term(haystack, skill):
            matched.append(skill)

    # Identifica skills técnicas exigidas pela vaga que não constam no perfil
    profile_low = {s.lower() for s in profile_skills}
    missing: list[str] = []
    for skill in COMMON_TECH_SKILLS:
        if skill not in profile_low and _contains_term(haystack, skill):
            missing.append(skill)

    # Pontuação ponderada: skills (65), cargo-alvo (20), modalidade (15)
    skill_score = 0.0
    if profile_skills:
        # Considera até 6 skills encontradas como 100% da parcela de skills
        denom = min(len(profile_skills), 6)
        skill_score = min(1.0, len(matched) / max(denom, 1)) * 65.0
    elif matched:
        skill_score = 40.0

    role_score = 0.0
    roles = _normalize_tokens(profile.target_roles)
    if roles:
        title_low = job.title.lower()
        for role in roles:
            words = [w for w in role.lower().split() if len(w) >= 3]
            if role.lower() in title_low or (words and all(w in title_low for w in words)):
                role_score = 20.0
                break
            if words and any(w in title_low for w in words):
                role_score = max(role_score, 10.0)
    elif profile.headline and any(
        w in job.title.lower() for w in profile.headline.lower().split() if len(w) >= 4
    ):
        role_score = 12.0

    pref_score = 8.0
    if profile.work_preference == job.remote_type:
        pref_score = 15.0
    elif (
        profile.work_preference == RemoteType.REMOTE
        and job.remote_type == RemoteType.HYBRID
    ):
        pref_score = 9.0
    elif job.remote_type == RemoteType.UNKNOWN:
        pref_score = 8.0
    else:
        pref_score = 4.0

    total = max(0, min(100, round(skill_score + role_score + pref_score)))

    profession = job.profession or infer_profession(job.title, job.tags, job.description)
    salary_brl = (
        job.salary_brl
        if job.salary_brl is not None
        else parse_salary_brl(job.salary_text, job.description)
    )
    lat, lon = job.latitude, job.longitude
    if (lat is None or lon is None) and job.location:
        coords = lookup_city_coords(job.location)
        if coords:
            lat, lon = coords

    dist_km: float | None = None
    if (
        lat is not None
        and lon is not None
        and profile.latitude is not None
        and profile.longitude is not None
    ):
        dist_km = haversine_km(profile.latitude, profile.longitude, lat, lon)

    return job.model_copy(
        update={
            "match_score": total,
            "matched_skills": matched[:12],
            "missing_skills": missing[:8],
            "profession": profession,
            "salary_brl": salary_brl,
            "latitude": lat,
            "longitude": lon,
            "distance_km": dist_km,
        }
    )


def evaluate_profile_readiness(
    profile: CandidateProfile, settings: AppSettings
) -> ReadinessCheck:
    """Avalia o que já está configurado e o que falta para enviar currículos."""
    has_contact = bool(
        profile.full_name.strip() and profile.email.strip() and profile.phone.strip()
    )
    has_resume = bool(profile.resume_path.strip() and Path(profile.resume_path.strip()).is_file())
    has_role_skills = bool(profile.skills or profile.target_roles or profile.headline.strip())
    has_location = bool(
        profile.city_state.strip()
        or (profile.latitude is not None and profile.longitude is not None)
    )
    has_salary = bool(profile.expected_salary.strip() or profile.min_salary_brl)
    has_links = bool(profile.linkedin_url.strip() or profile.github_url.strip())
    has_sources = len(settings.enabled_connectors) > 0

    items = [
        ReadinessItem(
            key="contact",
            title="Dados pessoais e contato",
            description="Nome completo, e-mail e telefone/WhatsApp para preencher formulários.",
            done=has_contact,
            required=True,
            target_tab="setup",
        ),
        ReadinessItem(
            key="resume",
            title="Currículo em PDF anexado",
            description="Arquivo PDF local usado para upload automático e cálculo de match.",
            done=has_resume,
            required=True,
            target_tab="setup",
        ),
        ReadinessItem(
            key="skills",
            title="Profissão, cargo-alvo e skills",
            description="Define quais vagas têm maior compatibilidade com seu perfil.",
            done=has_role_skills,
            required=True,
            target_tab="setup",
        ),
        ReadinessItem(
            key="location",
            title="Localização e raio em km",
            description="Cidade/estado ou coordenadas para filtrar vagas híbridas/presenciais perto de você.",
            done=has_location,
            required=False,
            target_tab="setup",
        ),
        ReadinessItem(
            key="salary",
            title="Pretensão salarial",
            description="Usada no filtro de remuneração e preenchida em formulários que perguntam pretensão.",
            done=has_salary,
            required=False,
            target_tab="setup",
        ),
        ReadinessItem(
            key="links",
            title="Links profissionais (LinkedIn / GitHub)",
            description="Acelera formulários de Gupy, Greenhouse, Lever e portais tech.",
            done=has_links,
            required=False,
            target_tab="setup",
        ),
        ReadinessItem(
            key="sources",
            title="Fontes e sessões dos portais",
            description="Conectores ativos e login opcional em LinkedIn / Gupy / Indeed.",
            done=has_sources,
            required=True,
            target_tab="sources",
        ),
    ]

    done_count = sum(1 for it in items if it.done)
    progress = round((done_count / len(items)) * 100)
    ready_to_apply = all(it.done for it in items if it.required)
    return ReadinessCheck(
        ready_to_apply=ready_to_apply,
        progress_percent=progress,
        items=items,
    )


def score_jobs(
    jobs: list[JobPosting], profile: CandidateProfile
) -> list[JobPosting]:
    """Ranqueia uma lista de vagas em ordem decrescente de compatibilidade."""
    scored = [score_job(job, profile) for job in jobs]
    scored.sort(key=lambda j: j.match_score, reverse=True)
    return scored


def build_screening_answers(
    job: JobPosting, profile: CandidateProfile
) -> dict[str, str]:
    """Combina respostas padrão do candidato com dados contextuais da vaga."""
    answers = dict(profile.screening_answers)
    if profile.expected_salary and "pretensao_salarial" not in answers:
        answers["pretensao_salarial"] = profile.expected_salary
    elif profile.expected_salary:
        answers["pretensao_salarial"] = profile.expected_salary
    answers["vaga_alvo"] = f"{job.title} ({job.company})"
    return answers


class _SafeDict(dict):
    def __missing__(self, key: str) -> str:
        return ""


def generate_cover_letter(
    job: JobPosting,
    profile: CandidateProfile,
    settings: AppSettings | None = None,
) -> str:
    """Gera carta de apresentação via template local e refina via LLM se configurado."""
    template = profile.cover_letter_template.strip() or DEFAULT_COVER_LETTER_TEMPLATE
    contact_parts = [
        p for p in (profile.email, profile.phone, profile.linkedin_url) if p.strip()
    ]
    matched_text = (
        ", ".join(job.matched_skills[:6])
        if job.matched_skills
        else ", ".join(profile.skills[:6]) or "tecnologias de desenvolvimento"
    )
    context = _SafeDict(
        company=job.company,
        title=job.title,
        headline=profile.headline or "profissional de tecnologia",
        matched_skills=matched_text,
        summary=profile.summary or "Tenho perfil colaborativo e foco em entregas de impacto.",
        full_name=profile.full_name or "Candidato(a)",
        contact_line=" | ".join(contact_parts),
    )
    draft = template.format_map(context).strip()

    if settings and settings.llm_base_url.strip() and settings.llm_model.strip():
        refined = _try_refine_with_llm(draft, job, profile, settings)
        if refined:
            return refined

    return draft


def _try_refine_with_llm(
    draft: str,
    job: JobPosting,
    profile: CandidateProfile,
    settings: AppSettings,
) -> str | None:
    base = settings.llm_base_url.rstrip("/")
    endpoint = base if base.endswith("/chat/completions") else f"{base}/chat/completions"
    headers = {"Content-Type": "application/json"}
    if settings.llm_api_key.strip():
        headers["Authorization"] = f"Bearer {settings.llm_api_key.strip()}"

    prompt = (
        "Adapte e melhore esta carta de apresentação em português (máximo 180 palavras), "
        "mantendo apenas fatos do perfil abaixo, sem inventar experiências.\n\n"
        f"Vaga: {job.title} na {job.company}\n"
        f"Descrição resumida: {job.description[:900]}\n"
        f"Skills do candidato: {', '.join(profile.skills)}\n"
        f"Rascunho base:\n{draft}"
    )
    payload = {
        "model": settings.llm_model.strip(),
        "messages": [
            {"role": "system", "content": "Você é um assistente objetivo de carreira."},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.4,
    }
    try:
        resp = httpx.post(endpoint, json=payload, headers=headers, timeout=18.0)
        resp.raise_for_status()
        data = resp.json()
        content = data["choices"][0]["message"]["content"].strip()
        return content or None
    except Exception:
        return None
