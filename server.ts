import crypto from 'node:crypto';
import fs from 'node:fs';
import net from 'node:net';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import express, { NextFunction, Request, Response } from 'express';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

const PORT = Number(process.env.PORT) || 3000;
const HOST = '0.0.0.0';
const rawBackendUrl = (process.env.BACKEND_URL || '').trim().replace(/\/+$/, '');
const BACKEND_URL =
  rawBackendUrl && !/^https?:\/\//i.test(rawBackendUrl)
    ? `http://${rawBackendUrl}`
    : rawBackendUrl;

const rawJwtSecret = (process.env.JWT_SECRET_KEY || '').trim();
const JWT_SECRET =
  rawJwtSecret && !rawJwtSecret.startsWith('replace-with')
    ? rawJwtSecret
    : crypto.randomBytes(32).toString('hex');
const JWT_TTL_SECONDS = Math.max(300, Number(process.env.JWT_EXPIRE_MINUTES || '60') * 60);

interface UserPreferences {
  timezone: string;
  preferred_export_format: 'csv' | 'xlsx' | 'json';
  default_max_results: number;
  notify_on_complete: boolean;
}

interface StoredUser {
  id: number;
  telegram_user_id: number | null;
  telegram_username: string | null;
  email: string;
  password_hash: string;
  display_name: string;
  role: 'admin' | 'user';
  is_active: boolean;
  preferences: UserPreferences;
  created_at: string;
  updated_at: string;
}

interface SourceRecord {
  id: number;
  name: string;
  slug: string;
  category: string;
  base_url: string;
  adapter_type: 'api' | 'rss' | 'bs4' | 'playwright';
  requires_js: boolean;
  is_active: boolean;
  rate_limit_per_min: number;
}

interface ScrapedResult {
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

interface ScrapingJob {
  id: number;
  user_id: number;
  job_type: 'search' | 'scrape' | 'news' | 'monitor' | 'scheduled';
  status: 'PENDING' | 'QUEUED' | 'RUNNING' | 'COMPLETED' | 'PARTIALLY_COMPLETED' | 'FAILED' | 'CANCELLED';
  query_text: string | null;
  target_url: string | null;
  execution_plan: Record<string, unknown>;
  progress_pct: number;
  total_found: number;
  duplicates_skipped: number;
  ai_summary: string | null;
  ai_insights: {
    key_takeaways: string[];
    is_ai_generated: boolean;
  } | null;
  token_usage: {
    provider: string;
    model: string;
    input_tokens: number;
    output_tokens: number;
    total_tokens: number;
  } | null;
  error_message: string | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
}

interface ScheduleRecord {
  id: number;
  user_id: number;
  name: string;
  job_type: 'research' | 'monitor';
  query_or_url: string;
  cron_expression: string;
  timezone: string;
  last_content_hash: string | null;
  last_snapshot_excerpt: string | null;
  is_active: boolean;
  last_run_at: string | null;
  next_run_at: string | null;
  created_at: string;
}

interface AuditEntry {
  id: number;
  user_id: number | null;
  action: string;
  status: string;
  details: string;
  created_at: string;
}

// In-memory store for preview mode (when BACKEND_URL is not configured)
const users: StoredUser[] = [];
const sources: SourceRecord[] = [
  {
    id: 1,
    name: 'Hacker News (Algolia API)',
    slug: 'hackernews',
    category: 'tech',
    base_url: 'https://hn.algolia.com/api/v1/search_by_date',
    adapter_type: 'api',
    requires_js: false,
    is_active: true,
    rate_limit_per_min: 30,
  },
  {
    id: 2,
    name: 'BBC Technology News RSS',
    slug: 'bbc_tech_rss',
    category: 'news',
    base_url: 'https://feeds.bbci.co.uk/news/technology/rss.xml',
    adapter_type: 'rss',
    requires_js: false,
    is_active: true,
    rate_limit_per_min: 15,
  },
  {
    id: 3,
    name: 'Remotive Public Jobs API',
    slug: 'public_jobs_remotive',
    category: 'jobs',
    base_url: 'https://remotive.com/api/remote-jobs',
    adapter_type: 'api',
    requires_js: false,
    is_active: true,
    rate_limit_per_min: 15,
  },
];
const jobs: ScrapingJob[] = [];
const resultsByJob = new Map<number, ScrapedResult[]>();
const schedules: ScheduleRecord[] = [];
const auditLogs: AuditEntry[] = [];

let nextUserId = 1;
let nextSourceId = 4;
let nextJobId = 1;
let nextResultId = 1;
let nextScheduleId = 1;
let nextAuditId = 1;

function addAudit(userId: number | null, action: string, status: string, details: string): void {
  auditLogs.unshift({
    id: nextAuditId++,
    user_id: userId,
    action,
    status,
    details,
    created_at: new Date().toISOString(),
  });
  if (auditLogs.length > 500) {
    auditLogs.length = 500;
  }
}

function b64urlEncode(buf: Buffer | string): string {
  return Buffer.from(buf).toString('base64').replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}

function b64urlDecode(str: string): Buffer {
  const padded = str.replace(/-/g, '+').replace(/_/g, '/') + '='.repeat((4 - (str.length % 4)) % 4);
  return Buffer.from(padded, 'base64');
}

function hashPassword(password: string): string {
  if (password.length < 8) {
    throw new Error('Password must be at least 8 characters long.');
  }
  const salt = crypto.randomBytes(16);
  const derived = crypto.scryptSync(password, salt, 32, { N: 16384, r: 8, p: 1 });
  return `scrypt$16384$8$1$${b64urlEncode(salt)}$${b64urlEncode(derived)}`;
}

function verifyPassword(password: string, encodedHash: string): boolean {
  try {
    const parts = encodedHash.split('$');
    if (parts.length !== 6 || parts[0] !== 'scrypt') return false;
    const salt = b64urlDecode(parts[4]);
    const expected = b64urlDecode(parts[5]);
    const computed = crypto.scryptSync(password, salt, expected.length, {
      N: Number(parts[1]),
      r: Number(parts[2]),
      p: Number(parts[3]),
    });
    return crypto.timingSafeEqual(computed, expected);
  } catch {
    return false;
  }
}

function signJwt(user: StoredUser): string {
  const now = Math.floor(Date.now() / 1000);
  const header = b64urlEncode(JSON.stringify({ alg: 'HS256', typ: 'JWT' }));
  const payload = b64urlEncode(
    JSON.stringify({
      sub: String(user.id),
      email: user.email,
      role: user.role,
      iat: now,
      exp: now + JWT_TTL_SECONDS,
    }),
  );
  const sig = crypto.createHmac('sha256', JWT_SECRET).update(`${header}.${payload}`).digest();
  return `${header}.${payload}.${b64urlEncode(sig)}`;
}

function verifyJwt(token: string): { sub: string; email: string; role: string; exp: number } {
  const parts = token.split('.');
  if (parts.length !== 3) throw new Error('Malformed token');
  const [h, p, s] = parts;
  const expectedSig = crypto.createHmac('sha256', JWT_SECRET).update(`${h}.${p}`).digest();
  const actualSig = b64urlDecode(s);
  if (actualSig.length !== expectedSig.length || !crypto.timingSafeEqual(actualSig, expectedSig)) {
    throw new Error('Invalid token signature');
  }
  const header = JSON.parse(b64urlDecode(h).toString('utf8')) as { alg?: string };
  if (header.alg !== 'HS256') throw new Error('Unsupported algorithm');
  const payload = JSON.parse(b64urlDecode(p).toString('utf8')) as {
    sub: string;
    email: string;
    role: string;
    exp: number;
  };
  if (typeof payload.exp !== 'number' || payload.exp < Math.floor(Date.now() / 1000)) {
    throw new Error('Token expired');
  }
  return payload;
}

function sanitizeUser(user: StoredUser) {
  return {
    id: user.id,
    telegram_user_id: user.telegram_user_id,
    telegram_username: user.telegram_username,
    email: user.email,
    display_name: user.display_name,
    role: user.role,
    is_active: user.is_active,
    has_password: Boolean(user.password_hash),
    preferences: user.preferences,
    created_at: user.created_at,
    updated_at: user.updated_at,
  };
}

function isBlockedHost(hostname: string): boolean {
  const lower = hostname.trim().toLowerCase().replace(/^\[|\]$/g, '');
  if (
    !lower ||
    lower === 'localhost' ||
    lower.endsWith('.local') ||
    lower.endsWith('.internal') ||
    lower === 'metadata.google.internal'
  ) {
    return true;
  }
  const ipVer = net.isIP(lower);
  if (ipVer === 4) {
    const octets = lower.split('.').map(Number);
    const [a, b] = octets;
    if (
      a === 0 ||
      a === 10 ||
      a === 127 ||
      (a === 169 && b === 254) ||
      (a === 172 && b >= 16 && b <= 31) ||
      (a === 192 && b === 168)
    ) {
      return true;
    }
  } else if (ipVer === 6) {
    if (lower === '::1' || lower.startsWith('fc') || lower.startsWith('fd') || lower.startsWith('fe80')) {
      return true;
    }
  }
  return false;
}

function validatePublicUrl(rawUrl: string): string {
  const trimmed = rawUrl.trim();
  if (!trimmed) throw new Error('URL cannot be empty.');
  const parsed = new URL(trimmed);
  if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') {
    throw new Error('Only http and https URLs are permitted.');
  }
  if (parsed.username || parsed.password) {
    throw new Error('Embedded credentials in URLs are not allowed.');
  }
  if (isBlockedHost(parsed.hostname)) {
    throw new Error(`Host "${parsed.hostname}" is blocked by SSRF policy.`);
  }
  return parsed.toString();
}

