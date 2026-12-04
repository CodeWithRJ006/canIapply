import React, { useState, useEffect } from 'react';
import { Skeleton } from '../components/Skeleton';
import { ErrorBanner } from '../components/ErrorBanner';
import { Button } from '../components/Button';
import { fetchIndexStatus, type IndexStatusOut, type IngestRunOut } from '../api/client';

export const IndexPage: React.FC = () => {
  const [data, setData] = useState<IndexStatusOut | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [expandedRunId, setExpandedRunId] = useState<number | null>(null);

  const loadStatus = async () => {
    setIsLoading(true);
    setError(null);
    try {
      const res = await fetchIndexStatus();
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load index status');
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    void loadStatus();
  }, []);

  const formatDateTime = (iso: string | null) => {
    if (!iso) return '—';
    try {
      const d = new Date(iso);
      return d.toLocaleString(undefined, {
        month: 'short',
        day: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
        second: '2-digit',
      });
    } catch {
      return iso;
    }
  };

  const computeDuration = (start: string, finish: string | null) => {
    if (!finish) return 'In progress';
    try {
      const s = new Date(start).getTime();
      const f = new Date(finish).getTime();
      const diffSec = Math.max(0, Math.floor((f - s) / 1000));
      if (diffSec < 60) return `${diffSec}s`;
      const mins = Math.floor(diffSec / 60);
      const remSec = diffSec % 60;
      return `${mins}m ${remSec}s`;
    } catch {
      return '—';
    }
  };

  return (
    <div className="space-y-6" data-testid="index-page">
      {/* Page Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 border-b border-rule pb-4">
        <div>
          <h1 className="text-xl font-mono font-semibold tracking-tight text-ink uppercase">
            Index Pipeline Status
          </h1>
          <p className="text-xs text-muted font-sans mt-1">
            Real-time status of job board indexing, fact extraction, and vector embedding pipelines.
          </p>
        </div>
        <div>
          <Button
            type="button"
            variant="secondary"
            size="sm"
            data-testid="refresh-index-btn"
            onClick={() => void loadStatus()}
            disabled={isLoading}
          >
            {isLoading ? 'Refreshing...' : 'Refresh'}
          </Button>
        </div>
      </div>

      <div className="border border-rule rounded-[4px] bg-surface p-3 text-xs font-sans text-muted leading-relaxed">
        <strong className="font-mono uppercase text-[11px] text-ink mr-1.5">
          What this page monitors:
        </strong>
        Live health of the Greenhouse and Lever job ingestion pipeline — showing how many open
        postings are indexed, how many have structured eligibility facts extracted, and how many
        have 384-d vector embeddings ready for search.
      </div>

      {error && (
        <ErrorBanner message={error} onRetry={() => void loadStatus()} />
      )}

      {/* Totals Stat Cards */}
      <section aria-label="Index Totals">
        <h2 className="sr-only">Index Totals</h2>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4" data-testid="index-totals">
          {isLoading && !data ? (
            <>
              <Skeleton className="h-24 w-full" />
              <Skeleton className="h-24 w-full" />
              <Skeleton className="h-24 w-full" />
            </>
          ) : (
            <>
              <div
                data-testid="stat-open-jobs"
                className="bg-surface border border-rule rounded-[4px] p-4 flex flex-col justify-between"
              >
                <span className="text-xs font-mono uppercase tracking-wider text-muted font-semibold">
                  Open Jobs
                </span>
                <span className="text-2xl font-mono font-semibold text-ink mt-2">
                  {data?.totals.open_jobs.toLocaleString() ?? 0}
                </span>
                <span className="text-[11px] font-mono text-muted mt-1">
                  Active public postings in live index
                </span>
              </div>

              <div
                data-testid="stat-with-facts"
                className="bg-surface border border-rule rounded-[4px] p-4 flex flex-col justify-between"
              >
                <span className="text-xs font-mono uppercase tracking-wider text-muted font-semibold">
                  With Facts Extracted
                </span>
                <span className="text-2xl font-mono font-semibold text-ink mt-2">
                  {data?.totals.with_facts.toLocaleString() ?? 0}
                </span>
                <span className="text-[11px] font-mono text-muted mt-1">
                  Hard requirements & candidate criteria verified
                </span>
              </div>

              <div
                data-testid="stat-with-embeddings"
                className="bg-surface border border-rule rounded-[4px] p-4 flex flex-col justify-between"
              >
                <span className="text-xs font-mono uppercase tracking-wider text-muted font-semibold">
                  With Embeddings
                </span>
                <span className="text-2xl font-mono font-semibold text-ink mt-2">
                  {data?.totals.with_embeddings.toLocaleString() ?? 0}
                </span>
                <span className="text-[11px] font-mono text-muted mt-1">
                  BAAI/bge-small-en-v1.5 dense vectors ready
                </span>
              </div>
            </>
          )}
        </div>
      </section>

      {/* Ingest Runs Table */}
      <section aria-label="Recent Ingest Runs" className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-xs font-mono uppercase tracking-wider font-semibold text-ink">
            Last 10 Ingest Runs
          </h2>
          <span className="text-[11px] font-mono text-muted">
            {data?.runs.length ?? 0} runs recorded
          </span>
        </div>

        <div className="border border-rule rounded-[4px] bg-surface overflow-x-auto">
          {isLoading && !data ? (
            <div className="p-4 space-y-3">
              <Skeleton className="h-8 w-full" />
              <Skeleton className="h-8 w-full" />
              <Skeleton className="h-8 w-full" />
            </div>
          ) : !data || data.runs.length === 0 ? (
            <div
              data-testid="no-runs-message"
              className="p-8 text-center text-xs font-mono text-muted"
            >
              No ingest runs recorded yet.
            </div>
          ) : (
            <table
              data-testid="ingest-runs-table"
              className="w-full text-left border-collapse text-xs font-sans"
            >
              <thead>
                <tr className="border-b border-rule bg-bg/50 font-mono text-[11px] uppercase tracking-wider text-muted">
                  <th scope="col" className="py-2.5 px-4 font-semibold">Run ID</th>
                  <th scope="col" className="py-2.5 px-4 font-semibold">Started</th>
                  <th scope="col" className="py-2.5 px-4 font-semibold">Duration</th>
                  <th scope="col" className="py-2.5 px-4 font-semibold">Companies</th>
                  <th scope="col" className="py-2.5 px-4 font-semibold">Jobs (New / Upd / Exp)</th>
                  <th scope="col" className="py-2.5 px-4 font-semibold">Status / Errors</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-rule font-mono">
                {data.runs.map((run: IngestRunOut) => {
                  const hasErrors =
                    run.companies_failed > 0 ||
                    (run.errors &&
                      (typeof run.errors === 'object'
                        ? Object.keys(run.errors as object).length > 0
                        : true));
                  const isExpanded = expandedRunId === run.id;

                  return (
                    <React.Fragment key={run.id}>
                      <tr
                        data-testid={`ingest-run-row-${run.id}`}
                        className="hover:bg-bg/40 transition-colors"
                      >
                        <td className="py-3 px-4 text-ink font-medium">#{run.id}</td>
                        <td className="py-3 px-4 text-muted">{formatDateTime(run.started_at)}</td>
                        <td className="py-3 px-4 text-muted">
                          {computeDuration(run.started_at, run.finished_at)}
                        </td>
                        <td className="py-3 px-4">
                          <span className="text-ok">{run.companies_ok} ok</span>
                          {run.companies_failed > 0 && (
                            <span className="text-bad ml-2 font-semibold">
                              {run.companies_failed} failed
                            </span>
                          )}
                        </td>
                        <td className="py-3 px-4 text-muted">
                          <span className="text-ink">{run.jobs_new}</span> new ·{' '}
                          <span>{run.jobs_updated}</span> upd ·{' '}
                          <span>{run.jobs_expired}</span> exp
                        </td>
                        <td className="py-3 px-4">
                          {hasErrors ? (
                            <button
                              type="button"
                              data-testid={`toggle-errors-${run.id}`}
                              onClick={() => setExpandedRunId(isExpanded ? null : run.id)}
                              className="text-bad font-medium underline hover:opacity-80 focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-accent"
                            >
                              {isExpanded ? 'Hide errors' : 'View errors'}
                            </button>
                          ) : (
                            <span className="text-ok">Completed ok</span>
                          )}
                        </td>
                      </tr>

                      {/* Expanded Errors Panel */}
                      {isExpanded && Boolean(run.errors) && (
                        <tr
                          data-testid={`ingest-run-errors-${run.id}`}
                          className="bg-bg/70 border-b border-rule"
                        >
                          <td colSpan={6} className="p-4">
                            <div className="space-y-1">
                              <span className="font-mono text-bad text-xs font-semibold uppercase block">
                                Company Errors Detail:
                              </span>
                              <pre className="font-mono text-[11px] bg-surface p-3 rounded-[4px] border border-bad/20 overflow-x-auto text-ink max-h-48">
                                {typeof run.errors === 'string'
                                  ? run.errors
                                  : JSON.stringify(run.errors, null, 2)}
                              </pre>
                            </div>
                          </td>
                        </tr>
                      )}
                    </React.Fragment>
                  );
                })}
              </tbody>
            </table>
          )}
        </div>
      </section>
    </div>
  );
};
