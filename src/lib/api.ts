import type {
  AuditEntry,
  AuthStatus,
  DashboardOverview,
  IntegrationsStatus,
  RagAnswerResponse,
  ScheduleRecord,
  ScrapedResult,
  ScrapingJob,
  SemanticSearchResponse,
  SourceConfig,
  TokenResponse,
  UserPreferences,
  UserProfile,
  UserRole,
} from '../types';

let inMemoryToken: string | null = null;

export function setAuthToken(token: string | null): void {
  inMemoryToken = token;
}

export function getAuthToken(): string | null {
  return inMemoryToken;
}

export function safeExternalHref(rawUrl: string | null | undefined): string | null {
  if (!rawUrl) return null;
  try {
    const parsed = new URL(rawUrl);
    if (parsed.protocol === 'http:' || parsed.protocol === 'https:') {
      return parsed.toString();
    }
    return null;
  } catch {
    return null;
  }
}

async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (!headers.has('Content-Type') && init.body) {
    headers.set('Content-Type', 'application/json');
  }
  if (inMemoryToken) {
    headers.set('Authorization', `Bearer ${inMemoryToken}`);
  }
  const response = await fetch(path, { ...init, headers });
  if (!response.ok) {
    let detail = `Request failed (${response.status})`;
    try {
      const body = (await response.json()) as { detail?: string };
      if (body?.detail) detail = body.detail;
    } catch {
      // ignore non-json errors
    }
    throw new Error(detail);
  }
  return (await response.json()) as T;
}

export const apiClient = {
  getAuthStatus: () => apiFetch<AuthStatus>('/api/v1/auth/status'),
  bootstrapAdmin: (payload: { email: string; password: string; display_name: string }) =>
    apiFetch<TokenResponse>('/api/v1/auth/bootstrap-admin', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  register: (payload: { email: string; password: string; display_name: string }) =>
    apiFetch<TokenResponse>('/api/v1/auth/register', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  login: (payload: { email: string; password: string }) =>
    apiFetch<TokenResponse>('/api/v1/auth/login', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  getMe: () => apiFetch<UserProfile>('/api/v1/auth/me'),

  getOverview: () => apiFetch<DashboardOverview>('/api/v1/dashboard/overview'),
  listJobs: () => apiFetch<ScrapingJob[]>('/api/v1/jobs'),
  createResearchJob: (prompt: string) =>
    apiFetch<{ message: string; job: ScrapingJob | null }>('/api/v1/jobs/research', {
      method: 'POST',
      body: JSON.stringify({ prompt }),
    }),
  createSearchJob: (keywords: string, category?: string | null, maxResults?: number) =>
    apiFetch<ScrapingJob>('/api/v1/jobs/search', {
      method: 'POST',
      body: JSON.stringify({ keywords, category: category || null, max_results: maxResults || null }),
    }),
  createScrapeJob: (url: string, requiresJs = false) =>
    apiFetch<ScrapingJob>('/api/v1/jobs/scrape', {
      method: 'POST',
      body: JSON.stringify({ url, requires_js: requiresJs }),
    }),
  cancelJob: (jobId: number) =>
    apiFetch<ScrapingJob>(`/api/v1/jobs/${jobId}/cancel`, { method: 'POST' }),

  listResults: (query = '') =>
    apiFetch<ScrapedResult[]>(`/api/v1/results?q=${encodeURIComponent(query)}`),
  getJobResults: (jobId: number) => apiFetch<ScrapedResult[]>(`/api/v1/jobs/${jobId}/results`),

  downloadExport: async (jobId: number, format: 'csv' | 'xlsx' | 'json') => {
    const headers = new Headers();
    if (inMemoryToken) {
      headers.set('Authorization', `Bearer ${inMemoryToken}`);
    }
    const resp = await fetch(`/api/v1/jobs/${jobId}/export?format=${format}`, { headers });
    if (!resp.ok) {
      throw new Error(`Export failed (${resp.status})`);
    }
    const blob = await resp.blob();
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `scoutai_job_${jobId}.${format}`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  },

  listSources: () => apiFetch<SourceConfig[]>('/api/v1/sources'),
  upsertSource: (payload: Omit<SourceConfig, 'id' | 'is_active'>) =>
    apiFetch<SourceConfig>('/api/v1/sources', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  toggleSource: (slug: string) =>
    apiFetch<SourceConfig>(`/api/v1/sources/${encodeURIComponent(slug)}/toggle`, {
      method: 'PATCH',
    }),

  listSchedules: () => apiFetch<ScheduleRecord[]>('/api/v1/schedules'),
  createSchedule: (payload: {
    name: string;
    job_type: 'research' | 'monitor';
    query_or_url: string;
    cron_expression: string;
  }) =>
    apiFetch<ScheduleRecord>('/api/v1/schedules', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  toggleSchedule: (scheduleId: number) =>
    apiFetch<ScheduleRecord>(`/api/v1/schedules/${scheduleId}/toggle`, { method: 'PATCH' }),
  runScheduleNow: (scheduleId: number) =>
    apiFetch<ScrapingJob>(`/api/v1/schedules/${scheduleId}/run`, { method: 'POST' }),
  deleteSchedule: async (scheduleId: number): Promise<void> => {
    const headers = new Headers();
    if (inMemoryToken) {
      headers.set('Authorization', `Bearer ${inMemoryToken}`);
    }
    const resp = await fetch(`/api/v1/schedules/${scheduleId}`, { method: 'DELETE', headers });
    if (!resp.ok) {
      throw new Error(`Delete failed (${resp.status})`);
    }
  },

  semanticSearch: (query: string, topK = 6) =>
    apiFetch<SemanticSearchResponse>('/api/v1/rag/search', {
      method: 'POST',
      body: JSON.stringify({ query, top_k: topK }),
    }),
  askKnowledgeBase: (question: string, topK = 5) =>
    apiFetch<RagAnswerResponse>('/api/v1/rag/ask', {
      method: 'POST',
      body: JSON.stringify({ question, top_k: topK }),
    }),

  getIntegrationsStatus: () => apiFetch<IntegrationsStatus>('/api/v1/integrations/status'),
  updatePreferences: (prefs: UserPreferences) =>
    apiFetch<UserProfile>('/api/v1/settings/preferences', {
      method: 'PUT',
      body: JSON.stringify(prefs),
    }),

  listUsersAdmin: () => apiFetch<UserProfile[]>('/api/v1/admin/users'),
  updateUserAdmin: (userId: number, patch: { role?: UserRole; is_active?: boolean }) =>
    apiFetch<UserProfile>(`/api/v1/admin/users/${userId}`, {
      method: 'PATCH',
      body: JSON.stringify(patch),
    }),
  listAuditLogsAdmin: () => apiFetch<AuditEntry[]>('/api/v1/admin/audit-logs'),
};
