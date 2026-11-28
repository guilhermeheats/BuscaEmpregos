import { Globe, LogIn, Save, XCircle } from "lucide-react";
import { useEffect, useState } from "react";
import { bridgeCall } from "../api/tauriBridge";
import type { AppSettings, AppState } from "../types";

interface Props {
  state: AppState;
  onStateUpdated: (next: AppState) => void;
  onNotify: (msg: string) => void;
}

export function SourcesPortalsView({ state, onStateUpdated, onNotify }: Props) {
  const [settings, setSettings] = useState<AppSettings>(state.settings);
  const [ghBoards, setGhBoards] = useState(
    state.settings.greenhouse_boards.join(", "),
  );
  const [leverBoards, setLeverBoards] = useState(
    state.settings.lever_boards.join(", "),
  );
  const [githubRepos, setGithubRepos] = useState(
    state.settings.github_repos.join(", "),
  );

  useEffect(() => {
    setSettings(state.settings);
    setGhBoards(state.settings.greenhouse_boards.join(", "));
    setLeverBoards(state.settings.lever_boards.join(", "));
    setGithubRepos(state.settings.github_repos.join(", "));
  }, [state.settings]);

  function toggleConnector(name: string) {
    setSettings((prev) => {
      const exists = prev.enabled_connectors.includes(name);
      return {
        ...prev,
        enabled_connectors: exists
          ? prev.enabled_connectors.filter((c) => c !== name)
          : [...prev.enabled_connectors, name],
      };
    });
  }

  async function handleSave() {
    const payload: AppSettings = {
      ...settings,
      greenhouse_boards: ghBoards
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean),
      lever_boards: leverBoards
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean),
      github_repos: githubRepos
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean),
    };
    const next = await bridgeCall<AppState>("save_settings", {
      settings: payload,
    });
    onStateUpdated(next);
    onNotify("Fontes e conectores salvos.");
  }

  async function openLogin(url: string) {
    await bridgeCall("open_login", { url });
    onNotify(
      `Navegador persistente aberto em ${url}. Faça login e clique em 'Fechar Navegador'.`,
    );
  }

  async function closeLogin() {
    await bridgeCall("close_browser", {});
    onNotify("Sessão fechada com cookies salvos.");
  }

  return (
    <div className="space-y-5 max-w-5xl pb-8">
      <section className="rounded-2xl surface-card p-5 space-y-4">
        <div className="flex items-center gap-2">
          <Globe className="w-4 h-4 text-indigo-400" />
          <h2 className="text-sm font-bold text-slate-100 uppercase tracking-wider">
            Fontes de Vagas (APIs Públicas, Boards ATS & Portais Brasileiros)
          </h2>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
          {state.connectors.map((c) => {
            const active = settings.enabled_connectors.includes(c.name);
            return (
              <label
                key={c.name}
                className={`rounded-xl border p-3 flex items-start gap-2.5 cursor-pointer transition ${
                  active
                    ? "bg-indigo-950/30 border-indigo-500/50"
                    : "bg-slate-950/50 border-slate-800/80"
                }`}
              >
                <input
                  type="checkbox"
                  checked={active}
                  onChange={() => toggleConnector(c.name)}
                  className="mt-0.5 rounded border-slate-700 bg-slate-900 accent-indigo-500"
                />
                <div>
                  <div className="text-xs font-semibold text-slate-100">
                    {c.display_name}
                  </div>
                  {c.requires_browser && (
                    <div className="text-[11px] text-amber-300 mt-0.5">
                      Usa sua sessão autenticada do Chromium
                    </div>
                  )}
                </div>
              </label>
            );
          })}
        </div>
      </section>

      <section className="rounded-2xl surface-card p-5 space-y-3 text-xs">
        <h3 className="text-xs font-bold text-indigo-300 uppercase tracking-wider">
          Boards de Empresas & Repositórios BR
        </h3>
        <label className="block space-y-1">
          <span className="text-slate-400">Greenhouse Boards (slugs):</span>
          <input
            type="text"
            value={ghBoards}
            onChange={(e) => setGhBoards(e.target.value)}
            className="w-full rounded-xl input-pro px-3 py-2 text-slate-100"
          />
        </label>
        <label className="block space-y-1">
          <span className="text-slate-400">Lever Boards (slugs):</span>
          <input
            type="text"
            value={leverBoards}
            onChange={(e) => setLeverBoards(e.target.value)}
            className="w-full rounded-xl input-pro px-3 py-2 text-slate-100"
          />
        </label>
        <label className="block space-y-1">
          <span className="text-slate-400">GitHub Vagas BR (owner/repo):</span>
          <input
            type="text"
            value={githubRepos}
            onChange={(e) => setGithubRepos(e.target.value)}
            className="w-full rounded-xl input-pro px-3 py-2 text-slate-100"
          />
        </label>
      </section>

      <section className="rounded-2xl surface-card p-5 space-y-3">
        <h3 className="text-xs font-bold text-indigo-300 uppercase tracking-wider">
          Sessão Persistente para Login Manual (LinkedIn, Gupy, Indeed)
        </h3>
        <p className="text-xs text-slate-400">
          Abra o navegador abaixo para entrar nas suas contas com segurança (incluindo 2FA/CAPTCHA). As candidaturas assistidas reutilizam essa mesma sessão.
        </p>
        <div className="flex flex-wrap gap-2">
          {[
            ["Abrir LinkedIn", "https://www.linkedin.com/login"],
            ["Abrir Gupy", "https://portal.gupy.io"],
            ["Abrir Indeed BR", "https://br.indeed.com/account/login"],
          ].map(([label, url]) => (
            <button
              key={url}
              type="button"
              onClick={() => openLogin(url)}
              className="inline-flex items-center gap-1.5 rounded-xl bg-slate-900 hover:bg-slate-800 border border-slate-700/80 px-3.5 py-2 text-xs font-medium text-slate-100 cursor-pointer"
            >
              <LogIn className="w-3.5 h-3.5 text-indigo-400" />
              {label}
            </button>
          ))}
          <button
            type="button"
            onClick={closeLogin}
            className="inline-flex items-center gap-1.5 rounded-xl bg-slate-900 hover:bg-slate-800 border border-slate-700/80 px-3.5 py-2 text-xs text-slate-300 cursor-pointer"
          >
            <XCircle className="w-3.5 h-3.5" />
            Fechar Navegador
          </button>
        </div>
      </section>

      {state.diagnostics.length > 0 && (
        <section className="rounded-2xl surface-card p-5 space-y-3">
          <h3 className="text-xs font-bold text-indigo-300 uppercase tracking-wider">
            Diagnóstico da Última Busca
          </h3>
          <div className="divide-y divide-slate-800/70 text-xs">
            {state.diagnostics.map((d) => (
              <div
                key={d.source}
                className="py-2 flex items-center justify-between gap-4"
              >
                <span className="font-semibold text-slate-200 w-36">
                  {d.source}
                </span>
                <span className="text-slate-400 w-24 tabular-nums">
                  {d.jobs.length} vaga(s)
                </span>
                <span
                  className={`flex-1 ${
                    d.error ? "text-amber-300" : "text-emerald-400"
                  }`}
                >
                  {d.error || "OK"}
                </span>
              </div>
            ))}
          </div>
        </section>
      )}

      <div className="flex justify-end">
        <button
          type="button"
          onClick={handleSave}
          className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-indigo-600 to-indigo-500 hover:from-indigo-500 hover:to-indigo-400 px-5 py-2.5 text-sm font-semibold text-white shadow-md shadow-indigo-950/50 cursor-pointer"
        >
          <Save className="w-4 h-4" />
          Salvar Fontes
        </button>
      </div>
    </div>
  );
}
