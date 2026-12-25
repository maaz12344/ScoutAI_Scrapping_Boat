export type DashboardPageId =
  | 'overview'
  | 'jobs'
  | 'results'
  | 'sources'
  | 'schedules'
  | 'integrations'
  | 'users'
  | 'analytics'
  | 'audit-logs'
  | 'settings';

export type UserRole = 'admin' | 'user';

export interface UserPreferences {
  timezone: string;
  preferred_export_format: 'csv' | 'xlsx' | 'json';
  default_max_results: number;
  notify_on_complete: boolean;
}

export interface UserProfile {
  id: number;
  telegram_user_id: number | null;
  telegram_username: string | null;
  email: string | null;
  display_name: string;
  role: UserRole;
  is_active: boolean;
  has_password: boolean;
  preferences: UserPreferences;
  created_at: string;
  updated_at: string;
}

export interface AuthStatus {
  has_local_admin: boolean;
  google_oauth_enabled: boolean;
  local_login_enabled: boolean;
  telegram_mode: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: 'bearer';
  expires_in_seconds: number;
  user: UserProfile;
}

export type JobStatus =
  | 'PENDING'
  | 'QUEUED'
  | 'RUNNING'
  | 'COMPLETED'
  | 'PARTIALLY_COMPLETED'
  | 'FAILED'
  | 'CANCELLED';

export interface ScrapingJob {
  id: number;
  user_id: number;
  job_type: 'search' | 'scrape' | 'news' | 'monitor' | 'scheduled';
  status: JobStatus;
  query_text: string | null;
  target_url: string | null;
  execution_plan: Record<string, unknown>;
  progress_pct: number;
  total_found: number;
  duplicates_skipped: number;
  ai_summary: string | null;
  ai_insights: {
    key_takeaways?: string[];
    is_ai_generated?: boolean;
  } | null;
  token_usage: {
    provider?: string;
    model?: string;
    input_tokens?: number;
    output_tokens?: number;
    total_tokens?: number;
  } | null;
  error_message: string | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
}

export interface ScrapedResult {
  id: number;
  job_id: number;
  user_id: number;
  source_name: string;
  title: string;
  url: string;
  canonical_url: string;
  content_hash: string;
  raw_excerpt: string;
  structured_data: Record<string, unknown>;
  published_at: string | null;
  collected_at: string;
}

export interface SourceConfig {
  id?: number | null;
  name: string;
  slug: string;
  category: string;
  base_url: string;
  adapter_type: 'api' | 'rss' | 'bs4' | 'playwright';
  requires_js: boolean;
  is_active: boolean;
  rate_limit_per_min: number;
}

export interface ScheduleRecord {
  id: number;
  user_id: number;
  name: string;
  job_type: 'research' | 'monitor';
  query_or_url: string;
  cron_expression: string;
  timezone: string;
  last_content_hash?: string | null;
  last_snapshot_excerpt?: string | null;
  is_active: boolean;
  last_run_at: string | null;
  next_run_at?: string | null;
  created_at: string;
}

export interface SemanticSearchHit {
  result_id: number;
  job_id: number;
  title: string;
  url: string;
  source_name: string;
  raw_excerpt: string;
  similarity: number;
  collected_at: string;
}

export interface SemanticSearchResponse {
  query: string;
  hits: SemanticSearchHit[];
}

export interface RagCitation {
  index: number;
  result_id: number;
  job_id: number;
  title: string;
  url: string;
  source_name: string;
  similarity: number;
}

export interface RagAnswerResponse {
  question: string;
  answer: string;
  citations: RagCitation[];
  is_ai_generated: boolean;
}

export interface DashboardOverview {
  total_jobs: number;
  total_results: number;
  duplicates_skipped: number;
  active_sources: number;
  total_tokens: number;
  status_breakdown: Record<string, number>;
  recent_jobs: ScrapingJob[];
}

export interface IntegrationsStatus {
  telegram: { configured: boolean; mode: string };
  llm: { provider: string; configured: boolean; intent_model: string; analysis_model: string };
  gmail: { enabled: boolean; configured: boolean; status: string };
  local_auth: { enabled: boolean };
}

export interface AuditEntry {
  id: number;
  user_id?: number | null;
  telegram_user_id?: number | null;
  action: string;
  status: string;
  details: string;
  created_at: string;
}
