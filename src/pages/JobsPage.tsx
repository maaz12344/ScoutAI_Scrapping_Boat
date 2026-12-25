import { useState } from 'react';
import { Download, RefreshCw, XCircle } from 'lucide-react';
import { apiClient } from '../lib/api';
import type { ScrapingJob } from '../types';

interface JobsPageProps {
  jobs: ScrapingJob[];
  loading: boolean;
  onRefresh: () => Promise<void>;
}

type JobCreateMode = 'research' | 'search' | 'scrape';

export function JobsPage({ jobs, loading, onRefresh }: JobsPageProps) {
  const [mode, setMode] = useState<JobCreateMode>('research');
  const [inputValue, setInputValue] = useState('');
  const [maxResults, setMaxResults] = useState(10);
  const [statusFilter, setStatusFilter] = useState<string>('ALL');
  const [selectedJob, setSelectedJob] = useState<ScrapingJob | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleCreateJob(e: React.FormEvent) {
    e.preventDefault();
    if (!inputValue.trim()) return;
    setSubmitting(true);
    setError(null);
    try {
      if (mode === 'research') {
        const res = await apiClient.createResearchJob(inputValue.trim());
        if (res.job) setSelectedJob(res.job);
      } else if (mode === 'search') {
        const job = await apiClient.createSearchJob(inputValue.trim(), null, maxResults);
        setSelectedJob(job);
      } else {
        const job = await apiClient.createScrapeJob(inputValue.trim(), false);
        setSelectedJob(job);
      }
      setInputValue('');
      await onRefresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to submit job.');
    } finally {
      setSubmitting(false);
    }
  }

  async function handleCancel(jobId: number) {
    try {
      await apiClient.cancelJob(jobId);
      await onRefresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to cancel job.');
    }
  }

  async function handleExport(jobId: number, fmt: 'csv' | 'xlsx' | 'json') {
    setError(null);
    try {
      await apiClient.downloadExport(jobId, fmt);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Export failed.');
    }
  }

  const filtered = jobs.filter((j) => statusFilter === 'ALL' || j.status === statusFilter);

  return (
    <div className="space-y-6">
      {/* Create Job Panel */}
      <section className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6">
        <div className="flex flex-wrap items-center justify-between gap-4 mb-4">
          <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
            Launch Scraping or Research Job
          </h2>
          <div className="flex items-center gap-1 p-1 bg-slate-100 dark:bg-slate-800 rounded-lg">
            {(
              [
                { id: 'research', label: 'Natural Language' },
                { id: 'search', label: 'Keyword Search' },
                { id: 'scrape', label: 'Direct URL' },
              ] as const
            ).map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => setMode(tab.id)}
                className={`px-3 py-1.5 text-xs font-medium rounded-md transition-colors whitespace-nowrap shrink-0 ${
                  mode === tab.id
                    ? 'bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 shadow-xs'
                    : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200'
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>
        </div>

        <form onSubmit={handleCreateJob} className="flex flex-col sm:flex-row gap-3">
          <input
            type="text"
            value={inputValue}
            onChange={(e) => setInputValue(e.target.value)}
            placeholder={
              mode === 'scrape'
                ? 'https://example.com/article'
                : mode === 'search'
                  ? 'python developer jobs'
                  : 'Find Python developer jobs in India'
            }
            className="flex-1 px-3 py-2.5 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-slate-900 dark:text-slate-100 focus:outline-none focus:ring-2 focus:ring-teal-600"
          />
          {mode === 'search' && (
            <input
              type="number"
              min={1}
              max={50}
              value={maxResults}
              onChange={(e) => setMaxResults(Number(e.target.value) || 10)}
              aria-label="Max results"
              className="w-24 px-3 py-2.5 text-sm font-mono tabular-nums rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-slate-900 dark:text-slate-100"
            />
          )}
          <button
            type="submit"
            disabled={submitting || !inputValue.trim()}
            className="px-5 py-2.5 text-sm font-medium text-white bg-teal-700 hover:bg-teal-800 disabled:opacity-60 rounded-lg transition-colors whitespace-nowrap shrink-0"
          >
            {submitting ? 'Executing...' : 'Submit Job'}
          </button>
        </form>
        {error && (
          <p role="alert" className="mt-3 text-xs text-red-600 dark:text-red-400">
            {error}
          </p>
        )}
      </section>

      {/* Filters + Jobs Table */}
      <section className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl overflow-hidden">
        <div className="px-6 py-4 border-b border-slate-200 dark:border-slate-800 flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-1 p-1 bg-slate-100 dark:bg-slate-800 rounded-lg overflow-x-auto">
            {['ALL', 'COMPLETED', 'PARTIALLY_COMPLETED', 'RUNNING', 'FAILED'].map((st) => (
              <button
                key={st}
                type="button"
                onClick={() => setStatusFilter(st)}
                className={`px-2.5 py-1 text-xs font-medium rounded-md transition-colors whitespace-nowrap shrink-0 ${
                  statusFilter === st
                    ? 'bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 shadow-xs'
                    : 'text-slate-600 dark:text-slate-400'
                }`}
              >
                {st}
              </button>
            ))}
          </div>
          <button
            type="button"
            onClick={() => onRefresh()}
            className="flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-slate-700 dark:text-slate-300 border border-slate-200 dark:border-slate-700 rounded-lg hover:bg-slate-50 dark:hover:bg-slate-800 whitespace-nowrap shrink-0"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            Refresh
          </button>
        </div>

        {loading ? (
          <div className="p-6 space-y-3">
            <div className="h-10 bg-slate-100 dark:bg-slate-800 rounded animate-pulse" />
            <div className="h-10 bg-slate-100 dark:bg-slate-800 rounded animate-pulse" />
          </div>
        ) : filtered.length === 0 ? (
          <div className="p-8 text-center text-sm text-slate-500 dark:text-slate-400">
            No scraping jobs match the selected filter.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="border-b border-slate-200 dark:border-slate-800 text-xs font-medium text-slate-500 dark:text-slate-400">
                  <th className="py-3 px-6">ID</th>
                  <th className="py-3 px-4">Type</th>
                  <th className="py-3 px-4">Query / URL</th>
                  <th className="py-3 px-4">Status</th>
                  <th className="py-3 px-4 text-right">Found</th>
                  <th className="py-3 px-4 text-right">Dupes</th>
                  <th className="py-3 px-6 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800/70 text-sm">
                {filtered.map((job) => (
                  <tr
                    key={job.id}
                    onClick={() => setSelectedJob(job)}
                    className="hover:bg-slate-50 dark:hover:bg-slate-800/40 cursor-pointer transition-colors"
                  >
                    <td className="py-3 px-6 font-mono tabular-nums">#{job.id}</td>
                    <td className="py-3 px-4 text-slate-600 dark:text-slate-400">{job.job_type}</td>
                    <td className="py-3 px-4 max-w-xs truncate text-slate-900 dark:text-slate-100">
                      {job.query_text || job.target_url || '—'}
                    </td>
                    <td className="py-3 px-4 text-xs font-medium">
                      <span
                        className={
                          job.status === 'COMPLETED'
                            ? 'text-emerald-700 dark:text-emerald-400'
                            : job.status === 'PARTIALLY_COMPLETED'
                              ? 'text-amber-700 dark:text-amber-400'
                              : job.status === 'FAILED'
                                ? 'text-red-700 dark:text-red-400'
                                : 'text-slate-600 dark:text-slate-400'
                        }
                      >
                        {job.status}
                      </span>
                    </td>
                    <td className="py-3 px-4 text-right font-mono tabular-nums">{job.total_found}</td>
                    <td className="py-3 px-4 text-right font-mono tabular-nums text-slate-500">
                      {job.duplicates_skipped}
                    </td>
                    <td
                      className="py-3 px-6 text-right"
                      onClick={(e) => e.stopPropagation()}
                    >
                      <div className="inline-flex items-center gap-2">
                        {job.total_found > 0 && (
                          <>
                            <button
                              type="button"
                              onClick={() => handleExport(job.id, 'csv')}
                              className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-medium border border-slate-200 dark:border-slate-700 rounded hover:bg-slate-100 dark:hover:bg-slate-800 whitespace-nowrap"
                            >
                              <Download className="w-3 h-3" />
                              CSV
                            </button>
                            <button
                              type="button"
                              onClick={() => handleExport(job.id, 'json')}
                              className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-medium border border-slate-200 dark:border-slate-700 rounded hover:bg-slate-100 dark:hover:bg-slate-800 whitespace-nowrap"
                            >
                              JSON
                            </button>
                          </>
                        )}
                        {(job.status === 'PENDING' || job.status === 'QUEUED' || job.status === 'RUNNING') && (
                          <button
                            type="button"
                            onClick={() => handleCancel(job.id)}
                            className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-medium text-red-700 dark:text-red-400 border border-red-200 dark:border-red-900 rounded hover:bg-red-50 dark:hover:bg-red-950/40 whitespace-nowrap"
                          >
                            <XCircle className="w-3 h-3" />
                            Cancel
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {selectedJob && (
        <section className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
              Job #{selectedJob.id} Summary & Diagnostics
            </h3>
            <span className="text-xs text-slate-500 dark:text-slate-400 font-mono tabular-nums">
              {selectedJob.status} · {selectedJob.progress_pct}%
            </span>
          </div>
          {selectedJob.ai_summary ? (
            <div className="text-sm text-slate-700 dark:text-slate-300 space-y-2">
              <p className="text-xs font-medium text-slate-500 dark:text-slate-400">
                {selectedJob.ai_insights?.is_ai_generated ? 'AI-Generated Summary' : 'Collection Summary'}
              </p>
              <p>{selectedJob.ai_summary}</p>
            </div>
          ) : (
            <p className="text-xs text-slate-500 dark:text-slate-400">
              No summary generated for this job yet.
            </p>
          )}
          {selectedJob.error_message && (
            <p className="text-xs text-amber-700 dark:text-amber-400">
              Notice: {selectedJob.error_message}
            </p>
          )}
        </section>
      )}
    </div>
  );
}
