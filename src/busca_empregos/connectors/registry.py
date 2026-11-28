"""Registro e orquestração concorrente dos conectores de vagas."""

from __future__ import annotations

import asyncio
from typing import Type

import httpx

from busca_empregos.connectors.base import DEFAULT_HEADERS, JobConnector
from busca_empregos.connectors.brazil_portals import (
    GitHubVagasBRConnector,
    GupyConnector,
    IndeedBRConnector,
    LinkedInBRConnector,
    ProgramathorConnector,
)
from busca_empregos.connectors.public_apis import (
    ArbeitnowConnector,
    GreenhouseConnector,
    LeverConnector,
    RemoteOKConnector,
    RemotiveConnector,
)
from busca_empregos.models import AppSettings, ConnectorResult, JobPosting, SearchQuery

CONNECTOR_CLASSES: dict[str, Type[JobConnector]] = {
    "remotive": RemotiveConnector,
    "arbeitnow": ArbeitnowConnector,
    "remoteok": RemoteOKConnector,
    "greenhouse": GreenhouseConnector,
    "lever": LeverConnector,
    "gupy": GupyConnector,
    "programathor": ProgramathorConnector,
    "github_vagas_br": GitHubVagasBRConnector,
    "linkedin_br": LinkedInBRConnector,
    "indeed_br": IndeedBRConnector,
}


def list_connector_metadata() -> list[dict[str, str | bool]]:
    """Retorna metadados dos conectores disponíveis para exibição na UI."""
    meta: list[dict[str, str | bool]] = []
    for key, cls in CONNECTOR_CLASSES.items():
        meta.append(
            {
                "name": key,
                "display_name": cls.display_name,
                "category": cls.category,
                "requires_browser": cls.requires_browser,
            }
        )
    return meta


async def search_all_connectors(
    query: SearchQuery,
    settings: AppSettings,
) -> tuple[list[JobPosting], list[ConnectorResult]]:
    """Executa busca em todos os conectores habilitados e deduplica vagas."""
    active_names = query.sources or settings.enabled_connectors
    connectors = [
        CONNECTOR_CLASSES[name](settings=settings)
        for name in active_names
        if name in CONNECTOR_CLASSES
    ]
    if not connectors:
        return [], []

    timeout = httpx.Timeout(20.0, connect=10.0)
    async with httpx.AsyncClient(
        headers=DEFAULT_HEADERS,
        timeout=timeout,
        follow_redirects=True,
    ) as client:
        results = await asyncio.gather(
            *(c.search(query, client) for c in connectors),
            return_exceptions=True,
        )

    final_results: list[ConnectorResult] = []
    seen_keys: set[tuple[str, str]] = set()
    jobs: list[JobPosting] = []

    for connector, res in zip(connectors, results):
        if isinstance(res, Exception):
            final_results.append(
                ConnectorResult(source=connector.name, error=str(res))
            )
            continue
        final_results.append(res)
        for job in res.jobs:
            dedup_key = (job.source, job.external_id)
            if dedup_key not in seen_keys:
                seen_keys.add(dedup_key)
                jobs.append(job)

    return jobs, final_results


def run_search_sync(
    query: SearchQuery,
    settings: AppSettings,
) -> tuple[list[JobPosting], list[ConnectorResult]]:
    """Wrapper síncrono para execução a partir de threads da UI."""
    return asyncio.run(search_all_connectors(query, settings))
