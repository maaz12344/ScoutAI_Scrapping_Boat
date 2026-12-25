import { useEffect, useState } from 'react';
import { ExternalLink, Search, Sparkles } from 'lucide-react';
import { apiClient, safeExternalHref } from '../lib/api';
import type { RagAnswerResponse, ScrapedResult, SemanticSearchHit } from '../types';

export function ResultsPage() {
  const [mode, setMode] = useState<'keyword' | 'semantic'>('keyword');
  const [query, setQuery] = useState('');
  const [results, setResults] = useState<ScrapedResult[]>([]);
  const [semanticHits, setSemanticHits] = useState<SemanticSearchHit[]>([]);
  const [ragAnswer, setRagAnswer] = useState<RagAnswerResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [ragLoading, setRagLoading] = useState(false);
  const [selected, setSelected] = useState<ScrapedResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function loadResults(searchText = '') {
    setLoading(true);
    setError(null);
    try {
      const data = await apiClient.listResults(searchText);
      setResults(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to fetch results.');
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadResults('');
  }, []);

  async function handleSearch(e: React.FormEvent) {
    e.preventDefault();
    if (mode === 'keyword') {
      await loadResults(query);
      return;
    }
    const clean = query.trim();
    if (clean.length < 2) {
      setError('Enter at least 2 characters for semantic similarity search.');
      return;
    }
    setRagLoading(true);
    setError(null);
    setRagAnswer(null);
    try {
      const res = await apiClient.semanticSearch(clean, 8);
      setSemanticHits(res.hits);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Semantic search failed.');
    } finally {
      setRagLoading(false);
    }
  }

  async function handleAskRag() {
    const clean = query.trim();
    if (clean.length < 3) {
      setError('Enter at least 3 characters to ask a RAG question.');
      return;
    }
    setRagLoading(true);
    setError(null);
    try {
      const [answerRes, searchRes] = await Promise.all([
        apiClient.askKnowledgeBase(clean, 5),
        apiClient.semanticSearch(clean, 6),
      ]);
      setRagAnswer(answerRes);
      setSemanticHits(searchRes.hits);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to answer question.');
    } finally {
      setRagLoading(false);
    }
  }

  return (
    <div className="space-y-6">
      <section className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="inline-flex rounded-lg border border-slate-200 dark:border-slate-800 p-1 bg-slate-50 dark:bg-slate-950">
            <button
              type="button"
              onClick={() => {
                setMode('keyword');
                setError(null);
              }}
              className={`px-3 py-1.5 text-xs font-medium rounded-md transition-colors whitespace-nowrap ${
                mode === 'keyword'
                  ? 'bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 shadow-xs'
                  : 'text-slate-500 dark:text-slate-400 hover:text-slate-800 dark:hover:text-slate-200'
              }`}
            >
              Keyword Filter
            </button>
            <button
              type="button"
              onClick={() => {
                setMode('semantic');
                setError(null);
              }}
              className={`px-3 py-1.5 text-xs font-medium rounded-md transition-colors whitespace-nowrap ${
                mode === 'semantic'
                  ? 'bg-white dark:bg-slate-800 text-slate-900 dark:text-slate-100 shadow-xs'
                  : 'text-slate-500 dark:text-slate-400 hover:text-slate-800 dark:hover:text-slate-200'
              }`}
            >
              Semantic Search & RAG Q&amp;A
            </button>
          </div>
          <span className="text-xs text-slate-500 dark:text-slate-400">
            {mode === 'semantic'
              ? 'pgvector cosine similarity + Gemini grounded synthesis'
              : 'Exact title, excerpt, and source filter'}
          </span>
        </div>

        <form onSubmit={handleSearch} className="flex flex-col sm:flex-row gap-3">
          <div className="relative flex-1">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-3" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder={
                mode === 'semantic'
                  ? 'Ask a question or enter a concept (e.g., What remote Rust roles came up?)'
                  : 'Filter collected records by title, excerpt, or source...'
              }
              className="w-full pl-9 pr-3 py-2.5 text-sm rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-slate-900 dark:text-slate-100 focus:outline-none focus:ring-2 focus:ring-teal-600"
            />
          </div>
          {mode === 'keyword' ? (
            <button
              type="submit"
              className="px-5 py-2.5 text-sm font-medium text-white bg-teal-700 hover:bg-teal-800 rounded-lg transition-colors whitespace-nowrap shrink-0"
            >
              Filter Results
            </button>
          ) : (
            <div className="flex gap-2 shrink-0">
              <button
                type="submit"
                disabled={ragLoading}
                className="px-4 py-2.5 text-sm font-medium border border-slate-300 dark:border-slate-700 text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800 disabled:opacity-60 rounded-lg transition-colors whitespace-nowrap"
              >
                {ragLoading ? 'Searching...' : 'Semantic Search'}
              </button>
              <button
                type="button"
                disabled={ragLoading}
                onClick={handleAskRag}
                className="inline-flex items-center gap-1.5 px-4 py-2.5 text-sm font-medium text-white bg-teal-700 hover:bg-teal-800 disabled:opacity-60 rounded-lg transition-colors whitespace-nowrap"
              >
                <Sparkles className="w-4 h-4" />
                Ask RAG
              </button>
            </div>
          )}
        </form>
        {error && (
          <p role="alert" className="text-xs text-red-600 dark:text-red-400">
            {error}
          </p>
        )}
      </section>

      {mode === 'semantic' && ragAnswer && (
        <section className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 space-y-4">
          <div className="flex items-center justify-between gap-3">
            <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
              Grounded Answer
            </h3>
            <span className="text-xs text-slate-500 dark:text-slate-400 font-mono">
              {ragAnswer.is_ai_generated ? 'Gemini RAG Synthesis' : 'Grounded Extractive Mode'}
            </span>
          </div>
          <p className="text-sm text-slate-700 dark:text-slate-200 whitespace-pre-line leading-relaxed">
            {ragAnswer.answer}
          </p>
          {ragAnswer.citations.length > 0 && (
            <div className="pt-3 border-t border-slate-100 dark:border-slate-800 space-y-2">
              <p className="text-xs font-medium text-slate-500 dark:text-slate-400">
                Source Citations
              </p>
              <ul className="space-y-1.5 text-xs">
                {ragAnswer.citations.map((cite) => {
                  const safeUrl = safeExternalHref(cite.url);
                  return (
                    <li key={cite.result_id} className="flex items-center justify-between gap-3">
                      <span className="text-slate-700 dark:text-slate-300 truncate">
                        <span className="font-mono text-slate-500 mr-2">[{cite.index}]</span>
                        {cite.title} · <span className="text-slate-500">{cite.source_name || 'Source'}</span>
                      </span>
                      {safeUrl && (
                        <a
                          href={safeUrl}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="inline-flex items-center gap-1 text-teal-700 dark:text-teal-400 hover:underline whitespace-nowrap shrink-0"
                        >
                          Source
                          <ExternalLink className="w-3 h-3" />
                        </a>
                      )}
                    </li>
                  );
                })}
              </ul>
            </div>
          )}
        </section>
      )}

      {mode === 'semantic' ? (
        <section className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl overflow-hidden">
          {ragLoading ? (
            <div className="p-6 space-y-3">
              <div className="h-12 bg-slate-100 dark:bg-slate-800 rounded animate-pulse" />
              <div className="h-12 bg-slate-100 dark:bg-slate-800 rounded animate-pulse" />
            </div>
          ) : semanticHits.length === 0 ? (
            <div className="p-8 text-center text-sm text-slate-500 dark:text-slate-400">
              Enter a query above and click Semantic Search or Ask RAG to retrieve vector matches from your collected records.
            </div>
          ) : (
            <div className="divide-y divide-slate-100 dark:divide-slate-800">
              {semanticHits.map((hit) => {
                const safeUrl = safeExternalHref(hit.url);
                return (
                  <article key={hit.result_id} className="p-5">
                    <div className="flex items-start justify-between gap-4">
                      <div className="min-w-0">
                        <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100 truncate">
                          {hit.title}
                        </h3>
                        <p className="mt-1 text-xs text-slate-500 dark:text-slate-400 font-mono tabular-nums">
                          {hit.source_name || 'Source'} · Job #{hit.job_id} · Similarity{' '}
                          {Math.round(hit.similarity * 100)}%
                        </p>
                      </div>
                      {safeUrl && (
                        <a
                          href={safeUrl}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="inline-flex items-center gap-1 text-xs font-medium text-teal-700 dark:text-teal-400 hover:underline whitespace-nowrap shrink-0"
                        >
                          Open Source
                          <ExternalLink className="w-3.5 h-3.5" />
                        </a>
                      )}
                    </div>
                    {hit.raw_excerpt && (
                      <p className="mt-2 text-xs text-slate-600 dark:text-slate-300 line-clamp-2 leading-relaxed">
                        {hit.raw_excerpt}
                      </p>
                    )}
                  </article>
                );
              })}
            </div>
          )}
        </section>
      ) : (
        <section className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl overflow-hidden">
          {loading ? (
            <div className="p-6 space-y-3">
              <div className="h-12 bg-slate-100 dark:bg-slate-800 rounded animate-pulse" />
              <div className="h-12 bg-slate-100 dark:bg-slate-800 rounded animate-pulse" />
            </div>
          ) : results.length === 0 ? (
            <div className="p-8 text-center text-sm text-slate-500 dark:text-slate-400">
              No collected results found yet. Run a research or scraping job to populate results.
            </div>
          ) : (
            <div className="divide-y divide-slate-100 dark:divide-slate-800">
              {results.map((item) => {
                const safeUrl = safeExternalHref(item.url);
                return (
                  <article
                    key={item.id}
                    onClick={() => setSelected(item)}
                    className="p-5 hover:bg-slate-50 dark:hover:bg-slate-800/40 cursor-pointer transition-colors"
                  >
                    <div className="flex items-start justify-between gap-4">
                      <div className="min-w-0">
                        <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100 truncate">
                          {item.title}
                        </h3>
                        <p className="mt-1 text-xs text-slate-500 dark:text-slate-400 font-mono tabular-nums">
                          {item.source_name || 'Source'} · Job #{item.job_id} ·{' '}
                          {new Date(item.collected_at).toLocaleString()}
                        </p>
                      </div>
                      {safeUrl && (
                        <a
                          href={safeUrl}
                          target="_blank"
                          rel="noopener noreferrer"
                          onClick={(e) => e.stopPropagation()}
                          className="inline-flex items-center gap-1 text-xs font-medium text-teal-700 dark:text-teal-400 hover:underline whitespace-nowrap shrink-0"
                        >
                          Open Source
                          <ExternalLink className="w-3.5 h-3.5" />
                        </a>
                      )}
                    </div>
                    {item.raw_excerpt && (
                      <p className="mt-2 text-xs text-slate-600 dark:text-slate-300 line-clamp-2 leading-relaxed">
                        {item.raw_excerpt}
                      </p>
                    )}
                  </article>
                );
              })}
            </div>
          )}
        </section>
      )}

      {mode === 'keyword' && selected && (
        <section className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-6 space-y-3">
          <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
            Record #{selected.id} Structured Metadata
          </h3>
          <p className="text-xs text-slate-500 dark:text-slate-400 font-mono">
            Hash: {selected.content_hash.slice(0, 16)} · Canonical: {selected.canonical_url}
          </p>
          <pre className="p-4 text-xs font-mono bg-slate-50 dark:bg-slate-950 border border-slate-200 dark:border-slate-800 rounded-lg overflow-x-auto text-slate-800 dark:text-slate-200">
            {JSON.stringify(selected.structured_data, null, 2)}
          </pre>
        </section>
      )}
    </div>
  );
}
