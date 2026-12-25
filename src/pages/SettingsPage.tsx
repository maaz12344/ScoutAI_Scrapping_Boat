import { useState } from 'react';
import { Moon, Sun } from 'lucide-react';
import { apiClient } from '../lib/api';
import type { UserPreferences, UserProfile } from '../types';

interface SettingsPageProps {
  user: UserProfile;
  darkMode: boolean;
  onToggleTheme: () => void;
  onUserUpdated: (user: UserProfile) => void;
}

export function SettingsPage({ user, darkMode, onToggleTheme, onUserUpdated }: SettingsPageProps) {
  const [prefs, setPrefs] = useState<UserPreferences>(user.preferences);
  const [saving, setSaving] = useState(false);
  const [savedMsg, setSavedMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    setSavedMsg(null);
    setError(null);
    try {
      const updated = await apiClient.updatePreferences(prefs);
      onUserUpdated(updated);
      setSavedMsg('Preferences saved.');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to save preferences.');
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="max-w-2xl space-y-6">
      <section className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 flex items-center justify-between">
        <div>
          <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
            Dashboard Appearance
          </h2>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
            Switch between crisp light slate and dark slate themes.
          </p>
        </div>
        <button
          type="button"
          onClick={onToggleTheme}
          className="inline-flex items-center gap-2 px-4 py-2 text-xs font-medium border border-slate-200 dark:border-slate-700 rounded-lg hover:bg-slate-50 dark:hover:bg-slate-800 whitespace-nowrap shrink-0"
        >
          {darkMode ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
          {darkMode ? 'Light Mode' : 'Dark Mode'}
        </button>
      </section>

      <section className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6">
        <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100 mb-4">
          Research & Delivery Preferences
        </h2>
        <form onSubmit={handleSave} className="space-y-4">
          <div>
            <label className="block text-xs font-medium text-slate-700 dark:text-slate-300 mb-1.5">
              Timezone
            </label>
            <input
              type="text"
              value={prefs.timezone}
              onChange={(e) => setPrefs({ ...prefs, timezone: e.target.value })}
              placeholder="UTC or Asia/Kolkata"
              className="w-full px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950"
            />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-medium text-slate-700 dark:text-slate-300 mb-1.5">
                Preferred Export Format
              </label>
              <select
                value={prefs.preferred_export_format}
                onChange={(e) =>
                  setPrefs({
                    ...prefs,
                    preferred_export_format: e.target.value as 'csv' | 'xlsx' | 'json',
                  })
                }
                className="w-full px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950"
              >
                <option value="csv">CSV</option>
                <option value="xlsx">Excel (.xlsx)</option>
                <option value="json">JSON</option>
              </select>
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-700 dark:text-slate-300 mb-1.5">
                Default Max Results (1–50)
              </label>
              <input
                type="number"
                min={1}
                max={50}
                value={prefs.default_max_results}
                onChange={(e) =>
                  setPrefs({
                    ...prefs,
                    default_max_results: Math.min(50, Math.max(1, Number(e.target.value) || 10)),
                  })
                }
                className="w-full px-3 py-2 text-sm font-mono tabular-nums rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950"
              />
            </div>
          </div>

          <label className="flex items-center gap-2 text-sm text-slate-700 dark:text-slate-300">
            <input
              type="checkbox"
              checked={prefs.notify_on_complete}
              onChange={(e) => setPrefs({ ...prefs, notify_on_complete: e.target.checked })}
              className="rounded border-slate-300"
            />
            Send Telegram completion summary when background jobs finish
          </label>

          {savedMsg && <p className="text-xs text-teal-700 dark:text-teal-400">{savedMsg}</p>}
          {error && (
            <p role="alert" className="text-xs text-red-600 dark:text-red-400">
              {error}
            </p>
          )}

          <button
            type="submit"
            disabled={saving}
            className="px-5 py-2 text-sm font-medium text-white bg-teal-700 hover:bg-teal-800 disabled:opacity-60 rounded-lg whitespace-nowrap"
          >
            {saving ? 'Saving...' : 'Save Preferences'}
          </button>
        </form>
      </section>
    </div>
  );
}
