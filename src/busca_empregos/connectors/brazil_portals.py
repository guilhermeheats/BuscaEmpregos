"""Conectores para portais e fontes brasileiras (Gupy, Programathor, GitHub Vagas BR, LinkedIn BR, Indeed BR)."""

from __future__ import annotations

import asyncio
import json
from urllib.parse import quote_plus

import httpx
from bs4 import BeautifulSoup

from busca_empregos.automation.browser import (
    detect_page_blocker,
    open_persistent_context,
)
from busca_empregos.connectors.base import (
    JobConnector,
    html_to_text,
    infer_remote_type,
    matches_query,
)
from busca_empregos.models import ConnectorResult, JobPosting, RemoteType, SearchQuery


class GupyConnector(JobConnector):
    name = "gupy"
    display_name = "Gupy (Portal Brasil)"
    category = "brazil_portal"

    async def search(
        self, query: SearchQuery, client: httpx.AsyncClient
    ) -> ConnectorResult:
        term = query.keywords.strip() or "desenvolvedor"
        url = f"https://portal.gupy.io/job-search/term={quote_plus(term)}"
        try:
            resp = await client.get(url)
            resp.raise_for_status()
        except Exception as exc:
            return ConnectorResult(source=self.name, error=f"Gupy falhou: {exc}")

        soup = BeautifulSoup(resp.text, "html.parser")
        next_data_el = soup.find("script", id="__NEXT_DATA__")
        if not next_data_el or not next_data_el.string:
            return ConnectorResult(
                source=self.name,
                error="Gupy não retornou dados estruturados (__NEXT_DATA__).",
            )

        try:
            payload = json.loads(next_data_el.string)
            items = (
                payload.get("props", {})
                .get("pageProps", {})
                .get("initialJobList", {})
                .get("data", [])
            )
        except Exception as exc:
            return ConnectorResult(source=self.name, error=f"Erro ao parsear Gupy: {exc}")

        jobs: list[JobPosting] = []
        for item in items:
            title = self.safe_str(item.get("name"))
            job_url = self.safe_str(item.get("jobUrl"))
            if not title or not job_url:
                continue
            city = self.safe_str(item.get("city"))
            state = self.safe_str(item.get("state"))
            location = ", ".join(part for part in (city, state) if part)
            workplace = self.safe_str(item.get("workplaceType"))
            remote_map = {
                "remote": RemoteType.REMOTE,
                "hybrid": RemoteType.HYBRID,
                "on-site": RemoteType.ONSITE,
            }
            remote_type = remote_map.get(
                workplace.lower(), infer_remote_type(f"{workplace} {location} {title}")
            )
            if remote_type == RemoteType.REMOTE and not location:
                location = "Remoto - Brasil"

            tags: list[str] = []
            if workplace:
                tags.append(workplace)
            if item.get("disabilities"):
                tags.append("PcD")

            job = JobPosting(
                external_id=str(item.get("id") or job_url),
                source=self.name,
                title=title,
                company=self.safe_str(item.get("careerPageName")) or "Empresa Gupy",
                location=location,
                remote_type=remote_type,
                url=job_url,
                apply_url=job_url,
                description=html_to_text(self.safe_str(item.get("description"))),
                tags=tags,
                posted_at=self.safe_str(item.get("publishedDate")),
                raw_data=item,
            )
            if matches_query(job, query):
                jobs.append(job)
                if len(jobs) >= query.limit_per_source:
                    break

        return ConnectorResult(source=self.name, jobs=jobs)


class ProgramathorConnector(JobConnector):
    name = "programathor"
    display_name = "ProgramaThor (Brasil Tech)"
    category = "brazil_portal"

    async def search(
        self, query: SearchQuery, client: httpx.AsyncClient
    ) -> ConnectorResult:
        url = "https://programathor.com.br/jobs"
        if query.remote_only:
            url = "https://programathor.com.br/jobs-remoto"
        try:
            resp = await client.get(url)
            resp.raise_for_status()
        except Exception as exc:
            return ConnectorResult(source=self.name, error=f"ProgramaThor falhou: {exc}")

        soup = BeautifulSoup(resp.text, "html.parser")
        cards = soup.select(".cell-list")
        jobs: list[JobPosting] = []

        for card in cards:
            link = card.find("a", href=True)
            if not link:
                continue
            href = self.safe_str(link["href"])
            if "/jobs/" not in href:
                continue
            full_url = (
                href if href.startswith("http") else f"https://programathor.com.br{href}"
            )
            parts = list(card.stripped_strings)
            if not parts:
                continue
            title = parts[0]
            company = parts[1] if len(parts) > 1 else "Empresa ProgramaThor"
            meta_parts = parts[2:] if len(parts) > 2 else []
            location = meta_parts[0] if meta_parts else "Brasil"
            tags = [p for p in meta_parts[1:8] if len(p) <= 32]
            summary = " | ".join(meta_parts)

            job = JobPosting(
                external_id=href,
                source=self.name,
                title=title,
                company=company,
                location=location,
                remote_type=infer_remote_type(f"{title} {location} {summary}"),
                url=full_url,
                apply_url=full_url,
                description=summary,
                tags=tags,
                raw_data={"parts": parts},
            )
            if matches_query(job, query):
                jobs.append(job)
                if len(jobs) >= query.limit_per_source:
                    break

        return ConnectorResult(source=self.name, jobs=jobs)


