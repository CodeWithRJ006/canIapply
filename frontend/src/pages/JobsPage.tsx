import React, { useState, useEffect, useCallback } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Button } from '../components/Button';
import { Skeleton } from '../components/Skeleton';
import { ErrorBanner } from '../components/ErrorBanner';
import { EmptyState } from '../components/EmptyState';
import { NotStatedTag } from '../components/NotStatedTag';
import {
  fetchCompareJobs,
  fetchFacets,
  ApiError,
  type CompareResponse,
  type CompareHitOut,
  type FacetsResponse,
} from '../api/client';

interface ModeConfig {
  key: keyof CompareResponse;
  label: string;
  description: string;
}

const MODES: ModeConfig[] = [
  {
    key: 'keyword',
    label: 'PostgreSQL full-text search',
    description: 'Lexical ranking with ts_rank_cd over title and description',
  },
  {
    key: 'vector',
    label: 'Vector',
    description: 'Cosine distance via pgvector (384-dim BAAI/bge-small-en-v1.5)',
  },
  {
    key: 'hybrid',
    label: 'Hybrid',
    description: 'Reciprocal Rank Fusion (RRF) of top 100 keyword & vector candidates',
  },
  {
    key: 'hybrid_filtered',
    label: 'Hybrid + filters',
    description: 'RRF with mandatory SQL WHERE constraints enforced in both candidate pools',
  },
];

export const CompareHitCard: React.FC<{ hit: CompareHitOut }> = ({ hit }) => {
  const hasViolations = hit.violates && hit.violates.length > 0;

  return (
    <article
      data-testid="compare-hit-card"
      className={`border rounded-[4px] p-3.5 bg-surface flex flex-col gap-2 transition-colors ${
        hasViolations ? 'border-bad/30 hover:border-bad/60' : 'border-rule hover:border-ink/30'
      }`}
    >
      <div className="flex items-start justify-between gap-2">
        <h3 className="font-semibold text-xs text-ink leading-snug line-clamp-2">
          {hit.title}
        </h3>
        <span className="font-mono text-[10px] text-muted shrink-0 tabular-nums">
          #{hit.rank}
        </span>
      </div>

      <div className="flex flex-wrap items-center gap-1.5 text-xs text-muted font-sans">
        <span className="font-medium text-ink/80">{hit.company}</span>
        <span>•</span>
        <span>{hit.city || (hit.is_remote ? 'Remote' : 'Location unstated')}</span>
        {hit.is_remote && (
          <span className="font-mono text-[10px] px-1 py-0.5 border border-rule rounded-[2px] bg-bg text-ink/70">
            Remote
          </span>
        )}
      </div>

      {/* Constraint Violation Tags */}
      {hasViolations && (
        <div className="flex flex-wrap gap-1 mt-0.5" data-testid="hit-violations">
          {hit.violates.map((v) => (
            <span
              key={v}
              data-testid="violation-tag"
              className="border border-bad text-bad bg-bad/5 text-[10px] font-mono px-1.5 py-0.5 rounded-[2px] font-semibold"
            >
              {v}
            </span>
          ))}
        </div>
      )}

      {/* Eligibility Not Stated Tag */}
      {!hit.eligibility_stated && (
        <div className="pt-0.5">
          <NotStatedTag />
        </div>
      )}

      {/* Footer with link & score */}
      <div className="flex items-center justify-between pt-2 border-t border-rule/50 mt-auto text-[11px]">
        {hit.url ? (
          <a
            href={hit.url}
            target="_blank"
            rel="noopener noreferrer"
            data-testid="open-original-link"
            className="text-accent hover:underline font-mono inline-flex items-center gap-1"
          >
            Open original ↗
          </a>
        ) : (
          <span className="text-muted/60 font-mono text-[10px]">No link</span>
        )}
        <span className="text-[10px] font-mono text-muted tabular-nums">
          score: {hit.score.toFixed(3)}
        </span>
      </div>
    </article>
  );
};

