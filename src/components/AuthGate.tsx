import { useEffect, useState } from 'react';
import { Lock, Mail, ShieldCheck, UserPlus } from 'lucide-react';
import { apiClient, setAuthToken } from '../lib/api';
import type { AuthStatus, UserProfile } from '../types';

interface AuthGateProps {
  onAuthenticated: (user: UserProfile) => void;
}

type AuthTab = 'bootstrap' | 'login' | 'register';

export function AuthGate({ onAuthenticated }: AuthGateProps) {
  const [status, setStatus] = useState<AuthStatus | null>(null);
  const [tab, setTab] = useState<AuthTab>('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [displayName, setDisplayName] = useState('');
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    apiClient
      .getAuthStatus()
      .then((res) => {
        if (!active) return;
        setStatus(res);
        setTab(res.has_local_admin ? 'login' : 'bootstrap');
      })
      .catch((err) => {
        if (active) setError(err instanceof Error ? err.message : 'Unable to reach auth service.');
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const resp =
        tab === 'bootstrap'
          ? await apiClient.bootstrapAdmin({
              email,
              password,
              display_name: displayName || 'ScoutAI Admin',
            })
          : tab === 'register'
            ? await apiClient.register({
                email,
                password,
                display_name: displayName || 'ScoutAI User',
              })
            : await apiClient.login({ email, password });

      setAuthToken(resp.access_token);
      onAuthenticated(resp.user);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Authentication failed.');
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 dark:bg-slate-950 dark:text-slate-100 flex items-center justify-center p-6">
      <div className="w-full max-w-md bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-8">
        <div className="mb-6">
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900 dark:text-slate-100">
            ScoutAI
          </h1>
          <p className="mt-1.5 text-sm text-slate-600 dark:text-slate-400 leading-relaxed">
            Personal research, permitted web scraping, and structured reporting console.
          </p>
          <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">
            Local Email Sign-In · Google OAuth Bypassed · Telegram{' '}
            {status?.telegram_mode ?? 'polling'}
          </p>
        </div>

        {loading ? (
          <div className="space-y-3 py-6">
            <div className="h-9 bg-slate-100 dark:bg-slate-800 rounded-lg animate-pulse" />
            <div className="h-9 bg-slate-100 dark:bg-slate-800 rounded-lg animate-pulse" />
            <div className="h-10 bg-slate-100 dark:bg-slate-800 rounded-lg animate-pulse" />
          </div>
        ) : (
          <>
            <div className="flex items-center gap-1 p-1 mb-6 bg-slate-100 dark:bg-slate-800 rounded-lg">
              {!status?.has_local_admin && (
                <button
                  type="button"
                  onClick={() => {
                    setTab('bootstrap');
                    setError(null);
                  }}
                  className={`flex-1 py-2 px-3 text-xs font-medium rounded-md transition-colors whitespace-nowrap shrink-0 ${
                    tab === 'bootstrap'
                      ? 'bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 shadow-xs'
                      : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200'
                  }`}
                >
                  Setup Admin
                </button>
              )}
              <button
                type="button"
                onClick={() => {
                  setTab('login');
                  setError(null);
                }}
                className={`flex-1 py-2 px-3 text-xs font-medium rounded-md transition-colors whitespace-nowrap shrink-0 ${
                  tab === 'login'
                    ? 'bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 shadow-xs'
                    : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200'
                }`}
              >
                Sign In
              </button>
              <button
                type="button"
                onClick={() => {
                  setTab('register');
                  setError(null);
                }}
                className={`flex-1 py-2 px-3 text-xs font-medium rounded-md transition-colors whitespace-nowrap shrink-0 ${
                  tab === 'register'
                    ? 'bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 shadow-xs'
                    : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200'
                }`}
              >
                Create Account
              </button>
            </div>

            {tab === 'bootstrap' && (
              <p className="mb-4 text-xs text-teal-700 dark:text-teal-400 leading-relaxed">
                No local administrator exists yet. Create your initial admin account to lock setup and access all workspace controls.
              </p>
            )}

            <form onSubmit={handleSubmit} className="space-y-4">
              {tab !== 'login' && (
                <div>
                  <label className="block text-xs font-medium text-slate-700 dark:text-slate-300 mb-1.5">
                    Display Name
                  </label>
                  <input
                    type="text"
                    value={displayName}
                    onChange={(e) => setDisplayName(e.target.value)}
                    placeholder={tab === 'bootstrap' ? 'ScoutAI Admin' : 'Your name'}
                    className="w-full px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-slate-900 dark:text-slate-100 focus:outline-none focus:ring-2 focus:ring-teal-600"
                  />
                </div>
              )}

              <div>
                <label className="block text-xs font-medium text-slate-700 dark:text-slate-300 mb-1.5">
                  Email Address
                </label>
                <div className="relative">
                  <Mail className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                  <input
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="you@example.com"
                    className="w-full pl-9 pr-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-slate-900 dark:text-slate-100 focus:outline-none focus:ring-2 focus:ring-teal-600"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-700 dark:text-slate-300 mb-1.5">
                  Password
                </label>
                <div className="relative">
                  <Lock className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                  <input
                    type="password"
                    required
                    minLength={8}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="Minimum 8 characters"
                    className="w-full pl-9 pr-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-slate-900 dark:text-slate-100 focus:outline-none focus:ring-2 focus:ring-teal-600"
                  />
                </div>
              </div>

              {error && (
                <p role="alert" className="text-xs text-red-600 dark:text-red-400">
                  {error}
                </p>
              )}

              <button
                type="submit"
                disabled={submitting}
                className="w-full flex items-center justify-center gap-2 py-2.5 px-4 text-sm font-medium text-white bg-teal-700 hover:bg-teal-800 disabled:opacity-60 rounded-lg transition-colors whitespace-nowrap shrink-0"
              >
                {tab === 'bootstrap' ? (
                  <>
                    <ShieldCheck className="w-4 h-4" />
                    {submitting ? 'Creating Admin...' : 'Claim Admin Account'}
                  </>
                ) : tab === 'register' ? (
                  <>
                    <UserPlus className="w-4 h-4" />
                    {submitting ? 'Creating Account...' : 'Create Account'}
                  </>
                ) : (
                  <>{submitting ? 'Signing In...' : 'Sign In'}</>
                )}
              </button>
            </form>
          </>
        )}
      </div>
    </div>
  );
}
