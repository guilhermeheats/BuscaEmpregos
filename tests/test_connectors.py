"""Testes dos conectores de vagas (APIs públicas, boards ATS e portais brasileiros)."""

from __future__ import annotations

import asyncio
import json

import httpx

from busca_empregos.connectors.brazil_portals import (
    GitHubVagasBRConnector,
    GupyConnector,
    ProgramathorConnector,
)
from busca_empregos.connectors.public_apis import (
    ArbeitnowConnector,
    GreenhouseConnector,
    LeverConnector,
    RemoteOKConnector,
    RemotiveConnector,
)
from busca_empregos.models import AppSettings, RemoteType, SearchQuery


def _mock_client(routes: dict[str, tuple[int, str, dict | None]]) -> httpx.AsyncClient:
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        for prefix, (status, text, json_data) in routes.items():
            if prefix in url:
                if json_data is not None:
                    return httpx.Response(status, json=json_data)
                return httpx.Response(status, text=text)
        return httpx.Response(404, text="Not Found")

    transport = httpx.MockTransport(handler)
    return httpx.AsyncClient(transport=transport)


def test_public_api_connectors() -> None:
    routes = {
        "remotive.com": (
            200,
            "",
            {
                "jobs": [
                    {
                        "id": 101,
                        "title": "Senior Python Engineer",
                        "company_name": "RemoteCo",
                        "candidate_required_location": "LATAM",
                        "url": "https://remotive.com/jobs/101",
                        "description": "<p>Python and FastAPI role</p>",
                        "tags": ["Python", "FastAPI"],
                        "publication_date": "2026-11-20",
                    }
                ]
            },
        ),
        "arbeitnow.com": (
            200,
            "",
            {
                "data": [
                    {
                        "slug": "py-dev-1",
                        "title": "Python Developer",
                        "company_name": "EuroTech",
                        "location": "Berlin",
                        "remote": True,
                        "url": "https://arbeitnow.com/py-dev-1",
                        "description": "<p>Build APIs with Python</p>",
                        "tags": ["Python"],
                    }
                ]
            },
        ),
        "remoteok.com": (
            200,
            "",
            [
                {"legal": "notice"},
                {
                    "id": 999,
                    "position": "Backend Python Developer",
                    "company": "GlobalInc",
                    "location": "Worldwide",
                    "salary_min": 60000,
                    "salary_max": 90000,
                    "url": "https://remoteok.com/999",
                    "description": "Python + Docker",
                    "tags": ["python", "docker"],
                },
            ],
        ),
        "boards-api.greenhouse.io": (
            200,
            "",
            {
                "jobs": [
                    {
                        "id": 55,
                        "title": "Staff Python Engineer",
                        "absolute_url": "https://boards.greenhouse.io/nubank/jobs/55",
                        "location": {"name": "São Paulo - Hybrid"},
                        "departments": [{"name": "Engineering"}],
                        "content": "<p>Python microservices</p>",
                    }
                ]
            },
        ),
        "api.lever.co": (
            200,
            "",
            [
                {
                    "id": "lev-1",
                    "text": "Python Data Engineer",
                    "hostedUrl": "https://jobs.lever.co/spotify/lev-1",
                    "workplaceType": "remote",
                    "categories": {"location": "Remote", "team": "Data"},
                    "description": "<p>Python & Spark</p>",
                }
            ],
        ),
    }

    settings = AppSettings(greenhouse_boards=["nubank"], lever_boards=["spotify"])
    query = SearchQuery(keywords="Python", limit_per_source=10)

    async def _run() -> None:
        async with _mock_client(routes) as client:
            r1 = await RemotiveConnector(settings).search(query, client)
            r2 = await ArbeitnowConnector(settings).search(query, client)
            r3 = await RemoteOKConnector(settings).search(query, client)
            r4 = await GreenhouseConnector(settings).search(query, client)
            r5 = await LeverConnector(settings).search(query, client)

            assert len(r1.jobs) == 1 and r1.jobs[0].source == "remotive"
            assert len(r2.jobs) == 1 and r2.jobs[0].remote_type == RemoteType.REMOTE
            assert len(r3.jobs) == 1 and "USD 60000" in r3.jobs[0].salary_text
            assert len(r4.jobs) == 1 and r4.jobs[0].remote_type == RemoteType.HYBRID
            assert len(r5.jobs) == 1 and r5.jobs[0].company == "Spotify"

    asyncio.run(_run())


def test_brazil_portal_connectors() -> None:
    gupy_next = {
        "props": {
            "pageProps": {
                "initialJobList": {
                    "data": [
                        {
                            "id": 777,
                            "name": "Pessoa Desenvolvedora Python Pleno",
                            "careerPageName": "TechBR",
                            "city": "São Paulo",
                            "state": "SP",
                            "workplaceType": "remote",
                            "jobUrl": "https://techbr.gupy.io/jobs/777",
                            "description": "<p>Vaga Python Django</p>",
                            "publishedDate": "2026-11-25",
                        }
                    ]
                }
            }
        }
    }
    gupy_html = f'<html><script id="__NEXT_DATA__" type="application/json">{json.dumps(gupy_next)}</script></html>'

    programathor_html = """
    <html><body>
      <div class="cell-list">
        <a href="/jobs/33685-dev-python">
          <h3>Desenvolvedor Python Sênior</h3>
          <span>EmpresaBR</span>
          <span>Remoto</span>
          <span>Sênior</span>
          <span>Python</span>
        </a>
      </div>
    </body></html>
    """

    github_issues = [
        {
            "number": 123,
            "title": "[Remoto] Desenvolvedor Python @ MinhaEmpresa",
            "html_url": "https://github.com/backend-br/vagas/issues/123",
            "body": "Stack: Python, FastAPI, PostgreSQL.",
            "labels": [{"name": "Remoto"}, {"name": "Python"}],
            "created_at": "2026-11-26T10:00:00Z",
        }
    ]

    routes = {
        "portal.gupy.io": (200, gupy_html, None),
        "programathor.com.br": (200, programathor_html, None),
        "api.github.com/repos/backend-br/vagas": (200, "", github_issues),
    }

    settings = AppSettings(github_repos=["backend-br/vagas"])
    query = SearchQuery(keywords="Python", limit_per_source=10)

    async def _run() -> None:
        async with _mock_client(routes) as client:
            rg = await GupyConnector(settings).search(query, client)
            rp = await ProgramathorConnector(settings).search(query, client)
            rgh = await GitHubVagasBRConnector(settings).search(query, client)

            assert len(rg.jobs) == 1
            assert rg.jobs[0].company == "TechBR"
            assert rg.jobs[0].remote_type == RemoteType.REMOTE

            assert len(rp.jobs) == 1
            assert rp.jobs[0].url == "https://programathor.com.br/jobs/33685-dev-python"

            assert len(rgh.jobs) == 1
            assert rgh.jobs[0].company == "MinhaEmpresa"

    asyncio.run(_run())
