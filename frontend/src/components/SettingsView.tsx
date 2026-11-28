import { KeyRound, Save, ShieldCheck } from "lucide-react";
import { useEffect, useState } from "react";
import { bridgeCall } from "../api/tauriBridge";
import type { ApplicationMode, AppSettings, AppState } from "../types";

interface Props {
  state: AppState;
  onStateUpdated: (next: AppState) => void;
  onNotify: (msg: string) => void;
}

export function SettingsView({ state, onStateUpdated, onNotify }: Props) {
  const [settings, setSettings] = useState<AppSettings>(state.settings);
  const [newKey, setNewKey] = useState("");
  const [confirmKey, setConfirmKey] = useState("");

  useEffect(() => {
    setSettings(state.settings);
  }, [state.settings]);

  async function saveSettings() {
    const next = await bridgeCall<AppState>("save_settings", { settings });
    onStateUpdated(next);
    onNotify("Configurações salvas.");
  }

  async function rekeyDb() {
    if (newKey.length < 4) {
      onNotify("A nova senha precisa ter pelo menos 4 caracteres.");
      return;
    }
    if (newKey !== confirmKey) {
      onNotify("As senhas não coincidem.");
      return;
    }
    try {
      await bridgeCall("rekey_db", { new_password: newKey });
      setNewKey("");
      setConfirmKey("");
      onNotify("Senha de criptografia SQLCipher alterada com sucesso.");
    } catch (err) {
      onNotify(err instanceof Error ? err.message : String(err));
    }
  }

  async function forgetKeyring() {
    await bridgeCall("forget_keyring", {});
    onNotify(
      "Chave removida do Keyring. A senha será solicitada ao reabrir o app.",
    );
  }

  return (
    <div className="space-y-5 max-w-4xl pb-8">
      <section className="rounded-2xl surface-card p-5 space-y-3 text-xs">
        <h2 className="text-xs font-bold text-indigo-300 uppercase tracking-wider">
          Preferências Gerais & Navegador
        </h2>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          <label className="space-y-1">
            <span className="text-slate-400">Fluxo padrão</span>
            <select
              value={settings.default_apply_mode}
              onChange={(e) =>
                setSettings({
                  ...settings,
                  default_apply_mode: e.target.value as ApplicationMode,
                })
              }
              className="w-full rounded-xl input-pro px-3 py-2 text-slate-100"
            >
              <option value="manual_prep">1. Preparar & Rastrear (Manual)</option>
              <option value="assisted">2. Candidatura Assistida</option>
              <option value="auto">3. Automação Direta (com Fallback)</option>
            </select>
          </label>

          <label className="space-y-1">
            <span className="text-slate-400">Executável Chromium</span>
            <input
              type="text"
              value={settings.browser_executable}
              onChange={(e) =>
                setSettings({ ...settings, browser_executable: e.target.value })
              }
              className="w-full rounded-xl input-pro px-3 py-2 text-slate-100"
            />
          </label>
        </div>

        <label className="block space-y-1">
          <span className="text-slate-400">Diretório de perfil persistente</span>
          <input
            type="text"
            value={settings.browser_profile_dir}
            onChange={(e) =>
              setSettings({ ...settings, browser_profile_dir: e.target.value })
            }
            className="w-full rounded-xl input-pro px-3 py-2 text-slate-100"
          />
        </label>

        <label className="inline-flex items-center gap-2 text-slate-300 cursor-pointer pt-1">
          <input
            type="checkbox"
            checked={settings.headless_search}
            onChange={(e) =>
              setSettings({ ...settings, headless_search: e.target.checked })
            }
            className="rounded border-slate-700 bg-slate-900 accent-indigo-500"
          />
          Executar buscas de portais Playwright em modo headless
        </label>
      </section>

      <section className="rounded-2xl surface-card p-5 space-y-3 text-xs">
        <h3 className="text-xs font-bold text-indigo-300 uppercase tracking-wider">
          IA / LLM Opcional (Ollama local ou API compatível com OpenAI)
        </h3>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          <input
            type="text"
            value={settings.llm_base_url}
            onChange={(e) =>
              setSettings({ ...settings, llm_base_url: e.target.value })
            }
            placeholder="Base URL (ex: http://localhost:11434/v1)"
            className="rounded-xl input-pro px-3 py-2 text-slate-100"
          />
          <input
            type="password"
            value={settings.llm_api_key}
            onChange={(e) =>
              setSettings({ ...settings, llm_api_key: e.target.value })
            }
            placeholder="API Key (opcional)"
            className="rounded-xl input-pro px-3 py-2 text-slate-100"
          />
          <input
            type="text"
            value={settings.llm_model}
            onChange={(e) =>
              setSettings({ ...settings, llm_model: e.target.value })
            }
            placeholder="Modelo (ex: llama3.1)"
            className="rounded-xl input-pro px-3 py-2 text-slate-100"
          />
        </div>

        <div className="flex justify-end pt-2">
          <button
            type="button"
            onClick={saveSettings}
            className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-indigo-600 to-indigo-500 hover:from-indigo-500 hover:to-indigo-400 px-4 py-2 text-xs font-semibold text-white cursor-pointer"
          >
            <Save className="w-3.5 h-3.5" />
            Salvar Configurações
          </button>
        </div>
      </section>

      <section className="rounded-2xl surface-card p-5 space-y-3 text-xs">
        <div className="flex items-center gap-2">
          <ShieldCheck className="w-4 h-4 text-emerald-400" />
          <h3 className="text-xs font-bold text-emerald-300 uppercase tracking-wider">
            Segurança & Criptografia SQLite (SQLCipher AES-256)
          </h3>
        </div>
        <p className="text-emerald-300 font-medium">
          Status:{" "}
          {state.is_encrypted
            ? "Banco criptografado em disco com SQLCipher"
            : "Banco em memória"}
        </p>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          <input
            type="password"
            value={newKey}
            onChange={(e) => setNewKey(e.target.value)}
            placeholder="Nova senha mestra"
            className="rounded-xl input-pro px-3 py-2 text-slate-100"
          />
          <input
            type="password"
            value={confirmKey}
            onChange={(e) => setConfirmKey(e.target.value)}
            placeholder="Confirmar nova senha"
            className="rounded-xl input-pro px-3 py-2 text-slate-100"
          />
        </div>

        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={rekeyDb}
            className="inline-flex items-center gap-1.5 rounded-xl bg-slate-900 hover:bg-slate-800 border border-slate-700/80 px-3.5 py-2 text-xs font-medium text-slate-100 cursor-pointer"
          >
            <KeyRound className="w-3.5 h-3.5 text-indigo-400" />
            Alterar Senha do Banco
          </button>
          {state.keyring_available && (
            <button
              type="button"
              onClick={forgetKeyring}
              className="rounded-xl bg-slate-900 hover:bg-slate-800 border border-slate-700/80 px-3.5 py-2 text-xs text-slate-300 cursor-pointer"
            >
              Remover Senha do Keyring
            </button>
          )}
        </div>
      </section>
    </div>
  );
}
