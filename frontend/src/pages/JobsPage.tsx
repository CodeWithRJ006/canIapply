import React, { useState, useEffect, useCallback, useMemo } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Button } from '../components/Button';
import { Skeleton } from '../components/Skeleton';
import { ErrorBanner } from '../components/ErrorBanner';
import { EmptyState } from '../components/EmptyState';
import { NotStatedTag } from '../components/NotStatedTag';
import { DataTable } from '../components/DataTable';
import { JobDetailPanel } from '../components/JobDetailPanel';
import {
  fetchCompareJobs,
  fetchJobs,
  fetchFacets,
  fetchSavedJobs,
  saveJob,
  unsaveJob,
  ApiError,
  type CompareResponse,
  type CompareHitOut,
  type SearchHitOut,
  type SavedJobOut,
  type FacetsResponse,
} from '../api/client';
import type { ColumnDef } from '@tanstack/react-table';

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

      {!hit.eligibility_stated && (
        <div className="pt-0.5">
          <NotStatedTag />
        </div>
      )}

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

  // Tab & View routing
  const tabParam = searchParams.get('tab');
  const isSaved = tabParam === 'saved';
  const isExplorer =
    !isSaved &&
    tabParam !== 'compare' &&
    (tabParam === 'explorer' ||
      searchParams.get('view') === 'explorer' ||
      searchParams.has('mode') ||
      searchParams.has('page') ||
      searchParams.has('type') ||
      searchParams.has('grad_year'));
  const activeTab: 'explorer' | 'compare' | 'saved' = isSaved
    ? 'saved'
    : isExplorer
    ? 'explorer'
    : 'compare';

  // Common URL Params
  const qParam = searchParams.get('q') || '';
  const cityParam = searchParams.get('city') || '';
  const remoteParam =
    searchParams.get('remote') === 'true'
      ? true
      : searchParams.get('remote') === 'false'
      ? false
      : null;
  const includeRemoteParam = searchParams.get('include_remote') === 'true';

  // Explorer-specific Params
  const modeParam = (searchParams.get('mode') as
    | 'keyword'
    | 'vector'
    | 'hybrid'
    | 'hybrid_filtered'
    | null) || 'hybrid_filtered';
  const typeParam = (searchParams.get('type') as
    | 'internship'
    | 'full_time'
    | 'contract'
    | 'unknown'
    | null) || '';
  const gradYearParam = searchParams.get('grad_year') || '';
  const pageParam = parseInt(searchParams.get('page') || '1', 10);
  const sortParam = (searchParams.get('sort') as
    | 'relevance'
    | 'posted_desc'
    | 'posted_asc'
    | null) || 'relevance';
  const jobParam = searchParams.get('job');
  const selectedJobId = jobParam ? parseInt(jobParam, 10) : null;

  // Local state
  const [queryInput, setQueryInput] = useState(qParam);
  const [facets, setFacets] = useState<FacetsResponse | null>(null);

  // Compare View state
  const [compareData, setCompareData] = useState<CompareResponse | null>(null);
  const [compareLoading, setCompareLoading] = useState(false);
  const [compareError, setCompareError] = useState<Error | null>(null);
  const [compareErrorStatus, setCompareErrorStatus] = useState<number | undefined>();

  // Explorer View state
  const [explorerHits, setExplorerHits] = useState<SearchHitOut[]>([]);
  const [explorerTotal, setExplorerTotal] = useState(0);
  const [explorerLoading, setExplorerLoading] = useState(false);
  const [explorerError, setExplorerError] = useState<string | null>(null);

  // Saved Jobs state
  const [savedJobs, setSavedJobs] = useState<SavedJobOut[]>([]);
  const [savedJobIds, setSavedJobIds] = useState<Set<number>>(new Set());
  const [savedLoading, setSavedLoading] = useState(false);
  const [savedError, setSavedError] = useState<string | null>(null);

  // Sync local query input with URL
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
          if (activeTab === 'explorer') {
            next.set('page', '1');
          }
          return next;
        },
        { replace: true }
      );
    }, 300);

    return () => clearTimeout(timer);
  }, [queryInput, qParam, activeTab, setSearchParams]);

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

  // Fetch saved jobs for the session (only needed when on explorer or saved tabs)
  const loadSavedJobs = useCallback(async () => {
    try {
      setSavedLoading(true);
      setSavedError(null);
      const data = await fetchSavedJobs();
      setSavedJobs(data);
      setSavedJobIds(new Set(data.map((j) => j.job_id)));
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Failed to load saved jobs';
      setSavedError(msg);
    } finally {
      setSavedLoading(false);
    }
  }, []);

  useEffect(() => {
    if (activeTab === 'saved' || activeTab === 'explorer') {
      loadSavedJobs();
    }
  }, [activeTab, loadSavedJobs]);

  // Optimistic Save / Unsave
  const handleToggleSave = useCallback(
    async (jobId: number) => {
      const wasSaved = savedJobIds.has(jobId);
      const prevSet = new Set(savedJobIds);

      // Optimistic local update
      const nextSet = new Set(prevSet);
      if (wasSaved) {
        nextSet.delete(jobId);
        setSavedJobs((prev) => prev.filter((j) => j.job_id !== jobId));
      } else {
        nextSet.add(jobId);
      }
      setSavedJobIds(nextSet);

      try {
        if (wasSaved) {
          await unsaveJob(jobId);
        } else {
          await saveJob(jobId);
          loadSavedJobs();
        }
      } catch {
        // Rollback on failure
        setSavedJobIds(prevSet);
        setSavedError(`Failed to ${wasSaved ? 'unsave' : 'save'} job #${jobId}. Please try again.`);
      }
    },
    [savedJobIds, loadSavedJobs]
  );

  // Fetch Compare data when in compare mode
  const loadCompare = useCallback(async () => {
    if (activeTab !== 'compare') return;

    setCompareLoading(true);
    setCompareError(null);
    setCompareErrorStatus(undefined);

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
        setCompareError(err);
        setCompareErrorStatus(err.status);
      } else if (err instanceof Error) {
        setCompareError(err);
      } else {
        setCompareError(new Error('Unknown error loading comparison'));
      }
    } finally {
      setCompareLoading(false);
    }
  }, [activeTab, qParam, cityParam, remoteParam, includeRemoteParam]);

  useEffect(() => {
    loadCompare();
  }, [loadCompare]);

  // Fetch Explorer data when in explorer mode
  const loadExplorer = useCallback(async () => {
    if (activeTab !== 'explorer') return;

    setExplorerLoading(true);
    setExplorerError(null);

    try {
      const gradYearNum = gradYearParam ? parseInt(gradYearParam, 10) : undefined;
      const data = await fetchJobs({
        q: qParam,
        mode: modeParam,
        city: cityParam || undefined,
        remote: remoteParam,
        include_remote: includeRemoteParam,
        type: typeParam ? (typeParam as 'internship' | 'full_time' | 'contract' | 'unknown') : undefined,
        grad_year: gradYearNum,
        page: pageParam,
        page_size: 20,
        sort: sortParam,
      });
      setExplorerHits(data.hits);
      setExplorerTotal(data.total);
    } catch (err) {
      setExplorerError(err instanceof Error ? err.message : 'Failed to search jobs');
    } finally {
      setExplorerLoading(false);
    }
  }, [
    activeTab,
    qParam,
    modeParam,
    cityParam,
    remoteParam,
    includeRemoteParam,
    typeParam,
    gradYearParam,
    pageParam,
    sortParam,
  ]);

  useEffect(() => {
    loadExplorer();
  }, [loadExplorer]);

  // Tab switching
  const handleTabChange = (newTab: 'explorer' | 'compare' | 'saved') => {
    setSearchParams((prev) => {
      const next = new URLSearchParams(prev);
      next.set('tab', newTab);
      if (newTab === 'compare') {
        next.delete('view');
        next.delete('mode');
        next.delete('page');
        next.delete('type');
        next.delete('grad_year');
        next.delete('sort');
      }
      return next;
    });
  };

  // Filter handlers
  const handleCityChange = (newCity: string) => {
    setSearchParams((prev) => {
      const next = new URLSearchParams(prev);
      if (newCity) next.set('city', newCity);
      else next.delete('city');
      if (activeTab === 'explorer') next.set('page', '1');
      return next;
    });
  };

  const handleRemoteToggle = () => {
    setSearchParams((prev) => {
      const next = new URLSearchParams(prev);
      if (remoteParam === true) next.delete('remote');
      else next.set('remote', 'true');
      if (activeTab === 'explorer') next.set('page', '1');
      return next;
    });
  };

  const handleIncludeRemoteChange = (checked: boolean) => {
    setSearchParams((prev) => {
      const next = new URLSearchParams(prev);
      if (checked) next.set('include_remote', 'true');
      else next.delete('include_remote');
      if (activeTab === 'explorer') next.set('page', '1');
      return next;
    });
  };

  const handleModeChange = (newMode: 'keyword' | 'vector' | 'hybrid' | 'hybrid_filtered') => {
    setSearchParams((prev) => {
      const next = new URLSearchParams(prev);
      next.set('mode', newMode);
      next.set('page', '1');
      return next;
    });
  };

  const handleTypeChange = (newType: string) => {
    setSearchParams((prev) => {
      const next = new URLSearchParams(prev);
      if (newType) next.set('type', newType);
      else next.delete('type');
      next.set('page', '1');
      return next;
    });
  };

  const handleGradYearChange = (newYear: string) => {
    setSearchParams((prev) => {
      const next = new URLSearchParams(prev);
      if (newYear.trim()) next.set('grad_year', newYear.trim());
      else next.delete('grad_year');
      next.set('page', '1');
      return next;
    });
  };

  const handlePageChange = (newPage: number) => {
    setSearchParams((prev) => {
      const next = new URLSearchParams(prev);
      next.set('page', String(newPage));
      return next;
    });
  };

  const handleSortChange = (newSort: 'relevance' | 'posted_desc' | 'posted_asc') => {
    setSearchParams((prev) => {
      const next = new URLSearchParams(prev);
      next.set('sort', newSort);
      next.set('page', '1');
      return next;
    });
  };

  const handleReset = () => {
    setQueryInput('');
    setSearchParams((prev) => {
      const next = new URLSearchParams();
      if (prev.get('tab')) next.set('tab', prev.get('tab')!);
      return next;
    });
  };

  const handleSelectJob = useCallback(
    (id: number | null) => {
      setSearchParams((prev) => {
        const next = new URLSearchParams(prev);
        if (id !== null) next.set('job', String(id));
        else next.delete('job');
        return next;
      });
    },
    [setSearchParams]
  );

  // Explorer Table Columns Definition
  const explorerColumns = useMemo<ColumnDef<SearchHitOut, unknown>[]>(
    () => [
      {
        accessorKey: 'title',
        header: 'Title',
        cell: ({ row }) => {
          const hit = row.original;
          return (
            <div className="flex flex-col gap-0.5">
              <span
                data-testid="job-row-title"
                className="font-semibold text-xs text-ink hover:text-accent cursor-pointer line-clamp-1"
                onClick={(e) => {
                  e.stopPropagation();
                  handleSelectJob(hit.job_id);
                }}
              >
                {hit.title}
              </span>
              <span className="text-[11px] text-muted">{hit.company}</span>
            </div>
          );
        },
      },
      {
        accessorKey: 'company',
        header: 'Company',
        cell: ({ row }) => (
          <span className="text-xs font-medium text-ink">{row.original.company}</span>
        ),
      },
      {
        accessorKey: 'city',
        header: 'City',
        cell: ({ row }) => (
          <span className="text-xs text-muted">
            {row.original.city || (row.original.is_remote ? 'Remote' : 'Location unstated')}
          </span>
        ),
      },
      {
        accessorKey: 'is_remote',
        header: 'Remote',
        cell: ({ row }) =>
          row.original.is_remote ? (
            <span className="px-1.5 py-0.5 border border-rule rounded-[2px] bg-bg font-mono text-[10px] text-ink/80">
              Remote
            </span>
          ) : (
            <span className="text-muted/50 text-xs font-mono">-</span>
          ),
      },
      {
        accessorKey: 'employment_type',
        header: 'Type',
        cell: ({ row }) => (
          <span className="capitalize text-xs text-muted">
            {row.original.employment_type?.replace('_', ' ') || 'Unknown'}
          </span>
        ),
      },
      {
        id: 'grad_year',
        header: 'Grad years',
        cell: ({ row }) => {
          const hit = row.original;
          if (!hit.eligibility_stated) {
            return <NotStatedTag />;
          }
          return <span className="font-mono text-xs text-ink">Stated</span>;
        },
      },
      {
        accessorKey: 'posted_at',
        header: 'Posted',
        cell: ({ row }) => {
          const d = row.original.posted_at;
          return (
            <span className="font-mono text-xs text-muted tabular-nums">
              {d ? new Date(d).toLocaleDateString() : '-'}
            </span>
          );
        },
      },
      {
        id: 'actions',
        header: '',
        cell: ({ row }) => {
          const hit = row.original;
          const isItemSaved = savedJobIds.has(hit.job_id);
          return (
            <button
              type="button"
              data-testid={`save-btn-${hit.job_id}`}
              onClick={(e) => {
                e.stopPropagation();
                handleToggleSave(hit.job_id);
              }}
              className={`p-1 text-xs font-mono rounded-[3px] border transition-colors ${
                isItemSaved
                  ? 'border-accent text-accent bg-accent/5'
                  : 'border-rule text-muted hover:text-ink hover:bg-bg'
              }`}
              title={isItemSaved ? 'Unsave job' : 'Save job'}
            >
              {isItemSaved ? '★' : '☆'}
            </button>
          );
        },
      },
    ],
    [savedJobIds, handleSelectJob, handleToggleSave]
  );

  // Saved Jobs Table Columns Definition
  const savedColumns = useMemo<ColumnDef<SavedJobOut, unknown>[]>(
    () => [
      {
        accessorKey: 'title',
        header: 'Title',
        cell: ({ row }) => {
          const job = row.original;
          return (
            <div className="flex flex-col gap-0.5">
              <span
                data-testid="job-row-title"
                className="font-semibold text-xs text-ink hover:text-accent cursor-pointer line-clamp-1"
                onClick={(e) => {
                  e.stopPropagation();
                  handleSelectJob(job.job_id);
                }}
              >
                {job.title}
              </span>
              <span className="text-[11px] text-muted">{job.company}</span>
            </div>
          );
        },
      },
      {
        accessorKey: 'company',
        header: 'Company',
        cell: ({ row }) => (
          <span className="text-xs font-medium text-ink">{row.original.company}</span>
        ),
      },
      {
        accessorKey: 'city',
        header: 'City',
        cell: ({ row }) => (
          <span className="text-xs text-muted">
            {row.original.city || (row.original.is_remote ? 'Remote' : 'Location unstated')}
          </span>
        ),
      },
      {
        accessorKey: 'employment_type',
        header: 'Type',
        cell: ({ row }) => (
          <span className="capitalize text-xs text-muted">
            {row.original.employment_type?.replace('_', ' ') || 'Unknown'}
          </span>
        ),
      },
      {
        accessorKey: 'posted_at',
        header: 'Posted',
        cell: ({ row }) => {
          const d = row.original.posted_at;
          return (
            <span className="font-mono text-xs text-muted tabular-nums">
              {d ? new Date(d).toLocaleDateString() : '-'}
            </span>
          );
        },
      },
      {
        id: 'actions',
        header: '',
        cell: ({ row }) => {
          const job = row.original;
          return (
            <Button
              variant="secondary"
              size="sm"
              data-testid={`unsave-btn-${job.job_id}`}
              onClick={(e) => {
                e?.stopPropagation();
                handleToggleSave(job.job_id);
              }}
            >
              Unsave
            </Button>
          );
        },
      },
    ],
    [handleSelectJob, handleToggleSave]
  );

  const totalPages = Math.ceil(explorerTotal / 20) || 1;

  return (
    <main className="max-w-7xl mx-auto px-4 py-8 space-y-6">
      {/* Page Header */}
      <header className="space-y-1">
        <div className="flex items-center justify-between">
          <h1
            data-testid="jobs-heading"
            className="text-xl font-bold font-sans tracking-tight text-ink"
          >
            {activeTab === 'saved'
              ? 'Saved Jobs'
              : activeTab === 'explorer'
              ? 'Jobs: Live Greenhouse & Lever Index'
              : 'Jobs: Retrieval Mode Comparison'}
          </h1>
          <span className="text-xs font-mono text-muted uppercase tracking-wider">
            {activeTab === 'saved'
              ? `Session Saved (${savedJobs.length})`
              : activeTab === 'explorer'
              ? `${explorerTotal} Open Roles`
              : 'Phase 9 • Live Evaluation'}
          </span>
        </div>
        <p className="text-xs text-muted max-w-2xl font-sans leading-relaxed">
          {activeTab === 'saved'
            ? 'Jobs saved during your current session. Saved jobs are tied to your first-party session cookie and persist across reloads.'
            : activeTab === 'explorer'
            ? 'Browse and search open postings across Greenhouse and Lever boards with SQL-enforced hard constraints, dense vector embeddings, and verified fact extraction.'
            : 'Compare results across PostgreSQL full-text search, Vector search, Hybrid search, and Filtered Hybrid search. Notice how unconstrained retrieval modes frequently surface jobs violating hard eligibility constraints.'}
        </p>
      </header>

      {/* View Toggle Bar */}
      <div
        className="flex items-center gap-1 border-b border-rule pb-2"
        data-testid="jobs-view-toggle"
        role="tablist"
      >
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === 'explorer'}
          data-testid="view-toggle-explorer"
          onClick={() => handleTabChange('explorer')}
          className={`px-3 py-1.5 text-xs font-mono font-medium rounded-[3px] border transition-colors ${
            activeTab === 'explorer'
              ? 'bg-accent text-white dark:text-[#111214] border-accent'
              : 'bg-surface text-ink hover:bg-bg border-rule'
          }`}
        >
          Explorer
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === 'compare'}
          data-testid="view-toggle-compare"
          onClick={() => handleTabChange('compare')}
          className={`px-3 py-1.5 text-xs font-mono font-medium rounded-[3px] border transition-colors ${
            activeTab === 'compare'
              ? 'bg-accent text-white dark:text-[#111214] border-accent'
              : 'bg-surface text-ink hover:bg-bg border-rule'
          }`}
        >
          Compare
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === 'saved'}
          data-testid="view-toggle-saved"
          onClick={() => handleTabChange('saved')}
          className={`px-3 py-1.5 text-xs font-mono font-medium rounded-[3px] border transition-colors inline-flex items-center gap-1.5 ${
            activeTab === 'saved'
              ? 'bg-accent text-white dark:text-[#111214] border-accent'
              : 'bg-surface text-ink hover:bg-bg border-rule'
          }`}
        >
          <span>Saved</span>
          {savedJobs.length > 0 && (
            <span className="px-1.5 py-0.2 bg-ink/10 rounded-[2px] text-[10px] tabular-nums">
              {savedJobs.length}
            </span>
          )}
        </button>
      </div>

      {/* VIEW 1: EXPLORER VIEW */}
      {activeTab === 'explorer' && (
        <div className="flex flex-col md:flex-row gap-6 items-start">
          {/* Left Rail Filters */}
          <aside className="w-full md:w-64 shrink-0 border border-rule rounded-[4px] bg-surface p-4 flex flex-col gap-4">
            <div className="flex items-center justify-between pb-2 border-b border-rule">
              <span className="text-xs font-mono font-semibold uppercase tracking-wider text-ink">
                Filters
              </span>
              <button
                type="button"
                data-testid="explorer-reset-btn"
                onClick={handleReset}
                className="text-[11px] font-mono text-muted hover:text-accent"
              >
                Reset
              </button>
            </div>

            {/* Search Input */}
            <div className="flex flex-col gap-1.5">
              <label htmlFor="explorer-search" className="text-[11px] font-mono text-muted uppercase">
                Search
              </label>
              <input
                id="explorer-search"
                type="search"
                data-testid="explorer-search-input"
                value={queryInput}
                onChange={(e) => setQueryInput(e.target.value)}
                placeholder="Title, skills, company..."
                className="w-full px-2.5 py-1.5 text-xs font-sans border border-rule rounded-[3px] bg-bg text-ink placeholder:text-muted focus:outline-none focus:ring-1 focus:ring-accent"
              />
            </div>

            {/* Mode Segmented Control */}
            <div className="flex flex-col gap-1.5">
              <label className="text-[11px] font-mono text-muted uppercase">
                Retrieval Mode
              </label>
              <div
                className="flex flex-col gap-1 border border-rule rounded-[3px] p-1 bg-bg/50"
                data-testid="mode-segmented-control"
              >
                {[
                  {
                    key: 'hybrid_filtered',
                    label: 'Hybrid + filters',
                    desc: 'Best match + strict SQL filters (Recommended)',
                  },
                  {
                    key: 'hybrid',
                    label: 'Hybrid',
                    desc: 'Keyword + meaning, ignores location/year filters',
                  },
                  {
                    key: 'vector',
                    label: 'Vector',
                    desc: 'Semantic meaning only, ignores filters',
                  },
                  {
                    key: 'keyword',
                    label: 'PostgreSQL full-text',
                    desc: 'Exact keyword match only',
                  },
                ].map((m) => (
                  <button
                    key={m.key}
                    type="button"
                    data-testid={`mode-btn-${m.key}`}
                    onClick={() =>
                      handleModeChange(
                        m.key as 'keyword' | 'vector' | 'hybrid' | 'hybrid_filtered'
                      )
                    }
                    className={`text-left px-2 py-1.5 rounded-[2px] transition-colors ${
                      modeParam === m.key
                        ? 'bg-accent text-white dark:text-[#111214] font-medium'
                        : 'text-muted hover:text-ink hover:bg-surface'
                    }`}
                  >
                    <div className="text-xs font-mono">{m.label}</div>
                    <div className="text-[10px] font-sans opacity-85 leading-tight mt-0.5">
                      {m.desc}
                    </div>
                  </button>
                ))}
              </div>
            </div>

            {/* City Select */}
            <div className="flex flex-col gap-1.5">
              <label htmlFor="explorer-city" className="text-[11px] font-mono text-muted uppercase">
                City
              </label>
              <select
                id="explorer-city"
                data-testid="explorer-city-select"
                value={cityParam}
                onChange={(e) => handleCityChange(e.target.value)}
                className="w-full px-2.5 py-1.5 text-xs font-sans border border-rule rounded-[3px] bg-bg text-ink focus:outline-none focus:ring-1 focus:ring-accent"
              >
                <option value="">All cities</option>
                {facets?.cities.map((c) => (
                  <option key={c.city} value={c.city}>
                    {c.city} ({c.count})
                  </option>
                ))}
              </select>
            </div>

            {/* Remote Controls */}
            <div className="flex flex-col gap-2 pt-1">
              <Button
                type="button"
                variant={remoteParam === true ? 'primary' : 'secondary'}
                size="sm"
                data-testid="explorer-remote-toggle"
                onClick={handleRemoteToggle}
                className="w-full justify-center"
              >
                {remoteParam === true ? '✓ Remote only' : 'Remote roles only'}
              </Button>

              <label className="flex items-center gap-2 cursor-pointer select-none text-xs text-ink/90">
                <input
                  type="checkbox"
                  data-testid="explorer-include-remote"
                  checked={includeRemoteParam}
                  onChange={(e) => handleIncludeRemoteChange(e.target.checked)}
                  className="rounded-[2px] border-rule text-accent focus:ring-accent"
                />
                <span className="font-sans text-[11px]">Include remote roles</span>
              </label>
            </div>

            {/* Employment Type */}
            <div className="flex flex-col gap-1.5">
              <label htmlFor="explorer-type" className="text-[11px] font-mono text-muted uppercase">
                Employment Type
              </label>
              <select
                id="explorer-type"
                data-testid="explorer-type-select"
                value={typeParam}
                onChange={(e) => handleTypeChange(e.target.value)}
                className="w-full px-2.5 py-1.5 text-xs font-sans border border-rule rounded-[3px] bg-bg text-ink focus:outline-none focus:ring-1 focus:ring-accent"
              >
                <option value="">All types</option>
                <option value="internship">Internship</option>
                <option value="full_time">Full-time</option>
                <option value="contract">Contract</option>
                <option value="unknown">Unknown</option>
              </select>
            </div>

            {/* Graduation Year */}
            <div className="flex flex-col gap-1.5">
              <label htmlFor="explorer-grad-year" className="text-[11px] font-mono text-muted uppercase">
                Graduation Year
              </label>
              <input
                id="explorer-grad-year"
                type="number"
                data-testid="explorer-grad-year-input"
                value={gradYearParam}
                onChange={(e) => handleGradYearChange(e.target.value)}
                placeholder="e.g. 2025"
                min="2015"
                max="2035"
                className="w-full px-2.5 py-1.5 text-xs font-sans border border-rule rounded-[3px] bg-bg text-ink placeholder:text-muted focus:outline-none focus:ring-1 focus:ring-accent"
              />
            </div>
          </aside>

          {/* Main Table Area */}
          <div className="flex-1 w-full space-y-4">
            {/* Table Actions Header */}
            <div className="flex items-center justify-between text-xs text-muted font-mono">
              <span>
                Showing {explorerHits.length > 0 ? (pageParam - 1) * 20 + 1 : 0}-
                {Math.min(pageParam * 20, explorerTotal)} of {explorerTotal} jobs
              </span>
              <div className="flex items-center gap-2">
                <span>Sort:</span>
                <select
                  data-testid="explorer-sort-select"
                  value={sortParam}
                  onChange={(e) =>
                    handleSortChange(
                      e.target.value as 'relevance' | 'posted_desc' | 'posted_asc'
                    )
                  }
                  className="px-2 py-1 text-xs border border-rule rounded-[3px] bg-bg text-ink font-mono"
                >
                  <option value="relevance">Relevance</option>
                  <option value="posted_desc">Date (Newest)</option>
                  <option value="posted_asc">Date (Oldest)</option>
                </select>
              </div>
            </div>

            {explorerError && (
              <ErrorBanner message={explorerError} onRetry={loadExplorer} />
            )}
            {savedError && (
              <ErrorBanner message={savedError} onRetry={loadSavedJobs} />
            )}

            {explorerLoading ? (
              <div className="border border-rule rounded-[4px] p-6 bg-surface">
                <Skeleton message="Retrieving jobs from index..." />
              </div>
            ) : explorerHits.length === 0 ? (
              <EmptyState
                data-testid="empty-explorer-state"
                title="No matching jobs found"
                description="Try clearing some filters or searching for broader terms."
                action={
                  <Button variant="secondary" size="sm" onClick={handleReset}>
                    Clear all filters
                  </Button>
                }
              />
            ) : (
              <DataTable
                data={explorerHits}
                columns={explorerColumns}
                onRowClick={(hit) => handleSelectJob(hit.job_id)}
                data-testid="explorer-data-table"
              />
            )}

            {/* Pagination Controls */}
            {totalPages > 1 && (
              <div
                className="flex items-center justify-between pt-2 border-t border-rule"
                data-testid="explorer-pagination"
              >
                <Button
                  variant="secondary"
                  size="sm"
                  data-testid="pagination-prev"
                  disabled={pageParam <= 1 || explorerLoading}
                  onClick={() => handlePageChange(pageParam - 1)}
                >
                  ← Previous
                </Button>
                <span className="font-mono text-xs text-muted tabular-nums">
                  Page {pageParam} of {totalPages}
                </span>
                <Button
                  variant="secondary"
                  size="sm"
                  data-testid="pagination-next"
                  disabled={pageParam >= totalPages || explorerLoading}
                  onClick={() => handlePageChange(pageParam + 1)}
                >
                  Next →
                </Button>
              </div>
            )}
          </div>
        </div>
      )}

      {/* VIEW 2: COMPARE VIEW (Phase 9 preserved) */}
      {activeTab === 'compare' && (
        <div className="space-y-6">
          {/* Controls Bar */}
          <div className="border border-rule rounded-[4px] bg-surface p-4 space-y-3">
            <div className="flex flex-col md:flex-row items-stretch md:items-center gap-3">
              {/* Query Input */}
              <div className="flex-1 relative">
                <input
                  type="search"
                  data-testid="compare-query-input"
                  value={queryInput}
                  onChange={(e) => setQueryInput(e.target.value)}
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

            {/* Include Remote Option */}
            <div className="flex items-center gap-2 pt-1 border-t border-rule/50">
              <label className="flex items-center gap-2 cursor-pointer select-none text-xs text-muted">
                <input
                  type="checkbox"
                  data-testid="compare-include-remote-checkbox"
                  checked={includeRemoteParam}
                  onChange={(e) => handleIncludeRemoteChange(e.target.checked)}
                  className="rounded-[2px] border-rule text-accent focus:ring-accent"
                />
                <span>Include remote roles in city matches</span>
              </label>
            </div>
          </div>

          {/* Error Banner */}
          {compareError && (
            <ErrorBanner
              message={
                compareError.message ||
                (compareErrorStatus
                  ? `Failed to load comparison data (HTTP ${compareErrorStatus}).`
                  : 'Failed to load comparison data.')
              }
              onRetry={loadCompare}
            />
          )}

          {/* Caption */}
          <div
            data-testid="compare-caption"
            className="text-[11px] font-mono text-muted bg-surface/50 p-2.5 rounded-[4px] border border-rule"
          >
            <strong>Finding demo:</strong> Violations are judged from extracted job facts here; the{' '}
            <a href="/evals" className="text-accent underline">
              Evals page
            </a>{' '}
            reports results against independently verified labels.
          </div>

          {/* Main 4-Column Grid */}
          {compareLoading ? (
            <div
              className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4"
              data-testid="compare-skeleton"
            >
              {[1, 2, 3, 4].map((col) => (
                <div key={col} className="space-y-3 border border-rule rounded-[4px] p-3 bg-surface">
                  <Skeleton message={`Loading mode ${col}...`} />
                </div>
              ))}
            </div>
          ) : compareData &&
            (compareData.keyword.length > 0 ||
              compareData.vector.length > 0 ||
              compareData.hybrid.length > 0 ||
              compareData.hybrid_filtered.length > 0) ? (
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4 items-start">
              {MODES.map((mode) => {
                const hits = compareData[mode.key] || [];
                const violationCount = hits.filter(
                  (h) => h.violates && h.violates.length > 0
                ).length;

                return (
                  <section
                    key={mode.key}
                    data-testid={`compare-column-${mode.key}`}
                    className="border border-rule rounded-[4px] bg-bg flex flex-col overflow-hidden"
                  >
                    {/* Column Header */}
                    <header className="p-3 bg-surface border-b border-rule space-y-1">
                      <div className="flex items-center justify-between gap-1">
                        <h2 className="font-semibold text-xs text-ink font-sans truncate">
                          {mode.label}
                        </h2>
                        <span
                          data-testid="column-violation-count"
                          className={`font-mono text-[10px] font-semibold px-1.5 py-0.5 rounded-[2px] tabular-nums shrink-0 ${
                            violationCount > 0
                              ? 'bg-bad/10 text-bad border border-bad/30'
                              : 'bg-ok/10 text-ok border border-ok/30'
                          }`}
                        >
                          {violationCount}/10 violate
                        </span>
                      </div>
                      <p className="text-[10px] text-muted line-clamp-1">{mode.description}</p>
                    </header>

                    {/* Hits List */}
                    <div className="p-2.5 flex flex-col gap-2.5">
                      {hits.length === 0 ? (
                        <p className="text-center text-xs text-muted/60 font-mono py-8">
                          No results
                        </p>
                      ) : (
                        hits.map((hit) => <CompareHitCard key={hit.job_id} hit={hit} />)
                      )}
                    </div>
                  </section>
                );
              })}
            </div>
          ) : (
            <EmptyState
              title="No matching jobs found"
              description="No postings matched your criteria across any retrieval mode."
            />
          )}
        </div>
      )}

      {/* VIEW 3: SAVED JOBS VIEW */}
      {activeTab === 'saved' && (
        <div className="space-y-4">
          {savedError && (
            <ErrorBanner message={savedError} onRetry={loadSavedJobs} />
          )}

          {savedLoading ? (
            <div className="border border-rule rounded-[4px] p-6 bg-surface">
              <Skeleton message="Loading saved jobs for session..." />
            </div>
          ) : savedJobs.length === 0 ? (
            <EmptyState
              data-testid="empty-saved-jobs"
              title="No saved jobs"
              description="Jobs you save from the Explorer will appear here for your current session."
              action={
                <Button
                  variant="primary"
                  size="sm"
                  onClick={() => handleTabChange('explorer')}
                >
                  Browse Explorer
                </Button>
              }
            />
          ) : (
            <DataTable
              data={savedJobs}
              columns={savedColumns}
              onRowClick={(job) => handleSelectJob(job.job_id)}
              data-testid="saved-data-table"
            />
          )}
        </div>
      )}

      {/* Right Side Job Detail Panel */}
      <JobDetailPanel
        jobId={selectedJobId}
        onClose={() => handleSelectJob(null)}
        isSaved={selectedJobId ? savedJobIds.has(selectedJobId) : false}
        onToggleSave={handleToggleSave}
      />
    </main>
  );
};
