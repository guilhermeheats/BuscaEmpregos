import {
  Bookmark,
  Briefcase,
  CheckCircle2,
  Copy,
  ExternalLink,
  MapPin,
  Play,
  RefreshCw,
  Search,
  SlidersHorizontal,
  Sparkles,
  Tag,
  Trash2,
  Wand2,
} from "lucide-react";
import { useEffect, useState } from "react";
import { bridgeCall, openExternalUrl } from "../api/tauriBridge";
import type {
  ApplicationMode,
  ApplicationRecord,
  ApplyOutcome,
  AppState,
  JobFilterParams,
  JobPosting,
  NavTab,
  RemoteType,
} from "../types";
import { ReadinessBanner } from "./ReadinessBanner";

interface Props {
  state: AppState;
  filters: JobFilterParams;
  onFiltersChange: (next: JobFilterParams) => void;
  onStateUpdated: (next: AppState) => void;
  onNotify: (msg: string) => void;
  onNavigate: (tab: NavTab) => void;
}

const REMOTE_LABELS: Record<RemoteType, string> = {
  remote: "Remoto",
  hybrid: "Híbrido",
  onsite: "Presencial",
  unknown: "Não informado",
};

const REMOTE_OPTIONS: Array<{ value: string; label: string }> = [
  { value: "all", label: "Todas" },
  { value: "remote", label: "Remoto" },
  { value: "hybrid", label: "Híbrido" },
  { value: "onsite", label: "Presencial" },
];

