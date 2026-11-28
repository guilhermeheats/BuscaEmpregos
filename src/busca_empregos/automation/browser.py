"""Gerenciamento de navegador Playwright persistente e detecção de bloqueios."""

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from playwright.sync_api import BrowserContext, Page, Playwright, sync_playwright

from busca_empregos.models import AppSettings, default_data_dir


def resolve_browser_executable(settings: AppSettings) -> str | None:
    """Seleciona o executável Chromium/Chrome disponível sem exigir download extra."""
    candidates = [
        settings.browser_executable.strip(),
        "/usr/bin/chromium",
        "/usr/bin/chromium-browser",
        "/usr/bin/google-chrome",
    ]
    for path in candidates:
        if path and Path(path).is_file():
            return path
    return None


def resolve_profile_dir(settings: AppSettings) -> Path:
    raw = settings.browser_profile_dir.strip()
    path = Path(raw) if raw else default_data_dir() / "browser_profile"
    path.mkdir(parents=True, exist_ok=True)
    return path


class PersistentBrowserHandle:
    """Mantém uma sessão Chromium persistente viva para fluxos interativos/assistidos."""

    def __init__(self, settings: AppSettings, *, headless: bool = False) -> None:
        self.settings = settings
        self.headless = headless
        self._pw: Playwright | None = None
        self.context: BrowserContext | None = None

    def start(self) -> BrowserContext:
        if self.context is not None:
            return self.context
        self._pw = sync_playwright().start()
        profile_dir = resolve_profile_dir(self.settings)
        executable = resolve_browser_executable(self.settings)
        kwargs: dict = {
            "user_data_dir": str(profile_dir),
            "headless": self.headless,
            "viewport": {"width": 1280, "height": 840},
            "locale": "pt-BR",
        }
        if executable:
            kwargs["executable_path"] = executable
        self.context = self._pw.chromium.launch_persistent_context(**kwargs)
        return self.context

    def close(self) -> None:
        try:
            if self.context is not None:
                self.context.close()
        except Exception:
            pass
        finally:
            self.context = None
        try:
            if self._pw is not None:
                self._pw.stop()
        except Exception:
            pass
        finally:
            self._pw = None


@contextmanager
def open_persistent_context(
    settings: AppSettings, *, headless: bool = False
) -> Iterator[BrowserContext]:
    """Context manager curto para tarefas automáticas que fecham o navegador ao concluir."""
    handle = PersistentBrowserHandle(settings, headless=headless)
    try:
        yield handle.start()
    finally:
        handle.close()


def detect_page_blocker(page: Page) -> str | None:
    """Detecta CAPTCHA, anti-bot ou parede de login sem tentar contorná-los."""
    url_low = (page.url or "").lower()

    captcha_selectors = [
        "iframe[src*='recaptcha']",
        "iframe[src*='hcaptcha']",
        "iframe[src*='challenges.cloudflare.com']",
        "div.g-recaptcha",
        "div.h-captcha",
        "#cf-turnstile-wrapper",
        "[data-testid='captcha']",
    ]
    for sel in captcha_selectors:
        try:
            if page.locator(sel).count() > 0:
                return "captcha"
        except Exception:
            continue

    try:
        body_text = (page.locator("body").inner_text(timeout=2000) or "").lower()
    except Exception:
        body_text = ""

    if any(
        marker in body_text
        for marker in (
            "verify you are human",
            "verifique que você é humano",
            "não sou um robô",
            "security verification",
            "unusual traffic",
        )
    ):
        return "captcha"

    if any(tok in url_low for tok in ("/login", "/signin", "/authwall", "checkpoint/challenge")):
        return "login"

    # Só classifica como login se houver campo de senha e nenhum formulário de candidatura visível
    try:
        has_password = page.locator("input[type='password']:visible").count() > 0
        has_apply_inputs = (
            page.locator("input[type='file'], textarea, input[name*='resume' i]").count() > 0
        )
        if has_password and not has_apply_inputs:
            return "login"
    except Exception:
        pass

    return None


def launch_login_session(
    settings: AppSettings,
    start_url: str = "https://www.linkedin.com/login",
) -> PersistentBrowserHandle:
    """Abre o navegador visível com perfil persistente para o usuário autenticar nos portais."""
    handle = PersistentBrowserHandle(settings, headless=False)
    ctx = handle.start()
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    page.goto(start_url, wait_until="domcontentloaded", timeout=25000)
    return handle
