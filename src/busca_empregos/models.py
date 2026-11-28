"""Modelos de dados da aplicação BuscaEmpregos."""

from __future__ import annotations

from enum import Enum
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field


class RemoteType(str, Enum):
    """Modalidade de trabalho de uma vaga ou preferência do candidato."""

    REMOTE = "remote"
    HYBRID = "hybrid"
    ONSITE = "onsite"
    UNKNOWN = "unknown"

    @property
    def label_pt(self) -> str:
        return {
            RemoteType.REMOTE: "Remoto",
            RemoteType.HYBRID: "Híbrido",
            RemoteType.ONSITE: "Presencial",
            RemoteType.UNKNOWN: "Não informado",
        }[self]


class ApplicationMode(str, Enum):
    """Os três fluxos suportados para candidatura."""

    MANUAL_PREP = "manual_prep"
    ASSISTED = "assisted"
    AUTO = "auto"

    @property
    def label_pt(self) -> str:
        return {
            ApplicationMode.MANUAL_PREP: "Preparar & Rastrear (Manual)",
            ApplicationMode.ASSISTED: "Candidatura Assistida",
            ApplicationMode.AUTO: "Automação Direta (com Fallback)",
        }[self]


class ApplicationStatus(str, Enum):
    """Estágios do pipeline Kanban de candidaturas."""

    SAVED = "saved"
    PREPARING = "preparing"
    APPLIED = "applied"
    INTERVIEW = "interview"
    OFFER = "offer"
    REJECTED = "rejected"

    @property
    def label_pt(self) -> str:
        return {
            ApplicationStatus.SAVED: "Salvas",
            ApplicationStatus.PREPARING: "Preparando",
            ApplicationStatus.APPLIED: "Enviadas",
            ApplicationStatus.INTERVIEW: "Entrevista",
            ApplicationStatus.OFFER: "Proposta",
            ApplicationStatus.REJECTED: "Rejeitadas",
        }[self]


DEFAULT_SCREENING_ANSWERS: dict[str, str] = {
    "autorizacao_trabalho": "Sim, possuo autorização legal para trabalhar.",
    "disponibilidade_inicio": "Imediata (ou aviso prévio de 15 a 30 dias).",
    "modelo_preferido": "Remoto ou Híbrido.",
    "pretensao_salarial": "A combinar conforme pacote de benefícios.",
    "experiencia_resumo": "Experiência sólida em desenvolvimento de software, APIs e entrega contínua.",
}

DEFAULT_COVER_LETTER_TEMPLATE = (
    "Olá equipe da {company},\n\n"
    "Tenho grande interesse na oportunidade de {title}. "
    "Meu perfil como {headline} combina experiência prática com {matched_skills}, "
    "além de foco em qualidade, clareza técnica e entregas consistentes.\n\n"
    "{summary}\n\n"
    "Fico à disposição para conversarmos sobre como posso contribuir com o time.\n\n"
    "Atenciosamente,\n"
    "{full_name}\n"
    "{contact_line}"
)


class JobPosting(BaseModel):
    """Representação normalizada de uma vaga coletada por qualquer conector."""

    id: int | None = None
    external_id: str
    source: str
    title: str
    company: str
    location: str = ""
    remote_type: RemoteType = RemoteType.UNKNOWN
    salary_text: str = ""
    url: str
    apply_url: str = ""
    description: str = ""
    tags: list[str] = Field(default_factory=list)
    posted_at: str = ""
    fetched_at: str = ""
    match_score: int = 0
    matched_skills: list[str] = Field(default_factory=list)
    missing_skills: list[str] = Field(default_factory=list)
    profession: str = ""
    salary_brl: int | None = None
    latitude: float | None = None
    longitude: float | None = None
    distance_km: float | None = None
    raw_data: dict[str, Any] = Field(default_factory=dict)

    @property
    def target_apply_url(self) -> str:
        return self.apply_url or self.url


