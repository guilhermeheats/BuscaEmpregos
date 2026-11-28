"""Motor dos três fluxos de candidatura: Manual/Kanban, Assistida e Automação Direta."""

from __future__ import annotations

import queue
import threading
import webbrowser
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, TypeVar

from pydantic import BaseModel, Field

from busca_empregos.automation.browser import PersistentBrowserHandle, launch_login_session
from busca_empregos.automation.form_filler import FormFillResult, fill_application_form
from busca_empregos.models import (
    ApplicationMode,
    ApplicationRecord,
    ApplicationStatus,
    AppSettings,
    CandidateProfile,
    JobPosting,
    default_data_dir,
)
from busca_empregos.services.matcher import build_screening_answers, generate_cover_letter
from busca_empregos.storage.database import Database

_T = TypeVar("_T")


class _DedicatedBrowserActor:
    """Executa operações Playwright síncronas sempre na mesma thread (afinidade greenlet)."""

    def __init__(self) -> None:
        self._tasks: queue.Queue[
            tuple[Callable[[], object], queue.Queue[tuple[bool, object]]] | None
        ] = queue.Queue()
        self._thread = threading.Thread(
            target=self._loop, name="playwright-actor", daemon=True
        )
        self._thread.start()

    def _loop(self) -> None:
        while True:
            item = self._tasks.get()
            if item is None:
                break
            fn, reply = item
            try:
                res = fn()
                reply.put((True, res))
            except Exception as exc:
                reply.put((False, exc))

    def run(self, fn: Callable[[], _T]) -> _T:
        if threading.current_thread() is self._thread:
            return fn()
        reply: queue.Queue[tuple[bool, object]] = queue.Queue(maxsize=1)
        self._tasks.put((fn, reply))
        ok, payload = reply.get()
        if not ok:
            raise payload  # type: ignore[misc]
        return payload  # type: ignore[return-value]


class ApplyOutcome(BaseModel):
    """Resultado unificado de qualquer um dos três fluxos de candidatura."""

    status: ApplicationStatus
    mode_requested: ApplicationMode
    mode_executed: ApplicationMode
    completed: bool = False
    needs_user_confirmation: bool = False
    message: str
    filled_fields: list[str] = Field(default_factory=list)
    unmapped_required: list[str] = Field(default_factory=list)
    blocker: str | None = None
    screenshot_path: str = ""
    cover_letter: str = ""
    application: ApplicationRecord | None = None


