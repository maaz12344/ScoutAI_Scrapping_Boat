import { useEffect, useState } from 'react';
import { apiClient } from '../lib/api';
import type { IntegrationsStatus } from '../types';

export function IntegrationsPage() {
  const [status, setStatus] = useState<IntegrationsStatus | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiClient
      .getIntegrationsStatus()
      .then(setStatus)
      .catch((err) => setError(err instanceof Error ? err.message : 'Unable to load integrations.'));
  }, []);

  if (error) {
    return (
      <p role="alert" className="text-sm text-red-600 dark:text-red-400">
        {error}
      </p>
    );
  }

  return (
    <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
      <section className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 space-y-2">
        <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
          Telegram Bot Channel
        </h2>
        <p className="text-sm text-slate-600 dark:text-slate-400">
          Delivery Mode: <span className="font-mono">{status?.telegram.mode ?? 'polling'}</span>
        </p>
        <p className="text-xs text-slate-500 dark:text-slate-400">
          Status: {status?.telegram.configured ? 'Bot token configured' : 'Set TELEGRAM_BOT_TOKEN in .env for live polling'}
        </p>
      </section>

      <section className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 space-y-2">
        <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
          Google Gemini LLM
        </h2>
        <p className="text-sm text-slate-600 dark:text-slate-400">
          Provider: <span className="font-mono">{status?.llm.provider ?? 'gemini'}</span> · Model:{' '}
          <span className="font-mono">{status?.llm.analysis_model ?? 'gemini-3.5-flash-lite'}</span>
        </p>
        <p className="text-xs text-slate-500 dark:text-slate-400">
          Status:{' '}
          {status?.llm.configured
            ? 'GEMINI_API_KEY configured'
            : 'Deterministic fallback active until GEMINI_API_KEY is added'}
        </p>
      </section>

      <section className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 space-y-2">
        <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
          Simple Local Authentication
        </h2>
        <p className="text-sm text-emerald-700 dark:text-emerald-400 font-medium">
          Active (Email & Password Login)
        </p>
        <p className="text-xs text-slate-500 dark:text-slate-400">
          Protected with salted scrypt password hashes and HS256 Bearer tokens without requiring Google Sign-In.
        </p>
      </section>

      <section className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 space-y-2">
        <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
          Gmail OAuth 2.0 Delivery
        </h2>
        <p className="text-sm text-amber-700 dark:text-amber-400 font-medium">
          Bypassed (GMAIL_ENABLED=false)
        </p>
        <p className="text-xs text-slate-500 dark:text-slate-400">
          Deferred per project settings. Reports remain available directly in Telegram and as CSV, Excel, and JSON downloads.
        </p>
      </section>
    </div>
  );
}
