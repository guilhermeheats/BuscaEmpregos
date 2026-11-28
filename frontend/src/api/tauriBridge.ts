import { invoke } from "@tauri-apps/api/core";
import { open, save } from "@tauri-apps/plugin-dialog";
import { openUrl } from "@tauri-apps/plugin-opener";

export async function bridgeCall<T>(
  method: string,
  params: Record<string, unknown> = {},
): Promise<T> {
  return invoke<T>("bridge_call", { method, params });
}

export async function pickPdfFile(): Promise<string | null> {
  const selected = await open({
    multiple: false,
    filters: [{ name: "Currículo PDF", extensions: ["pdf"] }],
    title: "Selecionar Currículo em PDF",
  });
  return typeof selected === "string" ? selected : null;
}

export async function pickCsvSavePath(): Promise<string | null> {
  const selected = await save({
    defaultPath: "candidaturas.csv",
    filters: [{ name: "CSV", extensions: ["csv"] }],
    title: "Exportar Candidaturas para CSV",
  });
  return typeof selected === "string" ? selected : null;
}

export async function openExternalUrl(url: string): Promise<void> {
  if (!url) return;
  try {
    await openUrl(url);
  } catch {
    window.open(url, "_blank", "noopener,noreferrer");
  }
}
