# BuscaEmpregos (Desktop App — Python / PySide6 / Playwright)

Aplicação desktop **100% sem Node.js** para buscar, ranquear, preparar e se candidatar a vagas de emprego, com suporte a APIs públicas, boards ATS e portais brasileiros.

## Stack

- **Interface Desktop**: Python 3.13+ e **PySide6 (Qt 6)**
- **Persistência Local Criptografada**: **SQLCipher (AES-256)** via `sqlcipher3-binary` (`~/.local/share/buscaempregos/busca_empregos.db`), com desbloqueio por senha mestra ou Keyring do sistema operacional (`keyring`) e migração automática de bancos SQLite em texto puro.
- **Automação de Navegador**: **Playwright (Python)** usando `/usr/bin/chromium` (ou navegador compatível) com sessão persistente
- **HTTP / Parsing**: `httpx`, `beautifulsoup4`, `pypdf`, `pydantic`

## Fontes de Vagas Suportadas

- **APIs Públicas & Boards Abertos**: Remotive, Arbeitnow, RemoteOK, Greenhouse Boards, Lever Postings
- **Portais e Comunidades Brasileiras**: Gupy, ProgramaThor, GitHub Vagas BR (`backend-br/vagas`, `frontendbr/vagas`, etc.), além de LinkedIn Brasil e Indeed Brasil via sessão autenticada no navegador

## Os Três Fluxos de Candidatura

1. **Preparar & Rastrear (Manual + Kanban)**: gera carta de apresentação e respostas de triagem, abre o link da vaga e organiza o pipeline no quadro Kanban (`Salvas`, `Preparando`, `Enviadas`, `Entrevista`, `Proposta`, `Rejeitadas`).
2. **Candidatura Assistida (com Revisão)**: abre o navegador persistente, preenche automaticamente os campos detectados e envia o currículo PDF, pausando antes do envio para você revisar, resolver eventuais CAPTCHAs/2FA e confirmar.
3. **Automação Direta (com Fallback Assistido)**: preenche e envia automaticamente formulários compatíveis sem bloqueios; caso encontre CAPTCHA, parede de login ou pergunta obrigatória não mapeada, faz fallback imediato para a Candidatura Assistida.

## Como Executar

```bash
uv run python main.py
```

## Testes

```bash
QT_QPA_PLATFORM=offscreen uv run pytest -v
```
