"""Automação de navegador e fluxos de candidatura."""

from busca_empregos.automation.apply_engine import ApplyEngine, ApplyOutcome
from busca_empregos.automation.browser import (
    PersistentBrowserHandle,
    detect_page_blocker,
    launch_login_session,
    open_persistent_context,
    resolve_browser_executable,
)
from busca_empregos.automation.form_filler import FormFillResult, fill_application_form

__all__ = [
    "ApplyEngine",
    "ApplyOutcome",
    "FormFillResult",
    "PersistentBrowserHandle",
    "detect_page_blocker",
    "fill_application_form",
    "launch_login_session",
    "open_persistent_context",
    "resolve_browser_executable",
]
