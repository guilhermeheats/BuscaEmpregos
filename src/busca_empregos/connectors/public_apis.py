"""Conectores para APIs públicas e boards abertos (Remotive, Arbeitnow, RemoteOK, Greenhouse, Lever)."""

from __future__ import annotations

import asyncio
from typing import Any

import httpx

from busca_empregos.connectors.base import (
    JobConnector,
    html_to_text,
    infer_remote_type,
    matches_query,
)
from busca_empregos.models import ConnectorResult, JobPosting, RemoteType, SearchQuery


class RemotiveConnector(JobConnector):
    name = "remotive"
    display_name = "Remotive (Remoto Global)"
    category = "public_api"

    async def search(
        self, query: SearchQuery, client: httpx.AsyncClient
    ) -> ConnectorResult:
        params: dict[str, Any] = {"limit": max(query.limit_per_source, 30)}
        if query.keywords.strip():
            params["search"] = query.keywords.strip()

        try:
            resp = await client.get("https://remotive.com/api/remote-jobs", params=params)
            resp.raise_for_status()
            payload = resp.json()
        except Exception as exc:
            return ConnectorResult(source=self.name, error=f"Remotive falhou: {exc}")

        jobs: list[JobPosting] = []
        for item in payload.get("jobs", []):
            title = self.safe_str(item.get("title"))
            url = self.safe_str(item.get("url"))
            if not title or not url:
                continue
            tags = [str(t) for t in (item.get("tags") or []) if t]
            category = self.safe_str(item.get("category"))
            if category and category not in tags:
                tags.insert(0, category)
            job = JobPosting(
                external_id=str(item.get("id") or url),
                source=self.name,
                title=title,
                company=self.safe_str(item.get("company_name")) or "Empresa não informada",
                location=self.safe_str(item.get("candidate_required_location")) or "Remoto",
                remote_type=RemoteType.REMOTE,
                salary_text=self.safe_str(item.get("salary")),
                url=url,
                apply_url=url,
                description=html_to_text(self.safe_str(item.get("description"))),
                tags=tags,
                posted_at=self.safe_str(item.get("publication_date")),
                raw_data=item,
            )
            if matches_query(job, query):
                jobs.append(job)
                if len(jobs) >= query.limit_per_source:
                    break

        return ConnectorResult(source=self.name, jobs=jobs)


class ArbeitnowConnector(JobConnector):
    name = "arbeitnow"
    display_name = "Arbeitnow (API Aberta)"
    category = "public_api"

    async def search(
        self, query: SearchQuery, client: httpx.AsyncClient
    ) -> ConnectorResult:
        try:
            resp = await client.get("https://www.arbeitnow.com/api/job-board-api")
            resp.raise_for_status()
            payload = resp.json()
        except Exception as exc:
            return ConnectorResult(source=self.name, error=f"Arbeitnow falhou: {exc}")

        jobs: list[JobPosting] = []
        for item in payload.get("data", []):
            title = self.safe_str(item.get("title"))
            url = self.safe_str(item.get("url"))
            if not title or not url:
                continue
            is_remote = bool(item.get("remote"))
            location = self.safe_str(item.get("location")) or ("Remoto" if is_remote else "")
            remote_type = RemoteType.REMOTE if is_remote else infer_remote_type(location)
            job = JobPosting(
                external_id=self.safe_str(item.get("slug")) or url,
                source=self.name,
                title=title,
                company=self.safe_str(item.get("company_name")) or "Empresa não informada",
                location=location,
                remote_type=remote_type,
                url=url,
                apply_url=url,
                description=html_to_text(self.safe_str(item.get("description"))),
                tags=[str(t) for t in (item.get("tags") or []) if t],
                posted_at=self.safe_str(item.get("created_at")),
                raw_data=item,
            )
            if matches_query(job, query):
                jobs.append(job)
                if len(jobs) >= query.limit_per_source:
                    break

        return ConnectorResult(source=self.name, jobs=jobs)


class RemoteOKConnector(JobConnector):
    name = "remoteok"
    display_name = "RemoteOK (API Aberta)"
    category = "public_api"

    async def search(
        self, query: SearchQuery, client: httpx.AsyncClient
    ) -> ConnectorResult:
        try:
            resp = await client.get("https://remoteok.com/api")
            resp.raise_for_status()
            payload = resp.json()
        except Exception as exc:
            return ConnectorResult(source=self.name, error=f"RemoteOK falhou: {exc}")

        if not isinstance(payload, list):
            return ConnectorResult(source=self.name, error="Formato inesperado do RemoteOK")

        jobs: list[JobPosting] = []
        for item in payload:
            if not isinstance(item, dict) or "position" not in item:
                continue
            title = self.safe_str(item.get("position"))
            url = self.safe_str(item.get("url"))
            if not title or not url:
                continue
            salary_min = item.get("salary_min")
            salary_max = item.get("salary_max")
            salary_text = ""
            if salary_min or salary_max:
                salary_text = f"USD {salary_min or '?'} - {salary_max or '?'}"
            job = JobPosting(
                external_id=str(item.get("id") or url),
                source=self.name,
                title=title,
                company=self.safe_str(item.get("company")) or "Empresa não informada",
                location=self.safe_str(item.get("location")) or "Remoto",
                remote_type=RemoteType.REMOTE,
                salary_text=salary_text,
                url=url,
                apply_url=self.safe_str(item.get("apply_url")) or url,
                description=html_to_text(self.safe_str(item.get("description"))),
                tags=[str(t) for t in (item.get("tags") or []) if t],
                posted_at=self.safe_str(item.get("date")),
                raw_data=item,
            )
            if matches_query(job, query):
                jobs.append(job)
                if len(jobs) >= query.limit_per_source:
                    break

        return ConnectorResult(source=self.name, jobs=jobs)


