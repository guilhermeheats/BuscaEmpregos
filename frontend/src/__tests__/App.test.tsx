import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import type { AppState, DbStatus } from "../types";

const mockInvoke = vi.fn();

vi.mock("@tauri-apps/api/core", () => ({
  invoke: (...args: unknown[]) => mockInvoke(...args),
}));

vi.mock("@tauri-apps/plugin-dialog", () => ({
  open: vi.fn(),
  save: vi.fn(),
}));

vi.mock("@tauri-apps/plugin-opener", () => ({
  openUrl: vi.fn(),
}));

const sampleState: AppState = {
  profile: {
    full_name: "Guilherme",
    email: "gui@example.com",
    phone: "11999999999",
    city_state: "São Paulo, SP",
    latitude: -23.5505,
    longitude: -46.6333,
    search_radius_km: 50,
    country: "Brasil",
    linkedin_url: "",
    github_url: "",
    portfolio_url: "",
    headline: "Backend Python",
    summary: "",
    skills: ["Python", "React"],
    target_roles: ["Backend"],
    work_preference: "remote",
    expected_salary: "R$ 10.000",
    min_salary_brl: 10000,
    resume_path: "",
    resume_text: "",
    screening_answers: {},
    cover_letter_template: "",
  },
  settings: {
    enabled_connectors: ["remotive", "gupy"],
    greenhouse_boards: [],
    lever_boards: [],
    github_repos: [],
    default_apply_mode: "assisted",
    browser_executable: "/usr/bin/chromium",
    browser_profile_dir: "",
    headless_search: true,
    llm_base_url: "",
    llm_api_key: "",
    llm_model: "",
  },
  readiness: {
    ready_to_apply: false,
    progress_percent: 57,
    items: [
      {
        key: "resume",
        title: "Currículo em PDF anexado",
        description: "Selecione um PDF.",
        done: false,
        required: true,
        target_tab: "setup",
      },
    ],
  },
  jobs: [
    {
      id: 1,
      external_id: "gupy-1",
      source: "gupy",
      title: "Desenvolvedor Python Sênior",
      company: "TechBR",
      location: "Campinas, SP",
      remote_type: "hybrid",
      salary_text: "R$ 12.000",
      salary_brl: 12000,
      profession: "Backend",
      latitude: -22.9099,
      longitude: -47.0626,
      distance_km: 86.4,
      url: "https://techbr.gupy.io/1",
      apply_url: "https://techbr.gupy.io/1",
      description: "Vaga Python FastAPI",
      tags: ["Python", "FastAPI"],
      posted_at: "2026-11-28",
      fetched_at: "2026-11-28",
      match_score: 92,
      matched_skills: ["Python"],
      missing_skills: [],
    },
  ],
  applications: [],
  tags: [
    { tag: "Python", count: 1 },
    { tag: "FastAPI", count: 1 },
  ],
  professions: ["Backend"],
  sources: ["gupy"],
  connectors: [],
  diagnostics: [],
  is_encrypted: true,
  keyring_available: false,
  has_keyring_key: false,
  active_assisted_job_id: null,
};

describe("App Tauri + React UI", () => {
  beforeEach(() => {
    mockInvoke.mockReset();
  });

  it("desbloqueia banco SQLCipher e exibe vagas com tag, distância em km e checklist", async () => {
    let unlocked = false;
    mockInvoke.mockImplementation(async (_cmd: string, args: { method: string; params?: Record<string, unknown> }) => {
      if (args.method === "db_status") {
        return {
          unlocked,
          exists: true,
          is_plaintext: false,
          keyring_available: false,
          db_path: "/tmp/busca.db",
        } satisfies DbStatus;
      }
      if (args.method === "unlock_db") {
        unlocked = true;
        return { unlocked: true, is_encrypted: true };
      }
      if (args.method === "get_state") {
        return sampleState;
      }
      if (args.method === "preview_cover_letter") {
        return { cover_letter: "Olá TechBR" };
      }
      if (args.method === "list_jobs") {
        return sampleState.jobs;
      }
      return {};
    });

    render(<App />);

    await waitFor(() => {
      expect(screen.getByText("Desbloquear BuscaEmpregos")).toBeInTheDocument();
    });

    fireEvent.change(
      screen.getByPlaceholderText("Senha mestra (mínimo 4 caracteres)"),
      { target: { value: "senha123" } },
    );
    fireEvent.click(screen.getByRole("button", { name: "Desbloquear" }));

    await waitFor(() => {
      expect(screen.getAllByText("Desenvolvedor Python Sênior").length).toBeGreaterThanOrEqual(1);
    });

    expect(screen.getAllByText(/~86\.4 km/).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText(/57% configurado/)).toBeInTheDocument();

    // Clica na tag Python para filtrar
    fireEvent.click(screen.getByRole("button", { name: /Python \(1\)/ }));
    await waitFor(() => {
      expect(mockInvoke).toHaveBeenCalledWith(
        "bridge_call",
        expect.objectContaining({
          method: "list_jobs",
          params: expect.objectContaining({ tag: "Python" }),
        }),
      );
    });

    // Navega para Preparação & Setup
    fireEvent.click(screen.getByRole("button", { name: /Preparação & Setup/ }));
    expect(
      screen.getByText("O que precisa configurar para mandar currículos"),
    ).toBeInTheDocument();
  });
});
