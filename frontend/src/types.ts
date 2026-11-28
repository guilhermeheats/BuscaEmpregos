export type RemoteType = "remote" | "hybrid" | "onsite" | "unknown";
export type ApplicationMode = "manual_prep" | "assisted" | "auto";
export type ApplicationStatus =
  | "saved"
  | "preparing"
  | "applied"
  | "interview"
  | "offer"
  | "rejected";

export type NavTab = "jobs" | "setup" | "kanban" | "sources" | "settings";

export interface JobPosting {
  id: number | null;
  external_id: string;
  source: string;
  title: string;
  company: string;
  location: string;
  remote_type: RemoteType;
  salary_text: string;
  salary_brl: number | null;
  profession: string;
  latitude: number | null;
  longitude: number | null;
  distance_km: number | null;
  url: string;
  apply_url: string;
  description: string;
  tags: string[];
  posted_at: string;
  fetched_at: string;
  match_score: number;
  matched_skills: string[];
  missing_skills: string[];
}

export interface CandidateProfile {
  full_name: string;
  email: string;
  phone: string;
  city_state: string;
  latitude: number | null;
  longitude: number | null;
  search_radius_km: number;
  country: string;
  linkedin_url: string;
  github_url: string;
  portfolio_url: string;
  headline: string;
  summary: string;
  skills: string[];
  target_roles: string[];
  work_preference: RemoteType;
  expected_salary: string;
  min_salary_brl: number | null;
  resume_path: string;
  resume_text: string;
  screening_answers: Record<string, string>;
  cover_letter_template: string;
}

export interface ApplicationRecord {
  id: number | null;
  job_id: number;
  status: ApplicationStatus;
  mode: ApplicationMode;
  cover_letter: string;
  custom_answers: Record<string, string>;
  notes: string;
  last_log: string;
  screenshot_path: string;
  applied_at: string;
  updated_at: string;
  job_title: string;
  company: string;
  job_url: string;
  apply_url: string;
  source: string;
  match_score: number;
}

export interface AppSettings {
  enabled_connectors: string[];
  greenhouse_boards: string[];
  lever_boards: string[];
  github_repos: string[];
  default_apply_mode: ApplicationMode;
  browser_executable: string;
  browser_profile_dir: string;
  headless_search: boolean;
  llm_base_url: string;
  llm_api_key: string;
  llm_model: string;
}

export interface ReadinessItem {
  key: string;
  title: string;
  description: string;
  done: boolean;
  required: boolean;
  target_tab: NavTab;
}

export interface ReadinessCheck {
  ready_to_apply: boolean;
  progress_percent: number;
  items: ReadinessItem[];
}

export interface TagCount {
  tag: string;
  count: number;
}

export interface ConnectorMeta {
  name: string;
  display_name: string;
  category: string;
  requires_browser: boolean;
}

export interface ConnectorResult {
  source: string;
  jobs: JobPosting[];
  error: string;
  requires_login: boolean;
  requires_captcha: boolean;
}

export interface DbStatus {
  unlocked: boolean;
  exists: boolean;
  is_plaintext: boolean;
  keyring_available: boolean;
  db_path: string;
}

export interface ApplyOutcome {
  status: ApplicationStatus;
  mode_requested: ApplicationMode;
  mode_executed: ApplicationMode;
  completed: boolean;
  needs_user_confirmation: boolean;
  message: string;
  filled_fields: string[];
  unmapped_required: string[];
  blocker: string | null;
  screenshot_path: string;
  cover_letter: string;
  application: ApplicationRecord | null;
}

export interface AppState {
  profile: CandidateProfile;
  settings: AppSettings;
  readiness: ReadinessCheck;
  jobs: JobPosting[];
  applications: ApplicationRecord[];
  tags: TagCount[];
  professions: string[];
  sources: string[];
  connectors: ConnectorMeta[];
  diagnostics: ConnectorResult[];
  is_encrypted: boolean;
  keyring_available: boolean;
  has_keyring_key: boolean;
  active_assisted_job_id: number | null;
}

export interface JobFilterParams {
  search: string;
  source: string;
  remote_type: string;
  profession: string;
  tag: string;
  min_score: number;
  min_salary_brl: number | null;
  include_unknown_salary: boolean;
  max_distance_km: number | null;
}
