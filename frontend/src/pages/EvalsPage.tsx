import React, { useState, useEffect, useCallback } from 'react';
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  LabelList,
  Legend,
} from 'recharts';
import { Skeleton } from '../components/Skeleton';
import { ErrorBanner } from '../components/ErrorBanner';
import {
  fetchEvalRuns,
  fetchMethodology,
  type EvalRunOut,
} from '../api/client';

export interface ConstraintFlipMetrics {
  n_evaluated_jobs?: number;
  modes?: Record<
    string,
    {
      violation_at_10_match?: number;
      violation_at_10_flip?: number;
      source_job_in_top10_match_rate?: number;
      source_job_in_top10_flip_rate?: number;
      recall_at_10_source_job?: number;
    }
  >;
  ground_truth_provenance?: {
    n_verified?: number;
    hand_label_share?: number;
    parser_share?: number;
    unverifiable_count?: number;
  };
  facts_vs_ground_truth_disagreements?: number;
  remote_variant_evaluated?: boolean;
}

export interface ExtractionMetrics {
  n_labeled?: number;
  overall_accuracy?: number;
  accuracy_city?: number;
  accuracy_is_remote?: number;
  accuracy_employment_type?: number;
  accuracy_grad_year_min?: number;
  accuracy_grad_year_max?: number;
  coverage?: Record<string, number>;
  employment_type_confusion_matrix?: Record<string, Record<string, number>>;
}

export interface RelevanceMetrics {
  n_queries?: number;
  n_human_labeled_pairs?: number;
  judge_agreement?: {
    accuracy?: number;
    cohen_kappa?: number;
  };
  modes?: Record<
    string,
    {
      ndcg_at_10?: number;
      recall_at_10?: number;
      mrr?: number;
    }
  >;
}

export interface FitMetrics {
  n_cases?: number;
  evidence_valid_rate?: number;
  dropped_claim_rate?: number;
  verdict_distribution?: Record<string, number>;
  injection_eval?: {
    injection_cases_count?: number;
    injection_failures?: number;
  };
  latency_ms?: {
    p50?: number;
    p95?: number;
  };
}

export interface DatasetSnapshot {
  open_jobs?: number;
  facts?: number;
  embeddings?: number;
  sha256?: string;
}

function formatDate(isoStr?: string | null): string {
  if (!isoStr) return 'N/A';
  try {
    const d = new Date(isoStr);
    return d.toISOString().slice(0, 10);
  } catch {
    return String(isoStr);
  }
}

const RunDetailsBlock: React.FC<{
  suite: string;
  run?: EvalRunOut;
}> = ({ suite, run }) => {
  if (!run) return null;

  return (
    <div
      data-testid={`run-details-${suite}`}
      className="p-3 bg-bg/50 border border-rule rounded-[4px] font-mono text-xs space-y-2"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
        <div className="flex items-center gap-2">
          <span className="text-muted uppercase font-semibold">Run #{run.id}</span>
          <span className="text-muted">•</span>
          <span className="text-ink">{formatDate(run.created_at)}</span>
        </div>
        <div className="flex items-center gap-1.5">
          <span className="text-muted">Git commit:</span>
          <a
            href={`https://github.com/CodeWithRJ006/canIapply/commit/${run.git_sha}`}
            target="_blank"
            rel="noopener noreferrer"
            data-testid={`run-git-sha-${suite}`}
            className="text-accent hover:underline font-bold"
          >
            {run.git_sha.slice(0, 7)} ↗
          </a>
        </div>
      </div>

      {run.dataset_snapshot && (() => {
        const snap = (run.dataset_snapshot as unknown as DatasetSnapshot) || {};
        return (
          <div
            data-testid={`dataset-snapshot-${suite}`}
            className="pt-2 border-t border-rule/50 flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-muted"
          >
            <span className="uppercase text-[10px] font-bold text-ink/70">
              Dataset Snapshot:
            </span>
            <span>
              open_jobs: <strong className="text-ink">{snap.open_jobs ?? '—'}</strong>
            </span>
            <span>
              facts: <strong className="text-ink">{snap.facts ?? '—'}</strong>
            </span>
            <span>
              embeddings:{' '}
              <strong className="text-ink">{snap.embeddings ?? '—'}</strong>
            </span>
            <span className="truncate max-w-sm" title={String(snap.sha256 || '')}>
              sha256:{' '}
              <strong className="text-ink">
                {snap.sha256 ? `${snap.sha256.slice(0, 16)}...` : '—'}
              </strong>
            </span>
          </div>
        );
      })()}
    </div>
  );
};

