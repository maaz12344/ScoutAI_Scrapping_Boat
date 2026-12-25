import { useEffect, useState } from 'react';
import { apiClient, safeExternalHref } from '../lib/api';
import type { SourceConfig, UserProfile } from '../types';

interface SourcesPageProps {
  user: UserProfile;
}

export function SourcesPage({ user }: SourcesPageProps) {
  const [sources, setSources] = useState<SourceConfig[]>([]);
  const [loading, setLoading] = useState(true);
  const [name, setName] = useState('');
  const [slug, setSlug] = useState('');
  const [category, setCategory] = useState('news');
  const [baseUrl, setBaseUrl] = useState('');
  const [error, setError] = useState<string | null>(null);

  async function loadSources() {
    setLoading(true);
    try {
      const data = await apiClient.listSources();
      setSources(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load sources.');
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadSources();
  }, []);

  async function handleAddSource(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      await apiClient.upsertSource({
        name: name.trim(),
        slug: slug.trim().toLowerCase(),
        category: category.trim().toLowerCase(),
        base_url: baseUrl.trim(),
        adapter_type: 'rss',
        requires_js: false,
        rate_limit_per_min: 15,
      });
      setName('');
      setSlug('');
      setBaseUrl('');
      await loadSources();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to save source.');
    }
  }

  async function handleToggle(targetSlug: string) {
    setError(null);
    try {
      await apiClient.toggleSource(targetSlug);
      await loadSources();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to toggle source.');
    }
  }

  return (
    <div className="space-y-6">
      {user.role === 'admin' && (
        <section className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6">
          <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100 mb-4">
            Register Permitted RSS / Public Source
          </h2>
          <form onSubmit={handleAddSource} className="grid grid-cols-1 md:grid-cols-4 gap-3">
            <input
              type="text"
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Source Name"
              className="px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950"
            />
            <input
              type="text"
              required
              pattern="[a-z0-9_]+"
              value={slug}
              onChange={(e) => setSlug(e.target.value)}
              placeholder="slug_identifier"
              className="px-3 py-2 text-sm font-mono rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950"
            />
            <input
              type="text"
              required
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              placeholder="news / tech / jobs"
              className="px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950"
            />
            <div className="flex gap-2">
              <input
                type="url"
                required
                value={baseUrl}
                onChange={(e) => setBaseUrl(e.target.value)}
                placeholder="https://example.com/feed.xml"
                className="flex-1 px-3 py-2 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950"
              />
              <button
                type="submit"
                className="px-4 py-2 text-sm font-medium text-white bg-teal-700 hover:bg-teal-800 rounded-lg whitespace-nowrap shrink-0"
              >
                Add
              </button>
            </div>
          </form>
        </section>
      )}

      {error && (
        <p role="alert" className="text-xs text-red-600 dark:text-red-400">
          {error}
        </p>
      )}

      <section className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl overflow-hidden">
        {loading ? (
          <div className="p-6 h-32 animate-pulse bg-slate-50 dark:bg-slate-900" />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="border-b border-slate-200 dark:border-slate-800 text-xs font-medium text-slate-500 dark:text-slate-400">
                  <th className="py-3 px-6">Source</th>
                  <th className="py-3 px-4">Category</th>
                  <th className="py-3 px-4">Adapter</th>
                  <th className="py-3 px-4 text-right">Rate Limit</th>
                  <th className="py-3 px-4">Status</th>
                  {user.role === 'admin' && <th className="py-3 px-6 text-right">Action</th>}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800/70 text-sm">
                {sources.map((src) => {
                  const safeHref = safeExternalHref(src.base_url);
                  return (
                    <tr key={src.slug} className="hover:bg-slate-50 dark:hover:bg-slate-800/40">
                      <td className="py-3 px-6">
                        <p className="font-medium text-slate-900 dark:text-slate-100">{src.name}</p>
                        <p className="text-xs text-slate-500 dark:text-slate-400 font-mono">
                          {safeHref ? (
                            <a
                              href={safeHref}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="hover:underline"
                            >
                              {src.base_url}
                            </a>
                          ) : (
                            src.slug
                          )}
                        </p>
                      </td>
                      <td className="py-3 px-4 text-slate-600 dark:text-slate-400">{src.category}</td>
                      <td className="py-3 px-4 font-mono text-xs text-slate-600 dark:text-slate-400">
                        {src.adapter_type}
                      </td>
                      <td className="py-3 px-4 text-right font-mono tabular-nums text-slate-700 dark:text-slate-300">
                        {src.rate_limit_per_min}/min
                      </td>
                      <td className="py-3 px-4 text-xs font-medium">
                        <span
                          className={
                            src.is_active
                              ? 'text-emerald-700 dark:text-emerald-400'
                              : 'text-slate-500 dark:text-slate-400'
                          }
                        >
                          {src.is_active ? 'Active' : 'Paused'}
                        </span>
                      </td>
                      {user.role === 'admin' && (
                        <td className="py-3 px-6 text-right">
                          <button
                            type="button"
                            onClick={() => handleToggle(src.slug)}
                            className="px-3 py-1 text-xs font-medium border border-slate-200 dark:border-slate-700 rounded hover:bg-slate-100 dark:hover:bg-slate-800 whitespace-nowrap"
                          >
                            {src.is_active ? 'Pause' : 'Enable'}
                          </button>
                        </td>
                      )}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