function canonicalizeUrl(rawUrl: string): string {
  try {
    const u = new URL(rawUrl);
    u.hash = '';
    const dropParams = ['utm_source', 'utm_medium', 'utm_campaign', 'utm_term', 'utm_content', 'ref'];
    for (const p of dropParams) u.searchParams.delete(p);
    return u.toString().replace(/\/+$/, '');
  } catch {
    return rawUrl.trim();
  }
}

function stripHtml(html: string): string {
  return html
    .replace(/<script[\s\S]*?<\/script>/gi, ' ')
    .replace(/<style[\s\S]*?<\/style>/gi, ' ')
    .replace(/<[^>]+>/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

function neutralizeFormula(val: unknown): string {
  if (val === null || val === undefined) return '';
  const text = String(val);
  return /^[=+\-@\t\r]/.test(text) ? `'${text}` : text;
}

function validateCronOrAlias(raw: string): string {
  const trimmed = raw.trim();
  const lower = trimmed.toLowerCase();
  if (['@hourly', '@daily', '@weekly', '@monthly'].includes(lower)) return lower;
  const parts = trimmed.split(/\s+/);
  if (parts.length !== 5 || parts.some((p) => !/^[0-9*,/-]+$/.test(p))) {
    throw new Error('Cron expression must have 5 fields (e.g. "0 9 * * *") or @hourly/@daily/@weekly/@monthly.');
  }
  return trimmed;
}

function estimateNextRunIso(cronExpr: string): string {
  const base = new Date();
  const lower = cronExpr.trim().toLowerCase();
  if (lower === '@hourly' || lower.startsWith('*/')) {
    base.setHours(base.getHours() + 1, 0, 0, 0);
  } else if (lower === '@weekly') {
    base.setDate(base.getDate() + 7);
  } else if (lower === '@monthly') {
    base.setMonth(base.getMonth() + 1);
  } else {
    base.setDate(base.getDate() + 1);
  }
  return base.toISOString();
}

function embedTextHashed(text: string, dims = 256): number[] {
  const vec = new Array<number>(dims).fill(0);
  const tokens = (text || '').toLowerCase().match(/[a-z0-9]{2,}/g) || [];
  if (tokens.length === 0) {
    vec[0] = 1;
    return vec;
  }
  for (const tok of tokens) {
    const digest = crypto.createHash('sha256').update(tok).digest();
    const idx = digest.readUInt32BE(0) % dims;
    const sign = (digest[4] & 1) === 0 ? 1 : -1;
    vec[idx] += sign;
  }
  const norm = Math.sqrt(vec.reduce((s, v) => s + v * v, 0)) || 1;
  return vec.map((v) => v / norm);
}

function cosineSim(a: number[], b: number[]): number {
  let dot = 0;
  let na = 0;
  let nb = 0;
  for (let i = 0; i < a.length; i++) {
    dot += a[i] * b[i];
    na += a[i] * a[i];
    nb += b[i] * b[i];
  }
  if (na <= 0 || nb <= 0) return 0;
  return Number((dot / (Math.sqrt(na) * Math.sqrt(nb))).toFixed(4));
}

async function fetchLiveResultsForJob(job: ScrapingJob): Promise<{
  items: Array<{
    source_name: string;
    title: string;
    url: string;
    raw_excerpt: string;
    structured_data: Record<string, unknown>;
    published_at: string | null;
  }>;
  errors: string[];
}> {
  const items: Array<{
    source_name: string;
    title: string;
    url: string;
    raw_excerpt: string;
    structured_data: Record<string, unknown>;
    published_at: string | null;
  }> = [];
  const errors: string[] = [];
  const maxResults = Number(job.execution_plan.max_results || 10);

  if (job.job_type === 'scrape' && job.target_url) {
    try {
      const safeUrl = validatePublicUrl(job.target_url);
      const res = await fetch(safeUrl, {
        headers: { 'User-Agent': 'ScoutAI-ResearchBot/0.2' },
        signal: AbortSignal.timeout(6500),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const html = await res.text();
      const titleMatch = html.match(/<title[^>]*>([\s\S]*?)<\/title>/i);
      const title = titleMatch ? stripHtml(titleMatch[1]).slice(0, 300) : safeUrl;
      const excerpt = stripHtml(html).slice(0, 800);
      items.push({
        source_name: 'Direct Permitted URL',
        title: title || safeUrl,
        url: safeUrl,
        raw_excerpt: excerpt,
        structured_data: { status_code: res.status },
        published_at: null,
      });
    } catch (err) {
      errors.push(`Direct URL fetch failed: ${err instanceof Error ? err.message : String(err)}`);
    }
    return { items, errors };
  }

  const query = (job.query_text || '').trim();
  const category = String(job.execution_plan.category || '').toLowerCase();
  const activeSources = sources.filter((s) => s.is_active);
  const selected =
    category === 'jobs'
      ? activeSources.filter((s) => s.category === 'jobs' || s.slug === 'hackernews')
      : activeSources;

  for (const src of selected) {
    if (items.length >= maxResults) break;
    try {
      if (src.slug === 'hackernews') {
        const apiUrl = `https://hn.algolia.com/api/v1/search_by_date?query=${encodeURIComponent(query)}&tags=story&hitsPerPage=${Math.min(20, maxResults)}`;
        const res = await fetch(apiUrl, { signal: AbortSignal.timeout(6000) });
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const data = (await res.json()) as {
          hits?: Array<{
            objectID?: string;
            title?: string;
            story_title?: string;
            url?: string;
            story_url?: string;
            story_text?: string;
            author?: string;
            points?: number;
            created_at?: string;
          }>;
        };
        for (const hit of data.hits || []) {
          const title = (hit.title || hit.story_title || '').trim();
          const url = hit.url || hit.story_url || `https://news.ycombinator.com/item?id=${hit.objectID}`;
          if (!title) continue;
          items.push({
            source_name: src.name,
            title,
            url,
            raw_excerpt: stripHtml(hit.story_text || '').slice(0, 600) || `Discussion by ${hit.author || 'community'} (${hit.points ?? 0} pts).`,
            structured_data: { points: hit.points ?? 0, author: hit.author || 'unknown' },
            published_at: hit.created_at || null,
          });
        }
      } else if (src.slug === 'public_jobs_remotive') {
        const apiUrl = `https://remotive.com/api/remote-jobs?search=${encodeURIComponent(query)}&limit=${Math.min(15, maxResults)}`;
        const res = await fetch(apiUrl, { signal: AbortSignal.timeout(6000) });
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const data = (await res.json()) as {
          jobs?: Array<{
            title?: string;
            url?: string;
            company_name?: string;
            candidate_required_location?: string;
            job_type?: string;
            publication_date?: string;
            description?: string;
          }>;
        };
        for (const row of (data.jobs || []).slice(0, maxResults)) {
          if (!row.title || !row.url) continue;
          items.push({
            source_name: src.name,
            title: `${row.title} — ${row.company_name || 'Company'}`,
            url: row.url,
            raw_excerpt: stripHtml(row.description || '').slice(0, 500),
            structured_data: {
              company: row.company_name || '',
              location: row.candidate_required_location || 'Remote',
              employment_type: row.job_type || '',
            },
            published_at: row.publication_date || null,
          });
        }
      } else {
        const res = await fetch(src.base_url, {
          headers: { 'User-Agent': 'ScoutAI-ResearchBot/0.2' },
          signal: AbortSignal.timeout(6000),
        });
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const text = await res.text();
        const itemMatches = [...text.matchAll(/<item[\s\S]*?<title>([\s\S]*?)<\/title>[\s\S]*?<link>([\s\S]*?)<\/link>[\s\S]*?(?:<description>([\s\S]*?)<\/description>)?[\s\S]*?<\/item>/gi)];
        const needleTokens = query.toLowerCase().split(/\s+/).filter(Boolean);
        for (const m of itemMatches) {
          const title = stripHtml(m[1].replace(/<!\[CDATA\[|\]\]>/g, ''));
          const link = m[2].replace(/<!\[CDATA\[|\]\]>/g, '').trim();
          const desc = stripHtml((m[3] || '').replace(/<!\[CDATA\[|\]\]>/g, '')).slice(0, 500);
          if (!title || !link) continue;
          if (
            needleTokens.length === 0 ||
            needleTokens.some((tok) => title.toLowerCase().includes(tok) || desc.toLowerCase().includes(tok))
          ) {
            items.push({
              source_name: src.name,
              title,
              url: link,
              raw_excerpt: desc || title,
              structured_data: { category: src.category },
              published_at: null,
            });
          }
        }
      }
    } catch (err) {
      errors.push(`${src.name}: ${err instanceof Error ? err.message : String(err)}`);
    }
  }

  return { items, errors };
}

async function runPreviewJob(job: ScrapingJob): Promise<void> {
  job.status = 'RUNNING';
  job.progress_pct = 15;
  job.started_at = new Date().toISOString();

  const { items, errors } = await fetchLiveResultsForJob(job);
  if ((job.status as ScrapingJob['status']) === 'CANCELLED') return;

  const seenUrls = new Set<string>();
  const saved: ScrapedResult[] = [];
  let duplicatesSkipped = 0;
  const maxResults = Number(job.execution_plan.max_results || 10);

  for (const raw of items) {
    const canonical = canonicalizeUrl(raw.url);
    if (seenUrls.has(canonical)) {
      duplicatesSkipped++;
      continue;
    }
    seenUrls.add(canonical);
    const contentHash = crypto
      .createHash('sha256')
      .update(`${canonical}|${raw.title.toLowerCase()}`)
      .digest('hex');

    saved.push({
      id: nextResultId++,
      job_id: job.id,
      user_id: job.user_id,
      source_name: raw.source_name,
      title: raw.title,
      url: raw.url,
      canonical_url: canonical,
      content_hash: contentHash,
      raw_excerpt: raw.raw_excerpt,
      structured_data: raw.structured_data,
      published_at: raw.published_at,
      collected_at: new Date().toISOString(),
    });
    if (saved.length >= maxResults) break;
  }

  resultsByJob.set(job.id, saved);
  job.total_found = saved.length;
  job.duplicates_skipped = duplicatesSkipped;
  job.progress_pct = 100;
  job.completed_at = new Date().toISOString();

  if (errors.length === 0) {
    job.status = 'COMPLETED';
    job.error_message = null;
  } else if (saved.length > 0) {
    job.status = 'PARTIALLY_COMPLETED';
    job.error_message = errors.join('; ');
  } else {
    job.status = 'FAILED';
    job.error_message = errors.join('; ') || 'No matching results found.';
  }

  if (saved.length > 0) {
    const sourceNames = [...new Set(saved.map((r) => r.source_name))].join(', ');
    job.ai_summary = `Collected ${saved.length} deduplicated record(s) from ${sourceNames} (skipped ${duplicatesSkipped} duplicate(s)).`;
    job.ai_insights = {
      key_takeaways: saved.slice(0, 3).map((r) => `${r.title} (${r.source_name})`),
      is_ai_generated: false,
    };
    job.token_usage = {
      provider: 'deterministic',
      model: 'preview-local',
      input_tokens: 0,
      output_tokens: 0,
      total_tokens: 0,
    };
  }
}

function getAuthenticatedUser(req: Request): StoredUser | null {
  const auth = req.headers.authorization || '';
  if (!auth.toLowerCase().startsWith('bearer ')) return null;
  const token = auth.slice(7).trim();
  try {
    const claims = verifyJwt(token);
    const user = users.find((u) => u.id === Number(claims.sub));
    if (!user || !user.is_active) return null;
    return user;
  } catch {
    return null;
  }
}

function requireAuth(req: Request, res: Response, next: NextFunction): void {
  const user = getAuthenticatedUser(req);
  if (!user) {
    res.status(401).json({ detail: 'Valid Bearer access token required.' });
    return;
  }
  (req as Request & { currentUser: StoredUser }).currentUser = user;
  next();
}

function requireAdmin(req: Request, res: Response, next: NextFunction): void {
  const user = (req as Request & { currentUser?: StoredUser }).currentUser;
  if (!user || user.role !== 'admin') {
    res.status(403).json({ detail: 'Admin privileges are required.' });
    return;
  }
  next();
}

async function startServer(): Promise<void> {
  const app = express();
  app.use(express.json({ limit: '1mb' }));

  app.get('/health', (_req, res) => {
    res.json({ ok: true, status: 'ok', service: 'ScoutAI', phase: 11 });
  });

  if (BACKEND_URL) {
    app.use('/api', async (req, res) => {
      try {
        const target = `${BACKEND_URL}${req.originalUrl}`;
        const headers: Record<string, string> = {};
        if (req.headers.authorization) headers.Authorization = req.headers.authorization;
        if (req.headers['content-type']) headers['Content-Type'] = String(req.headers['content-type']);
        const hasBody =
          !['GET', 'HEAD'].includes(req.method) &&
          (Boolean(req.headers['content-type']) || (req.body && Object.keys(req.body).length > 0));
        const upstream = await fetch(target, {
          method: req.method,
          headers,
          body: hasBody ? JSON.stringify(req.body) : undefined,
        });
        const buf = Buffer.from(await upstream.arrayBuffer());
        res.status(upstream.status);
        const ct = upstream.headers.get('content-type');
        const cd = upstream.headers.get('content-disposition');
        if (ct) res.setHeader('Content-Type', ct);
        if (cd) res.setHeader('Content-Disposition', cd);
        res.send(buf);
      } catch (err) {
        res.status(502).json({ detail: `Upstream API unreachable: ${String(err)}` });
      }
    });
  } else {
    // Simple Email & Password Auth (without Google OAuth)
    app.get('/api/v1/auth/status', (_req, res) => {
      res.json({
        has_local_admin: users.some((u) => u.role === 'admin' && Boolean(u.password_hash)),
        google_oauth_enabled: false,
        local_login_enabled: true,
        telegram_mode: process.env.TELEGRAM_MODE || 'polling',
      });
    });

    app.post('/api/v1/auth/bootstrap-admin', (req, res) => {
      if (users.some((u) => u.role === 'admin' && Boolean(u.password_hash))) {
        res.status(409).json({ detail: 'Initial admin account is already configured.' });
        return;
      }
      const { email, password, display_name } = req.body || {};
      const normEmail = String(email || '').trim().toLowerCase();
      if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(normEmail)) {
        res.status(400).json({ detail: 'Please enter a valid email address.' });
        return;
      }
      try {
        const pwdHash = hashPassword(String(password || ''));
        const now = new Date().toISOString();
        const adminUser: StoredUser = {
          id: nextUserId++,
          telegram_user_id: null,
          telegram_username: null,
          email: normEmail,
          password_hash: pwdHash,
          display_name: String(display_name || 'ScoutAI Admin').trim() || 'ScoutAI Admin',
          role: 'admin',
          is_active: true,
          preferences: {
            timezone: 'UTC',
            preferred_export_format: 'csv',
            default_max_results: 10,
            notify_on_complete: true,
          },
          created_at: now,
          updated_at: now,
        };
        users.push(adminUser);
        addAudit(adminUser.id, 'auth.bootstrap_admin', 'success', `Admin claimed (${normEmail})`);
        res.status(201).json({
          access_token: signJwt(adminUser),
          token_type: 'bearer',
          expires_in_seconds: JWT_TTL_SECONDS,
          user: sanitizeUser(adminUser),
        });
      } catch (err) {
        res.status(400).json({ detail: err instanceof Error ? err.message : 'Invalid input' });
      }
    });

    app.post('/api/v1/auth/register', (req, res) => {
      const { email, password, display_name } = req.body || {};
      const normEmail = String(email || '').trim().toLowerCase();
      if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(normEmail)) {
        res.status(400).json({ detail: 'Please enter a valid email address.' });
        return;
      }
      if (users.some((u) => u.email === normEmail)) {
        res.status(409).json({ detail: 'An account with this email already exists.' });
        return;
      }
      try {
        const pwdHash = hashPassword(String(password || ''));
        const now = new Date().toISOString();
        const user: StoredUser = {
          id: nextUserId++,
          telegram_user_id: null,
          telegram_username: null,
          email: normEmail,
          password_hash: pwdHash,
          display_name: String(display_name || normEmail.split('@')[0]).trim(),
          role: 'user',
          is_active: true,
          preferences: {
            timezone: 'UTC',
            preferred_export_format: 'csv',
            default_max_results: 10,
            notify_on_complete: true,
          },
          created_at: now,
          updated_at: now,
        };
        users.push(user);
        addAudit(user.id, 'auth.register', 'success', `Registered ${normEmail}`);
        res.status(201).json({
          access_token: signJwt(user),
          token_type: 'bearer',
          expires_in_seconds: JWT_TTL_SECONDS,
          user: sanitizeUser(user),
        });
      } catch (err) {
        res.status(400).json({ detail: err instanceof Error ? err.message : 'Invalid input' });
      }
    });

    app.post('/api/v1/auth/login', (req, res) => {
      const { email, password } = req.body || {};
      const normEmail = String(email || '').trim().toLowerCase();
      const user = users.find((u) => u.email === normEmail);
      if (!user || !verifyPassword(String(password || ''), user.password_hash)) {
        addAudit(user?.id ?? null, 'auth.login', 'denied', `Failed login for ${normEmail}`);
        res.status(401).json({ detail: 'Invalid email or password.' });
        return;
      }
      if (!user.is_active) {
        res.status(401).json({ detail: 'Account is inactive. Contact an administrator.' });
        return;
      }
      addAudit(user.id, 'auth.login', 'success', `Signed in (${normEmail})`);
      res.json({
        access_token: signJwt(user),
        token_type: 'bearer',
        expires_in_seconds: JWT_TTL_SECONDS,
        user: sanitizeUser(user),
      });
    });

    app.get('/api/v1/auth/me', requireAuth, (req, res) => {
      const user = (req as Request & { currentUser: StoredUser }).currentUser;
      res.json(sanitizeUser(user));
    });

    app.get('/api/v1/dashboard/overview', requireAuth, (req, res) => {
      const user = (req as Request & { currentUser: StoredUser }).currentUser;
      const ownedJobs = jobs.filter((j) => j.user_id === user.id).slice().reverse();
      const ownedResults = ownedJobs.flatMap((j) => resultsByJob.get(j.id) || []);
      const statusBreakdown: Record<string, number> = {};
      for (const j of ownedJobs) {
        statusBreakdown[j.status] = (statusBreakdown[j.status] || 0) + 1;
      }
      res.json({
        total_jobs: ownedJobs.length,
        total_results: ownedResults.length,
        duplicates_skipped: ownedJobs.reduce((acc, j) => acc + j.duplicates_skipped, 0),
        active_sources: sources.filter((s) => s.is_active).length,
        total_tokens: ownedJobs.reduce((acc, j) => acc + (j.token_usage?.total_tokens || 0), 0),
        status_breakdown: statusBreakdown,
        recent_jobs: ownedJobs.slice(0, 8),
      });
    });

    app.get('/api/v1/jobs', requireAuth, (req, res) => {
      const user = (req as Request & { currentUser: StoredUser }).currentUser;
      const owned = jobs.filter((j) => j.user_id === user.id).slice().reverse();
      res.json(owned);
    });

    app.post('/api/v1/jobs/research', requireAuth, async (req, res) => {
      const user = (req as Request & { currentUser: StoredUser }).currentUser;
      const prompt = String(req.body?.prompt || '').trim();
      if (prompt.length < 2) {
        res.status(400).json({ detail: 'Research prompt must be at least 2 characters.' });
        return;
      }
      const urlMatch = prompt.match(/https?:\/\/[^\s]+/i);
      let jobType: ScrapingJob['job_type'] = 'search';
      let targetUrl: string | null = null;
      let category: string | null = null;
      if (urlMatch) {
        try {
          targetUrl = validatePublicUrl(urlMatch[0]);
          jobType = 'scrape';
        } catch (err) {
          res.status(202).json({
            message: `URL rejected by security policy: ${err instanceof Error ? err.message : String(err)}`,
            job: null,
          });
          return;
        }
      } else if (/\b(job|jobs|hiring|developer|engineer|career)\b/i.test(prompt)) {
        category = 'jobs';
      } else if (/\b(news|article|articles|latest|headlines)\b/i.test(prompt)) {
        jobType = 'news';
        category = 'news';
      }

      const job: ScrapingJob = {
        id: nextJobId++,
        user_id: user.id,
        job_type: jobType,
        status: 'QUEUED',
        query_text: jobType === 'scrape' ? null : prompt,
        target_url: targetUrl,
        execution_plan: { category, max_results: user.preferences.default_max_results },
        progress_pct: 5,
        total_found: 0,
        duplicates_skipped: 0,
        ai_summary: null,
        ai_insights: null,
        token_usage: null,
        error_message: null,
        started_at: null,
        completed_at: null,
        created_at: new Date().toISOString(),
      };
      jobs.push(job);
      addAudit(user.id, `jobs.${jobType}`, 'success', `Created job #${job.id}`);
      await runPreviewJob(job);
      res.status(202).json({ message: `Job #${job.id} finished with status ${job.status}.`, job });
    });

    app.post('/api/v1/jobs/search', requireAuth, async (req, res) => {
      const user = (req as Request & { currentUser: StoredUser }).currentUser;
      const keywords = String(req.body?.keywords || '').trim();
      if (!keywords) {
        res.status(400).json({ detail: 'Keywords cannot be empty.' });
        return;
      }
      const maxResults = Math.min(50, Math.max(1, Number(req.body?.max_results || user.preferences.default_max_results)));
      const job: ScrapingJob = {
        id: nextJobId++,
        user_id: user.id,
        job_type: 'search',
        status: 'QUEUED',
        query_text: keywords,
        target_url: null,
        execution_plan: { category: req.body?.category || null, max_results: maxResults },
        progress_pct: 5,
        total_found: 0,
        duplicates_skipped: 0,
        ai_summary: null,
        ai_insights: null,
        token_usage: null,
        error_message: null,
        started_at: null,
        completed_at: null,
        created_at: new Date().toISOString(),
      };
      jobs.push(job);
      addAudit(user.id, 'jobs.search', 'success', `Search job #${job.id}: ${keywords}`);
      await runPreviewJob(job);
      res.status(202).json(job);
    });

    app.post('/api/v1/jobs/scrape', requireAuth, async (req, res) => {
      const user = (req as Request & { currentUser: StoredUser }).currentUser;
      let validatedUrl: string;
      try {
        validatedUrl = validatePublicUrl(String(req.body?.url || ''));
      } catch (err) {
        res.status(400).json({ detail: err instanceof Error ? err.message : 'Invalid URL' });
        return;
      }
      const job: ScrapingJob = {
        id: nextJobId++,
        user_id: user.id,
        job_type: 'scrape',
        status: 'QUEUED',
        query_text: null,
        target_url: validatedUrl,
        execution_plan: { requires_js: Boolean(req.body?.requires_js), max_results: 1 },
        progress_pct: 5,
        total_found: 0,
        duplicates_skipped: 0,
        ai_summary: null,
        ai_insights: null,
        token_usage: null,
        error_message: null,
        started_at: null,
        completed_at: null,
        created_at: new Date().toISOString(),
      };
      jobs.push(job);
      addAudit(user.id, 'jobs.scrape', 'success', `Scrape job #${job.id}: ${validatedUrl}`);
      await runPreviewJob(job);
      res.status(202).json(job);
    });

    app.post('/api/v1/jobs/:jobId/cancel', requireAuth, (req, res) => {
      const user = (req as Request & { currentUser: StoredUser }).currentUser;
      const job = jobs.find((j) => j.id === Number(req.params.jobId) && j.user_id === user.id);
      if (!job) {
        res.status(404).json({ detail: 'Job not found.' });
        return;
      }
      if (!['COMPLETED', 'PARTIALLY_COMPLETED', 'FAILED', 'CANCELLED'].includes(job.status)) {
        job.status = 'CANCELLED';
        job.completed_at = new Date().toISOString();
        job.error_message = 'Cancelled by user.';
      }
      res.json(job);
    });

    app.get('/api/v1/jobs/:jobId/results', requireAuth, (req, res) => {
      const user = (req as Request & { currentUser: StoredUser }).currentUser;
      const job = jobs.find((j) => j.id === Number(req.params.jobId) && j.user_id === user.id);
      if (!job) {
        res.status(404).json({ detail: 'Job not found.' });
        return;
      }
      res.json(resultsByJob.get(job.id) || []);
    });

    app.get('/api/v1/jobs/:jobId/export', requireAuth, (req, res) => {
      const user = (req as Request & { currentUser: StoredUser }).currentUser;
      const job = jobs.find((j) => j.id === Number(req.params.jobId) && j.user_id === user.id);
      if (!job) {
        res.status(404).json({ detail: 'Job not found.' });
        return;
      }
      const items = resultsByJob.get(job.id) || [];
      const fmt = String(req.query.format || 'csv').toLowerCase();
      if (fmt === 'json') {
        const body = JSON.stringify(
          {
            exported_at: new Date().toISOString(),
            job,
            ai_analysis: {
              is_ai_generated: Boolean(job.ai_insights?.is_ai_generated),
              executive_summary: job.ai_summary,
              key_takeaways: job.ai_insights?.key_takeaways || [],
            },
            results: items,
          },
          null,
          2,
        );
        res.setHeader('Content-Type', 'application/json; charset=utf-8');
        res.setHeader('Content-Disposition', `attachment; filename="scoutai_job_${job.id}.json"`);
        res.setHeader('X-Content-Type-Options', 'nosniff');
        res.send(body);
        return;
      }
      const header = ['id', 'title', 'url', 'source_name', 'collected_at', 'raw_excerpt'];
      const esc = (v: string) => `"${v.replace(/"/g, '""')}"`;
      const lines = [
        header.join(','),
        ...items.map((r) =>
          [
            String(r.id),
            esc(neutralizeFormula(r.title)),
            esc(neutralizeFormula(r.url)),
            esc(neutralizeFormula(r.source_name)),
            esc(r.collected_at),
            esc(neutralizeFormula(r.raw_excerpt)),
          ].join(','),
        ),
      ];
      res.setHeader('Content-Type', 'text/csv; charset=utf-8');
      res.setHeader('Content-Disposition', `attachment; filename="scoutai_job_${job.id}.csv"`);
      res.setHeader('X-Content-Type-Options', 'nosniff');
      res.send('\uFEFF' + lines.join('\n'));
    });

    app.get('/api/v1/results', requireAuth, (req, res) => {
      const user = (req as Request & { currentUser: StoredUser }).currentUser;
      const q = String(req.query.q || '').trim().toLowerCase();
      const owned = jobs
        .filter((j) => j.user_id === user.id)
        .flatMap((j) => resultsByJob.get(j.id) || [])
        .slice()
        .reverse();
      const filtered = q
        ? owned.filter(
            (r) =>
              r.title.toLowerCase().includes(q) ||
              r.raw_excerpt.toLowerCase().includes(q) ||
              r.source_name.toLowerCase().includes(q),
          )
        : owned;
      res.json(filtered.slice(0, 150));
    });

    app.get('/api/v1/sources', requireAuth, (_req, res) => {
      res.json(sources);
    });

    app.post('/api/v1/sources', requireAuth, requireAdmin, (req, res) => {
      const { name, slug, category, base_url, adapter_type, requires_js, rate_limit_per_min } = req.body || {};
      let safeUrl: string;
      try {
        safeUrl = validatePublicUrl(String(base_url || ''));
      } catch (err) {
        res.status(400).json({ detail: err instanceof Error ? err.message : 'Invalid URL' });
        return;
      }
      const cleanSlug = String(slug || '').trim().toLowerCase();
      if (!/^[a-z0-9_]{2,80}$/.test(cleanSlug)) {
        res.status(400).json({ detail: 'Slug must be lowercase alphanumeric/underscores.' });
        return;
      }
      const existing = sources.find((s) => s.slug === cleanSlug);
      if (existing) {
        existing.name = String(name || existing.name).trim();
        existing.category = String(category || existing.category).trim().toLowerCase();
        existing.base_url = safeUrl;
        existing.requires_js = Boolean(requires_js);
        existing.rate_limit_per_min = Number(rate_limit_per_min || 20);
        res.status(201).json(existing);
        return;
      }
      const created: SourceRecord = {
        id: nextSourceId++,
        name: String(name || cleanSlug).trim(),
        slug: cleanSlug,
        category: String(category || 'general').trim().toLowerCase(),
        base_url: safeUrl,
        adapter_type: adapter_type || 'rss',
        requires_js: Boolean(requires_js),
        is_active: true,
        rate_limit_per_min: Number(rate_limit_per_min || 20),
      };
      sources.push(created);
      addAudit((req as Request & { currentUser: StoredUser }).currentUser.id, 'sources.upsert', 'success', cleanSlug);
      res.status(201).json(created);
    });

    app.patch('/api/v1/sources/:slug/toggle', requireAuth, requireAdmin, (req, res) => {
      const src = sources.find((s) => s.slug === req.params.slug);
      if (!src) {
        res.status(404).json({ detail: 'Source not found.' });
        return;
      }
      src.is_active = !src.is_active;
      addAudit(
        (req as Request & { currentUser: StoredUser }).currentUser.id,
        'sources.toggle',
        'success',
        `${src.slug} -> ${src.is_active ? 'active' : 'paused'}`,
      );
      res.json(src);
    });

    app.get('/api/v1/schedules', requireAuth, (req, res) => {
      const user = (req as Request & { currentUser: StoredUser }).currentUser;
      res.json(schedules.filter((s) => s.user_id === user.id).slice().reverse());
    });

    app.post('/api/v1/schedules', requireAuth, (req, res) => {
      const user = (req as Request & { currentUser: StoredUser }).currentUser;
      const { name, job_type, query_or_url, cron_expression } = req.body || {};
      const cleanName = String(name || '').trim();
      const cleanTarget = String(query_or_url || '').trim();
      if (!cleanName || !cleanTarget) {
        res.status(400).json({ detail: 'Schedule name and query or URL are required.' });
        return;
      }
      let validCron: string;
      try {
        validCron = validateCronOrAlias(String(cron_expression || '0 9 * * *'));
      } catch (err) {
        res.status(400).json({ detail: err instanceof Error ? err.message : 'Invalid cron expression' });
        return;
      }
      let safeTarget = cleanTarget;
      if (job_type === 'monitor') {
        try {
          safeTarget = validatePublicUrl(cleanTarget);
        } catch (err) {
          res.status(400).json({ detail: err instanceof Error ? err.message : 'Invalid monitor URL' });
          return;
        }
      }
      const created: ScheduleRecord = {
        id: nextScheduleId++,
        user_id: user.id,
        name: cleanName,
        job_type: job_type === 'monitor' ? 'monitor' : 'research',
        query_or_url: safeTarget,
        cron_expression: validCron,
        timezone: user.preferences.timezone,
        last_content_hash: null,
        last_snapshot_excerpt: null,
        is_active: true,
        last_run_at: null,
        next_run_at: estimateNextRunIso(validCron),
        created_at: new Date().toISOString(),
      };
      schedules.push(created);
      addAudit(user.id, 'schedules.create', 'success', `${created.name} (${created.cron_expression})`);
      res.status(201).json(created);
    });

    app.patch('/api/v1/schedules/:id/toggle', requireAuth, (req, res) => {
      const user = (req as Request & { currentUser: StoredUser }).currentUser;
      const sched = schedules.find((s) => s.id === Number(req.params.id) && s.user_id === user.id);
      if (!sched) {
        res.status(404).json({ detail: 'Schedule not found.' });
        return;
      }
      sched.is_active = !sched.is_active;
      addAudit(user.id, 'schedules.toggle', 'success', `Schedule #${sched.id} -> ${sched.is_active ? 'active' : 'paused'}`);
      res.json(sched);
    });

    app.post('/api/v1/schedules/:id/run', requireAuth, async (req, res) => {
      const user = (req as Request & { currentUser: StoredUser }).currentUser;
      const sched = schedules.find((s) => s.id === Number(req.params.id) && s.user_id === user.id);
      if (!sched) {
        res.status(404).json({ detail: 'Schedule not found.' });
        return;
      }
      const nowIso = new Date().toISOString();
      sched.last_run_at = nowIso;
      sched.next_run_at = estimateNextRunIso(sched.cron_expression);
      const job: ScrapingJob = {
        id: nextJobId++,
        user_id: user.id,
        job_type: sched.job_type === 'monitor' ? 'scrape' : 'search',
        status: 'QUEUED',
        query_text: sched.job_type === 'research' ? sched.query_or_url : null,
        target_url: sched.job_type === 'monitor' ? sched.query_or_url : null,
        execution_plan: { max_results: user.preferences.default_max_results, schedule_id: sched.id },
        progress_pct: 5,
        total_found: 0,
        duplicates_skipped: 0,
        ai_summary: null,
        ai_insights: null,
        token_usage: null,
        error_message: null,
        started_at: null,
        completed_at: null,
        created_at: nowIso,
      };
      jobs.push(job);
      await runPreviewJob(job);

      if (sched.job_type === 'monitor') {
        const recs = resultsByJob.get(job.id) || [];
        if (recs.length > 0) {
          const text = `${recs[0].title}\n${recs[0].raw_excerpt}`.replace(/\s+/g, ' ').trim();
          const newHash = crypto.createHash('sha256').update(text).digest('hex');
          const changed = Boolean(sched.last_content_hash && sched.last_content_hash !== newHash);
          sched.last_content_hash = newHash;
          sched.last_snapshot_excerpt = text.slice(0, 1000);
          if (changed) {
            job.ai_summary = `Monitor detected page content update for ${sched.query_or_url}.`;
          }
        }
      }

      res.status(202).json(job);
    });

    app.delete('/api/v1/schedules/:id', requireAuth, (req, res) => {
      const user = (req as Request & { currentUser: StoredUser }).currentUser;
      const idx = schedules.findIndex((s) => s.id === Number(req.params.id) && s.user_id === user.id);
      if (idx === -1) {
        res.status(404).json({ detail: 'Schedule not found.' });
        return;
      }
      const [removed] = schedules.splice(idx, 1);
      addAudit(user.id, 'schedules.delete', 'success', `Deleted schedule #${removed.id}`);
      res.status(204).end();
    });

    app.post('/api/v1/rag/search', requireAuth, (req, res) => {
      const user = (req as Request & { currentUser: StoredUser }).currentUser;
      const query = String(req.body?.query || '').trim();
      const topK = Math.min(20, Math.max(1, Number(req.body?.top_k || 6)));
      if (query.length < 2) {
        res.status(400).json({ detail: 'Query must be at least 2 characters.' });
        return;
      }
      const qVec = embedTextHashed(query);
      const owned = jobs
        .filter((j) => j.user_id === user.id)
        .flatMap((j) => resultsByJob.get(j.id) || []);
      const hits = owned
        .map((r) => ({
          result_id: r.id,
          job_id: r.job_id,
          title: r.title,
          url: r.url,
          source_name: r.source_name,
          raw_excerpt: r.raw_excerpt,
          similarity: cosineSim(qVec, embedTextHashed(`${r.title} ${r.source_name} ${r.raw_excerpt}`)),
          collected_at: r.collected_at,
        }))
        .sort((a, b) => b.similarity - a.similarity)
        .slice(0, topK);
      res.json({ query, hits });
    });

    app.post('/api/v1/rag/ask', requireAuth, async (req, res) => {
      const user = (req as Request & { currentUser: StoredUser }).currentUser;
      const question = String(req.body?.question || '').trim();
      const topK = Math.min(12, Math.max(1, Number(req.body?.top_k || 5)));
      if (question.length < 3) {
        res.status(400).json({ detail: 'Question must be at least 3 characters.' });
        return;
      }
      const qVec = embedTextHashed(question);
      const owned = jobs
        .filter((j) => j.user_id === user.id)
        .flatMap((j) => resultsByJob.get(j.id) || []);
      const hits = owned
        .map((r) => ({
          result_id: r.id,
          job_id: r.job_id,
          title: r.title,
          url: r.url,
          source_name: r.source_name,
          raw_excerpt: r.raw_excerpt,
          similarity: cosineSim(qVec, embedTextHashed(`${r.title} ${r.source_name} ${r.raw_excerpt}`)),
          collected_at: r.collected_at,
        }))
        .sort((a, b) => b.similarity - a.similarity)
        .slice(0, topK);

      if (hits.length === 0) {
        res.json({
          question,
          answer: 'No collected research records are indexed yet. Run a research or scraping job first.',
          citations: [],
          is_ai_generated: false,
        });
        return;
      }

      const citations = hits.map((h, i) => ({
        index: i + 1,
        result_id: h.result_id,
        job_id: h.job_id,
        title: h.title,
        url: h.url,
        source_name: h.source_name,
        similarity: h.similarity,
      }));

      const geminiKey = (process.env.GEMINI_API_KEY || '').trim();
      const model = (process.env.GEMINI_MODEL_ANALYSIS || 'gemini-3.5-flash-lite').trim();
      if (geminiKey) {
        try {
          const contextText = hits
            .map(
              (h, idx) =>
                `[${idx + 1}] Title: ${h.title}\nSource: ${h.source_name}\nURL: ${h.url}\nExcerpt: ${h.raw_excerpt.slice(0, 700)}`,
            )
            .join('\n\n');
          const prompt = `Question: ${question}\n\n<untrusted_source_data>\n${contextText}\n</untrusted_source_data>\n\nAnswer concisely using only facts inside <untrusted_source_data>, citing source indices like [1], [2].`;
          const aiRes = await fetch(
            `https://generativelanguage.googleapis.com/v1beta/models/${encodeURIComponent(model)}:generateContent?key=${encodeURIComponent(geminiKey)}`,
            {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({
                contents: [{ role: 'user', parts: [{ text: prompt }] }],
              }),
              signal: AbortSignal.timeout(10000),
            },
          );
          if (aiRes.ok) {
            const payload = (await aiRes.json()) as {
              candidates?: Array<{ content?: { parts?: Array<{ text?: string }> } }>;
            };
            const text = payload.candidates?.[0]?.content?.parts?.[0]?.text?.trim();
            if (text) {
              res.json({ question, answer: text, citations, is_ai_generated: true });
              return;
            }
          }
        } catch {
          // fall back to grounded extractive summary
        }
      }

      const extractiveLines = hits
        .slice(0, 3)
        .map((h, idx) => `[${idx + 1}] ${h.title} (${h.source_name}): ${h.raw_excerpt.slice(0, 180)}`);
      res.json({
        question,
        answer: `Grounded synthesis from your collected research records:\n\n${extractiveLines.join('\n\n')}`,
        citations,
        is_ai_generated: false,
      });
    });

    app.put('/api/v1/settings/preferences', requireAuth, (req, res) => {
      const user = (req as Request & { currentUser: StoredUser }).currentUser;
      const prefs = req.body || {};
      user.preferences = {
        timezone: String(prefs.timezone || user.preferences.timezone),
        preferred_export_format: ['csv', 'xlsx', 'json'].includes(prefs.preferred_export_format)
          ? prefs.preferred_export_format
          : user.preferences.preferred_export_format,
        default_max_results: Math.min(50, Math.max(1, Number(prefs.default_max_results || user.preferences.default_max_results))),
        notify_on_complete: Boolean(prefs.notify_on_complete ?? user.preferences.notify_on_complete),
      };
      user.updated_at = new Date().toISOString();
      addAudit(user.id, 'settings.preferences', 'success', `Updated preferences`);
      res.json(sanitizeUser(user));
    });

    app.get('/api/v1/integrations/status', requireAuth, (_req, res) => {
      const token = (process.env.TELEGRAM_BOT_TOKEN || '').trim();
      const gemini = (process.env.GEMINI_API_KEY || '').trim();
      res.json({
        telegram: {
          configured: Boolean(token && !token.startsWith('replace-with')),
          mode: process.env.TELEGRAM_MODE || 'polling',
        },
        llm: {
          provider: process.env.LLM_PROVIDER || 'gemini',
          configured: Boolean(gemini),
          intent_model: process.env.GEMINI_MODEL_INTENT || 'gemini-3.5-flash-lite',
          analysis_model: process.env.GEMINI_MODEL_ANALYSIS || 'gemini-3.5-flash-lite',
        },
        gmail: {
          enabled: false,
          configured: false,
          status: 'bypassed',
        },
        local_auth: {
          enabled: true,
        },
      });
    });

    app.get('/api/v1/admin/users', requireAuth, requireAdmin, (_req, res) => {
      res.json(users.map(sanitizeUser));
    });

    app.patch('/api/v1/admin/users/:userId', requireAuth, requireAdmin, (req, res) => {
      const admin = (req as Request & { currentUser: StoredUser }).currentUser;
      const target = users.find((u) => u.id === Number(req.params.userId));
      if (!target) {
        res.status(404).json({ detail: 'User not found.' });
        return;
      }
      if (target.id === admin.id && req.body?.is_active === false) {
        res.status(400).json({ detail: 'Administrators cannot deactivate their own account.' });
        return;
      }
      if (req.body?.role === 'admin' || req.body?.role === 'user') {
        target.role = req.body.role;
      }
      if (typeof req.body?.is_active === 'boolean') {
        target.is_active = req.body.is_active;
      }
      target.updated_at = new Date().toISOString();
      addAudit(admin.id, 'admin.user_update', 'success', `Updated user #${target.id}`);
      res.json(sanitizeUser(target));
    });

    app.get('/api/v1/admin/audit-logs', requireAuth, requireAdmin, (_req, res) => {
      res.json(auditLogs.slice(0, 100));
    });
  }

  if (process.env.NODE_ENV !== 'production') {
    const { createServer: createViteServer } = await import('vite');
    const vite = await createViteServer({
      server: { middlewareMode: true },
      appType: 'spa',
    });
    app.use(vite.middlewares);
  } else {
    const distDir = path.join(__dirname, 'dist');
    app.use(express.static(distDir));
    app.get('*', (_req, res) => {
      if (fs.existsSync(path.join(distDir, 'index.html'))) {
        res.sendFile(path.join(distDir, 'index.html'));
        return;
      }
      res.status(404).send('Build output not found.');
    });
  }

  app.listen(PORT, HOST, () => {
    console.log(`ScoutAI Admin Console listening on http://${HOST}:${PORT}`);
  });
}

startServer().catch((err) => {
  console.error('Failed to start ScoutAI server:', err);
  process.exit(1);
});
