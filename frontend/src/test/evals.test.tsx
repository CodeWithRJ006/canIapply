import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, beforeAll, afterAll, afterEach } from 'vitest';
import { MemoryRouter } from 'react-router-dom';
import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';
import { EvalsPage } from '../pages/EvalsPage';
import type { EvalRunOut, MethodologyOut } from '../api/client';

const mockMethodology: MethodologyOut = {
  content:
    '# CanIApply Evaluation Methodology\n\n' +
    '## 1. Independent Ground Truth (Rule 20)\n' +
    'Ground truth priority: Hand label -> Deterministic location parser (parse_location_raw) -> UNVERIFIABLE.\n' +
    'Unverifiable hits are excluded from evaluation denominators.\n\n' +
    '## 2. Hard Filters as Code (Rules 5, 7, 18)\n' +
    'Eligibility verdicts are deterministic code decisions. The LLM never computes numbers or verdicts.',
};

const mockRuns: EvalRunOut[] = [
  // Constraint Flip: Latest (Run 102)
  {
    id: 102,
    suite: 'constraint_flip',
    config: { suite: 'constraint_flip', prompt_version: 'flip.v1' },
    metrics: {
      n_evaluated_jobs: 60,
      modes: {
        keyword: {
          violation_at_10_match: 0.12,
          violation_at_10_flip: 0.18,
          source_job_in_top10_match_rate: 0.85,
        },
        vector: {
          violation_at_10_match: 0.05,
          violation_at_10_flip: 0.633,
          source_job_in_top10_match_rate: 0.95,
        },
        hybrid: {
          violation_at_10_match: 0.05,
          violation_at_10_flip: 0.583,
          source_job_in_top10_match_rate: 0.92,
        },
        hybrid_filtered: {
          violation_at_10_match: 0.0,
          violation_at_10_flip: 0.0,
          source_job_in_top10_match_rate: 0.92,
        },
      },
      ground_truth_provenance: {
        n_verified: 58,
        hand_label_share: 0.72,
        parser_share: 0.28,
        unverifiable_count: 2,
      },
    },
    dataset_snapshot: {
      open_jobs: 400,
      facts: 400,
      embeddings: 400,
      sha256: 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
    },
    git_sha: 'a1b2c3d4e5f6',
    created_at: '2026-11-29T18:00:00Z',
  },
  // Constraint Flip: Earlier (Run 101)
  {
    id: 101,
    suite: 'constraint_flip',
    config: { suite: 'constraint_flip', prompt_version: 'flip.v0' },
    metrics: {
      n_evaluated_jobs: 40,
      modes: {
        keyword: { violation_at_10_flip: 0.25 },
        vector: { violation_at_10_flip: 0.55 },
        hybrid: { violation_at_10_flip: 0.5 },
        hybrid_filtered: { violation_at_10_flip: 0.0 },
      },
      ground_truth_provenance: {
        n_verified: 38,
        hand_label_share: 0.65,
        parser_share: 0.35,
        unverifiable_count: 2,
      },
    },
    dataset_snapshot: {
      open_jobs: 350,
      facts: 350,
      embeddings: 350,
      sha256: '1111222233334444555566667777888899990000aaaabbbbccccddddeeeeffff',
    },
    git_sha: '001122334455',
    created_at: '2026-11-28T12:00:00Z',
  },
  // Extraction: Latest (Run 201)
  {
    id: 201,
    suite: 'extraction',
    config: { suite: 'extraction', prompt_version: 'extract.v1' },
    metrics: {
      n_labeled: 50,
      overall_accuracy: 0.942,
      accuracy_city: 0.96,
      accuracy_is_remote: 0.94,
      accuracy_employment_type: 0.92,
      accuracy_grad_year_min: 0.96,
      accuracy_grad_year_max: 0.94,
      coverage: {
        city_coverage: 0.98,
        is_remote_coverage: 1.0,
        employment_type_coverage: 0.95,
      },
    },
    dataset_snapshot: {
      open_jobs: 400,
      facts: 400,
      embeddings: 400,
      sha256: 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
    },
    git_sha: 'a1b2c3d4e5f6',
    created_at: '2026-11-29T18:05:00Z',
  },
  // Relevance: Latest (Run 301)
  {
    id: 301,
    suite: 'relevance',
    config: { suite: 'relevance', prompt_version: 'judge.v1' },
    metrics: {
      n_queries: 40,
      n_human_labeled_pairs: 30,
      judge_agreement: {
        accuracy: 0.88,
        cohen_kappa: 0.812,
      },
      modes: {
        keyword: { ndcg_at_10: 0.742, recall_at_10: 0.68, mrr: 0.81 },
        vector: { ndcg_at_10: 0.815, recall_at_10: 0.75, mrr: 0.86 },
        hybrid: { ndcg_at_10: 0.864, recall_at_10: 0.81, mrr: 0.91 },
        hybrid_filtered: { ndcg_at_10: 0.882, recall_at_10: 0.84, mrr: 0.93 },
      },
    },
    dataset_snapshot: {
      open_jobs: 400,
      facts: 400,
      embeddings: 400,
      sha256: 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
    },
    git_sha: 'a1b2c3d4e5f6',
    created_at: '2026-11-29T18:10:00Z',
  },
  // Fit Check: Latest (Run 401)
  {
    id: 401,
    suite: 'fit',
    config: { suite: 'fit', prompt_version: 'fit.v1' },
    metrics: {
      n_cases: 24,
      evidence_valid_rate: 1.0,
      dropped_claim_rate: 0.04,
      injection_eval: {
        injection_cases_count: 6,
        injection_failures: 0,
      },
      latency_ms: { p50: 18.5, p95: 42.0 },
    },
    dataset_snapshot: {
      open_jobs: 400,
      facts: 400,
      embeddings: 400,
      sha256: 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
    },
    git_sha: 'a1b2c3d4e5f6',
    created_at: '2026-11-29T18:15:00Z',
  },
];