class CandidateProfile(BaseModel):
    """Perfil do candidato usado no match, geração de textos e preenchimento de formulários."""

    full_name: str = ""
    email: str = ""
    phone: str = ""
    city_state: str = ""
    latitude: float | None = None
    longitude: float | None = None
    search_radius_km: int = 50
    country: str = "Brasil"
    linkedin_url: str = ""
    github_url: str = ""
    portfolio_url: str = ""
    headline: str = ""
    summary: str = ""
    skills: list[str] = Field(default_factory=list)
    target_roles: list[str] = Field(default_factory=list)
    work_preference: RemoteType = RemoteType.REMOTE
    expected_salary: str = ""
    min_salary_brl: int | None = None
    resume_path: str = ""
    resume_text: str = ""
    screening_answers: dict[str, str] = Field(
        default_factory=lambda: dict(DEFAULT_SCREENING_ANSWERS)
    )
    cover_letter_template: str = DEFAULT_COVER_LETTER_TEMPLATE


class ReadinessItem(BaseModel):
    """Item individual do checklist de prontidão para envio de currículos."""

    key: str
    title: str
    description: str
    done: bool
    required: bool = True
    target_tab: str = "setup"


class ReadinessCheck(BaseModel):
    """Resumo do que falta configurar para começar a enviar currículos."""

    ready_to_apply: bool
    progress_percent: int
    items: list[ReadinessItem] = Field(default_factory=list)


class ApplicationRecord(BaseModel):
    """Registro de candidatura no banco e no quadro Kanban."""

    id: int | None = None
    job_id: int
    status: ApplicationStatus = ApplicationStatus.SAVED
    mode: ApplicationMode = ApplicationMode.ASSISTED
    cover_letter: str = ""
    custom_answers: dict[str, str] = Field(default_factory=dict)
    notes: str = ""
    last_log: str = ""
    screenshot_path: str = ""
    applied_at: str = ""
    updated_at: str = ""

    # Campos enriquecidos em consultas com JOIN em jobs
    job_title: str = ""
    company: str = ""
    job_url: str = ""
    apply_url: str = ""
    source: str = ""
    match_score: int = 0


def default_data_dir() -> Path:
    return Path.home() / ".local" / "share" / "buscaempregos"


class AppSettings(BaseModel):
    """Configurações persistidas da aplicação."""

    enabled_connectors: list[str] = Field(
        default_factory=lambda: [
            "remotive",
            "arbeitnow",
            "remoteok",
            "greenhouse",
            "lever",
            "gupy",
            "programathor",
            "github_vagas_br",
        ]
    )
    greenhouse_boards: list[str] = Field(
        default_factory=lambda: ["gitlab", "brex", "coinbase", "databricks", "nubank"]
    )
    lever_boards: list[str] = Field(
        default_factory=lambda: ["palantir", "spotify"]
    )
    github_repos: list[str] = Field(
        default_factory=lambda: [
            "backend-br/vagas",
            "frontendbr/vagas",
            "react-brasil/vagas",
            "qa-brasil/vagas",
        ]
    )
    default_apply_mode: ApplicationMode = ApplicationMode.ASSISTED
    browser_executable: str = "/usr/bin/chromium"
    browser_profile_dir: str = Field(
        default_factory=lambda: str(default_data_dir() / "browser_profile")
    )
    headless_search: bool = True
    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_model: str = ""


class SearchQuery(BaseModel):
    """Parâmetros de busca unificados enviados aos conectores."""

    keywords: str = ""
    location: str = ""
    remote_only: bool = False
    limit_per_source: int = 25
    sources: list[str] = Field(default_factory=list)


class ConnectorResult(BaseModel):
    """Resultado individual de um conector na busca."""

    source: str
    jobs: list[JobPosting] = Field(default_factory=list)
    error: str = ""
    requires_login: bool = False
    requires_captcha: bool = False