class GitHubVagasBRConnector(JobConnector):
    name = "github_vagas_br"
    display_name = "GitHub Vagas BR (Comunidades)"
    category = "brazil_portal"

    async def _fetch_repo(
        self, repo: str, query: SearchQuery, client: httpx.AsyncClient
    ) -> list[JobPosting]:
        url = f"https://api.github.com/repos/{repo}/issues?state=open&per_page=15"
        resp = await client.get(url)
        if resp.status_code in (403, 404):
            return []
        resp.raise_for_status()
        issues = resp.json()
        if not isinstance(issues, list):
            return []

        out: list[JobPosting] = []
        for issue in issues:
            if "pull_request" in issue:
                continue
            title = self.safe_str(issue.get("title"))
            html_url = self.safe_str(issue.get("html_url"))
            if not title or not html_url:
                continue
            labels = [
                self.safe_str(lbl.get("name"))
                for lbl in (issue.get("labels") or [])
                if lbl.get("name")
            ]
            body = self.safe_str(issue.get("body"))
            company = repo.split("/")[0]
            if "@" in title:
                company = title.split("@", 1)[1].strip(" []|-") or company
            elif " na " in title.lower():
                idx = title.lower().rfind(" na ")
                company = title[idx + 4 :].strip(" []|-") or company

            job = JobPosting(
                external_id=f"{repo}#{issue.get('number')}",
                source=self.name,
                title=title,
                company=company,
                location="Brasil / Remoto" if "remoto" in f"{title} {' '.join(labels)}".lower() else "Brasil",
                remote_type=infer_remote_type(f"{title} {' '.join(labels)} {body[:300]}"),
                url=html_url,
                apply_url=html_url,
                description=body,
                tags=labels,
                posted_at=self.safe_str(issue.get("created_at")),
                raw_data={"repo": repo, "number": issue.get("number")},
            )
            if matches_query(job, query):
                out.append(job)
        return out

    async def search(
        self, query: SearchQuery, client: httpx.AsyncClient
    ) -> ConnectorResult:
        repos = [r.strip() for r in self.settings.github_repos if r.strip()]
        if not repos:
            return ConnectorResult(source=self.name, jobs=[])

        results = await asyncio.gather(
            *(self._fetch_repo(r, query, client) for r in repos),
            return_exceptions=True,
        )
        jobs: list[JobPosting] = []
        errors: list[str] = []
        for repo, res in zip(repos, results):
            if isinstance(res, Exception):
                errors.append(f"{repo}: {res}")
            else:
                jobs.extend(res)

        return ConnectorResult(
            source=self.name,
            jobs=jobs[: query.limit_per_source],
            error="; ".join(errors) if errors and not jobs else "",
        )