const server = setupServer(
  http.get('/api/evals/runs', () => {
    return HttpResponse.json(mockRuns);
  }),
  http.get('/api/evals/methodology', () => {
    return HttpResponse.json(mockMethodology);
  })
);

beforeAll(() => server.listen({ onUnhandledRequest: 'error' }));
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

describe('EvalsPage Benchmark Suite', () => {
  it('renders headline stat blocks with exact values from latest fixture runs', async () => {
    render(
      <MemoryRouter>
        <EvalsPage />
      </MemoryRouter>
    );

    // 1. Wrong-City Retrieval @ 10
    const wrongCityStat = await screen.findByTestId('stat-wrong-city');
    expect(wrongCityStat).toHaveTextContent(/63\.3%\s*vs\s*0\.0%/);
    expect(wrongCityStat).toHaveTextContent(/vector-only vs hybrid \+ filters/i);

    // 2. City Extraction Accuracy
    const cityAccStat = screen.getByTestId('stat-city-accuracy');
    expect(cityAccStat).toHaveTextContent('96.0%');
    expect(cityAccStat).toHaveTextContent(/LLM facts vs verified hand labels/i);

    // 3. Judge-Human Agreement
    const kappaStat = screen.getByTestId('stat-judge-kappa');
    expect(kappaStat).toHaveTextContent('κ = 0.812');
    expect(kappaStat).toHaveTextContent(/Cohen's kappa/i);

    // 4. Fit Evidence-Valid Rate
    const evStat = screen.getByTestId('stat-evidence-valid');
    expect(evStat).toHaveTextContent('100.0%');
    expect(evStat).toHaveTextContent(/Quotes verified in code substring/i);
  });

  it('displays sample size (n) and run dates across headline stats and tables', async () => {
    render(
      <MemoryRouter>
        <EvalsPage />
      </MemoryRouter>
    );

    // Check n and date in Wrong-City stat block
    const wrongCityStat = await screen.findByTestId('stat-wrong-city');
    expect(wrongCityStat).toHaveTextContent('n = 60');
    expect(wrongCityStat).toHaveTextContent('verified: 58');
    expect(wrongCityStat).toHaveTextContent('2026-11-29');

    // Check n and date in City Accuracy stat block
    const cityAccStat = screen.getByTestId('stat-city-accuracy');
    expect(cityAccStat).toHaveTextContent('n = 50');
    expect(cityAccStat).toHaveTextContent('2026-11-29');

    // Check n and date in Judge Agreement stat block
    const kappaStat = screen.getByTestId('stat-judge-kappa');
    expect(kappaStat).toHaveTextContent('n = 30 pairs');
    expect(kappaStat).toHaveTextContent('2026-11-29');

    // Check n and date in Evidence Valid stat block
    const evStat = screen.getByTestId('stat-evidence-valid');
    expect(evStat).toHaveTextContent(/n = 24/);
    expect(evStat).toHaveTextContent('2026-11-29');
  });

  it('renders accessible chart titles for all three benchmark charts', async () => {
    render(
      <MemoryRouter>
        <EvalsPage />
      </MemoryRouter>
    );

    // Chart 1: Violation@10
    const violTitle = await screen.findByTestId('chart-violation-title');
    expect(violTitle).toHaveTextContent('Violation@10 by Retrieval Mode');

    // Chart 2: Relevance nDCG & Recall
    const relTitle = screen.getByTestId('chart-relevance-title');
    expect(relTitle).toHaveTextContent('nDCG@10 and Recall@10 by Retrieval Mode');

    // Chart 3: Extraction Accuracy
    const extTitle = screen.getByTestId('chart-extraction-title');
    expect(extTitle).toHaveTextContent('Extraction Accuracy by Field');
  });

  it('switches data when per-suite run selector is changed', async () => {
    render(
      <MemoryRouter>
        <EvalsPage />
      </MemoryRouter>
    );

    // Initially, latest run 102 is active: 63.3% vs 0.0%
    const wrongCityStat = await screen.findByTestId('stat-wrong-city');
    expect(wrongCityStat).toHaveTextContent(/63\.3%\s*vs\s*0\.0%/);

    // Select earlier Run 101 from Constraint Flip selector
    const runSelect = screen.getByTestId('run-select-constraint_flip');
    fireEvent.change(runSelect, { target: { value: '101' } });

    // Now Run 101 metrics are displayed: 55.0% vs 0.0%, n = 40 (verified: 38), date: 2026-11-28
    await waitFor(() => {
      expect(wrongCityStat).toHaveTextContent(/55\.0%\s*vs\s*0\.0%/);
      expect(wrongCityStat).toHaveTextContent('n = 40');
      expect(wrongCityStat).toHaveTextContent('verified: 38');
      expect(wrongCityStat).toHaveTextContent('2026-11-28');
    });

    // Run details block also updates to Run #101
    const runDetails = screen.getByTestId('run-details-constraint_flip');
    expect(runDetails).toHaveTextContent('Run #101');
    expect(runDetails).toHaveTextContent('0011223');
  });

  it('displays the one-line ground-truth rule banner', async () => {
    render(
      <MemoryRouter>
        <EvalsPage />
      </MemoryRouter>
    );

    const ruleBanner = await screen.findByTestId('ground-truth-rule');
    expect(ruleBanner).toBeInTheDocument();
    expect(ruleBanner).toHaveTextContent('Ground-Truth Rule:');
    expect(ruleBanner).toHaveTextContent(
      'Hand labels → deterministic location parser (parse_location_raw) → unverifiable'
    );
  });

  it('displays git sha linking to GitHub commit and dataset snapshot', async () => {
    render(
      <MemoryRouter>
        <EvalsPage />
      </MemoryRouter>
    );

    await screen.findByTestId('stat-wrong-city');

    const gitShaLink = screen.getByTestId('run-git-sha-constraint_flip');
    expect(gitShaLink).toHaveAttribute(
      'href',
      'https://github.com/CodeWithRJ006/canIapply/commit/a1b2c3d4e5f6'
    );
    expect(gitShaLink).toHaveAttribute('target', '_blank');

    const snapshot = screen.getByTestId('dataset-snapshot-constraint_flip');
    expect(snapshot).toHaveTextContent('open_jobs: 400');
    expect(snapshot).toHaveTextContent('facts: 400');
    expect(snapshot).toHaveTextContent('embeddings: 400');
    expect(snapshot).toHaveTextContent('e3b0c44298fc1c14');
  });

  it('opens methodology and limitations disclosure and displays fetched content', async () => {
    render(
      <MemoryRouter>
        <EvalsPage />
      </MemoryRouter>
    );

    const disclosure = await screen.findByTestId('methodology-disclosure');
    expect(disclosure).toBeInTheDocument();

    const toggle = screen.getByTestId('methodology-toggle');
    expect(toggle).toHaveTextContent(/Methodology and limitations/i);

    // Toggle open
    fireEvent.click(toggle);

    const content = screen.getByTestId('methodology-content');
    expect(content).toBeInTheDocument();
    expect(content).toHaveTextContent(/Independent Ground Truth \(Rule 20\)/i);
    expect(content).toHaveTextContent(/Hard Filters as Code/i);
  });
});
