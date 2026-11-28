import {
  Briefcase,
  CheckSquare,
  Columns3,
  Globe,
  Settings,
  ShieldCheck,
} from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { bridgeCall } from "./api/tauriBridge";
import { JobsExplorer } from "./components/JobsExplorer";
import { KanbanBoard } from "./components/KanbanBoard";
import { SettingsView } from "./components/SettingsView";
import { SetupChecklistView } from "./components/SetupChecklistView";
import { SourcesPortalsView } from "./components/SourcesPortalsView";
import { UnlockModal } from "./components/UnlockModal";
import type {
  AppState,
  DbStatus,
  JobFilterParams,
  JobPosting,
  NavTab,
} from "./types";

const DEFAULT_FILTERS: JobFilterParams = {
  search: "",
  source: "all",
  remote_type: "all",
  profession: "all",
  tag: "all",
  min_score: 0,
  min_salary_brl: null,
  include_unknown_salary: true,
  max_distance_km: null,
};

const TAB_HEADERS: Record<NavTab, { title: string; subtitle: string }> = {
  jobs: {
    title: "Explorar Vagas",
    subtitle: "Filtre por tags, profissão, salário, modalidade e distância em km",
  },
  setup: {
    title: "Preparação & Setup",
    subtitle: "Checklist completo do que precisa configurar antes de enviar currículos",
  },
  kanban: {
    title: "Kanban de Candidaturas",
    subtitle: "Gerencie cada etapa do seu funil de entrevistas e propostas",
  },
  sources: {
    title: "Fontes & Portais",
    subtitle: "APIs públicas, boards ATS e sessões autenticadas nos portais brasileiros",
  },
  settings: {
    title: "Configurações & Segurança",
    subtitle: "Fluxo padrão, Chromium, LLM opcional e criptografia SQLCipher",
  },
};