export const JobsPage: React.FC = () => {
  const [searchParams, setSearchParams] = useSearchParams();

  const qParam = searchParams.get('q') || '';
  const cityParam = searchParams.get('city') || '';
  const remoteParam =
    searchParams.get('remote') === 'true'
      ? true
      : searchParams.get('remote') === 'false'
      ? false
      : null;
  const includeRemoteParam = searchParams.get('include_remote') === 'true';

  const [queryInput, setQueryInput] = useState(qParam);
  const [facets, setFacets] = useState<FacetsResponse | null>(null);

  const [compareData, setCompareData] = useState<CompareResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<Error | null>(null);
  const [errorStatus, setErrorStatus] = useState<number | undefined>();

  // Keep local query input in sync with URL searchParams (e.g. back/forward navigation or reset)
  useEffect(() => {
    setQueryInput(qParam);
  }, [qParam]);

  // Debounce query input to URL query params (300ms)
  useEffect(() => {
    if (queryInput === qParam) return;

    const timer = setTimeout(() => {
      setSearchParams(
        (prev) => {
          const next = new URLSearchParams(prev);
          if (queryInput.trim()) {
            next.set('q', queryInput.trim());
          } else {
            next.delete('q');
          }
          return next;
        },
        { replace: true }
      );
    }, 300);

    return () => clearTimeout(timer);
  }, [queryInput, qParam, setSearchParams]);

  // Fetch facets once
  useEffect(() => {
    let isMounted = true;
    fetchFacets()
      .then((data) => {
        if (isMounted) setFacets(data);
      })
      .catch((err) => {
        console.error('Failed to fetch facets', err);
      });
    return () => {
      isMounted = false;
    };
  }, []);

  // Fetch compare jobs whenever searchParams change
  const loadCompare = useCallback(async () => {
    setLoading(true);
    setError(null);
    setErrorStatus(undefined);

    try {
      const data = await fetchCompareJobs({
        q: qParam,
        city: cityParam,
        remote: remoteParam,
        include_remote: includeRemoteParam,
      });
      setCompareData(data);
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err);
        setErrorStatus(err.status);
      } else if (err instanceof Error) {
        setError(err);
      } else {
        setError(new Error('Unknown error loading comparison'));
      }
    } finally {
      setLoading(false);
    }
  }, [qParam, cityParam, remoteParam, includeRemoteParam]);

  useEffect(() => {
    loadCompare();
  }, [loadCompare]);

  // Handlers
  const handleQueryChange = (val: string) => {
    setQueryInput(val);
  };

  const handleCityChange = (newCity: string) => {
    setSearchParams((prev) => {
      const next = new URLSearchParams(prev);
      if (newCity) {
        next.set('city', newCity);
      } else {
        next.delete('city');
      }
      return next;
    });
  };

  const handleRemoteToggle = () => {
    setSearchParams((prev) => {
      const next = new URLSearchParams(prev);
      if (remoteParam === true) {
        next.delete('remote');
      } else {
        next.set('remote', 'true');
      }
      return next;
    });
  };

  const handleIncludeRemoteChange = (checked: boolean) => {
    setSearchParams((prev) => {
      const next = new URLSearchParams(prev);
      if (checked) {
        next.set('include_remote', 'true');
      } else {
        next.delete('include_remote');
      }
      return next;
    });
  };

  const handleReset = () => {
    setQueryInput('');
    setSearchParams(new URLSearchParams());
  };

  const totalHits =
    (compareData?.keyword?.length || 0) +
    (compareData?.vector?.length || 0) +
    (compareData?.hybrid?.length || 0) +
    (compareData?.hybrid_filtered?.length || 0);

  const isEmpty = !loading && !error && (!compareData || totalHits === 0);

  return (
    <main className="max-w-7xl mx-auto px-4 py-8 space-y-6">
      {/* Header */}
      <header className="space-y-1">
        <div className="flex items-center justify-between">
          <h1
            data-testid="jobs-heading"
            className="text-xl font-bold font-sans tracking-tight text-ink"
          >
            Jobs: Retrieval Mode Comparison
          </h1>
          <span className="text-xs font-mono text-muted uppercase tracking-wider">
            Phase 9 • Live Evaluation
          </span>
        </div>
        <p className="text-xs text-muted max-w-2xl font-sans leading-relaxed">
          Compare results across PostgreSQL full-text search, Vector search, Hybrid search, and
          Filtered Hybrid search. Notice how unconstrained retrieval modes frequently surface jobs
          violating hard eligibility constraints.
        </p>
      </header>

      {/* Controls Bar */}
      <div className="border border-rule rounded-[4px] bg-surface p-4 space-y-3">
        <div className="flex flex-col md:flex-row items-stretch md:items-center gap-3">
          {/* Query Input */}
          <div className="flex-1 relative">
            <input
              type="search"
              data-testid="compare-query-input"
              value={queryInput}
              onChange={(e) => handleQueryChange(e.target.value)}
              placeholder="Search query (e.g. Python, React, Backend)..."
              className="w-full px-3 py-2 text-xs font-sans border border-rule rounded-[4px] bg-bg text-ink placeholder:text-muted focus:outline-none focus:ring-1 focus:ring-accent focus:border-accent"
              aria-label="Search query"
            />
          </div>

          {/* City Select */}
          <div className="w-full md:w-56">
            <select
              data-testid="compare-city-select"
              value={cityParam}
              onChange={(e) => handleCityChange(e.target.value)}
              className="w-full px-3 py-2 text-xs font-sans border border-rule rounded-[4px] bg-bg text-ink focus:outline-none focus:ring-1 focus:ring-accent focus:border-accent"
              aria-label="Filter by city"
            >
              <option value="">All cities</option>
              {facets?.cities.map((c) => (
                <option key={c.city} value={c.city}>
                  {c.city} ({c.count})
                </option>
              ))}
            </select>
          </div>

          {/* Remote Toggle */}
          <Button
            type="button"
            variant={remoteParam === true ? 'primary' : 'secondary'}
            size="sm"
            data-testid="compare-remote-toggle"
            aria-pressed={remoteParam === true}
            onClick={handleRemoteToggle}
            className="shrink-0"
          >
            {remoteParam === true ? 'Remote only' : 'Remote'}
          </Button>

          {/* Reset Button */}
          <Button
            type="button"
            variant="secondary"
            size="sm"
            data-testid="compare-reset-button"
            onClick={handleReset}
            className="shrink-0"
          >
            Reset
          </Button>
        </div>

        {/* Include Remote Checkbox */}
        <div className="flex items-center gap-2 pt-2 border-t border-rule/50">
          <label className="flex items-center gap-2 text-xs font-sans text-muted cursor-pointer select-none">
            <input
              type="checkbox"
              data-testid="compare-include-remote-checkbox"
              checked={includeRemoteParam}
              onChange={(e) => handleIncludeRemoteChange(e.target.checked)}
              className="rounded-[2px] border-rule text-accent focus:ring-accent h-3.5 w-3.5"
            />
            <span>Include remote jobs with city constraint</span>
          </label>
        </div>
      </div>

      {/* Error State */}
      {error && (
        <ErrorBanner
          message={error.message}
          status={errorStatus}
          onRetry={loadCompare}
          data-testid="error-banner"
        />
      )}

      {/* Loading Skeleton */}
      {loading && (
        <Skeleton
          message="Retrieving jobs across all 4 search pipelines..."
          data-testid="skeleton"
        />
      )}

      {/* Empty State */}
      {isEmpty && (
        <EmptyState
          title="No matching jobs found"
          description="No search results were found for the given query and constraint filters. Try adjusting your search query or clicking Reset."
          action={
            <Button variant="secondary" size="sm" onClick={handleReset}>
              Reset filters
            </Button>
          }
          data-testid="empty-state"
        />
      )}

      {/* Four Column Mode Grid */}
      {!loading && !error && compareData && !isEmpty && (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
          {MODES.map((mode) => {
            const hits = compareData[mode.key] || [];
            const violateCount = hits.filter(
              (h) => h.violates && h.violates.length > 0
            ).length;

            return (
              <section
                key={mode.key}
                data-testid={`compare-column-${mode.key}`}
                className="flex flex-col border border-rule rounded-[4px] bg-surface overflow-hidden"
                aria-label={mode.label}
              >
                {/* Column Header */}
                <header className="p-3 border-b border-rule bg-bg/40 flex flex-col gap-1.5">
                  <div className="flex items-center justify-between gap-2">
                    <h2
                      className="font-mono text-xs uppercase tracking-wider font-bold text-ink truncate"
                      title={mode.label}
                    >
                      {mode.label}
                    </h2>
                    <span
                      data-testid="column-violation-count"
                      className={`font-mono text-[11px] font-semibold px-2 py-0.5 rounded-[2px] border shrink-0 ${
                        violateCount > 0
                          ? 'border-bad/40 text-bad bg-bad/5'
                          : 'border-ok/40 text-ok bg-ok/5'
                      }`}
                    >
                      {violateCount}/10 violate
                    </span>
                  </div>
                  <p className="text-[11px] text-muted line-clamp-1 font-sans">
                    {mode.description}
                  </p>
                </header>

                {/* Column Hits */}
                <div className="p-3 flex-1 flex flex-col gap-3 overflow-y-auto max-h-[800px]">
                  {hits.length === 0 ? (
                    <div className="py-8 text-center text-xs text-muted font-mono">
                      0 results
                    </div>
                  ) : (
                    hits.map((hit) => (
                      <CompareHitCard key={`${mode.key}-${hit.job_id}`} hit={hit} />
                    ))
                  )}
                </div>
              </section>
            );
          })}
        </div>
      )}

      {/* Mandatory Broadsheet Caption */}
      <footer
        data-testid="compare-caption"
        className="border border-rule rounded-[4px] bg-surface p-4 text-xs font-mono text-muted flex flex-col sm:flex-row sm:items-center justify-between gap-3"
      >
        <p className="leading-relaxed">
          Violations are judged from extracted job facts here; the Evals page reports results
          against independently verified labels.
        </p>
        <a
          href="/evals"
          className="text-accent hover:underline shrink-0 font-sans font-medium text-xs inline-flex items-center gap-1"
        >
          View Evals →
        </a>
      </footer>
    </main>
  );
};
