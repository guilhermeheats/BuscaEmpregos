"""Interfaces e utilitários compartilhados pelos conectores de vagas."""

from __future__ import annotations

import html
import re
from abc import ABC, abstractmethod
from typing import Any

import httpx
from bs4 import BeautifulSoup

from busca_empregos.models import AppSettings, ConnectorResult, JobPosting, RemoteType, SearchQuery

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36 BuscaEmpregos/0.1"
    ),
    "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
}


def html_to_text(raw_html: str) -> str:
    """Converte HTML de descrição de vaga em texto legível preservando quebras básicas."""
    if not raw_html:
        return ""
    unescaped = html.unescape(raw_html)
    soup = BeautifulSoup(unescaped, "html.parser")
    for br in soup.find_all(["br", "p", "li", "h1", "h2", "h3", "h4"]):
        br.append("\n")
    text = soup.get_text(" ", strip=True)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def infer_remote_type(text: str) -> RemoteType:
    """Infere modalidade (remoto, híbrido, presencial) a partir de texto livre."""
    low = (text or "").lower()
    if any(k in low for k in ("hybrid", "híbrido", "hibrido")):
        return RemoteType.HYBRID
    if any(k in low for k in ("remote", "remoto", "remota", "home office", "anywhere", "work from home")):
        return RemoteType.REMOTE
    if any(k in low for k in ("on-site", "onsite", "presencial", "in-office")):
        return RemoteType.ONSITE
    return RemoteType.UNKNOWN


def matches_query(job: JobPosting, query: SearchQuery) -> bool:
    """Filtra localmente vagas retornadas por APIs que não filtram todos os parâmetros."""
    if query.remote_only and job.remote_type not in (RemoteType.REMOTE, RemoteType.HYBRID):
        return False

    if query.location.strip():
        loc_q = query.location.strip().lower()
        hay_loc = f"{job.location} {job.remote_type.label_pt}".lower()
        if loc_q not in hay_loc and "remoto" not in hay_loc and "remote" not in hay_loc:
            return False

    if query.keywords.strip():
        terms = [t for t in re.split(r"[\s,]+", query.keywords.strip().lower()) if len(t) >= 2]
        if terms:
            haystack = " ".join(
                [job.title, job.company, job.location, job.description, " ".join(job.tags)]
            ).lower()
            if not any(term in haystack for term in terms):
                return False

    return True


class JobConnector(ABC):
    """Contrato base para todos os conectores de vagas."""

    name: str = ""
    display_name: str = ""
    category: str = "public_api"  # public_api | ats_board | brazil_portal | browser_portal
    requires_browser: bool = False

    def __init__(self, settings: AppSettings | None = None) -> None:
        self.settings = settings or AppSettings()

    @abstractmethod
    async def search(
        self,
        query: SearchQuery,
        client: httpx.AsyncClient,
    ) -> ConnectorResult:
        """Executa a busca de vagas e retorna um ConnectorResult."""

    @staticmethod
    def safe_str(value: Any) -> str:
        return "" if value is None else str(value).strip()
