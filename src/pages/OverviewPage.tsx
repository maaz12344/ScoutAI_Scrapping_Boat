import { useState } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { ArrowRight, Search } from 'lucide-react';
import { AgentPipelineFlow } from '../components/AgentPipelineFlow';
import { apiClient } from '../lib/api';
import type { DashboardOverview, DashboardPageId } from '../types';

interface OverviewPageProps {
  overview: DashboardOverview | null;
  loading: boolean;
  onRefresh: () => Promise<void>;
  onNavigate: (page: DashboardPageId) => void;
}

export function OverviewPage({ overview, loading, onRefresh, onNavigate }: OverviewPageProps) {
  const [prompt, setPrompt] = useState('');
  const [running, setRunning] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function handleQuickResearch(e: React.FormEvent) {
    e.preventDefault();
    if (!prompt.trim()) return;
    setRunning(true);
    setError(null);
    setFeedback(null);
    try {
      const resp = await apiClient.createResearchJob(prompt.trim());
      setFeedback(resp.message);
      setPrompt('');
      await onRefresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to launch research job.');
    } finally {
      setRunning(false);
    }
  }

  const chartData = Object.entries(overview?.status_breakdown || {}).map(([status, count]) => ({
    status,
    count,
  }));

  return (
    <div className="space-y-8">
      {/* Quick Research Launcher */}
      <section className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6">
        <div className="mb-3">
          <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
            Natural-Language Research Intake
          </h2>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
            Ask for topics, jobs, or paste a permitted public URL to collect, deduplicate, and summarize.
          </p>
        </div>

        <form onSubmit={handleQuickResearch} className="flex flex-col sm:flex-row gap-3">
          <div className="relative flex-1">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-3" />
            <input
              type="text"
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              placeholder="e.g. Find the latest 10 articles about artificial intelligence"
              className="w-full pl-9 pr-3 py-2.5 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-slate-900 dark:text-slate-100 focus:outline-none focus:ring-2 focus:ring-teal-600"
            />
          </div>
          <button
            type="submit"
            disabled={running || !prompt.trim()}
            className="px-5 py-2.5 text-sm font-medium text-white bg-teal-700 hover:bg-teal-800 disabled:opacity-60 rounded-lg transition-colors whitespace-nowrap shrink-0"
          >
            {running ? 'Running...' : 'Run Research'}
          </button>
        </form>

        {feedback && (
          <p className="mt-3 text-xs text-teal-700 dark:text-teal-400">{feedback}</p>
        )}
        {error && (
          <p role="alert" className="mt-3 text-xs text-red-600 dark:text-red-400">
            {error}
          </p>
        )}
      </section>

      {/* 4-Column KPI Strip */}
      <section className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {[
          { label: 'Total Research Jobs', value: overview?.total_jobs ?? 0 },
          { label: 'Collected Records', value: overview?.total_results ?? 0 },
          { label: 'Duplicates Skipped', value: overview?.duplicates_skipped ?? 0 },
          { label: 'Active Permitted Sources', value: overview?.active_sources ?? 0 },
        ].map((kpi) => (
          <div
            key={kpi.label}
            className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-5"
          >
            <p className="text-xs font-medium text-slate-500 dark:text-slate-400">{kpi.label}</p>
            <p className="mt-2 text-2xl font-semibold text-slate-900 dark:text-slate-100 font-mono tabular-nums">
              {loading ? '—' : kpi.value.toLocaleString()}
            </p>
          </div>
        ))}
      </section>

      {/* Charts & LangGraph Workflow */}
      <section className="grid grid-cols-1 lg:grid-cols-2 gap-6 items-stretch">
        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 flex flex-col">
          <div className="flex items-center justify-between mb-4">
            <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
              Jobs by Lifecycle Status
            </h3>
            <span className="text-xs text-slate-500 dark:text-slate-400 font-mono tabular-nums">
              {overview?.total_tokens.toLocaleString() ?? 0} tokens
            </span>
          </div>
          {chartData.length === 0 ? (
            <div className="h-64 flex flex-col items-center justify-center text-center border border-dashed border-slate-200 dark:border-slate-800 rounded-lg p-6">
              <p className="text-sm text-slate-600 dark:text-slate-400">
                No jobs recorded yet. Launch your first research query above to populate job metrics.
              </p>
            </div>
          ) : (
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="status" tick={{ fontSize: 11, fill: '#64748b' }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#64748b' }} />
                  <Tooltip />
                  <Bar dataKey="count" fill="#0f766e" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 flex flex-col">
          <div className="flex items-center justify-between mb-4">
            <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
              LangGraph & Worker Execution Flow
            </h3>
            <span className="text-xs text-slate-500 dark:text-slate-400">
              SSRF-Guarded Pipeline
            </span>
          </div>
          <AgentPipelineFlow />
        </div>
      </section>

      {/* Recent Jobs Table */}
      <section className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl overflow-hidden">
        <div className="px-6 py-4 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between">
          <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
            Recent Scraping Jobs
          </h3>
          <button
            type="button"
            onClick={() => onNavigate('jobs')}
            className="flex items-center gap-1 text-xs font-medium text-teal-700 dark:text-teal-400 hover:underline whitespace-nowrap shrink-0"
          >
            View All Jobs
            <ArrowRight className="w-3.5 h-3.5" />
          </button>
        </div>

        {!overview || overview.recent_jobs.length === 0 ? (
          <div className="p-8 text-center">
            <p className="text-sm text-slate-500 dark:text-slate-400">
              No scraping jobs yet. Submit a natural-language query or visit Scraping Jobs to begin.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="border-b border-slate-200 dark:border-slate-800 text-xs font-medium text-slate-500 dark:text-slate-400">
                  <th className="py-3 px-6">ID</th>
                  <th className="py-3 px-4">Type</th>
                  <th className="py-3 px-4">Query / Target</th>
                  <th className="py-3 px-4">Status</th>
                  <th className="py-3 px-4 text-right">Records</th>
                  <th className="py-3 px-6 text-right">Created</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800/70 text-sm">
                {overview.recent_jobs.map((job) => (
                  <tr
                    key={job.id}
                    className="hover:bg-slate-50 dark:hover:bg-slate-800/40 transition-colors"
                  >
                    <td className="py-3 px-6 font-mono tabular-nums text-slate-700 dark:text-slate-300">
                      #{job.id}
                    </td>
                    <td className="py-3 px-4 text-slate-600 dark:text-slate-400">{job.job_type}</td>
                    <td className="py-3 px-4 text-slate-900 dark:text-slate-100 max-w-xs truncate">
                      {job.query_text || job.target_url || '—'}
                    </td>
                    <td className="py-3 px-4">
                      <span
                        className={`text-xs font-medium ${
                          job.status === 'COMPLETED'
                            ? 'text-emerald-700 dark:text-emerald-400'
                            : job.status === 'PARTIALLY_COMPLETED'
                              ? 'text-amber-700 dark:text-amber-400'
                              : job.status === 'FAILED'
                                ? 'text-red-700 dark:text-red-400'
                                : 'text-slate-600 dark:text-slate-400'
                        }`}
                      >
                        {job.status}
                      </span>
                    </td>
                    <td className="py-3 px-4 text-right font-mono tabular-nums text-slate-700 dark:text-slate-300">
                      {job.total_found}
                    </td>
                    <td className="py-3 px-6 text-right font-mono tabular-nums text-xs text-slate-500 dark:text-slate-400">
                      {new Date(job.created_at).toLocaleString()}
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
