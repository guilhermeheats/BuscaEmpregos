import { KeyRound, Lock, ShieldCheck } from "lucide-react";
import { useState } from "react";
import { bridgeCall } from "../api/tauriBridge";
import type { DbStatus } from "../types";

interface Props {
  dbStatus: DbStatus;
  onUnlocked: () => void;
}

export function UnlockModal({ dbStatus, onUnlocked }: Props) {
  const isSetup = !dbStatus.exists || dbStatus.is_plaintext;
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [saveKeyring, setSaveKeyring] = useState(dbStatus.keyring_available);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function handleUnlock(autoKeyring = false) {
    setError("");
    if (!autoKeyring) {
      if (password.length < 4) {
        setError("A senha deve ter pelo menos 4 caracteres.");
        return;
      }
      if (isSetup && password !== confirm) {
        setError("As senhas digitadas não coincidem.");
        return;
      }
    }
    setLoading(true);
    try {
      await bridgeCall("unlock_db", {
        password,
        save_keyring: saveKeyring,
        auto_keyring: autoKeyring,
      });
      onUnlocked();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen app-bg flex items-center justify-center p-6">
      <div className="w-full max-w-md rounded-2xl surface-elevated p-7 space-y-6">
        <div className="flex items-center gap-3.5">
          <div className="h-12 w-12 rounded-2xl bg-gradient-to-br from-indigo-500/25 to-cyan-500/15 border border-indigo-400/30 flex items-center justify-center text-indigo-300 shadow-inner">
            {isSetup ? <ShieldCheck className="w-6 h-6" /> : <Lock className="w-6 h-6" />}
          </div>
          <div>
            <h1 className="text-lg font-semibold tracking-tight text-slate-50">
              {isSetup
                ? "Proteger Banco com SQLCipher"
                : "Desbloquear BuscaEmpregos"}
            </h1>
            <p className="text-xs text-slate-400 mt-0.5">
              Cofre local AES-256 para vagas, currículo e sessões
            </p>
          </div>
        </div>

        <p className="text-sm text-slate-300/90 leading-relaxed">
          {!dbStatus.exists
            ? "Defina uma senha mestra para criptografar seu banco SQLite local ou gere uma chave automática segura no Keyring do sistema."
            : dbStatus.is_plaintext
              ? "Detectamos um banco SQLite em texto puro. Ao definir uma senha, seus dados serão migrados automaticamente para SQLCipher."
              : "Digite sua senha mestra para descriptografar seu perfil, vagas e candidaturas."}
        </p>

        <div className="space-y-3">
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && handleUnlock(false)}
            placeholder="Senha mestra (mínimo 4 caracteres)"
            className="w-full rounded-xl input-pro px-3.5 py-2.5 text-sm text-slate-100 placeholder-slate-500"
          />

          {isSetup && (
            <input
              type="password"
              value={confirm}
              onChange={(e) => setConfirm(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && handleUnlock(false)}
              placeholder="Confirme a senha mestra"
              className="w-full rounded-xl input-pro px-3.5 py-2.5 text-sm text-slate-100 placeholder-slate-500"
            />
          )}

          <label className="flex items-center gap-2.5 pt-1 text-xs text-slate-300 cursor-pointer select-none">
            <input
              type="checkbox"
              checked={saveKeyring}
              disabled={!dbStatus.keyring_available}
              onChange={(e) => setSaveKeyring(e.target.checked)}
              className="rounded border-slate-700 bg-slate-900 text-indigo-500 accent-indigo-500"
            />
            Salvar no Keyring do sistema para abrir automaticamente
          </label>
        </div>

        {error && (
          <div className="rounded-xl bg-rose-950/60 border border-rose-500/40 px-3.5 py-2.5 text-xs text-rose-200">
            {error}
          </div>
        )}

        <div className="flex flex-col gap-2.5 pt-1">
          <button
            type="button"
            disabled={loading}
            onClick={() => handleUnlock(false)}
            className="w-full rounded-xl bg-gradient-to-r from-indigo-600 to-indigo-500 hover:from-indigo-500 hover:to-indigo-400 disabled:opacity-50 py-2.5 text-sm font-semibold text-white shadow-lg shadow-indigo-950/50 transition cursor-pointer"
          >
            {loading
              ? "Desbloqueando..."
              : isSetup
                ? "Criptografar e Entrar"
                : "Desbloquear"}
          </button>

          {isSetup && dbStatus.keyring_available && (
            <button
              type="button"
              disabled={loading}
              onClick={() => handleUnlock(true)}
              className="w-full rounded-xl bg-slate-900/90 hover:bg-slate-800 border border-slate-700/80 py-2.5 text-xs font-medium text-slate-200 flex items-center justify-center gap-2 transition cursor-pointer"
            >
              <KeyRound className="w-4 h-4 text-emerald-400" />
              Gerar chave automática e salvar no Keyring
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