class GreenhouseConnector(JobConnector):
    name = "greenhouse"
    display_name = "Greenhouse (Boards de Empresas)"
    category = "ats_board"

    async def _fetch_board(
        self, board: str, query: SearchQuery, client: httpx.AsyncClient
    ) -> list[JobPosting]:
        url = f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true"
        resp = await client.get(url)
        if resp.status_code == 404:
            return []
        resp.raise_for_status()
        payload = resp.json()
        out: list[JobPosting] = []
        for item in payload.get("jobs", []):
            title = self.safe_str(item.get("title"))
            abs_url = self.safe_str(item.get("absolute_url"))
            if not title or not abs_url:
                continue
            loc = self.safe_str((item.get("location") or {}).get("name"))
            depts = [
                self.safe_str(d.get("name"))
                for d in (item.get("departments") or [])
                if d.get("name")
            ]
            job = JobPosting(
                external_id=f"{board}:{item.get('id')}",
                source=self.name,
                title=title,
                company=board.capitalize(),
                location=loc,
                remote_type=infer_remote_type(f"{title} {loc}"),
                url=abs_url,
                apply_url=abs_url,
                description=html_to_text(self.safe_str(item.get("content"))),
                tags=depts,
                posted_at=self.safe_str(item.get("updated_at")),
                raw_data=item,
            )
            if matches_query(job, query):
                out.append(job)
        return out

    async def search(
        self, query: SearchQuery, client: httpx.AsyncClient
    ) -> ConnectorResult:
        boards = [b.strip() for b in self.settings.greenhouse_boards if b.strip()]
        if not boards:
            return ConnectorResult(source=self.name, jobs=[])

        results = await asyncio.gather(
            *(self._fetch_board(b, query, client) for b in boards),
            return_exceptions=True,
        )
        jobs: list[JobPosting] = []
        errors: list[str] = []
        for board, res in zip(boards, results):
            if isinstance(res, Exception):
                errors.append(f"{board}: {res}")
            else:
                jobs.extend(res)

        return ConnectorResult(
            source=self.name,
            jobs=jobs[: query.limit_per_source],
            error="; ".join(errors) if errors and not jobs else "",
        )


class LeverConnector(JobConnector):
    name = "lever"
    display_name = "Lever (Boards de Empresas)"
    category = "ats_board"

    async def _fetch_board(
        self, board: str, query: SearchQuery, client: httpx.AsyncClient
    ) -> list[JobPosting]:
        url = f"https://api.lever.co/v0/postings/{board}?mode=json"
        resp = await client.get(url)
        if resp.status_code == 404:
            return []
        resp.raise_for_status()
        payload = resp.json()
        if not isinstance(payload, list):
            return []

        out: list[JobPosting] = []
        for item in payload:
            title = self.safe_str(item.get("text"))
            hosted_url = self.safe_str(item.get("hostedUrl"))
            if not title or not hosted_url:
                continue
            cats = item.get("categories") or {}
            loc = self.safe_str(cats.get("location"))
            workplace = self.safe_str(item.get("workplaceType"))
            tags = [
                self.safe_str(cats.get(k))
                for k in ("team", "department", "commitment")
                if cats.get(k)
            ]
            desc = html_to_text(
                self.safe_str(item.get("description"))
                + "\n"
                + self.safe_str(item.get("additional"))
            )
            job = JobPosting(
                external_id=f"{board}:{item.get('id')}",
                source=self.name,
                title=title,
                company=board.capitalize(),
                location=loc,
                remote_type=infer_remote_type(f"{workplace} {loc} {title}"),
                url=hosted_url,
                apply_url=self.safe_str(item.get("applyUrl")) or hosted_url,
                description=desc,
                tags=tags,
                posted_at=str(item.get("createdAt") or ""),
                raw_data=item,
            )
            if matches_query(job, query):
                out.append(job)
        return out

    async def search(
        self, query: SearchQuery, client: httpx.AsyncClient
    ) -> ConnectorResult:
        boards = [b.strip() for b in self.settings.lever_boards if b.strip()]
        if not boards:
            return ConnectorResult(source=self.name, jobs=[])

        results = await asyncio.gather(
            *(self._fetch_board(b, query, client) for b in boards),
            return_exceptions=True,
        )
        jobs: list[JobPosting] = []
        errors: list[str] = []
        for board, res in zip(boards, results):
            if isinstance(res, Exception):
                errors.append(f"{board}: {res}")
            else:
                jobs.extend(res)

        return ConnectorResult(
            source=self.name,
            jobs=jobs[: query.limit_per_source],
            error="; ".join(errors) if errors and not jobs else "",
        )