class LinkedInBRConnector(JobConnector):
    name = "linkedin_br"
    display_name = "LinkedIn Brasil (Sessão Playwright)"
    category = "browser_portal"
    requires_browser = True

    async def search(
        self, query: SearchQuery, client: httpx.AsyncClient
    ) -> ConnectorResult:
        del client
        keywords = quote_plus(query.keywords.strip() or "desenvolvedor")
        location = quote_plus(query.location.strip() or "Brasil")
        remote_param = "&f_WT=2" if query.remote_only else ""
        url = f"https://www.linkedin.com/jobs/search/?keywords={keywords}&location={location}{remote_param}"

        def _run_sync() -> ConnectorResult:
            with open_persistent_context(
                self.settings, headless=self.settings.headless_search
            ) as context:
                page = context.new_page()
                page.goto(url, wait_until="domcontentloaded", timeout=25000)
                page.wait_for_timeout(2000)

                blocker = detect_page_blocker(page)
                if blocker == "captcha":
                    return ConnectorResult(
                        source=self.name,
                        requires_captcha=True,
                        error="LinkedIn solicitou verificação de segurança/CAPTCHA. Resolva manualmente abrindo a sessão do navegador.",
                    )

                cards = page.locator(
                    "ul.jobs-search__results-list li, div.job-search-card, li.jobs-search-results__list-item"
                )
                count = min(cards.count(), query.limit_per_source)
                if count == 0 and ("login" in page.url or "authwall" in page.url):
                    return ConnectorResult(
                        source=self.name,
                        requires_login=True,
                        error="LinkedIn exige login ativo. Clique em 'Abrir Navegador para Login' em Fontes & Sessões.",
                    )

                jobs: list[JobPosting] = []
                for idx in range(count):
                    card = cards.nth(idx)
                    link_el = card.locator("a.base-card__full-link, a.job-card-list__title").first
                    title_el = card.locator("h3.base-search-card__title, a.job-card-list__title").first
                    company_el = card.locator("h4.base-search-card__subtitle, span.job-card-container__primary-description").first
                    loc_el = card.locator("span.job-search-card__location, li.job-card-container__metadata-item").first

                    href = link_el.get_attribute("href") if link_el.count() else ""
                    title = title_el.inner_text().strip() if title_el.count() else ""
                    company = company_el.inner_text().strip() if company_el.count() else "LinkedIn"
                    loc = loc_el.inner_text().strip() if loc_el.count() else "Brasil"
                    if not title or not href:
                        continue
                    clean_url = href.split("?")[0]
                    jobs.append(
                        JobPosting(
                            external_id=clean_url,
                            source=self.name,
                            title=title,
                            company=company,
                            location=loc,
                            remote_type=infer_remote_type(f"{title} {loc}"),
                            url=clean_url,
                            apply_url=clean_url,
                            description=f"Vaga coletada via sessão LinkedIn ({loc}). Abra a vaga para visualizar a descrição completa ou iniciar candidatura.",
                            tags=["LinkedIn BR"],
                        )
                    )
                return ConnectorResult(source=self.name, jobs=jobs)

        try:
            return await asyncio.to_thread(_run_sync)
        except Exception as exc:
            return ConnectorResult(source=self.name, error=f"LinkedIn BR falhou: {exc}")


class IndeedBRConnector(JobConnector):
    name = "indeed_br"
    display_name = "Indeed Brasil (Sessão Playwright)"
    category = "browser_portal"
    requires_browser = True

    async def search(
        self, query: SearchQuery, client: httpx.AsyncClient
    ) -> ConnectorResult:
        del client
        q = quote_plus(query.keywords.strip() or "desenvolvedor")
        loc = quote_plus(query.location.strip() or ("Remoto" if query.remote_only else "Brasil"))
        url = f"https://br.indeed.com/jobs?q={q}&l={loc}"

        def _run_sync() -> ConnectorResult:
            with open_persistent_context(
                self.settings, headless=self.settings.headless_search
            ) as context:
                page = context.new_page()
                page.goto(url, wait_until="domcontentloaded", timeout=25000)
                page.wait_for_timeout(2000)

                blocker = detect_page_blocker(page)
                if blocker == "captcha":
                    return ConnectorResult(
                        source=self.name,
                        requires_captcha=True,
                        error="Indeed solicitou verificação anti-bot/CAPTCHA. Abra a sessão do navegador para concluir manualmente.",
                    )
                if blocker == "login":
                    return ConnectorResult(
                        source=self.name,
                        requires_login=True,
                        error="Indeed solicitou login na sua sessão do navegador.",
                    )

                cards = page.locator("div.job_seen_beacon, td.resultContent")
                count = min(cards.count(), query.limit_per_source)
                jobs: list[JobPosting] = []
                for idx in range(count):
                    card = cards.nth(idx)
                    a = card.locator("h2.jobTitle a, a.jcs-JobTitle").first
                    if not a.count():
                        continue
                    href = a.get_attribute("href") or ""
                    full_url = href if href.startswith("http") else f"https://br.indeed.com{href}"
                    title = a.inner_text().strip()
                    comp_el = card.locator("[data-testid='company-name'], span.companyName").first
                    loc_el = card.locator("[data-testid='text-location'], div.companyLocation").first
                    company = comp_el.inner_text().strip() if comp_el.count() else "Indeed BR"
                    job_loc = loc_el.inner_text().strip() if loc_el.count() else "Brasil"
                    if not title:
                        continue
                    jobs.append(
                        JobPosting(
                            external_id=full_url,
                            source=self.name,
                            title=title,
                            company=company,
                            location=job_loc,
                            remote_type=infer_remote_type(f"{title} {job_loc}"),
                            url=full_url,
                            apply_url=full_url,
                            description=f"Vaga coletada no Indeed Brasil ({job_loc}).",
                            tags=["Indeed BR"],
                        )
                    )
                return ConnectorResult(source=self.name, jobs=jobs)

        try:
            return await asyncio.to_thread(_run_sync)
        except Exception as exc:
            return ConnectorResult(source=self.name, error=f"Indeed BR falhou: {exc}")