export function App() {
  const [dbStatus, setDbStatus] = useState<DbStatus | null>(null);
  const [state, setState] = useState<AppState | null>(null);
  const [tab, setTab] = useState<NavTab>("jobs");
  const [filters, setFilters] = useState<JobFilterParams>(DEFAULT_FILTERS);
  const [statusMsg, setStatusMsg] = useState(
    "Pronto. Configure seu perfil ou clique em 'Buscar Online'.",
  );
  const [bootError, setBootError] = useState("");

  const loadFullState = useCallback(async (currentFilters: JobFilterParams) => {
    const next = await bridgeCall<AppState>("get_state", { ...currentFilters });
    setState(next);
  }, []);

  const bootstrap = useCallback(async () => {
    try {
      const status = await bridgeCall<DbStatus>("db_status");
      setDbStatus(status);
      if (status.unlocked) {
        await loadFullState(DEFAULT_FILTERS);
      }
    } catch (err) {
      setBootError(err instanceof Error ? err.message : String(err));
    }
  }, [loadFullState]);

  useEffect(() => {
    bootstrap();
  }, [bootstrap]);

  async function handleFiltersChange(nextFilters: JobFilterParams) {
    setFilters(nextFilters);
    if (!state) return;
    try {
      const jobs = await bridgeCall<JobPosting[]>("list_jobs", {
        ...nextFilters,
      });
      setState((prev) => (prev ? { ...prev, jobs } : prev));
    } catch (err) {
      setStatusMsg(err instanceof Error ? err.message : String(err));
    }
  }

  if (bootError) {
    return (
      <div className="min-h-screen app-bg flex items-center justify-center p-6 text-center">
        <div className="max-w-md rounded-2xl surface-elevated border-rose-500/40 p-6 space-y-3">
          <h1 className="text-base font-bold text-rose-300">
            Falha ao iniciar o núcleo Python/SQLCipher
          </h1>
          <p className="text-xs text-slate-300">{bootError}</p>
        </div>
      </div>
    );
  }

  if (!dbStatus) {
    return (
      <div className="min-h-screen app-bg flex items-center justify-center text-sm text-slate-400">
        Iniciando BuscaEmpregos...
      </div>
    );
  }

  if (!dbStatus.unlocked || !state) {
    return (
      <UnlockModal
        dbStatus={dbStatus}
        onUnlocked={async () => {
          const st = await bridgeCall<DbStatus>("db_status");
          setDbStatus(st);
          await loadFullState(filters);
        }}
      />
    );
  }

  const navItems: Array<{
    id: NavTab;
    label: string;
    icon: typeof Briefcase;
    badge?: string;
  }> = [
    {
      id: "jobs",
      label: "Explorar Vagas",
      icon: Briefcase,
      badge: state.jobs.length ? String(state.jobs.length) : undefined,
    },
    {
      id: "setup",
      label: "Preparação & Setup",
      icon: CheckSquare,
      badge: `${state.readiness.progress_percent}%`,
    },
    {
      id: "kanban",
      label: "Kanban",
      icon: Columns3,
      badge: state.applications.length
        ? String(state.applications.length)
        : undefined,
    },
    { id: "sources", label: "Fontes & Portais", icon: Globe },
    { id: "settings", label: "Configurações", icon: Settings },
  ];

  const header = TAB_HEADERS[tab];

  return (
    <div className="h-screen w-screen app-bg text-slate-100 flex overflow-hidden">
      {/* Sidebar */}
      <aside className="w-64 shrink-0 bg-slate-950/85 border-r border-slate-800/80 backdrop-blur-md flex flex-col p-4">
        <div className="px-2 pb-6 pt-1">
          <div className="flex items-center gap-3">
            <div className="h-9 w-9 rounded-xl bg-gradient-to-br from-indigo-500 to-cyan-500 flex items-center justify-center font-bold text-sm text-white shadow-lg shadow-indigo-950/60">
              BE
            </div>
            <div>
              <h1 className="text-base font-bold tracking-tight text-slate-50 leading-none">
                BuscaEmpregos
              </h1>
              <p className="text-[11px] text-slate-400 mt-1">
                Tauri • React • SQLCipher
              </p>
            </div>
          </div>
        </div>

        <nav className="space-y-1 flex-1">
          {navItems.map((item) => {
            const Icon = item.icon;
            const active = tab === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => setTab(item.id)}
                className={`w-full flex items-center justify-between rounded-xl px-3 py-2.5 text-sm font-medium transition cursor-pointer ${
                  active
                    ? "bg-indigo-600/90 text-white shadow-md shadow-indigo-950/50"
                    : "text-slate-400 hover:bg-slate-900 hover:text-slate-100"
                }`}
              >
                <span className="flex items-center gap-2.5">
                  <Icon className="w-4 h-4" />
                  {item.label}
                </span>
                {item.badge && (
                  <span
                    className={`text-[11px] px-2 py-0.5 rounded-full tabular-nums ${
                      active
                        ? "bg-white/15 text-white"
                        : "bg-slate-900 border border-slate-800 text-slate-400"
                    }`}
                  >
                    {item.badge}
                  </span>
                )}
              </button>
            );
          })}
        </nav>

        <div className="rounded-xl surface-card p-3.5 text-[11px] text-slate-400 space-y-2">
          <div className="flex items-center justify-between">
            <span className="flex items-center gap-1.5 text-emerald-400 font-semibold">
              <ShieldCheck className="w-3.5 h-3.5" />
              SQLite Criptografado
            </span>
            <span className="text-[10px] text-slate-500">AES-256</span>
          </div>
          <div className="space-y-1">
            <div className="flex justify-between text-[11px]">
              <span>Prontidão do perfil</span>
              <span className="text-slate-200 font-semibold tabular-nums">
                {state.readiness.progress_percent}%
              </span>
            </div>
            <div className="w-full h-1.5 rounded-full bg-slate-800 overflow-hidden">
              <div
                className="h-full bg-gradient-to-r from-indigo-500 to-emerald-400 rounded-full"
                style={{ width: `${state.readiness.progress_percent}%` }}
              />
            </div>
          </div>
          <p className="truncate text-slate-400">
            {state.profile.city_state || "Localização não definida"}
          </p>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-14 shrink-0 border-b border-slate-800/80 bg-slate-950/60 backdrop-blur-sm px-6 flex items-center justify-between">
          <div>
            <h2 className="text-sm font-bold tracking-tight text-slate-100">
              {header.title}
            </h2>
            <p className="text-[11px] text-slate-400">{header.subtitle}</p>
          </div>
          <div className="flex items-center gap-2 text-xs">
            <span className="px-2.5 py-1 rounded-full bg-slate-900 border border-slate-800 text-slate-300 tabular-nums">
              {state.jobs.length} vagas
            </span>
            <span className="px-2.5 py-1 rounded-full bg-slate-900 border border-slate-800 text-slate-300 tabular-nums">
              {state.applications.length} no Kanban
            </span>
          </div>
        </header>

        <main className="flex-1 overflow-y-auto p-5 min-h-0">
          {tab === "jobs" && (
            <JobsExplorer
              state={state}
              filters={filters}
              onFiltersChange={handleFiltersChange}
              onStateUpdated={setState}
              onNotify={setStatusMsg}
              onNavigate={setTab}
            />
          )}
          {tab === "setup" && (
            <SetupChecklistView
              state={state}
              onStateUpdated={setState}
              onNotify={setStatusMsg}
              onNavigate={setTab}
            />
          )}
          {tab === "kanban" && (
            <KanbanBoard
              state={state}
              onStateUpdated={setState}
              onNotify={setStatusMsg}
            />
          )}
          {tab === "sources" && (
            <SourcesPortalsView
              state={state}
              onStateUpdated={setState}
              onNotify={setStatusMsg}
            />
          )}
          {tab === "settings" && (
            <SettingsView
              state={state}
              onStateUpdated={setState}
              onNotify={setStatusMsg}
            />
          )}
        </main>

        <footer className="h-9 shrink-0 border-t border-slate-800/80 bg-slate-950/80 px-5 flex items-center justify-between text-xs text-slate-400">
          <span className="truncate">{statusMsg}</span>
          <span className="shrink-0 text-slate-500">
            SQLCipher AES-256 • Playwright Chromium
          </span>
        </footer>
      </div>
    </div>
  );
}

export default App;
