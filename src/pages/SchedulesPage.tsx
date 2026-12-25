import { useEffect, useState } from 'react';
import { Pause, Play, Trash2 } from 'lucide-react';
import { apiClient } from '../lib/api';
import type { ScheduleRecord } from '../types';

interface SchedulesPageProps {
  onJobTriggered: () => Promise<void>;
}

export function SchedulesPage({ onJobTriggered }: SchedulesPageProps) {
  const [schedules, setSchedules] = useState<ScheduleRecord[]>([]);
  const [name, setName] = useState('');
  const [jobType, setJobType] = useState<'research' | 'monitor'>('research');
  const [queryOrUrl, setQueryOrUrl] = useState('');
  const [cron, setCron] = useState('0 9 * * *');
  const [runningId, setRunningId] = useState<number | null>(null);
  const [togglingId, setTogglingId] = useState<number | null>(null);
  const [deletingId, setDeletingId] = useState<number | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function loadSchedules() {
    try {
      const data = await apiClient.listSchedules();
      setSchedules(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load schedules.');
    }
  }

  useEffect(() => {
    loadSchedules();
  }, []);

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      await apiClient.createSchedule({
        name: name.trim(),
        job_type: jobType,
        query_or_url: queryOrUrl.trim(),
        cron_expression: cron.trim(),
      });
      setName('');
      setQueryOrUrl('');
      setNotice('Schedule saved and queued for Celery Beat evaluation. You can also trigger Run Now immediately.');
      await loadSchedules();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to save schedule.');
    }
  }

  async function handleRunNow(scheduleId: number) {
    setRunningId(scheduleId);
    setError(null);
    setNotice(null);
    try {
      const job = await apiClient.runScheduleNow(scheduleId);
      setNotice(`Executed schedule immediately as Job #${job.id} (${job.status}).`);
      await loadSchedules();
      await onJobTriggered();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to run schedule.');
    } finally {
      setRunningId(null);
    }
  }

  async function handleToggle(scheduleId: number) {
    setTogglingId(scheduleId);
    setError(null);
    setNotice(null);
    try {
      const updated = await apiClient.toggleSchedule(scheduleId);
      setNotice(`Schedule "${updated.name}" is now ${updated.is_active ? 'active' : 'paused'}.`);
      await loadSchedules();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to toggle schedule.');
    } finally {
      setTogglingId(null);
    }
  }

  async function handleDelete(scheduleId: number) {
    setDeletingId(scheduleId);
    setError(null);
    setNotice(null);
    try {
      await apiClient.deleteSchedule(scheduleId);
      setNotice(`Removed schedule #${scheduleId}.`);
      await loadSchedules();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to delete schedule.');
    } finally {
      setDeletingId(null);
    }
  }

  return (
    <div className="space-y-6">
      <section className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6">
        <div className="mb-4">
          <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
            Create Recurring Research or Change Monitor
          </h2>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
            Schedule automated Celery Beat research digests or SSRF-protected website change monitors (supports 5-field cron or @hourly / @daily / @weekly).
          </p>
        </div>
        <form onSubmit={handleCreate} className="grid grid-cols-1 md:grid-cols-5 gap-3">
          <input
            type="text"
            required
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Morning Tech Brief"
            className="px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950"
          />
          <select
            value={jobType}
            onChange={(e) => setJobType(e.target.value as 'research' | 'monitor')}
            className="px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950"
          >
            <option value="research">Recurring Research</option>
            <option value="monitor">Website Monitor</option>
          </select>
          <input
            type="text"
            required
            value={queryOrUrl}
            onChange={(e) => setQueryOrUrl(e.target.value)}
            placeholder={jobType === 'monitor' ? 'https://example.com' : 'artificial intelligence'}
            className="md:col-span-2 px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950"
          />
          <div className="flex gap-2">
            <input
              type="text"
              required
              value={cron}
              onChange={(e) => setCron(e.target.value)}
              placeholder="0 9 * * *"
              className="w-28 px-3 py-2 text-sm font-mono rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950"
            />
            <button
              type="submit"
              className="flex-1 px-4 py-2 text-sm font-medium text-white bg-teal-700 hover:bg-teal-800 rounded-lg whitespace-nowrap shrink-0"
            >
              Save
            </button>
          </div>
        </form>
        {notice && <p className="mt-3 text-xs text-teal-700 dark:text-teal-400">{notice}</p>}
        {error && (
          <p role="alert" className="mt-3 text-xs text-red-600 dark:text-red-400">
            {error}
          </p>
        )}
      </section>

      <section className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl overflow-hidden">
        {schedules.length === 0 ? (
          <div className="p-8 text-center text-sm text-slate-500 dark:text-slate-400">
            No scheduled tasks created yet.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="border-b border-slate-200 dark:border-slate-800 text-xs font-medium text-slate-500 dark:text-slate-400">
                  <th className="py-3 px-6">Name</th>
                  <th className="py-3 px-4">Type</th>
                  <th className="py-3 px-4">Target</th>
                  <th className="py-3 px-4">Cron</th>
                  <th className="py-3 px-4">State</th>
                  <th className="py-3 px-4">Next Run</th>
                  <th className="py-3 px-6 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800/70 text-sm">
                {schedules.map((s) => (
                  <tr key={s.id}>
                    <td className="py-3 px-6 font-medium text-slate-900 dark:text-slate-100">
                      {s.name}
                    </td>
                    <td className="py-3 px-4 text-slate-600 dark:text-slate-400">{s.job_type}</td>
                    <td className="py-3 px-4 max-w-xs truncate">{s.query_or_url}</td>
                    <td className="py-3 px-4 font-mono text-xs">{s.cron_expression}</td>
                    <td className="py-3 px-4 text-xs">
                      <span
                        className={
                          s.is_active
                            ? 'text-teal-700 dark:text-teal-400 font-medium'
                            : 'text-slate-500 dark:text-slate-400'
                        }
                      >
                        {s.is_active ? 'Active' : 'Paused'}
                      </span>
                    </td>
                    <td className="py-3 px-4 font-mono text-xs text-slate-500 dark:text-slate-400 tabular-nums whitespace-nowrap">
                      {s.next_run_at ? new Date(s.next_run_at).toLocaleString() : '—'}
                    </td>
                    <td className="py-3 px-6 text-right">
                      <div className="inline-flex items-center gap-2">
                        <button
                          type="button"
                          disabled={runningId === s.id}
                          onClick={() => handleRunNow(s.id)}
                          className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-white bg-teal-700 hover:bg-teal-800 disabled:opacity-60 rounded-lg whitespace-nowrap"
                        >
                          <Play className="w-3 h-3" />
                          {runningId === s.id ? 'Running...' : 'Run Now'}
                        </button>
                        <button
                          type="button"
                          disabled={togglingId === s.id}
                          onClick={() => handleToggle(s.id)}
                          className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-medium border border-slate-300 dark:border-slate-700 text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800 disabled:opacity-60 rounded-lg whitespace-nowrap"
                        >
                          {s.is_active ? <Pause className="w-3 h-3" /> : <Play className="w-3 h-3" />}
                          {s.is_active ? 'Pause' : 'Resume'}
                        </button>
                        <button
                          type="button"
                          disabled={deletingId === s.id}
                          onClick={() => handleDelete(s.id)}
                          aria-label={`Delete schedule ${s.name}`}
                          className="inline-flex items-center p-1.5 text-slate-500 hover:text-red-600 dark:text-slate-400 dark:hover:text-red-400 rounded-lg"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