export function JobsExplorer({
  state,
  filters,
  onFiltersChange,
  onStateUpdated,
  onNotify,
  onNavigate,
}: Props) {
  const [selectedId, setSelectedId] = useState<number | null>(
    state.jobs[0]?.id ?? null,
  );
  const [searching, setSearching] = useState(false);
  const [applyingMode, setApplyingMode] = useState<ApplicationMode | null>(null);
  const [coverLetter, setCoverLetter] = useState("");
  const [detailTab, setDetailTab] = useState<"desc" | "cover">("desc");
  const [assistedNotice, setAssistedNotice] = useState<string | null>(null);

  const selectedJob: JobPosting | null =
    state.jobs.find((j) => j.id === selectedId) ?? state.jobs[0] ?? null;

  const appsByJob = new Map<number, ApplicationRecord>();
  for (const app of state.applications) {
    appsByJob.set(app.job_id, app);
  }

  useEffect(() => {
    if (!selectedJob?.id) {
      setCoverLetter("");
      return;
    }
    let cancelled = false;
    bridgeCall<{ cover_letter: string }>("preview_cover_letter", {
      job_id: selectedJob.id,
    })
      .then((res) => {
        if (!cancelled) setCoverLetter(res.cover_letter);
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [selectedJob?.id]);

  async function handleSearchOnline() {
    setSearching(true);
    onNotify("Buscando vagas em APIs públicas e portais brasileiros...");
    try {
      const res = await bridgeCall<{ fetched_count: number; state: AppState }>(
        "search_jobs_online",
        {
          keywords: filters.search,
          location: state.profile.city_state,
          remote_only: filters.remote_type === "remote",
          limit_per_source: 25,
          ...filters,
        },
      );
      onStateUpdated(res.state);
      const okCount = res.state.diagnostics.filter((d) => !d.error).length;
      onNotify(
        `Busca concluída: ${res.fetched_count} vagas coletadas (${okCount}/${res.state.diagnostics.length} fontes OK).`,
      );
    } catch (err) {
      onNotify(`Erro na busca: ${err instanceof Error ? err.message : String(err)}`);
    } finally {
      setSearching(false);
    }
  }

  async function handleApply(mode: ApplicationMode) {
    if (!selectedJob?.id) return;
    if (
      mode !== "manual_prep" &&
      (!state.profile.full_name.trim() || !state.profile.email.trim())
    ) {
      onNotify(
        "Complete Nome e E-mail na aba 'Preparação & Setup' antes de preencher formulários.",
      );
      onNavigate("setup");
      return;
    }

    setApplyingMode(mode);
    onNotify(`Executando fluxo para "${selectedJob.title}"...`);
    try {
      const res = await bridgeCall<{ outcome: ApplyOutcome; state: AppState }>(
        "apply_job",
        { job_id: selectedJob.id, mode },
      );
      onStateUpdated(res.state);
      if (res.outcome.cover_letter) {
        setCoverLetter(res.outcome.cover_letter);
      }
      setAssistedNotice(
        res.outcome.needs_user_confirmation ? res.outcome.message : null,
      );
      onNotify(res.outcome.message);
    } catch (err) {
      onNotify(`Erro ao aplicar: ${err instanceof Error ? err.message : String(err)}`);
    } finally {
      setApplyingMode(null);
    }
  }

  async function handleConfirmAssisted() {
    if (!selectedJob?.id) return;
    const res = await bridgeCall<{ outcome: ApplyOutcome; state: AppState }>(
      "confirm_assisted",
      { job_id: selectedJob.id },
    );
    setAssistedNotice(null);
    onStateUpdated(res.state);
    onNotify(res.outcome.message);
  }

  async function handleCloseAssisted() {
    await bridgeCall("close_browser", {});
    setAssistedNotice(null);
    onNotify("Sessão de revisão fechada.");
  }

  async function handleSaveKanban() {
    if (!selectedJob?.id) return;
    const res = await bridgeCall<{ state: AppState }>("save_to_kanban", {
      job_id: selectedJob.id,
      cover_letter: coverLetter,
    });
    onStateUpdated(res.state);
    onNotify("Vaga salva no Kanban ('Salvas').");
  }

  async function handleClearUnsaved() {
    const next = await bridgeCall<AppState>("clear_unsaved_jobs", { ...filters });
    onStateUpdated(next);
    onNotify("Vagas sem candidatura removidas.");
  }

  const hasUserCoords =
    state.profile.latitude !== null && state.profile.longitude !== null;

  return (
    <div className="flex flex-col h-full gap-3.5">
      <ReadinessBanner readiness={state.readiness} onNavigate={onNavigate} />

      {/* Painel de filtros */}
      <div className="rounded-2xl surface-card p-3.5 space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          <div className="relative flex-1 min-w-[230px]">
            <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={filters.search}
              onChange={(e) =>
                onFiltersChange({ ...filters, search: e.target.value })
              }
              onKeyDown={(e) => e.key === "Enter" && handleSearchOnline()}
              placeholder="Buscar cargo, empresa, stack ou cidade..."
              className="w-full rounded-xl input-pro pl-10 pr-3 py-2 text-sm text-slate-100 placeholder-slate-500"
            />
          </div>

          <select
            aria-label="Profissão"
            value={filters.profession}
            onChange={(e) =>
              onFiltersChange({ ...filters, profession: e.target.value })
            }
            className="rounded-xl input-pro px-3 py-2 text-xs font-medium text-slate-200"
          >
            <option value="all">Todas as profissões</option>
            {state.professions.map((p) => (
              <option key={p} value={p}>
                {p}
              </option>
            ))}
          </select>

          <select
            aria-label="Fonte"
            value={filters.source}
            onChange={(e) =>
              onFiltersChange({ ...filters, source: e.target.value })
            }
            className="rounded-xl input-pro px-3 py-2 text-xs font-medium text-slate-200"
          >
            <option value="all">Todas as fontes</option>
            {state.sources.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>

          <button
            type="button"
            disabled={searching}
            onClick={handleSearchOnline}
            className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-indigo-600 to-indigo-500 hover:from-indigo-500 hover:to-indigo-400 disabled:opacity-50 px-4 py-2 text-xs font-semibold text-white shadow-md shadow-indigo-950/50 transition cursor-pointer"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${searching ? "animate-spin" : ""}`} />
            {searching ? "Buscando..." : "Buscar Online"}
          </button>

          <button
            type="button"
            onClick={handleClearUnsaved}
            title="Limpar vagas não salvas"
            className="inline-flex items-center gap-1.5 rounded-xl bg-slate-900/80 hover:bg-slate-800 border border-slate-800 px-3 py-2 text-xs font-medium text-slate-400 hover:text-slate-200 transition cursor-pointer"
          >
            <Trash2 className="w-3.5 h-3.5" />
            Limpar
          </button>
        </div>

        {/* Linha 2: Controles refinados */}
        <div className="flex flex-wrap items-center gap-x-5 gap-y-2 pt-2.5 border-t border-slate-800/70 text-xs">
          <div className="flex items-center gap-2">
            <span className="text-slate-400 font-medium">Modalidade</span>
            <div className="inline-flex rounded-xl bg-slate-950/90 p-0.5 border border-slate-800">
              {REMOTE_OPTIONS.map((opt) => (
                <button
                  key={opt.value}
                  type="button"
                  onClick={() =>
                    onFiltersChange({ ...filters, remote_type: opt.value })
                  }
                  className={`px-2.5 py-1 rounded-lg font-medium transition cursor-pointer ${
                    filters.remote_type === opt.value
                      ? "bg-indigo-600 text-white shadow-sm"
                      : "text-slate-400 hover:text-slate-200"
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          </div>

          <div className="flex items-center gap-2">
            <span className="text-slate-400 font-medium">Salário mín.</span>
            <div className="relative">
              <span className="absolute left-2.5 top-1/2 -translate-y-1/2 text-[11px] text-slate-500">
                R$
              </span>
              <input
                type="number"
                min={0}
                step={500}
                value={filters.min_salary_brl ?? ""}
                onChange={(e) =>
                  onFiltersChange({
                    ...filters,
                    min_salary_brl: e.target.value ? Number(e.target.value) : null,
                  })
                }
                placeholder="6000"
                className="w-24 rounded-lg input-pro pl-7 pr-2 py-1 text-xs text-slate-100 tabular-nums"
              />
            </div>
            <label className="inline-flex items-center gap-1.5 text-slate-400 cursor-pointer select-none">
              <input
                type="checkbox"
                checked={filters.include_unknown_salary}
                onChange={(e) =>
                  onFiltersChange({
                    ...filters,
                    include_unknown_salary: e.target.checked,
                  })
                }
                className="rounded border-slate-700 bg-slate-900 accent-indigo-500"
              />
              Incluir sem salário
            </label>
          </div>

          <div className="flex items-center gap-2">
            <MapPin className="w-3.5 h-3.5 text-cyan-400" />
            {hasUserCoords ? (
              <>
                <span className="text-slate-400 font-medium">Raio</span>
                <input
                  type="range"
                  min={0}
                  max={300}
                  step={10}
                  value={filters.max_distance_km ?? 0}
                  onChange={(e) => {
                    const val = Number(e.target.value);
                    onFiltersChange({
                      ...filters,
                      max_distance_km: val === 0 ? null : val,
                    });
                  }}
                  className="w-24 accent-cyan-400 cursor-pointer"
                />
                <span className="text-slate-200 font-semibold min-w-[78px] tabular-nums">
                  {filters.max_distance_km
                    ? `Até ${filters.max_distance_km} km`
                    : "Qualquer dist."}
                </span>
              </>
            ) : (
              <button
                type="button"
                onClick={() => onNavigate("setup")}
                className="text-amber-300/90 hover:text-amber-200 hover:underline cursor-pointer"
              >
                Definir cidade para filtrar por km
              </button>
            )}
          </div>

          <div className="flex items-center gap-1.5 ml-auto">
            <SlidersHorizontal className="w-3.5 h-3.5 text-slate-400" />
            <span className="text-slate-400">Match ≥</span>
            <input
              type="number"
              min={0}
              max={100}
              step={10}
              value={filters.min_score}
              onChange={(e) =>
                onFiltersChange({
                  ...filters,
                  min_score: Math.max(0, Math.min(100, Number(e.target.value) || 0)),
                })
              }
              className="w-14 rounded-lg input-pro px-2 py-1 text-xs text-slate-100 tabular-nums"
            />
            <span className="text-slate-400">%</span>
          </div>
        </div>

        {/* Tags clicáveis */}
        {state.tags.length > 0 && (
          <div className="flex items-center gap-1.5 overflow-x-auto pt-1 pb-0.5">
            <Tag className="w-3.5 h-3.5 text-indigo-400 shrink-0 mr-0.5" />
            <button
              type="button"
              onClick={() => onFiltersChange({ ...filters, tag: "all" })}
              className={`shrink-0 rounded-full px-2.5 py-1 text-[11px] font-medium border transition cursor-pointer ${
                filters.tag === "all"
                  ? "bg-indigo-600 border-indigo-500 text-white"
                  : "bg-slate-900/80 border-slate-800 text-slate-300 hover:border-slate-600"
              }`}
            >
              Todas as tags
            </button>
            {state.tags.map((item) => {
              const active = filters.tag.toLowerCase() === item.tag.toLowerCase();
              return (
                <button
                  key={item.tag}
                  type="button"
                  onClick={() =>
                    onFiltersChange({
                      ...filters,
                      tag: active ? "all" : item.tag,
                    })
                  }
                  className={`shrink-0 rounded-full px-2.5 py-1 text-[11px] font-medium border transition cursor-pointer ${
                    active
                      ? "bg-indigo-600 border-indigo-500 text-white shadow-sm"
                      : "bg-slate-900/80 border-slate-800 text-slate-300 hover:border-slate-600"
                  }`}
                >
                  {item.tag}{" "}
                  <span className="opacity-65 tabular-nums">({item.count})</span>
                </button>
              );
            })}
          </div>
        )}
      </div>

      {/* Lista + Detalhes */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 flex-1 min-h-0">
        {/* Lista de vagas */}
        <div className="lg:col-span-5 rounded-2xl surface-card overflow-y-auto p-3 space-y-2">
          <div className="flex items-center justify-between px-1.5 pb-1">
            <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-400 tabular-nums">
              {state.jobs.length} vaga(s) encontrada(s)
            </span>
          </div>

          {state.jobs.length === 0 && (
            <div className="text-center py-14 px-4 text-slate-400 text-sm space-y-2">
              <div className="h-12 w-12 rounded-2xl bg-slate-900 border border-slate-800 flex items-center justify-center mx-auto text-slate-500">
                <Briefcase className="w-5 h-5" />
              </div>
              <p className="font-medium text-slate-300">
                Nenhuma vaga corresponde aos filtros atuais.
              </p>
              <p className="text-xs text-slate-500">
                Clique em &ldquo;Buscar Online&rdquo; para coletar novas vagas ou ajuste os filtros.
              </p>
            </div>
          )}

          {state.jobs.map((job) => {
            const isSelected = selectedJob?.id === job.id;
            const appRec = job.id ? appsByJob.get(job.id) : undefined;
            const scoreStyle =
              job.match_score >= 70
                ? "bg-emerald-500/15 text-emerald-300 border-emerald-500/30"
                : job.match_score >= 40
                  ? "bg-amber-500/15 text-amber-300 border-amber-500/30"
                  : "bg-slate-800/80 text-slate-400 border-slate-700/80";
            const monogram = (job.company || "?").trim().charAt(0).toUpperCase();

            return (
              <button
                key={`${job.source}-${job.external_id}`}
                type="button"
                onClick={() => setSelectedId(job.id)}
                className={`w-full text-left rounded-xl border p-3.5 transition cursor-pointer ${
                  isSelected
                    ? "bg-indigo-950/35 border-indigo-500/70 shadow-sm"
                    : "bg-slate-950/45 border-slate-800/80 hover:border-slate-700 hover:bg-slate-900/50"
                }`}
              >
                <div className="flex items-start gap-3">
                  <div className="h-9 w-9 rounded-xl bg-slate-800/90 border border-slate-700/70 flex items-center justify-center text-xs font-bold text-indigo-300 shrink-0">
                    {monogram}
                  </div>
                  <div className="flex-1 min-w-0">
                    <div className="flex items-start justify-between gap-2">
                      <h3 className="text-sm font-semibold text-slate-100 leading-snug">
                        {job.title}
                      </h3>
                      <span
                        className={`shrink-0 text-[11px] font-bold px-2 py-0.5 rounded-full border tabular-nums ${scoreStyle}`}
                      >
                        {job.match_score}%
                      </span>
                    </div>
                    <p className="text-xs text-slate-400 mt-0.5 truncate">
                      {job.company} • <span className="text-slate-500">{job.source}</span>
                    </p>
                  </div>
                </div>

                <div className="flex flex-wrap items-center gap-1.5 mt-3 text-[11px]">
                  <span className="px-2 py-0.5 rounded-md bg-slate-900 border border-slate-800 text-slate-300">
                    {REMOTE_LABELS[job.remote_type]}
                  </span>
                  {job.profession && (
                    <span className="px-2 py-0.5 rounded-md bg-indigo-500/10 border border-indigo-500/20 text-indigo-300">
                      {job.profession}
                    </span>
                  )}
                  {job.distance_km !== null && job.remote_type !== "remote" && (
                    <span className="px-2 py-0.5 rounded-md bg-cyan-500/10 border border-cyan-500/20 text-cyan-300 tabular-nums">
                      ~{job.distance_km} km
                    </span>
                  )}
                  {job.salary_brl && (
                    <span className="px-2 py-0.5 rounded-md bg-emerald-500/10 border border-emerald-500/20 text-emerald-300 tabular-nums">
                      R$ {job.salary_brl.toLocaleString("pt-BR")}
                    </span>
                  )}
                  {appRec && (
                    <span className="ml-auto px-2 py-0.5 rounded-md bg-violet-500/20 border border-violet-500/30 text-violet-200 font-medium">
                      {appRec.status}
                    </span>
                  )}
                </div>
              </button>
            );
          })}
        </div>

        {/* Detalhes da vaga */}
        <div className="lg:col-span-7 rounded-2xl surface-card p-5 flex flex-col min-h-0 overflow-hidden">
          {!selectedJob ? (
            <div className="m-auto text-center text-slate-400 text-sm space-y-2">
              <Briefcase className="w-8 h-8 mx-auto text-slate-600" />
              <p>Selecione uma vaga ao lado para ver detalhes e se candidatar.</p>
            </div>
          ) : (
            <>
              <div className="flex items-start justify-between gap-3">
                <div>
                  <h2 className="text-xl font-bold tracking-tight text-slate-50">
                    {selectedJob.title}
                  </h2>
                  <p className="text-sm text-slate-400 mt-1">
                    <span className="text-slate-200 font-medium">{selectedJob.company}</span>
                    {" • "}
                    {selectedJob.location || REMOTE_LABELS[selectedJob.remote_type]}
                    {selectedJob.distance_km !== null &&
                      selectedJob.remote_type !== "remote" &&
                      ` • ~${selectedJob.distance_km} km de você`}
                    {selectedJob.salary_text && ` • ${selectedJob.salary_text}`}
                  </p>
                </div>
                <div className="flex items-center gap-2 shrink-0">
                  <button
                    type="button"
                    onClick={handleSaveKanban}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-slate-900 hover:bg-slate-800 border border-slate-700/80 px-3 py-1.5 text-xs font-medium text-slate-200 transition cursor-pointer"
                  >
                    <Bookmark className="w-3.5 h-3.5 text-indigo-400" />
                    Salvar
                  </button>
                  <button
                    type="button"
                    onClick={() =>
                      openExternalUrl(selectedJob.apply_url || selectedJob.url)
                    }
                    className="inline-flex items-center gap-1.5 rounded-xl bg-slate-900 hover:bg-slate-800 border border-slate-700/80 px-3 py-1.5 text-xs font-medium text-slate-200 transition cursor-pointer"
                  >
                    <ExternalLink className="w-3.5 h-3.5 text-slate-400" />
                    Abrir link
                  </button>
                </div>
              </div>

              {/* Match bar */}
              <div className="mt-3.5 rounded-xl bg-slate-950/70 border border-slate-800/90 p-3.5 text-xs space-y-2">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-slate-200">
                    Compatibilidade com seu perfil:{" "}
                    <span className="text-indigo-300 tabular-nums">
                      {selectedJob.match_score}%
                    </span>
                  </span>
                  <span className="text-slate-400">
                    Fonte: <span className="text-slate-200">{selectedJob.source}</span>
                  </span>
                </div>
                <div className="w-full h-1.5 rounded-full bg-slate-800 overflow-hidden">
                  <div
                    className="h-full bg-gradient-to-r from-indigo-500 to-emerald-400 rounded-full"
                    style={{ width: `${selectedJob.match_score}%` }}
                  />
                </div>
                <div className="flex flex-wrap gap-x-4 gap-y-1 pt-0.5">
                  <span className="text-emerald-300">
                    Aderentes:{" "}
                    {selectedJob.matched_skills.join(", ") ||
                      "Configure suas skills em Preparação & Setup"}
                  </span>
                  {selectedJob.missing_skills.length > 0 && (
                    <span className="text-amber-300">
                      Faltantes: {selectedJob.missing_skills.join(", ")}
                    </span>
                  )}
                </div>
              </div>

              {/* Banner de confirmação assistida */}
              {(assistedNotice ||
                state.active_assisted_job_id === selectedJob.id) && (
                <div className="mt-3 rounded-xl bg-amber-950/50 border border-amber-500/50 p-3 flex flex-wrap items-center justify-between gap-2">
                  <p className="text-xs text-amber-100 flex-1">
                    {assistedNotice ||
                      "Navegador aberto com formulário preenchido. Revise/resolva CAPTCHA e confirme após enviar."}
                  </p>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={handleConfirmAssisted}
                      className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 px-3 py-1.5 text-xs font-semibold text-white cursor-pointer"
                    >
                      <CheckCircle2 className="w-3.5 h-3.5" />
                      Confirmar Envio
                    </button>
                    <button
                      type="button"
                      onClick={handleCloseAssisted}
                      className="rounded-lg bg-slate-800 hover:bg-slate-700 px-3 py-1.5 text-xs text-slate-200 cursor-pointer"
                    >
                      Fechar Navegador
                    </button>
                  </div>
                </div>
              )}

              {/* Os 3 fluxos */}
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5 mt-3.5">
                <button
                  type="button"
                  disabled={applyingMode !== null}
                  onClick={() => handleApply("manual_prep")}
                  className="rounded-xl bg-slate-900/90 hover:bg-slate-800 border border-slate-700/80 p-3 text-left transition cursor-pointer disabled:opacity-50"
                >
                  <div className="flex items-center gap-1.5 text-xs font-semibold text-slate-100">
                    <Sparkles className="w-3.5 h-3.5 text-indigo-400" />
                    1. Preparar (Manual)
                  </div>
                  <p className="text-[11px] text-slate-400 mt-1 leading-snug">
                    Gera carta, abre o link e salva no Kanban
                  </p>
                </button>

                <button
                  type="button"
                  disabled={applyingMode !== null}
                  onClick={() => handleApply("assisted")}
                  className="rounded-xl bg-indigo-600/15 hover:bg-indigo-600/25 border border-indigo-500/45 p-3 text-left transition cursor-pointer disabled:opacity-50"
                >
                  <div className="flex items-center gap-1.5 text-xs font-semibold text-indigo-200">
                    <Wand2 className="w-3.5 h-3.5 text-indigo-400" />
                    {applyingMode === "assisted" ? "Preenchendo..." : "2. Assistida"}
                  </div>
                  <p className="text-[11px] text-indigo-200/75 mt-1 leading-snug">
                    Preenche formulário e pausa para revisão
                  </p>
                </button>

                <button
                  type="button"
                  disabled={applyingMode !== null}
                  onClick={() => handleApply("auto")}
                  className="rounded-xl bg-emerald-600/15 hover:bg-emerald-600/25 border border-emerald-500/45 p-3 text-left transition cursor-pointer disabled:opacity-50"
                >
                  <div className="flex items-center gap-1.5 text-xs font-semibold text-emerald-200">
                    <Play className="w-3.5 h-3.5 text-emerald-400" />
                    {applyingMode === "auto" ? "Enviando..." : "3. Auto-Aplicar"}
                  </div>
                  <p className="text-[11px] text-emerald-200/75 mt-1 leading-snug">
                    Envia direto ou cai para Assistida
                  </p>
                </button>
              </div>

              {/* Abas */}
              <div className="flex items-center gap-1.5 mt-4 border-b border-slate-800/80 pb-2">
                <button
                  type="button"
                  onClick={() => setDetailTab("desc")}
                  className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition cursor-pointer ${
                    detailTab === "desc"
                      ? "bg-indigo-600 text-white"
                      : "text-slate-400 hover:text-slate-200"
                  }`}
                >
                  Descrição da Vaga
                </button>
                <button
                  type="button"
                  onClick={() => setDetailTab("cover")}
                  className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition cursor-pointer ${
                    detailTab === "cover"
                      ? "bg-indigo-600 text-white"
                      : "text-slate-400 hover:text-slate-200"
                  }`}
                >
                  Carta & Preparação
                </button>
              </div>

              <div className="flex-1 min-h-0 mt-3 overflow-y-auto">
                {detailTab === "desc" ? (
                  <div className="whitespace-pre-wrap text-sm text-slate-300 leading-relaxed pr-2">
                    {selectedJob.description ||
                      "Descrição não fornecida pela API. Use 'Abrir link' para visualizar no portal."}
                  </div>
                ) : (
                  <div className="flex flex-col h-full gap-2.5">
                    <textarea
                      value={coverLetter}
                      onChange={(e) => setCoverLetter(e.target.value)}
                      className="w-full flex-1 min-h-[200px] rounded-xl input-pro p-3.5 text-sm text-slate-200 leading-relaxed"
                    />
                    <div className="flex justify-end">
                      <button
                        type="button"
                        onClick={() => {
                          navigator.clipboard.writeText(coverLetter);
                          onNotify("Carta copiada para a área de transferência.");
                        }}
                        className="inline-flex items-center gap-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 border border-slate-700 px-3.5 py-1.5 text-xs font-medium text-slate-200 cursor-pointer"
                      >
                        <Copy className="w-3.5 h-3.5" />
                        Copiar carta
                      </button>
                    </div>
                  </div>
                )}
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