class ApplyEngine:
    """Coordena preparação manual, candidatura assistida e automação direta."""

    def __init__(self, db: Database) -> None:
        self.db = db
        self._actor = _DedicatedBrowserActor()
        self._active_handle: PersistentBrowserHandle | None = None
        self._active_job_id: int | None = None

    def close_active_session(self) -> None:
        def _close() -> None:
            if self._active_handle is not None:
                self._active_handle.close()
                self._active_handle = None
                self._active_job_id = None

        self._actor.run(_close)

    def open_login_browser(self, settings: AppSettings, url: str) -> None:
        """Abre uma sessão persistente do navegador para o usuário autenticar em portais."""
        def _open() -> None:
            if self._active_handle is not None:
                self._active_handle.close()
                self._active_handle = None
                self._active_job_id = None
            self._active_handle = launch_login_session(settings, start_url=url)

        self._actor.run(_open)

    def has_active_session(self) -> bool:
        return self._active_handle is not None

    def active_job_id(self) -> int | None:
        return self._active_job_id

    # ------------------------------------------------------------------
    # Fluxo 1: Preparar candidatura + rastreador Kanban (envio manual)
    # ------------------------------------------------------------------
    def prepare_manual(
        self,
        job: JobPosting,
        profile: CandidateProfile,
        settings: AppSettings,
        *,
        open_browser: bool = True,
    ) -> ApplyOutcome:
        assert job.id is not None, "A vaga precisa estar salva no banco antes da candidatura."
        cover_letter = generate_cover_letter(job, profile, settings)
        answers = build_screening_answers(job, profile)

        record = self.db.upsert_application(
            ApplicationRecord(
                job_id=job.id,
                status=ApplicationStatus.PREPARING,
                mode=ApplicationMode.MANUAL_PREP,
                cover_letter=cover_letter,
                custom_answers=answers,
                last_log="Material preparado para envio manual (carta e respostas geradas).",
            )
        )
        if open_browser and job.target_apply_url:
            try:
                webbrowser.open(job.target_apply_url)
            except Exception:
                pass

        return ApplyOutcome(
            status=ApplicationStatus.PREPARING,
            mode_requested=ApplicationMode.MANUAL_PREP,
            mode_executed=ApplicationMode.MANUAL_PREP,
            completed=True,
            needs_user_confirmation=False,
            message=(
                "Carta e respostas preparadas e salvas no Kanban (coluna 'Preparando'). "
                "Conclua o envio no site e mova o card para 'Enviadas'."
            ),
            cover_letter=cover_letter,
            application=record,
        )

    # ------------------------------------------------------------------
    # Fluxo 2: Candidatura assistida com revisão antes do envio
    # ------------------------------------------------------------------
    def run_assisted(
        self,
        job: JobPosting,
        profile: CandidateProfile,
        settings: AppSettings,
    ) -> ApplyOutcome:
        return self._run_browser_flow(
            job=job,
            profile=profile,
            settings=settings,
            requested_mode=ApplicationMode.ASSISTED,
            allow_auto_submit=False,
        )

    # ------------------------------------------------------------------
    # Fluxo 3: Automação direta com fallback automático para assistida
    # ------------------------------------------------------------------
    def run_auto(
        self,
        job: JobPosting,
        profile: CandidateProfile,
        settings: AppSettings,
    ) -> ApplyOutcome:
        return self._run_browser_flow(
            job=job,
            profile=profile,
            settings=settings,
            requested_mode=ApplicationMode.AUTO,
            allow_auto_submit=True,
        )

    def confirm_assisted_submission(self, job_id: int) -> ApplyOutcome:
        """Confirma que o usuário revisou e enviou a candidatura no navegador."""
        self.close_active_session()
        record = self.db.update_application_status(
            job_id,
            ApplicationStatus.APPLIED,
            log_message="Envio confirmado manualmente pelo usuário após revisão assistida.",
        )
        return ApplyOutcome(
            status=ApplicationStatus.APPLIED,
            mode_requested=ApplicationMode.ASSISTED,
            mode_executed=ApplicationMode.ASSISTED,
            completed=True,
            needs_user_confirmation=False,
            message="Candidatura confirmada e movida para 'Enviadas' no Kanban!",
            application=record,
        )

    def _run_browser_flow(
        self,
        *,
        job: JobPosting,
        profile: CandidateProfile,
        settings: AppSettings,
        requested_mode: ApplicationMode,
        allow_auto_submit: bool,
    ) -> ApplyOutcome:
        return self._actor.run(
            lambda: self._run_browser_flow_on_actor(
                job=job,
                profile=profile,
                settings=settings,
                requested_mode=requested_mode,
                allow_auto_submit=allow_auto_submit,
            )
        )

    def _run_browser_flow_on_actor(
        self,
        *,
        job: JobPosting,
        profile: CandidateProfile,
        settings: AppSettings,
        requested_mode: ApplicationMode,
        allow_auto_submit: bool,
    ) -> ApplyOutcome:
        assert job.id is not None, "A vaga precisa estar salva no banco antes da candidatura."
        if self._active_handle is not None:
            self._active_handle.close()
            self._active_handle = None
            self._active_job_id = None

        cover_letter = generate_cover_letter(job, profile, settings)
        answers = build_screening_answers(job, profile)

        handle = PersistentBrowserHandle(settings, headless=False)
        try:
            ctx = handle.start()
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            page.goto(job.target_apply_url, wait_until="domcontentloaded", timeout=30000)
            page.wait_for_timeout(1800)
            fill_res: FormFillResult = fill_application_form(
                page, profile, cover_letter, answers
            )
        except Exception as exc:
            handle.close()
            record = self.db.upsert_application(
                ApplicationRecord(
                    job_id=job.id,
                    status=ApplicationStatus.PREPARING,
                    mode=requested_mode,
                    cover_letter=cover_letter,
                    custom_answers=answers,
                    last_log=f"Erro ao abrir página de candidatura: {exc}",
                )
            )
            return ApplyOutcome(
                status=ApplicationStatus.PREPARING,
                mode_requested=requested_mode,
                mode_executed=ApplicationMode.MANUAL_PREP,
                completed=False,
                message=f"Não foi possível automatizar a página ({exc}). Material salvo para envio manual.",
                cover_letter=cover_letter,
                application=record,
            )

        can_auto_submit = (
            allow_auto_submit
            and fill_res.blocker is None
            and len(fill_res.unmapped_required_fields) == 0
            and fill_res.submit_selector is not None
            and len(fill_res.filled_fields) > 0
        )

        if can_auto_submit and fill_res.submit_selector:
            try:
                page.locator(fill_res.submit_selector).first.click(timeout=5000)
                page.wait_for_timeout(2500)
                screenshot = self._save_screenshot(page, job.id)
                handle.close()
                record = self.db.upsert_application(
                    ApplicationRecord(
                        job_id=job.id,
                        status=ApplicationStatus.APPLIED,
                        mode=ApplicationMode.AUTO,
                        cover_letter=cover_letter,
                        custom_answers=answers,
                        screenshot_path=screenshot,
                        last_log=(
                            f"Automação direta enviada ({fill_res.ats_detected}). "
                            f"Campos preenchidos: {', '.join(fill_res.filled_fields)}."
                        ),
                    )
                )
                return ApplyOutcome(
                    status=ApplicationStatus.APPLIED,
                    mode_requested=requested_mode,
                    mode_executed=ApplicationMode.AUTO,
                    completed=True,
                    needs_user_confirmation=False,
                    message=(
                        f"Candidatura enviada automaticamente ({fill_res.ats_detected})! "
                        f"Campos preenchidos: {len(fill_res.filled_fields)}."
                    ),
                    filled_fields=fill_res.filled_fields,
                    screenshot_path=screenshot,
                    cover_letter=cover_letter,
                    application=record,
                )
            except Exception as exc:
                # Fallback limpo para modo assistido se o clique final falhar
                fill_res.blocker = f"submit_error: {exc}"

        # Modo assistido ou fallback automático da automação direta:
        # Mantém o navegador aberto para o usuário revisar/resolver CAPTCHA/login e confirmar envio.
        self._active_handle = handle
        self._active_job_id = job.id

        reasons: list[str] = []
        if fill_res.blocker == "captcha":
            reasons.append("CAPTCHA/verificação humana detectada")
        elif fill_res.blocker == "login":
            reasons.append("login necessário no portal")
        elif fill_res.blocker == "no_form":
            reasons.append("formulário não encontrado diretamente nesta URL")
        elif fill_res.blocker:
            reasons.append(fill_res.blocker)
        if fill_res.unmapped_required_fields:
            reasons.append(
                f"campos obrigatórios pendentes: {', '.join(fill_res.unmapped_required_fields)}"
            )
        if allow_auto_submit and not fill_res.submit_selector and not reasons:
            reasons.append("botão final de envio não identificado com segurança")

        fallback_note = (
            f"Fallback para Candidatura Assistida ({'; '.join(reasons)})."
            if allow_auto_submit and reasons
            else "Formulário preenchido para revisão assistida antes do envio."
        )

        record = self.db.upsert_application(
            ApplicationRecord(
                job_id=job.id,
                status=ApplicationStatus.PREPARING,
                mode=ApplicationMode.ASSISTED,
                cover_letter=cover_letter,
                custom_answers=answers,
                last_log=fallback_note,
            )
        )

        return ApplyOutcome(
            status=ApplicationStatus.PREPARING,
            mode_requested=requested_mode,
            mode_executed=ApplicationMode.ASSISTED,
            completed=False,
            needs_user_confirmation=True,
            message=(
                f"{fallback_note} Revise no navegador aberto, conclua o envio e clique em 'Confirmar Envio'."
            ),
            filled_fields=fill_res.filled_fields,
            unmapped_required=fill_res.unmapped_required_fields,
            blocker=fill_res.blocker,
            cover_letter=cover_letter,
            application=record,
        )

    @staticmethod
    def _save_screenshot(page, job_id: int) -> str:
        shots_dir = default_data_dir() / "screenshots"
        shots_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        out = shots_dir / f"apply_job_{job_id}_{stamp}.png"
        try:
            page.screenshot(path=str(out), full_page=False)
            return str(out)
        except Exception:
            return ""
