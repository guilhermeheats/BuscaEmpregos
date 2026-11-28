import { AlertTriangle, CheckCircle2, ChevronRight } from "lucide-react";
import type { NavTab, ReadinessCheck } from "../types";

interface Props {
  readiness: ReadinessCheck;
  onNavigate: (tab: NavTab) => void;
}

export function ReadinessBanner({ readiness, onNavigate }: Props) {
  const pendingRequired = readiness.items.filter((i) => i.required && !i.done);
  const pendingOptional = readiness.items.filter((i) => !i.required && !i.done);

  if (readiness.ready_to_apply && pendingOptional.length === 0) {
    return null;
  }

  return (
    <div
      className={`rounded-2xl border px-4 py-3 flex flex-wrap items-center justify-between gap-3 backdrop-blur-sm ${
        readiness.ready_to_apply
          ? "surface-card"
          : "bg-amber-950/30 border-amber-500/35"
      }`}
    >
      <div className="flex items-start gap-3">
        <div
          className={`h-8 w-8 rounded-xl flex items-center justify-center shrink-0 ${
            readiness.ready_to_apply
              ? "bg-emerald-500/15 text-emerald-400"
              : "bg-amber-500/15 text-amber-400"
          }`}
        >
          {readiness.ready_to_apply ? (
            <CheckCircle2 className="w-4 h-4" />
          ) : (
            <AlertTriangle className="w-4 h-4" />
          )}
        </div>
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs font-semibold text-slate-100">
              {readiness.ready_to_apply
                ? "Pronto para enviar currículos"
                : "Complete a configuração para enviar currículos"}
            </span>
            <span className="text-[11px] px-2 py-0.5 rounded-full bg-slate-800/90 border border-slate-700/80 text-slate-200 font-medium tabular-nums">
              {readiness.progress_percent}% configurado
            </span>
          </div>
          <p className="text-xs text-slate-400">
            {pendingRequired.length > 0
              ? `Obrigatório pendente: ${pendingRequired.map((i) => i.title).join(", ")}.`
              : `Recomendado: ${pendingOptional.map((i) => i.title).join(", ")}.`}
          </p>
        </div>
      </div>

      <button
        type="button"
        onClick={() =>
          onNavigate(
            pendingRequired[0]?.target_tab ?? pendingOptional[0]?.target_tab ?? "setup",
          )
        }
        className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 px-3.5 py-2 text-xs font-semibold text-white shadow-sm transition cursor-pointer"
      >
        Configurar agora
        <ChevronRight className="w-3.5 h-3.5" />
      </button>
    </div>
  );
}