export const EvalsPage: React.FC = () => {
  const [runs, setRuns] = useState<EvalRunOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<Error | null>(null);
  const [methodology, setMethodology] = useState<string>('');

  // Grouped runs by suite and selected run per suite
  const [selectedRunIds, setSelectedRunIds] = useState<Record<string, number>>({});

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [allRuns, meth] = await Promise.all([
        fetchEvalRuns(),
        fetchMethodology().catch(() => ({ content: '' })),
      ]);
      setRuns(allRuns);
      if (meth.content) {
        setMethodology(meth.content);
      }

      // Default to latest run for each suite
      const initial: Record<string, number> = {};
      const suites = ['constraint_flip', 'extraction', 'relevance', 'fit'];
      for (const suite of suites) {
        const suiteRuns = allRuns.filter((r) => r.suite === suite);
        if (suiteRuns.length > 0) {
          initial[suite] = suiteRuns[0].id;
        }
      }
      setSelectedRunIds(initial);
    } catch (err) {
      setError(err instanceof Error ? err : new Error('Failed to load evaluation data'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const runsBySuite = {
    constraint_flip: runs.filter((r) => r.suite === 'constraint_flip'),
    extraction: runs.filter((r) => r.suite === 'extraction'),
    relevance: runs.filter((r) => r.suite === 'relevance'),
    fit: runs.filter((r) => r.suite === 'fit'),
  };

  const selectedConstraintRun =
    runsBySuite.constraint_flip.find((r) => r.id === selectedRunIds.constraint_flip) ||
    runsBySuite.constraint_flip[0];

  const selectedExtractionRun =
    runsBySuite.extraction.find((r) => r.id === selectedRunIds.extraction) ||
    runsBySuite.extraction[0];

  const selectedRelevanceRun =
    runsBySuite.relevance.find((r) => r.id === selectedRunIds.relevance) ||
    runsBySuite.relevance[0];

  const selectedFitRun =
    runsBySuite.fit.find((r) => r.id === selectedRunIds.fit) || runsBySuite.fit[0];

  const constraintMetrics =
    (selectedConstraintRun?.metrics as unknown as ConstraintFlipMetrics) || {};
  const extractionMetrics =
    (selectedExtractionRun?.metrics as unknown as ExtractionMetrics) || {};
  const relevanceMetrics =
    (selectedRelevanceRun?.metrics as unknown as RelevanceMetrics) || {};
  const fitMetrics = (selectedFitRun?.metrics as unknown as FitMetrics) || {};

  // Stat 1: Wrong-city retrieval @ 10 (vector-only vs hybrid + filters)
  const vectorViol = constraintMetrics.modes?.vector?.violation_at_10_flip ?? 0;
  const filteredViol =
    constraintMetrics.modes?.hybrid_filtered?.violation_at_10_flip ?? 0;
  const nConstraintJobs = constraintMetrics.n_evaluated_jobs ?? 0;
  const nConstraintVerified =
    constraintMetrics.ground_truth_provenance?.n_verified ?? 0;

  // Stat 2: City extraction accuracy
  const cityAccuracy =
    extractionMetrics.accuracy_city ??
    (extractionMetrics as unknown as { fields?: { city?: { accuracy?: number } } })
      .fields?.city?.accuracy ??
    0;
  const nExtractionLabeled =
    extractionMetrics.n_labeled ??
    (extractionMetrics as unknown as { fields?: { city?: { n?: number } } })
      .fields?.city?.n ??
    0;

  // Stat 3: Judge-human agreement (kappa)
  const judgeKappa = relevanceMetrics.judge_agreement?.cohen_kappa ?? 0;
  const nRelevancePairs = relevanceMetrics.n_human_labeled_pairs ?? 0;

  // Stat 4: Fit evidence-valid rate
  const evidenceValidRate = fitMetrics.evidence_valid_rate ?? 0;
  const nFitCases = fitMetrics.n_cases ?? 0;

  const handleRunSelect = (suite: string, runId: number) => {
    setSelectedRunIds((prev) => ({
      ...prev,
      [suite]: runId,
    }));
  };

  // Chart 1 Data: Violation@10 by mode
  const constraintModes = constraintMetrics.modes || {};
  const violationChartData = [
    {
      mode: 'PostgreSQL full-text search',
      shortMode: 'Postgres FTS',
      violationPct: (constraintModes.keyword?.violation_at_10_flip ?? 0) * 100,
    },
    {
      mode: 'Vector',
      shortMode: 'Vector',
      violationPct: (constraintModes.vector?.violation_at_10_flip ?? 0) * 100,
    },
    {
      mode: 'Hybrid',
      shortMode: 'Hybrid',
      violationPct: (constraintModes.hybrid?.violation_at_10_flip ?? 0) * 100,
    },
    {
      mode: 'Hybrid + filters',
      shortMode: 'Hybrid + filters',
      violationPct: (constraintModes.hybrid_filtered?.violation_at_10_flip ?? 0) * 100,
    },
  ];

  // Chart 2 Data: nDCG@10 and recall@10 by mode (grouped)
  const relevanceModes = relevanceMetrics.modes || {};
  const relevanceChartData = [
    {
      mode: 'PostgreSQL full-text search',
      shortMode: 'Postgres FTS',
      ndcg: Number((relevanceModes.keyword?.ndcg_at_10 ?? 0).toFixed(3)),
      recall: Number((relevanceModes.keyword?.recall_at_10 ?? 0).toFixed(3)),
    },
    {
      mode: 'Vector',
      shortMode: 'Vector',
      ndcg: Number((relevanceModes.vector?.ndcg_at_10 ?? 0).toFixed(3)),
      recall: Number((relevanceModes.vector?.recall_at_10 ?? 0).toFixed(3)),
    },
    {
      mode: 'Hybrid',
      shortMode: 'Hybrid',
      ndcg: Number((relevanceModes.hybrid?.ndcg_at_10 ?? 0).toFixed(3)),
      recall: Number((relevanceModes.hybrid?.recall_at_10 ?? 0).toFixed(3)),
    },
    {
      mode: 'Hybrid + filters',
      shortMode: 'Hybrid + filters',
      ndcg: Number((relevanceModes.hybrid_filtered?.ndcg_at_10 ?? 0).toFixed(3)),
      recall: Number((relevanceModes.hybrid_filtered?.recall_at_10 ?? 0).toFixed(3)),
    },
  ];

  // Chart 3 Data: Extraction accuracy by field
  const extractionChartData = [
    {
      field: 'City',
      accuracyPct: (extractionMetrics.accuracy_city ?? 0) * 100,
    },
    {
      field: 'Remote',
      accuracyPct: (extractionMetrics.accuracy_is_remote ?? 0) * 100,
    },
    {
      field: 'Employment Type',
      accuracyPct: (extractionMetrics.accuracy_employment_type ?? 0) * 100,
    },
    {
      field: 'Grad Year Min',
      accuracyPct: (extractionMetrics.accuracy_grad_year_min ?? 0) * 100,
    },
    {
      field: 'Grad Year Max',
      accuracyPct: (extractionMetrics.accuracy_grad_year_max ?? 0) * 100,
    },
    {
      field: 'Overall',
      accuracyPct: (extractionMetrics.overall_accuracy ?? 0) * 100,
    },
  ];

  return (
    <main className="max-w-7xl mx-auto px-4 py-8 space-y-8 font-sans">
      {/* Header */}
      <header className="space-y-2">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <h1
            data-testid="evals-heading"
            className="text-2xl font-bold tracking-tight text-ink"
          >
            Evaluations
          </h1>
          <span className="text-xs font-mono text-muted uppercase tracking-wider">
            Phase 10 • Empirical Benchmarks
          </span>
        </div>
        <p className="text-xs text-muted max-w-3xl leading-relaxed">
          Audit-grade evaluation benchmarks with independent ground-truth verification. Tests prove
          hard constraints (location, remote) are strictly enforced in code, unlike unconstrained
          embedding retrieval.
        </p>
      </header>

      {/* Ground-Truth Rule in One Line */}
      <div
        data-testid="ground-truth-rule"
        className="border border-rule rounded-[4px] bg-surface p-3 font-mono text-xs text-muted flex flex-col sm:flex-row sm:items-center gap-2"
      >
        <span className="font-bold text-ink uppercase tracking-wider shrink-0">
          Ground-Truth Rule:
        </span>
        <span className="text-ink/80 truncate">
          Hand labels → deterministic location parser (parse_location_raw) → unverifiable (excluded
          from violation denominators); strictly independent of LLM job_facts.
        </span>
      </div>

      {/* Methodology and limitations disclosure */}
      <section aria-label="Methodology and limitations disclosure">
        <details
          data-testid="methodology-disclosure"
          className="border border-rule rounded-[4px] bg-surface p-4 group"
        >
          <summary
            data-testid="methodology-toggle"
            className="cursor-pointer font-mono text-xs uppercase font-bold tracking-wider text-ink flex items-center justify-between select-none"
          >
            <div className="flex items-center gap-2">
              <span className="w-2 h-2 rounded-full bg-accent inline-block" />
              <span>Methodology and limitations</span>
            </div>
            <span className="text-muted text-xs font-sans font-normal hover:text-ink">
              Audit disclosure &amp; protocol ▾
            </span>
          </summary>
          <div
            data-testid="methodology-content"
            className="mt-4 pt-4 border-t border-rule font-sans text-xs text-ink leading-relaxed whitespace-pre-wrap max-h-[500px] overflow-y-auto"
          >
            {methodology || 'Loading methodology disclosure...'}
          </div>
        </details>
      </section>

      {/* Per-Suite Run Selector Bar */}
      <section
        aria-label="Per-suite Run Selector"
        data-testid="run-selectors-bar"
        className="border border-rule rounded-[4px] bg-surface p-4 space-y-3 font-mono text-xs"
      >
        <div className="flex items-center justify-between">
          <span className="font-bold text-ink uppercase tracking-wider text-[11px]">
            Per-Suite Run Selector (Latest by default)
          </span>
          <span className="text-muted text-[10px]">
            Switching a run refreshes metrics, charts &amp; dataset snapshots
          </span>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 pt-2 border-t border-rule/50">
          {/* Constraint Flip Selector */}
          <div className="space-y-1">
            <label
              htmlFor="run-select-constraint_flip"
              className="text-[10px] text-muted uppercase font-semibold block"
            >
              Constraint Flip
            </label>
            <select
              id="run-select-constraint_flip"
              data-testid="run-select-constraint_flip"
              value={selectedRunIds.constraint_flip || ''}
              onChange={(e) => handleRunSelect('constraint_flip', Number(e.target.value))}
              className="w-full px-2 py-1 text-xs border border-rule rounded-[2px] bg-bg text-ink focus:outline-none focus:ring-1 focus:ring-accent"
              aria-label="Select Constraint Flip Run"
            >
              {runsBySuite.constraint_flip.map((r) => (
                <option key={r.id} value={r.id}>
                  Run #{r.id} ({formatDate(r.created_at)}) - {r.git_sha.slice(0, 7)}
                </option>
              ))}
            </select>
          </div>

          {/* Extraction Selector */}
          <div className="space-y-1">
            <label
              htmlFor="run-select-extraction"
              className="text-[10px] text-muted uppercase font-semibold block"
            >
              Extraction
            </label>
            <select
              id="run-select-extraction"
              data-testid="run-select-extraction"
              value={selectedRunIds.extraction || ''}
              onChange={(e) => handleRunSelect('extraction', Number(e.target.value))}
              className="w-full px-2 py-1 text-xs border border-rule rounded-[2px] bg-bg text-ink focus:outline-none focus:ring-1 focus:ring-accent"
              aria-label="Select Extraction Run"
            >
              {runsBySuite.extraction.map((r) => (
                <option key={r.id} value={r.id}>
                  Run #{r.id} ({formatDate(r.created_at)}) - {r.git_sha.slice(0, 7)}
                </option>
              ))}
            </select>
          </div>

          {/* Relevance Selector */}
          <div className="space-y-1">
            <label
              htmlFor="run-select-relevance"
              className="text-[10px] text-muted uppercase font-semibold block"
            >
              Relevance Ranking
            </label>
            <select
              id="run-select-relevance"
              data-testid="run-select-relevance"
              value={selectedRunIds.relevance || ''}
              onChange={(e) => handleRunSelect('relevance', Number(e.target.value))}
              className="w-full px-2 py-1 text-xs border border-rule rounded-[2px] bg-bg text-ink focus:outline-none focus:ring-1 focus:ring-accent"
              aria-label="Select Relevance Run"
            >
              {runsBySuite.relevance.map((r) => (
                <option key={r.id} value={r.id}>
                  Run #{r.id} ({formatDate(r.created_at)}) - {r.git_sha.slice(0, 7)}
                </option>
              ))}
            </select>
          </div>

          {/* Fit Selector */}
          <div className="space-y-1">
            <label
              htmlFor="run-select-fit"
              className="text-[10px] text-muted uppercase font-semibold block"
            >
              Fit Check Suite
            </label>
            <select
              id="run-select-fit"
              data-testid="run-select-fit"
              value={selectedRunIds.fit || ''}
              onChange={(e) => handleRunSelect('fit', Number(e.target.value))}
              className="w-full px-2 py-1 text-xs border border-rule rounded-[2px] bg-bg text-ink focus:outline-none focus:ring-1 focus:ring-accent"
              aria-label="Select Fit Check Run"
            >
              {runsBySuite.fit.map((r) => (
                <option key={r.id} value={r.id}>
                  Run #{r.id} ({formatDate(r.created_at)}) - {r.git_sha.slice(0, 7)}
                </option>
              ))}
            </select>
          </div>
        </div>
      </section>

      {/* Error & Loading States */}
      <div className="border border-rule rounded-[4px] bg-surface p-3 text-xs font-sans text-muted leading-relaxed">
        <strong className="font-mono uppercase text-[11px] text-ink mr-1.5">
          What this page proves:
        </strong>
        Automated benchmark suites verifying that SQL-filtered hybrid search eliminates wrong-city
        recommendations (unlike pure vector search), that extracted job facts match independent
        labels, and that every fit-check quote is verified in code.
      </div>

      {error && (
        <ErrorBanner
          message={error.message}
          onRetry={loadData}
          data-testid="error-banner"
        />
      )}

      {loading && (
        <Skeleton
          message="Loading evaluation runs and benchmark metrics..."
          data-testid="skeleton"
        />
      )}

      {!loading && (
        <>
          {/* Headline Stat Blocks (Mono, with n and run date) */}
          <section
            aria-label="Headline Evaluation Metrics"
            className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4"
          >
            {/* Stat Block 1 */}
            <article
              data-testid="stat-wrong-city"
              className="border border-rule rounded-[4px] bg-surface p-4 flex flex-col justify-between gap-3 font-mono"
            >
              <div className="space-y-1">
                <span className="text-[11px] uppercase tracking-wider text-muted font-semibold block">
                  Wrong-City Retrieval @ 10
                </span>
                <div className="text-xl font-bold text-ink tabular-nums">
                  {(vectorViol * 100).toFixed(1)}% vs {(filteredViol * 100).toFixed(1)}%
                </div>
                <span className="text-[11px] text-muted block font-sans">
                  vector-only vs hybrid + filters
                </span>
              </div>
              <div className="pt-2 border-t border-rule/50 text-[10px] text-muted space-y-0.5">
                <div>
                  n = <strong className="text-ink">{nConstraintJobs}</strong> (verified:{' '}
                  <strong className="text-ink">{nConstraintVerified}</strong>)
                </div>
                <div>
                  Date:{' '}
                  <span className="text-ink">
                    {formatDate(selectedConstraintRun?.created_at)}
                  </span>
                </div>
                <div className="text-bad/80 font-semibold">
                  Judged vs independent ground truth
                </div>
              </div>
            </article>

            {/* Stat Block 2 */}
            <article
              data-testid="stat-city-accuracy"
              className="border border-rule rounded-[4px] bg-surface p-4 flex flex-col justify-between gap-3 font-mono"
            >
              <div className="space-y-1">
                <span className="text-[11px] uppercase tracking-wider text-muted font-semibold block">
                  City Extraction Accuracy
                </span>
                <div className="text-xl font-bold text-ok tabular-nums">
                  {(cityAccuracy * 100).toFixed(1)}%
                </div>
                <span className="text-[11px] text-muted block font-sans">
                  LLM facts vs verified hand labels
                </span>
              </div>
              <div className="pt-2 border-t border-rule/50 text-[10px] text-muted space-y-0.5">
                <div>
                  n = <strong className="text-ink">{nExtractionLabeled}</strong> labeled jobs
                </div>
                <div>
                  Date:{' '}
                  <span className="text-ink">
                    {formatDate(selectedExtractionRun?.created_at)}
                  </span>
                </div>
                <div className="text-ok/80 font-semibold">Exact string normalization</div>
              </div>
            </article>

            {/* Stat Block 3 */}
            <article
              data-testid="stat-judge-kappa"
              className="border border-rule rounded-[4px] bg-surface p-4 flex flex-col justify-between gap-3 font-mono"
            >
              <div className="space-y-1">
                <span className="text-[11px] uppercase tracking-wider text-muted font-semibold block">
                  Judge-Human Agreement
                </span>
                <div className="text-xl font-bold text-ink tabular-nums">
                  κ = {judgeKappa.toFixed(3)}
                </div>
                <span className="text-[11px] text-muted block font-sans">
                  Cohen&apos;s kappa (blind human sample)
                </span>
              </div>
              <div className="pt-2 border-t border-rule/50 text-[10px] text-muted space-y-0.5">
                <div>
                  n = <strong className="text-ink">{nRelevancePairs}</strong> pairs
                </div>
                <div>
                  Date:{' '}
                  <span className="text-ink">
                    {formatDate(selectedRelevanceRun?.created_at)}
                  </span>
                </div>
                <div className="text-accent/90 font-semibold">Blind calibration sample</div>
              </div>
            </article>

            {/* Stat Block 4 */}
            <article
              data-testid="stat-evidence-valid"
              className="border border-rule rounded-[4px] bg-surface p-4 flex flex-col justify-between gap-3 font-mono"
            >
              <div className="space-y-1">
                <span className="text-[11px] uppercase tracking-wider text-muted font-semibold block">
                  Fit Evidence-Valid Rate
                </span>
                <div className="text-xl font-bold text-ok tabular-nums">
                  {(evidenceValidRate * 100).toFixed(1)}%
                </div>
                <span className="text-[11px] text-muted block font-sans">
                  Quotes verified in code substring
                </span>
              </div>
              <div className="pt-2 border-t border-rule/50 text-[10px] text-muted space-y-0.5">
                <div>
                  n = <strong className="text-ink">{nFitCases}</strong> test cases
                </div>
                <div>
                  Date:{' '}
                  <span className="text-ink">{formatDate(selectedFitRun?.created_at)}</span>
                </div>
                <div className="text-ok/80 font-semibold">0 unverifiable claims allowed</div>
              </div>
            </article>
          </section>

          {/* Section 1: Constraint Flip & Violation Rates */}
          <section
            data-testid="section-violation-chart"
            aria-labelledby="chart-violation-title"
            className="border border-rule rounded-[4px] bg-surface p-6 space-y-4"
          >
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
              <div>
                <h2
                  id="chart-violation-title"
                  data-testid="chart-violation-title"
                  className="font-mono text-xs uppercase tracking-wider font-bold text-ink"
                >
                  Violation@10 by Retrieval Mode
                </h2>
                <p className="text-xs text-muted font-sans mt-0.5">
                  Proportion of top-10 retrieved jobs violating the target city when flipped
                  (unconstrained vs filtered).
                </p>
              </div>
            </div>

            {/* Run details & snapshot */}
            <RunDetailsBlock suite="constraint_flip" run={selectedConstraintRun} />

            {/* Chart */}
            <div role="img" className="h-64 w-full" aria-label="Violation@10 by mode bar chart">
              <ResponsiveContainer width="100%" height={250}>
                <BarChart
                  data={violationChartData}
                  margin={{ top: 20, right: 20, left: -10, bottom: 20 }}
                >
                  <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#E2E0DA" />
                  <XAxis
                    dataKey="shortMode"
                    tick={{ fill: '#6B6B6B', fontSize: 11, fontFamily: 'monospace' }}
                    stroke="#6B6B6B"
                  />
                  <YAxis
                    domain={[0, 100]}
                    unit="%"
                    tick={{ fill: '#6B6B6B', fontSize: 11, fontFamily: 'monospace' }}
                    stroke="#6B6B6B"
                  />
                  <Tooltip
                    formatter={(val: number) => [`${val.toFixed(1)}%`, 'Violation@10']}
                    contentStyle={{
                      backgroundColor: '#FFFFFF',
                      borderColor: '#E2E0DA',
                      fontFamily: 'monospace',
                      fontSize: 12,
                    }}
                  />
                  <Bar dataKey="violationPct" fill="#B42318" radius={[2, 2, 0, 0]}>
                    <LabelList
                      dataKey="violationPct"
                      position="top"
                      formatter={(val: number) => `${val.toFixed(1)}%`}
                      style={{ fontSize: 11, fontFamily: 'monospace', fill: '#141414' }}
                    />
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>

            {/* Table with exact numbers and n */}
            <div className="overflow-x-auto pt-2 border-t border-rule/50">
              <table
                data-testid="table-violation-modes"
                className="w-full text-left text-xs font-mono"
              >
                <thead>
                  <tr className="border-b border-rule text-muted uppercase text-[10px]">
                    <th className="py-2 pr-4 font-semibold">Mode</th>
                    <th className="py-2 px-4 font-semibold">Flip Viol@10</th>
                    <th className="py-2 px-4 font-semibold">Match Viol@10</th>
                    <th className="py-2 px-4 font-semibold">Source in Top 10 (Match)</th>
                    <th className="py-2 pl-4 font-semibold">Evaluated (n)</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-rule/40 text-ink">
                  {violationChartData.map((row) => {
                    const raw =
                      constraintModes[
                        row.mode === 'PostgreSQL full-text search'
                          ? 'keyword'
                          : row.mode.toLowerCase().replace(/ \+ /g, '_').replace(/ /g, '_')
                      ] || {};
                    return (
                      <tr key={row.mode} className="hover:bg-bg/40">
                        <td className="py-2 pr-4 font-bold">{row.mode}</td>
                        <td className="py-2 px-4 tabular-nums">
                          {row.violationPct.toFixed(1)}%
                        </td>
                        <td className="py-2 px-4 tabular-nums">
                          {((raw.violation_at_10_match ?? 0) * 100).toFixed(1)}%
                        </td>
                        <td className="py-2 px-4 tabular-nums">
                          {((raw.source_job_in_top10_match_rate ?? 0) * 100).toFixed(1)}%
                        </td>
                        <td className="py-2 pl-4 tabular-nums text-muted">
                          {nConstraintJobs} (verified: {nConstraintVerified})
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>

          {/* Section 2: Relevance & Ranking Quality */}
          <section
            data-testid="section-relevance-chart"
            aria-labelledby="chart-relevance-title"
            className="border border-rule rounded-[4px] bg-surface p-6 space-y-4"
          >
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
              <div>
                <h2
                  id="chart-relevance-title"
                  data-testid="chart-relevance-title"
                  className="font-mono text-xs uppercase tracking-wider font-bold text-ink"
                >
                  nDCG@10 and Recall@10 by Retrieval Mode
                </h2>
                <p className="text-xs text-muted font-sans mt-0.5">
                  Graded ranking quality (nDCG@10) and relevant item coverage (Recall@10) across
                  pooled top-10 candidate queries.
                </p>
              </div>
            </div>

            {/* Run details & snapshot */}
            <RunDetailsBlock suite="relevance" run={selectedRelevanceRun} />

            {/* Chart */}
            <div
              role="img"
              className="h-64 w-full"
              aria-label="nDCG@10 and recall@10 by mode grouped bar chart"
            >
              <ResponsiveContainer width="100%" height={250}>
                <BarChart
                  data={relevanceChartData}
                  margin={{ top: 20, right: 20, left: -10, bottom: 20 }}
                >
                  <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#E2E0DA" />
                  <XAxis
                    dataKey="shortMode"
                    tick={{ fill: '#6B6B6B', fontSize: 11, fontFamily: 'monospace' }}
                    stroke="#6B6B6B"
                  />
                  <YAxis
                    domain={[0, 1]}
                    tick={{ fill: '#6B6B6B', fontSize: 11, fontFamily: 'monospace' }}
                    stroke="#6B6B6B"
                  />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#FFFFFF',
                      borderColor: '#E2E0DA',
                      fontFamily: 'monospace',
                      fontSize: 12,
                    }}
                  />
                  <Legend
                    wrapperStyle={{
                      fontFamily: 'monospace',
                      fontSize: 11,
                      paddingTop: 10,
                    }}
                  />
                  <Bar dataKey="ndcg" name="nDCG@10" fill="#1F5EFF" radius={[2, 2, 0, 0]}>
                    <LabelList
                      dataKey="ndcg"
                      position="top"
                      formatter={(val: number) => val.toFixed(3)}
                      style={{ fontSize: 11, fontFamily: 'monospace', fill: '#141414' }}
                    />
                  </Bar>
                  <Bar dataKey="recall" name="Recall@10" fill="#1E7A46" radius={[2, 2, 0, 0]}>
                    <LabelList
                      dataKey="recall"
                      position="top"
                      formatter={(val: number) => val.toFixed(3)}
                      style={{ fontSize: 11, fontFamily: 'monospace', fill: '#141414' }}
                    />
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>

            {/* Table with exact numbers and n */}
            <div className="overflow-x-auto pt-2 border-t border-rule/50">
              <table
                data-testid="table-relevance-modes"
                className="w-full text-left text-xs font-mono"
              >
                <thead>
                  <tr className="border-b border-rule text-muted uppercase text-[10px]">
                    <th className="py-2 pr-4 font-semibold">Mode</th>
                    <th className="py-2 px-4 font-semibold">nDCG@10</th>
                    <th className="py-2 px-4 font-semibold">Recall@10</th>
                    <th className="py-2 px-4 font-semibold">MRR</th>
                    <th className="py-2 pl-4 font-semibold">Queries (n)</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-rule/40 text-ink">
                  {relevanceChartData.map((row) => {
                    const raw =
                      relevanceModes[
                        row.mode === 'PostgreSQL full-text search'
                          ? 'keyword'
                          : row.mode.toLowerCase().replace(/ \+ /g, '_').replace(/ /g, '_')
                      ] || {};
                    return (
                      <tr key={row.mode} className="hover:bg-bg/40">
                        <td className="py-2 pr-4 font-bold">{row.mode}</td>
                        <td className="py-2 px-4 tabular-nums">
                          {(raw.ndcg_at_10 ?? 0).toFixed(4)}
                        </td>
                        <td className="py-2 px-4 tabular-nums">
                          {(raw.recall_at_10 ?? 0).toFixed(4)}
                        </td>
                        <td className="py-2 px-4 tabular-nums">{(raw.mrr ?? 0).toFixed(4)}</td>
                        <td className="py-2 pl-4 tabular-nums text-muted">
                          {relevanceMetrics.n_queries ?? 0}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>

          {/* Section 3: Extraction Accuracy by Field */}
          <section
            data-testid="section-extraction-chart"
            aria-labelledby="chart-extraction-title"
            className="border border-rule rounded-[4px] bg-surface p-6 space-y-4"
          >
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
              <div>
                <h2
                  id="chart-extraction-title"
                  data-testid="chart-extraction-title"
                  className="font-mono text-xs uppercase tracking-wider font-bold text-ink"
                >
                  Extraction Accuracy by Field
                </h2>
                <p className="text-xs text-muted font-sans mt-0.5">
                  LLM field extraction accuracy evaluated against committed human ground-truth
                  labels.
                </p>
              </div>
            </div>

            {/* Run details & snapshot */}
            <RunDetailsBlock suite="extraction" run={selectedExtractionRun} />

            {/* Chart */}
            <div role="img" className="h-64 w-full" aria-label="Extraction accuracy by field bar chart">
              <ResponsiveContainer width="100%" height={250}>
                <BarChart
                  data={extractionChartData}
                  margin={{ top: 20, right: 20, left: -10, bottom: 20 }}
                >
                  <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#E2E0DA" />
                  <XAxis
                    dataKey="field"
                    tick={{ fill: '#6B6B6B', fontSize: 11, fontFamily: 'monospace' }}
                    stroke="#6B6B6B"
                  />
                  <YAxis
                    domain={[0, 100]}
                    unit="%"
                    tick={{ fill: '#6B6B6B', fontSize: 11, fontFamily: 'monospace' }}
                    stroke="#6B6B6B"
                  />
                  <Tooltip
                    formatter={(val: number) => [`${val.toFixed(1)}%`, 'Accuracy']}
                    contentStyle={{
                      backgroundColor: '#FFFFFF',
                      borderColor: '#E2E0DA',
                      fontFamily: 'monospace',
                      fontSize: 12,
                    }}
                  />
                  <Bar dataKey="accuracyPct" fill="#1E7A46" radius={[2, 2, 0, 0]}>
                    <LabelList
                      dataKey="accuracyPct"
                      position="top"
                      formatter={(val: number) => `${val.toFixed(1)}%`}
                      style={{ fontSize: 11, fontFamily: 'monospace', fill: '#141414' }}
                    />
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>

            {/* Table with exact numbers and n */}
            <div className="overflow-x-auto pt-2 border-t border-rule/50">
              <table
                data-testid="table-extraction-fields"
                className="w-full text-left text-xs font-mono"
              >
                <thead>
                  <tr className="border-b border-rule text-muted uppercase text-[10px]">
                    <th className="py-2 pr-4 font-semibold">Field</th>
                    <th className="py-2 px-4 font-semibold">Accuracy</th>
                    <th className="py-2 px-4 font-semibold">Coverage</th>
                    <th className="py-2 pl-4 font-semibold">Sample Size (n)</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-rule/40 text-ink">
                  {extractionChartData.map((row) => {
                    const covMap = extractionMetrics.coverage || {};
                    const keyMap: Record<string, string> = {
                      City: 'city_coverage',
                      Remote: 'is_remote_coverage',
                      'Employment Type': 'employment_type_coverage',
                      'Grad Year Min': 'grad_year_min_coverage',
                      'Grad Year Max': 'grad_year_max_coverage',
                      Overall: '',
                    };
                    const covKey = keyMap[row.field];
                    const covVal = covKey ? covMap[covKey] : null;

                    return (
                      <tr key={row.field} className="hover:bg-bg/40">
                        <td className="py-2 pr-4 font-bold">{row.field}</td>
                        <td className="py-2 px-4 tabular-nums">
                          {row.accuracyPct.toFixed(1)}%
                        </td>
                        <td className="py-2 px-4 tabular-nums text-muted">
                          {covVal !== null && covVal !== undefined
                            ? `${(covVal * 100).toFixed(1)}%`
                            : '—'}
                        </td>
                        <td className="py-2 pl-4 tabular-nums text-muted">
                          {nExtractionLabeled}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>

          {/* Section 4: Fit Check Suite Run Details */}
          <section
            data-testid="section-fit-run"
            aria-label="Fit Check Suite"
            className="border border-rule rounded-[4px] bg-surface p-6 space-y-4"
          >
            <div>
              <h2 className="font-mono text-xs uppercase tracking-wider font-bold text-ink">
                Fit Check Suite Verification
              </h2>
              <p className="text-xs text-muted font-sans mt-0.5">
                Evaluation of end-to-end fit checking, prompt injection resistance, and verbatim
                quote verification.
              </p>
            </div>

            <RunDetailsBlock suite="fit" run={selectedFitRun} />

            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs font-mono">
              <div className="p-3 border border-rule/50 rounded-[2px] bg-bg/30">
                <span className="text-[10px] text-muted block uppercase">Cases Evaluated</span>
                <strong className="text-sm text-ink">{fitMetrics.n_cases ?? 0}</strong>
              </div>
              <div className="p-3 border border-rule/50 rounded-[2px] bg-bg/30">
                <span className="text-[10px] text-muted block uppercase">Evidence Valid</span>
                <strong className="text-sm text-ok">
                  {((fitMetrics.evidence_valid_rate ?? 0) * 100).toFixed(1)}%
                </strong>
              </div>
              <div className="p-3 border border-rule/50 rounded-[2px] bg-bg/30">
                <span className="text-[10px] text-muted block uppercase">Dropped Claims</span>
                <strong className="text-sm text-ink">
                  {((fitMetrics.dropped_claim_rate ?? 0) * 100).toFixed(1)}%
                </strong>
              </div>
              <div className="p-3 border border-rule/50 rounded-[2px] bg-bg/30">
                <span className="text-[10px] text-muted block uppercase">Injection Failures</span>
                <strong className="text-sm text-ok">
                  {fitMetrics.injection_eval?.injection_failures ?? 0} /{' '}
                  {fitMetrics.injection_eval?.injection_cases_count ?? 0}
                </strong>
              </div>
            </div>
          </section>
        </>
      )}
    </main>
  );
};
