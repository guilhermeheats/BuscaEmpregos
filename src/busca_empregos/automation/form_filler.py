"""Motor de detecção e preenchimento de formulários de candidatura (PT-BR e EN)."""

from __future__ import annotations

import re
from pathlib import Path

from playwright.sync_api import Locator, Page
from pydantic import BaseModel, Field

from busca_empregos.automation.browser import detect_page_blocker
from busca_empregos.models import CandidateProfile


class FormFillResult(BaseModel):
    """Resumo detalhado do preenchimento de formulário em uma página."""

    ats_detected: str = "generic"
    filled_fields: list[str] = Field(default_factory=list)
    unmapped_required_fields: list[str] = Field(default_factory=list)
    blocker: str | None = None
    submit_selector: str | None = None
    total_controls_seen: int = 0


def detect_ats(url: str) -> str:
    low = (url or "").lower()
    if "greenhouse.io" in low:
        return "greenhouse"
    if "lever.co" in low:
        return "lever"
    if "gupy.io" in low:
        return "gupy"
    if "linkedin.com" in low:
        return "linkedin"
    if "indeed.com" in low:
        return "indeed"
    return "generic"


# Mapeamento declarativo: (identificador, lista de palavras-chave no label/name/placeholder)
FIELD_MATCHERS: list[tuple[str, tuple[str, ...]]] = [
    ("first_name", ("first name", "primeiro nome", "given name", "first_name")),
    ("last_name", ("last name", "sobrenome", "family name", "last_name")),
    ("full_name", ("full name", "nome completo", "seu nome", "name", "nome")),
    ("email", ("e-mail", "email", "mail")),
    ("phone", ("telefone", "celular", "whatsapp", "phone", "mobile", "fone")),
    ("linkedin", ("linkedin",)),
    ("github", ("github",)),
    ("portfolio", ("portfolio", "portfólio", "website", "site pessoal", "url")),
    ("city", ("cidade", "city", "localização", "location", "endereço", "address")),
    ("salary", ("pretensão", "pretensao", "salary", "remuneração", "salário")),
    ("cover_letter", ("carta", "cover letter", "apresentação", "sobre você", "why", "por que", "additional information", "informações adicionais")),
]


def _extract_field_descriptor(page: Page, el: Locator) -> tuple[str, str, bool]:
    """Retorna (texto_descritivo, input_type, is_required) para um controle HTML."""
    attrs = el.evaluate(
        """(node) => {
            const id = node.id || '';
            let labelText = '';
            if (id) {
                const lbl = document.querySelector(`label[for="${CSS.escape(id)}"]`);
                if (lbl) labelText = lbl.innerText || '';
            }
            if (!labelText) {
                const parentLabel = node.closest('label');
                if (parentLabel) labelText = parentLabel.innerText || '';
            }
            const tag = node.tagName.toLowerCase();
            const type = (node.getAttribute('type') || (tag === 'textarea' ? 'textarea' : tag)).toLowerCase();
            const descriptor = [
                labelText,
                node.getAttribute('aria-label') || '',
                node.getAttribute('placeholder') || '',
                node.getAttribute('name') || '',
                id,
            ].join(' ').trim();
            const required = Boolean(
                node.required ||
                node.getAttribute('aria-required') === 'true' ||
                (labelText && labelText.includes('*'))
            );
            return { descriptor, type, required };
        }"""
    )
    return attrs["descriptor"], attrs["type"], bool(attrs["required"])


def resolve_field_value(
    descriptor: str,
    profile: CandidateProfile,
    cover_letter: str,
    answers: dict[str, str],
) -> tuple[str, str] | None:
    """Mapeia um descritor de campo HTML para (nome_lógico, valor) usando perfil e respostas."""
    low = re.sub(r"\s+", " ", descriptor.lower()).strip()
    if not low:
        return None

    parts = profile.full_name.strip().split()
    first_name = parts[0] if parts else ""
    last_name = " ".join(parts[1:]) if len(parts) > 1 else ""

    value_map = {
        "first_name": first_name,
        "last_name": last_name,
        "full_name": profile.full_name.strip(),
        "email": profile.email.strip(),
        "phone": profile.phone.strip(),
        "linkedin": profile.linkedin_url.strip(),
        "github": profile.github_url.strip(),
        "portfolio": profile.portfolio_url.strip(),
        "city": profile.city_state.strip(),
        "salary": profile.expected_salary.strip() or answers.get("pretensao_salarial", ""),
        "cover_letter": cover_letter.strip(),
    }

    for field_key, keywords in FIELD_MATCHERS:
        if any(kw in low for kw in keywords):
            val = value_map.get(field_key, "")
            if val:
                return field_key, val
            return field_key, ""

    # Tenta casar com perguntas de triagem configuradas pelo usuário
    for q_key, q_val in answers.items():
        tokens = [t for t in re.split(r"[_\s]+", q_key.lower()) if len(t) >= 4]
        if tokens and any(t in low for t in tokens):
            return q_key, q_val

    return None


