import {
  ArrowLeft,
  ArrowRight,
  Download,
  ExternalLink,
  Pencil,
  Trash2,
  X,
} from "lucide-react";
import { useState } from "react";
import { bridgeCall, openExternalUrl, pickCsvSavePath } from "../api/tauriBridge";
import type {
  ApplicationRecord,
  ApplicationStatus,
  AppState,
} from "../types";

interface Props {
  state: AppState;
  onStateUpdated: (next: AppState) => void;
  onNotify: (msg: string) => void;
}

const COLUMNS: Array<{
  status: ApplicationStatus;
  label: string;
  dot: string;
}> = [
  { status: "saved", label: "Salvas", dot: "bg-slate-400" },
  { status: "preparing", label: "Preparando", dot: "bg-amber-400" },
  { status: "applied", label: "Enviadas", dot: "bg-indigo-400" },
  { status: "interview", label: "Entrevista", dot: "bg-cyan-400" },
  { status: "offer", label: "Proposta", dot: "bg-emerald-400" },
  { status: "rejected", label: "Rejeitadas", dot: "bg-rose-400" },
];

export function KanbanBoard({ state, onStateUpdated, onNotify }: Props) {
  const [editing, setEditing] = useState<ApplicationRecord | null>(null);
  const [editNotes, setEditNotes] = useState("");
  const [editCover, setEditCover] = useState("");
  const [editStatus, setEditStatus] = useState<ApplicationStatus>("saved");

  async function moveCard(jobId: number, status: ApplicationStatus) {
    const next = await bridgeCall<AppState>("kanban_move", {
      job_id: jobId,
      status,
    });
    onStateUpdated(next);
    onNotify("Estágio atualizado no Kanban.");
  }

  async function deleteCard(jobId: number) {
    const next = await bridgeCall<AppState>("kanban_delete", { job_id: jobId });
    onStateUpdated(next);
    onNotify("Candidatura removida do Kanban.");
  }

  function startEdit(rec: ApplicationRecord) {
    setEditing(rec);
    setEditNotes(rec.notes);
    setEditCover(rec.cover_letter);
    setEditStatus(rec.status);
  }

  async function saveEdit() {
    if (!editing) return;
    const next = await bridgeCall<AppState>("kanban_update", {
      job_id: editing.job_id,
      status: editStatus,
      notes: editNotes,
      cover_letter: editCover,
    });
    onStateUpdated(next);
    setEditing(null);
    onNotify("Candidatura atualizada.");
  }

  async function handleExportCsv() {
    try {
      const path = await pickCsvSavePath();
      if (!path) return;
      const res = await bridgeCall<{ path: string }>("export_csv", { path });
      onNotify(`CSV exportado em: ${res.path}`);
    } catch (err) {
      onNotify(`Erro ao exportar CSV: ${err instanceof Error ? err.message : String(err)}`);
    }
  }

  return (
    <div className="flex flex-col h-full gap-4">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-base font-bold text-slate-50">
            Pipeline de Candidaturas ({state.applications.length})
          </h2>
          <p className="text-xs text-slate-400">
            Acompanhe todas as vagas salvas, em preparação, enviadas e entrevistas.
          </p>
        </div>
        <button
          type="button"
          onClick={handleExportCsv}
          className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 hover:bg-indigo-500 px-3.5 py-2 text-xs font-semibold text-white shadow-sm cursor-pointer"
        >
          <Download className="w-3.5 h-3.5" />
          Exportar CSV
        </button>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-6 gap-3 flex-1 min-h-0">
        {COLUMNS.map((col, colIdx) => {
          const cards = state.applications.filter((a) => a.status === col.status);
          return (
            <div
              key={col.status}
              className="rounded-2xl surface-card p-3 flex flex-col min-h-[260px]"
            >
              <div className="flex items-center justify-between mb-3 px-0.5">
                <span className="inline-flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-slate-200">
                  <span className={`h-2 w-2 rounded-full ${col.dot}`} />
                  {col.label}
                </span>
                <span className="text-[11px] px-2 py-0.5 rounded-full bg-slate-900 border border-slate-800 text-slate-300 tabular-nums">
                  {cards.length}
                </span>
              </div>

              <div className="space-y-2 overflow-y-auto flex-1">
                {cards.map((rec) => (
                  <div
                    key={rec.job_id}
                    className="rounded-xl bg-slate-950/65 border border-slate-800/80 hover:border-slate-700 p-3 space-y-2 transition"
                  >
                    <div>
                      <h4 className="text-xs font-semibold text-slate-100 leading-snug">
                        {rec.job_title}
                      </h4>
                      <p className="text-[11px] text-slate-400 mt-0.5">
                        {rec.company} •{" "}
                        <span className="text-indigo-300 tabular-nums">
                          {rec.match_score}%
                        </span>
                      </p>
                    </div>
                    {rec.notes && (
                      <p className="text-[11px] text-slate-300 line-clamp-2">
                        {rec.notes}
                      </p>
                    )}

                    <div className="flex items-center gap-1 pt-1">
                      {colIdx > 0 && (
                        <button
                          type="button"
                          onClick={() =>
                            moveCard(rec.job_id, COLUMNS[colIdx - 1].status)
                          }
                          title={`Mover para ${COLUMNS[colIdx - 1].label}`}
                          className="p-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 border border-slate-800 text-slate-300 cursor-pointer"
                        >
                          <ArrowLeft className="w-3 h-3" />
                        </button>
                      )}
                      {colIdx < COLUMNS.length - 1 && (
                        <button
                          type="button"
                          onClick={() =>
                            moveCard(rec.job_id, COLUMNS[colIdx + 1].status)
                          }
                          title={`Mover para ${COLUMNS[colIdx + 1].label}`}
                          className="p-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 border border-slate-800 text-slate-300 cursor-pointer"
                        >
                          <ArrowRight className="w-3 h-3" />
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() => startEdit(rec)}
                        className="p-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 border border-slate-800 text-slate-300 cursor-pointer ml-auto"
                      >
                        <Pencil className="w-3 h-3" />
                      </button>
                      <button
                        type="button"
                        onClick={() =>
                          openExternalUrl(rec.apply_url || rec.job_url)
                        }
                        className="p-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 border border-slate-800 text-slate-300 cursor-pointer"
                      >
                        <ExternalLink className="w-3 h-3" />
                      </button>
                      <button
                        type="button"
                        onClick={() => deleteCard(rec.job_id)}
                        className="p-1.5 rounded-lg bg-slate-900 hover:bg-rose-950 border border-slate-800 text-slate-400 hover:text-rose-300 cursor-pointer"
                      >
                        <Trash2 className="w-3 h-3" />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          );
        })}
      </div>

      {editing && (
        <div className="fixed inset-0 z-50 bg-black/75 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="w-full max-w-lg rounded-2xl surface-elevated p-5 space-y-4">
            <div className="flex items-start justify-between">
              <div>
                <h3 className="text-base font-bold text-slate-50">
                  {editing.job_title}
                </h3>
                <p className="text-xs text-slate-400">{editing.company}</p>
              </div>
              <button
                type="button"
                onClick={() => setEditing(null)}
                className="text-slate-400 hover:text-slate-100 cursor-pointer"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <label className="block space-y-1 text-xs">
              <span className="text-slate-400">Estágio</span>
              <select
                value={editStatus}
                onChange={(e) =>
                  setEditStatus(e.target.value as ApplicationStatus)
                }
                className="w-full rounded-xl input-pro px-3 py-2 text-slate-100"
              >
                {COLUMNS.map((c) => (
                  <option key={c.status} value={c.status}>
                    {c.label}
                  </option>
                ))}
              </select>
            </label>

            <label className="block space-y-1 text-xs">
              <span className="text-slate-400">Notas pessoais</span>
              <textarea
                rows={3}
                value={editNotes}
                onChange={(e) => setEditNotes(e.target.value)}
                className="w-full rounded-xl input-pro p-2.5 text-slate-100"
              />
            </label>

            <label className="block space-y-1 text-xs">
              <span className="text-slate-400">Carta de apresentação</span>
              <textarea
                rows={6}
                value={editCover}
                onChange={(e) => setEditCover(e.target.value)}
                className="w-full rounded-xl input-pro p-2.5 text-slate-100"
              />
            </label>

            {editing.last_log && (
              <p className="text-[11px] text-slate-400">
                Último evento: {editing.last_log}
              </p>
            )}

            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setEditing(null)}
                className="rounded-xl bg-slate-800 hover:bg-slate-700 px-4 py-2 text-xs text-slate-200 cursor-pointer"
              >
                Cancelar
              </button>
              <button
                type="button"
                onClick={saveEdit}
                className="rounded-xl bg-indigo-600 hover:bg-indigo-500 px-4 py-2 text-xs font-semibold text-white cursor-pointer"
              >
                Salvar Alterações
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
