import {
  AlertCircle,
  CheckCircle2,
  FileText,
  MapPin,
  Plus,
  Save,
  Trash2,
  Upload,
} from "lucide-react";
import { useEffect, useState } from "react";
import { bridgeCall, pickPdfFile } from "../api/tauriBridge";
import type { AppState, CandidateProfile, NavTab, RemoteType } from "../types";

interface Props {
  state: AppState;
  onStateUpdated: (next: AppState) => void;
  onNotify: (msg: string) => void;
  onNavigate: (tab: NavTab) => void;
}

export function SetupChecklistView({
  state,
  onStateUpdated,
  onNotify,
  onNavigate,
}: Props) {
  const [form, setForm] = useState<CandidateProfile>(state.profile);
  const [skillsInput, setSkillsInput] = useState(state.profile.skills.join(", "));
  const [rolesInput, setRolesInput] = useState(
    state.profile.target_roles.join(", "),
  );
  const [saving, setSaving] = useState(false);
  const [locating, setLocating] = useState(false);
  const [newQaKey, setNewQaKey] = useState("");
  const [newQaVal, setNewQaVal] = useState("");

  useEffect(() => {
    setForm(state.profile);
    setSkillsInput(state.profile.skills.join(", "));
    setRolesInput(state.profile.target_roles.join(", "));
  }, [state.profile]);

  async function handlePickResume() {
    try {
      const path = await pickPdfFile();
      if (!path) return;
      const extracted = await bridgeCall<{ path: string; text: string }>(
        "extract_resume",
        { path },
      );
      setForm((prev) => ({
        ...prev,
        resume_path: extracted.path,
        resume_text: extracted.text,
      }));
      onNotify("Currículo PDF carregado e texto extraído.");
    } catch (err) {
      onNotify(`Erro ao carregar PDF: ${err instanceof Error ? err.message : String(err)}`);
    }
  }

  async function handleGeocode() {
    if (!form.city_state.trim()) {
      onNotify("Digite sua cidade/estado ou CEP primeiro.");
      return;
    }
    setLocating(true);
    try {
      const res = await bridgeCall<{
        found: boolean;
        latitude?: number;
        longitude?: number;
      }>("geocode_location", { query: form.city_state });
      if (res.found && res.latitude !== undefined && res.longitude !== undefined) {
        setForm((prev) => ({
          ...prev,
          latitude: res.latitude!,
          longitude: res.longitude!,
        }));
        onNotify(
          `Coordenadas localizadas (${res.latitude.toFixed(3)}, ${res.longitude.toFixed(3)}). Salve para aplicar o raio em km.`,
        );
      } else {
        onNotify("Não foi possível localizar essa cidade. Tente 'Cidade, Estado'.");
      }
    } finally {
      setLocating(false);
    }
  }

  async function handleSave() {
    setSaving(true);
    try {
      const payload: CandidateProfile = {
        ...form,
        skills: skillsInput
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean),
        target_roles: rolesInput
          .split(",")
          .map((r) => r.trim())
          .filter(Boolean),
      };
      const next = await bridgeCall<AppState>("save_profile", {
        profile: payload,
      });
      onStateUpdated(next);
      onNotify("Perfil salvo e compatibilidade/distâncias recalculadas!");
    } catch (err) {
      onNotify(`Erro ao salvar perfil: ${err instanceof Error ? err.message : String(err)}`);
    } finally {
      setSaving(false);
    }
  }

  function addQaPair() {
    if (!newQaKey.trim()) return;
    setForm((prev) => ({
      ...prev,
      screening_answers: {
        ...prev.screening_answers,
        [newQaKey.trim()]: newQaVal.trim(),
      },
    }));
    setNewQaKey("");
    setNewQaVal("");
  }

  function removeQaPair(key: string) {
    setForm((prev) => {
      const copy = { ...prev.screening_answers };
      delete copy[key];
      return { ...prev, screening_answers: copy };
    });
  }

  return (
    <div className="space-y-5 max-w-5xl pb-8">
      <section className="rounded-2xl surface-card p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-bold text-slate-50">
              O que precisa configurar para mandar currículos
            </h2>
            <p className="text-xs text-slate-400 mt-0.5">
              Complete os itens obrigatórios para liberar o preenchimento automático e filtros por distância/salário.
            </p>
          </div>
          <span className="text-xs font-bold px-3 py-1 rounded-full bg-indigo-500/15 border border-indigo-500/35 text-indigo-300 tabular-nums">
            {state.readiness.progress_percent}% pronto
          </span>
        </div>

        <div className="w-full h-2 rounded-full bg-slate-800/90 overflow-hidden">
          <div
            className="h-full bg-gradient-to-r from-indigo-500 to-emerald-400 transition-all duration-300"
            style={{ width: `${state.readiness.progress_percent}%` }}
          />
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
          {state.readiness.items.map((item) => (
            <div
              key={item.key}
              className={`rounded-xl border p-3 flex items-start gap-2.5 ${
                item.done
                  ? "bg-emerald-950/20 border-emerald-500/25"
                  : item.required
                    ? "bg-amber-950/25 border-amber-500/35"
                    : "bg-slate-950/50 border-slate-800/80"
              }`}
            >
              {item.done ? (
                <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0 mt-0.5" />
              ) : (
                <AlertCircle
                  className={`w-4 h-4 shrink-0 mt-0.5 ${
                    item.required ? "text-amber-400" : "text-slate-500"
                  }`}
                />
              )}
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2">
                  <span className="text-xs font-semibold text-slate-100">
                    {item.title}
                  </span>
                  {item.required && !item.done && (
                    <span className="text-[10px] px-1.5 py-0.5 rounded bg-amber-500/20 text-amber-300 font-semibold">
                      Obrigatório
                    </span>
                  )}
                </div>
                <p className="text-[11px] text-slate-400 mt-0.5">
                  {item.description}
                </p>
              </div>
              {item.target_tab !== "setup" && !item.done && (
                <button
                  type="button"
                  onClick={() => onNavigate(item.target_tab)}
                  className="text-[11px] text-indigo-300 hover:underline shrink-0 cursor-pointer"
                >
                  Abrir
                </button>
              )}
            </div>
          ))}
        </div>
      </section>

      <section className="rounded-2xl surface-card p-5 space-y-4">
        <h3 className="text-xs font-bold text-indigo-300 uppercase tracking-wider">
          1. Dados Pessoais & Links
        </h3>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5 text-sm">
          <label className="space-y-1">
            <span className="text-xs text-slate-400">Nome Completo *</span>
            <input
              type="text"
              value={form.full_name}
              onChange={(e) => setForm({ ...form, full_name: e.target.value })}
              placeholder="Seu nome completo"
              className="w-full rounded-xl input-pro px-3 py-2 text-slate-100"
            />
          </label>
          <label className="space-y-1">
            <span className="text-xs text-slate-400">E-mail *</span>
            <input
              type="email"
              value={form.email}
              onChange={(e) => setForm({ ...form, email: e.target.value })}
              placeholder="voce@email.com"
              className="w-full rounded-xl input-pro px-3 py-2 text-slate-100"
            />
          </label>
          <label className="space-y-1">
            <span className="text-xs text-slate-400">Telefone / WhatsApp *</span>
            <input
              type="text"
              value={form.phone}
              onChange={(e) => setForm({ ...form, phone: e.target.value })}
              placeholder="+55 11 99999-0000"
              className="w-full rounded-xl input-pro px-3 py-2 text-slate-100"
            />
          </label>
          <label className="space-y-1">
            <span className="text-xs text-slate-400">LinkedIn URL</span>
            <input
              type="text"
              value={form.linkedin_url}
              onChange={(e) =>
                setForm({ ...form, linkedin_url: e.target.value })
              }
              placeholder="https://linkedin.com/in/..."
              className="w-full rounded-xl input-pro px-3 py-2 text-slate-100"
            />
          </label>
          <label className="space-y-1">
            <span className="text-xs text-slate-400">GitHub URL</span>
            <input
              type="text"
              value={form.github_url}
              onChange={(e) => setForm({ ...form, github_url: e.target.value })}
              placeholder="https://github.com/..."
              className="w-full rounded-xl input-pro px-3 py-2 text-slate-100"
            />
          </label>
          <label className="space-y-1">
            <span className="text-xs text-slate-400">Portfólio / Site</span>
            <input
              type="text"
              value={form.portfolio_url}
              onChange={(e) =>
                setForm({ ...form, portfolio_url: e.target.value })
              }
              placeholder="https://seusite.dev"
              className="w-full rounded-xl input-pro px-3 py-2 text-slate-100"
            />
          </label>
        </div>
      </section>

      <section className="rounded-2xl surface-card p-5 space-y-4">
        <h3 className="text-xs font-bold text-indigo-300 uppercase tracking-wider">
          2. Localização (Raio em km), Profissão & Pretensão Salarial
        </h3>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5 text-sm">
          <div className="space-y-1">
            <span className="text-xs text-slate-400">
              Sua Cidade / Estado (para vagas perto de você)
            </span>
            <div className="flex gap-2">
              <input
                type="text"
                value={form.city_state}
                onChange={(e) =>
                  setForm({ ...form, city_state: e.target.value })
                }
                placeholder="Ex: São Paulo, SP"
                className="flex-1 rounded-xl input-pro px-3 py-2 text-slate-100"
              />
              <button
                type="button"
                disabled={locating}
                onClick={handleGeocode}
                className="inline-flex items-center gap-1.5 rounded-xl bg-slate-900 hover:bg-slate-800 border border-slate-700 px-3 py-2 text-xs font-medium text-cyan-300 cursor-pointer"
              >
                <MapPin className="w-3.5 h-3.5" />
                {locating ? "..." : "Localizar"}
              </button>
            </div>
            {form.latitude !== null && form.longitude !== null && (
              <p className="text-[11px] text-emerald-400 tabular-nums">
                Coordenadas ativas: {form.latitude.toFixed(4)},{" "}
                {form.longitude.toFixed(4)}
              </p>
            )}
          </div>

          <label className="space-y-1">
            <span className="text-xs text-slate-400 tabular-nums">
              Raio padrão de distância: {form.search_radius_km} km
            </span>
            <input
              type="range"
              min={5}
              max={300}
              step={5}
              value={form.search_radius_km}
              onChange={(e) =>
                setForm({ ...form, search_radius_km: Number(e.target.value) })
              }
              className="w-full accent-cyan-400 mt-2 cursor-pointer"
            />
          </label>

          <label className="space-y-1">
            <span className="text-xs text-slate-400">Título / Profissão Principal</span>
            <input
              type="text"
              value={form.headline}
              onChange={(e) => setForm({ ...form, headline: e.target.value })}
              placeholder="Ex: Desenvolvedor Backend Python"
              className="w-full rounded-xl input-pro px-3 py-2 text-slate-100"
            />
          </label>

          <label className="space-y-1">
            <span className="text-xs text-slate-400">Modalidade Preferida</span>
            <select
              value={form.work_preference}
              onChange={(e) =>
                setForm({
                  ...form,
                  work_preference: e.target.value as RemoteType,
                })
              }
              className="w-full rounded-xl input-pro px-3 py-2 text-slate-100"
            >
              <option value="remote">Remoto</option>
              <option value="hybrid">Híbrido</option>
              <option value="onsite">Presencial</option>
            </select>
          </label>

          <label className="space-y-1">
            <span className="text-xs text-slate-400">
              Pretensão Salarial Mínima (R$/mês)
            </span>
            <input
              type="number"
              min={0}
              step={500}
              value={form.min_salary_brl ?? ""}
              onChange={(e) =>
                setForm({
                  ...form,
                  min_salary_brl: e.target.value ? Number(e.target.value) : null,
                })
              }
              placeholder="Ex: 8000"
              className="w-full rounded-xl input-pro px-3 py-2 text-slate-100 tabular-nums"
            />
          </label>

          <label className="space-y-1">
            <span className="text-xs text-slate-400">
              Texto de Pretensão (para formulários)
            </span>
            <input
              type="text"
              value={form.expected_salary}
              onChange={(e) =>
                setForm({ ...form, expected_salary: e.target.value })
              }
              placeholder="Ex: R$ 8.500 CLT ou R$ 11.000 PJ"
              className="w-full rounded-xl input-pro px-3 py-2 text-slate-100"
            />
          </label>

          <label className="space-y-1">
            <span className="text-xs text-slate-400">
              Cargos-alvo (separados por vírgula)
            </span>
            <input
              type="text"
              value={rolesInput}
              onChange={(e) => setRolesInput(e.target.value)}
              placeholder="Backend Engineer, Python Developer, Full-Stack"
              className="w-full rounded-xl input-pro px-3 py-2 text-slate-100"
            />
          </label>

          <label className="space-y-1">
            <span className="text-xs text-slate-400">
              Skills / Tags (separadas por vírgula)
            </span>
            <input
              type="text"
              value={skillsInput}
              onChange={(e) => setSkillsInput(e.target.value)}
              placeholder="Python, React, TypeScript, Docker, PostgreSQL"
              className="w-full rounded-xl input-pro px-3 py-2 text-slate-100"
            />
          </label>
        </div>

        <label className="block space-y-1 text-sm">
          <span className="text-xs text-slate-400">Resumo Profissional</span>
          <textarea
            rows={3}
            value={form.summary}
            onChange={(e) => setForm({ ...form, summary: e.target.value })}
            placeholder="Resumo curto das suas experiências e resultados..."
            className="w-full rounded-xl input-pro px-3 py-2 text-slate-100"
          />
        </label>
      </section>

      <section className="rounded-2xl surface-card p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <FileText className="w-4 h-4 text-indigo-400" />
            <h3 className="text-xs font-bold text-indigo-300 uppercase tracking-wider">
              3. Currículo em PDF *
            </h3>
          </div>
          <button
            type="button"
            onClick={handlePickResume}
            className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 px-3.5 py-2 text-xs font-semibold text-white cursor-pointer"
          >
            <Upload className="w-3.5 h-3.5" />
            Selecionar PDF
          </button>
        </div>

        <input
          type="text"
          readOnly
          value={form.resume_path}
          placeholder="Nenhum PDF selecionado ainda..."
          className="w-full rounded-xl input-pro px-3 py-2 text-xs text-slate-300"
        />
        {form.resume_text && (
          <textarea
            rows={4}
            value={form.resume_text}
            onChange={(e) => setForm({ ...form, resume_text: e.target.value })}
            className="w-full rounded-xl input-pro p-3 text-xs text-slate-400"
          />
        )}
      </section>

      <section className="rounded-2xl surface-card p-5 space-y-3">
        <h3 className="text-xs font-bold text-indigo-300 uppercase tracking-wider">
          4. Respostas de Triagem & Carta Padrão
        </h3>

        <div className="space-y-2">
          {Object.entries(form.screening_answers).map(([k, v]) => (
            <div key={k} className="flex gap-2 items-center text-xs">
              <span className="w-48 shrink-0 rounded-lg bg-slate-900 border border-slate-800 px-2.5 py-2 text-slate-200 font-medium truncate">
                {k}
              </span>
              <input
                type="text"
                value={v}
                onChange={(e) =>
                  setForm((prev) => ({
                    ...prev,
                    screening_answers: {
                      ...prev.screening_answers,
                      [k]: e.target.value,
                    },
                  }))
                }
                className="flex-1 rounded-lg input-pro px-2.5 py-2 text-slate-100"
              />
              <button
                type="button"
                onClick={() => removeQaPair(k)}
                className="p-2 rounded-lg bg-slate-900 hover:bg-rose-950 border border-slate-800 text-slate-400 hover:text-rose-300 cursor-pointer"
              >
                <Trash2 className="w-3.5 h-3.5" />
              </button>
            </div>
          ))}

          <div className="flex gap-2 pt-1 text-xs">
            <input
              type="text"
              value={newQaKey}
              onChange={(e) => setNewQaKey(e.target.value)}
              placeholder="Palavra-chave (ex: ingles)"
              className="w-48 rounded-lg input-pro px-2.5 py-2 text-slate-100"
            />
            <input
              type="text"
              value={newQaVal}
              onChange={(e) => setNewQaVal(e.target.value)}
              placeholder="Resposta padrão"
              className="flex-1 rounded-lg input-pro px-2.5 py-2 text-slate-100"
            />
            <button
              type="button"
              onClick={addQaPair}
              className="inline-flex items-center gap-1 rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-700 px-3 py-2 text-slate-200 cursor-pointer"
            >
              <Plus className="w-3.5 h-3.5" />
              Adicionar
            </button>
          </div>
        </div>

        <label className="block space-y-1 text-xs pt-2">
          <span className="text-slate-400">
            Template da Carta ({`{company}, {title}, {headline}, {matched_skills}, {summary}, {full_name}, {contact_line}`})
          </span>
          <textarea
            rows={5}
            value={form.cover_letter_template}
            onChange={(e) =>
              setForm({ ...form, cover_letter_template: e.target.value })
            }
            className="w-full rounded-xl input-pro p-3 text-xs text-slate-200"
          />
        </label>
      </section>

      <div className="flex justify-end">
        <button
          type="button"
          disabled={saving}
          onClick={handleSave}
          className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-indigo-600 to-indigo-500 hover:from-indigo-500 hover:to-indigo-400 disabled:opacity-50 px-5 py-2.5 text-sm font-semibold text-white shadow-md shadow-indigo-950/50 cursor-pointer"
        >
          <Save className="w-4 h-4" />
          {saving ? "Salvando..." : "Salvar Tudo & Recalcular Match"}
        </button>
      </div>
    </div>
  );
}
