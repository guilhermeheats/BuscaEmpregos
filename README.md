# BuscaEmpregos — Hub Inteligente de Vagas

Aplicação desktop em **Tauri v2 (Rust) + React + TypeScript + Tailwind CSS**, apoiada por um núcleo Python local para automação Playwright, extração de currículo PDF e persistência criptografada com **SQLCipher (AES-256)**.

## Funcionalidades Principais

- **Checklist Guiado de Configuração**: indica exatamente o que falta configurar para enviar currículos (dados de contato, currículo PDF, profissão/skills, localização e sessões dos portais).
- **Filtros Intuitivos**:
  - **Tags clicáveis** com contagem de vagas;
  - **Profissão / Área** (`Backend`, `Frontend`, `Full-Stack`, `Dados & IA`, `DevOps & Cloud`, `QA & Testes`, `Mobile`, `Produto & Design`, `Segurança`);
  - **Modalidade** (`Todas`, `Remoto`, `Híbrido`, `Presencial`);
  - **Pretensão Salarial** mínima em `R$/mês` (com opção de incluir ou ocultar vagas sem salário divulgado);
  - **Distância Geográfica em km** (Haversine a partir da sua cidade/coordenadas).
- **Fontes de Vagas**:
  - **APIs Públicas & Boards Abertos**: Remotive, Arbeitnow, RemoteOK, Greenhouse, Lever.
  - **Portais Brasileiros**: Gupy, ProgramaThor, GitHub Vagas BR (`backend-br/vagas`, `frontendbr/vagas`, `react-brasil/vagas`, `qa-brasil/vagas`), LinkedIn BR e Indeed BR (via sessão persistente no Chromium).
- **Os Três Fluxos de Candidatura**:
  1. **Preparar & Rastrear (Manual + Kanban)**
  2. **Candidatura Assistida (preenche campos + PDF e pausa para revisão)**
  3. **Automação Direta (envia formulários compatíveis e faz fallback automático para Assistida se houver CAPTCHA, login ou pergunta não mapeada)**
- **Banco SQLite Criptografado (SQLCipher AES-256)**: desbloqueio por senha mestra ou Keyring do sistema, troca de senha (`rekey`) e migração automática de bancos em texto puro.

## Como Executar (Tauri Desktop App)

```bash
npm run dev
```

*(Ou para gerar o executável de produção: `npm run build`.)*

*(Alternativa em PySide6 nativo ainda disponível via `uv run python main.py`.)*

## Testes

```bash
# Backend Python + SQLCipher + Playwright + Bridge
QT_QPA_PLATFORM=offscreen uv run pytest -v

# Frontend TypeScript + React (Vitest)
npm --prefix frontend test

# Build de produção do frontend e verificação Rust/Tauri
npm --prefix frontend run build && cargo check --manifest-path src-tauri/Cargo.toml
```