def find_apply_entry_button(page: Page) -> Locator | None:
    """Localiza botão inicial de 'Candidatar-se / Apply' caso a página ainda não mostre o formulário."""
    candidates = [
        "button:has-text('Candidatar-se')",
        "a:has-text('Candidatar-se')",
        "button:has-text('Apply now')",
        "a:has-text('Apply for this job')",
        "button:has-text('Easy Apply')",
        "button:has-text('Candidatura simplificada')",
    ]
    for sel in candidates:
        try:
            loc = page.locator(sel).first
            if loc.count() > 0 and loc.is_visible():
                return loc
        except Exception:
            continue
    return None


def find_submit_selector(page: Page) -> str | None:
    """Identifica o botão final de envio do formulário."""
    candidates = [
        "button[type='submit']:visible",
        "input[type='submit']:visible",
        "button:has-text('Enviar candidatura'):visible",
        "button:has-text('Finalizar candidatura'):visible",
        "button:has-text('Submit application'):visible",
        "button:has-text('Submit Application'):visible",
        "button:has-text('Enviar'):visible",
    ]
    for sel in candidates:
        try:
            if page.locator(sel).count() > 0:
                return sel
        except Exception:
            continue
    return None


def fill_application_form(
    page: Page,
    profile: CandidateProfile,
    cover_letter: str,
    answers: dict[str, str],
) -> FormFillResult:
    """Analisa e preenche campos de formulário visíveis na página atual."""
    ats = detect_ats(page.url)
    blocker = detect_page_blocker(page)
    if blocker:
        return FormFillResult(ats_detected=ats, blocker=blocker)

    # Se estiver na página de descrição da vaga sem formulário, tenta abrir o formulário
    form_controls = page.locator("form input:visible, form textarea:visible, form select:visible")
    if form_controls.count() == 0:
        entry_btn = find_apply_entry_button(page)
        if entry_btn is not None:
            try:
                entry_btn.click(timeout=5000)
                page.wait_for_timeout(1500)
            except Exception:
                pass

    blocker = detect_page_blocker(page)
    if blocker:
        return FormFillResult(ats_detected=ats, blocker=blocker)

    filled: list[str] = []
    unmapped_required: list[str] = []

    # 1. Upload de currículo (<input type="file">)
    file_inputs = page.locator("input[type='file']")
    if file_inputs.count() > 0 and profile.resume_path.strip():
        resume_file = Path(profile.resume_path.strip())
        if resume_file.is_file():
            try:
                file_inputs.first.set_input_files(str(resume_file))
                filled.append(f"curriculo ({resume_file.name})")
            except Exception:
                pass

    # 2. Campos de texto e textarea visíveis
    controls = page.locator("input:visible, textarea:visible")
    total_controls = controls.count()
    skip_types = {"hidden", "submit", "button", "reset", "file", "checkbox", "radio", "search"}

    for idx in range(total_controls):
        el = controls.nth(idx)
        try:
            descriptor, input_type, is_required = _extract_field_descriptor(page, el)
        except Exception:
            continue
        if input_type in skip_types:
            continue

        resolved = resolve_field_value(descriptor, profile, cover_letter, answers)
        if resolved is None:
            if is_required:
                unmapped_required.append(descriptor[:60] or f"campo_{idx}")
            continue

        field_key, value = resolved
        if not value:
            if is_required:
                unmapped_required.append(field_key)
            continue

        try:
            current = el.input_value(timeout=1000)
        except Exception:
            current = ""

        if not current.strip():
            try:
                el.fill(value, timeout=2000)
                filled.append(field_key)
            except Exception:
                if is_required:
                    unmapped_required.append(field_key)
        else:
            filled.append(f"{field_key} (mantido)")

    submit_sel = find_submit_selector(page)
    if total_controls == 0 and not filled and file_inputs.count() == 0:
        return FormFillResult(
            ats_detected=ats,
            blocker="no_form",
            total_controls_seen=0,
        )

    return FormFillResult(
        ats_detected=ats,
        filled_fields=filled,
        unmapped_required_fields=unmapped_required,
        blocker=None,
        submit_selector=submit_sel,
        total_controls_seen=total_controls,
    )
