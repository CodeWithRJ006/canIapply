import React, { useState, useEffect, useCallback, useMemo, useRef } from 'react';
import { Button } from '../components/Button';
import { TextArea } from '../components/TextArea';
import { VerdictStamp } from '../components/VerdictStamp';
import { RequirementTable } from '../components/RequirementTable';
import { SourcePane } from '../components/SourcePane';
import { SkillEvidence } from '../components/SkillEvidence';
import { DataTable } from '../components/DataTable';
import { Skeleton } from '../components/Skeleton';
import { ErrorBanner } from '../components/ErrorBanner';
import { NotStatedTag } from '../components/NotStatedTag';
import {
  extractResumeFromFile,
  fetchSamples,
  submitFitCheck,
  type FitCheckResponse,
  type ApiError,
} from '../api/client';
import { useResume } from '../context/ResumeContext';
import type { ColumnDef } from '@tanstack/react-table';

const DEMO_POSTINGS: Array<{ id: string; label: string; text: string }> = [
  {
    id: 'bengaluru-backend',
    label: 'Demo: Senior Backend (Bengaluru)',
    text: `Role: Senior Backend Engineer
Company: TechFlow Systems
Location: Bengaluru, India (Hybrid)
Employment Type: Full-Time

Requirements:
- Bachelor of Science or Technology in Computer Science or related field required.
- Minimum 4+ years of professional backend development experience.
- Strong proficiency in Python, PostgreSQL, and RESTful API architecture.
- Must be located in Bengaluru, India or willing to relocate.
- Preferred: Experience with Redis, Docker, and Kubernetes deployment workflows.`,
  },
  {
    id: 'pune-frontend',
    label: 'Demo: Frontend Engineer (Pune)',
    text: `Role: Senior Frontend Engineer
Company: Apex Systems
Location: Pune, India (On-site)
Employment Type: Full-Time

Requirements:
- Must be based on-site in Pune, India.
- Bachelor of Technology or Science in Computer Science required.
- 3+ years of experience with TypeScript and React.
- Preferred: Experience with Docker and CI/CD pipelines.`,
  },
  {
    id: 'grad-2026',
    label: 'Demo: New Grad 2026 (Bengaluru)',
    text: `Role: Software Engineer - New Grad
Company: CloudScale
Location: Bengaluru, India
Employment Type: Full-Time

Requirements:
- Must be a 2026 graduate (2026 grad batch).
- Bachelor of Technology in Computer Science or related field required.
- Strong foundation in Python and SQL.
- Preferred: Familiarity with Docker and Linux.`,
  },
  {
    id: 'remote-cloud',
    label: 'Demo: Staff Cloud Architect (Remote)',
    text: `Role: Staff Cloud Architect
Company: DataCore
Location: Remote
Employment Type: Full-Time

Requirements:
- 100% Remote position open across India.
- Bachelor of Technology or Science in Computer Science required.
- Deep expertise with Python, Docker, Kubernetes, and AWS.
- Preferred: Experience with PostgreSQL and Redis.`,
  },
];

export const HomePage: React.FC = () => {
  const { postingText, setPostingText, resumeText, setResumeText } = useResume();
  const [isLoading, setIsLoading] = useState(false);
  const [elapsedSeconds, setElapsedSeconds] = useState(0);
  const [error, setError] = useState<{ message: string; status?: number } | null>(null);
  const [result, setResult] = useState<FitCheckResponse | null>(null);
  const [activeQuote, setActiveQuote] = useState<string | null>(null);
  const [isPostingSampleLoading, setIsPostingSampleLoading] = useState(false);
  const [isResumeSampleLoading, setIsResumeSampleLoading] = useState(false);
  const [isResumeUploading, setIsResumeUploading] = useState(false);
  const [uploadedFilename, setUploadedFilename] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const handleResumeFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setIsResumeUploading(true);
    setError(null);
    try {
      const res = await extractResumeFromFile(file);
      setResumeText(res.text);
      setUploadedFilename(res.filename);
    } catch (err) {
      const apiErr = err as ApiError;
      const detail =
        (apiErr?.data as { detail?: string; error?: { message?: string } })?.detail ||
        (apiErr?.data as { error?: { message?: string } })?.error?.message ||
        'Failed to extract text from uploaded resume.';
      setError({ message: detail, status: apiErr?.status });
    } finally {
      setIsResumeUploading(false);
      if (fileInputRef.current) fileInputRef.current.value = '';
    }
  };

  // Validation rules
  const postingValid = postingText.trim().length >= 200 && postingText.length <= 30000;
  const resumeValid = resumeText.trim().length >= 200 && resumeText.length <= 50000;
  const canSubmit = postingValid && resumeValid && !isLoading;

  // Timer for pending state
  useEffect(() => {
    let interval: ReturnType<typeof setInterval> | undefined;
    if (isLoading) {
      setElapsedSeconds(0);
      const start = Date.now();
      interval = setInterval(() => {
        setElapsedSeconds(Math.floor((Date.now() - start) / 1000));
      }, 1000);
    }
    return () => {
      if (interval) clearInterval(interval);
    };
  }, [isLoading]);

  // Load samples from /api/samples
  const handleLoadSamplePosting = async () => {
    try {
      setIsPostingSampleLoading(true);
      const samples = await fetchSamples();
      setPostingText(samples.posting || samples.sample_posting || '');
    } catch (err) {
      const apiErr = err as ApiError;
      setError({ message: 'Failed to load sample posting.', status: apiErr?.status });
    } finally {
      setIsPostingSampleLoading(false);
    }
  };

  const handleLoadSampleResume = async () => {
    try {
      setIsResumeSampleLoading(true);
      const samples = await fetchSamples();
      setResumeText(samples.resume || samples.sample_resume || '');
    } catch (err) {
      const apiErr = err as ApiError;
      setError({ message: 'Failed to load sample resume.', status: apiErr?.status });
    } finally {
      setIsResumeSampleLoading(false);
    }
  };

  // Submit Fit Check
  const handleSubmit = useCallback(async () => {
    if (!postingValid || !resumeValid || isLoading) return;

    setIsLoading(true);
    setError(null);

    try {
      const data = await submitFitCheck({
        posting_text: postingText,
        resume_text: resumeText,
      });
      setResult(data);
    } catch (err) {
      const apiErr = err as ApiError;
      let detailMsg = apiErr?.message || 'Failed to complete fit check evaluation.';
      if (apiErr?.data && typeof apiErr.data === 'object') {
        const d = apiErr.data as Record<string, unknown>;
        if (d.error && typeof d.error === 'object' && 'message' in (d.error as Record<string, unknown>)) {
          detailMsg = String((d.error as Record<string, unknown>).message);
        } else if ('detail' in d) {
          detailMsg = String(d.detail);
        }
      } else if (typeof apiErr?.data === 'string' && apiErr.data) {
        detailMsg = apiErr.data;
      }
      setError({
        message: detailMsg,
        status: apiErr?.status,
      });
    } finally {
      setIsLoading(false);
    }
  }, [postingText, resumeText, postingValid, resumeValid, isLoading]);

  // Ctrl/Cmd + Enter keyboard submit
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') {
        if (canSubmit) {
          e.preventDefault();
          handleSubmit();
        }
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [canSubmit, handleSubmit]);

  // TanStack table columns for similar open jobs
  const similarColumns = useMemo<ColumnDef<Record<string, unknown>, unknown>[]>(
    () => [
      {
        accessorKey: 'title',
        header: 'Job Title',
        cell: ({ row }) => (
          <span className="font-medium text-ink">
            {String(row.original.title || `Job #${row.original.job_id}`)}
          </span>
        ),
      },
      {
        accessorKey: 'company',
        header: 'Company',
        cell: ({ row }) => <span>{String(row.original.company || '—')}</span>,
      },
      {
        accessorKey: 'location',
        header: 'Location',
        cell: ({ row }) => {
          const city = row.original.city as string | null;
          const isRemote = Boolean(row.original.is_remote);
          return (
            <span className="font-mono text-xs">
              {city || (isRemote ? 'Remote' : 'Not specified')}
              {city && isRemote ? ' (Remote)' : ''}
            </span>
          );
        },
      },
      {
        accessorKey: 'employment_type',
        header: 'Type',
        cell: ({ row }) => (
          <span className="font-mono text-[11px] uppercase text-muted">
            {String(row.original.employment_type || 'unknown')}
          </span>
        ),
      },
      {
        accessorKey: 'eligibility',
        header: 'Eligibility Criteria',
        cell: ({ row }) => {
          const stated = row.original.eligibility_stated;
          if (stated === false) {
            return <NotStatedTag />;
          }
          return <span className="font-mono text-xs text-ok font-medium">Stated</span>;
        },
      },
    ],
    []
  );

  return (
    <main className="flex flex-col gap-8 pb-12">
      {/* Header and Direction */}
      <section className="flex flex-col gap-2 border-b border-rule pb-5">
        <div className="flex items-center justify-between flex-wrap gap-4">
          <div>
            <h1 data-testid="home-heading" className="text-xl sm:text-2xl font-bold tracking-tight text-ink font-mono uppercase">
              CanIApply
            </h1>
            <p className="text-xs sm:text-sm text-muted font-sans mt-0.5">
              Structured eligibility verdict, skill evidence, and fit verification backed by verified verbatim quotes.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <span className="text-[11px] font-mono text-muted border border-rule px-2 py-1 rounded-[3px] bg-surface">
              Shortcuts: <kbd className="font-semibold text-ink">Ctrl/⌘+Enter</kbd> to check
            </span>
          </div>
        </div>
      </section>

      {/* Two Panes Input Form */}
      <section className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Pane 1: Job Posting */}
        <div className="flex flex-col gap-2 border border-rule rounded-[4px] p-4 bg-surface">
          <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-rule">
            <span className="font-mono text-xs uppercase tracking-wider font-semibold text-ink">
              1. Job Posting
            </span>
            <div className="flex items-center gap-1.5">
              <select
                aria-label="Select a demo job posting"
                data-testid="demo-posting-select"
                defaultValue=""
                onChange={(e) => {
                  const chosen = DEMO_POSTINGS.find((d) => d.id === e.target.value);
                  if (chosen) {
                    setPostingText(chosen.text);
                    setError(null);
                  }
                }}
                className="px-2 py-1 text-xs font-mono border border-rule rounded-[3px] bg-bg text-ink focus:outline-none focus:ring-1 focus:ring-accent"
              >
                <option value="" disabled>
                  Demo presets...
                </option>
                {DEMO_POSTINGS.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.label}
                  </option>
                ))}
              </select>
              <Button
                type="button"
                variant="tertiary"
                size="sm"
                loading={isPostingSampleLoading}
                onClick={handleLoadSamplePosting}
                data-testid="load-sample-posting"
              >
                Load sample posting
              </Button>
            </div>
          </div>
          <TextArea
            label="Job Posting Description"
            placeholder="Paste complete job posting text with title, location, and requirements (minimum 200 characters)..."
            value={postingText}
            onChange={(e) => setPostingText(e.target.value)}
            minChars={200}
            maxChars={30000}
            data-testid="posting-input"
          />
        </div>

        {/* Pane 2: Resume */}
        <div className="flex flex-col gap-2 border border-rule rounded-[4px] p-4 bg-surface">
          <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-rule">
            <span className="font-mono text-xs uppercase tracking-wider font-semibold text-ink">
              2. Candidate Resume
              {uploadedFilename && (
                <span className="ml-2 text-[10px] font-normal text-ok">
                  ({uploadedFilename})
                </span>
              )}
            </span>
            <div className="flex items-center gap-1.5">
              <input
                ref={fileInputRef}
                type="file"
                accept=".pdf,.docx,.txt,.md"
                onChange={(e) => void handleResumeFileUpload(e)}
                className="sr-only"
                data-testid="resume-file-input"
                aria-label="Upload resume file (PDF, Word, TXT, MD)"
              />
              <Button
                type="button"
                variant="secondary"
                size="sm"
                loading={isResumeUploading}
                onClick={() => fileInputRef.current?.click()}
                data-testid="upload-resume-btn"
              >
                Upload PDF / Word
              </Button>
              <Button
                type="button"
                variant="tertiary"
                size="sm"
                loading={isResumeSampleLoading}
                onClick={handleLoadSampleResume}
                data-testid="load-sample-resume"
              >
                Load sample resume
              </Button>
            </div>
          </div>
          <TextArea
            label="Resume Text"
            placeholder="Paste candidate resume text with education, location, and experience (minimum 200 characters)..."
            value={resumeText}
            onChange={(e) => setResumeText(e.target.value)}
            minChars={200}
            maxChars={50000}
            data-testid="resume-input"
          />
        </div>
      </section>

      {/* Check Submit Action Bar */}
      <section className="flex flex-col sm:flex-row items-center justify-between gap-4 p-4 border border-rule rounded-[4px] bg-surface">
        <div className="text-xs text-muted font-mono">
          {!postingValid || !resumeValid ? (
            <span className="text-unknown">
              Both inputs must be at least 200 characters to verify eligibility.
            </span>
          ) : (
            <span className="text-ok">
              Ready to verify eligibility and skill evidence.
            </span>
          )}
        </div>

        <Button
          type="button"
          variant="primary"
          size="md"
          disabled={!canSubmit}
          loading={isLoading}
          onClick={handleSubmit}
          data-testid="check-button"
          className="w-full sm:w-auto"
        >
          Check Eligibility
        </Button>
      </section>

      {/* Loading Skeleton */}
      {isLoading && (
        <Skeleton
          counter={elapsedSeconds}
          message="Evaluating job requirements and candidate claims..."
          data-testid="loading-skeleton"
        />
      )}

      {/* Error Banner */}
      {error && !isLoading && (
        <ErrorBanner
          message={error.message}
          status={error.status}
          onRetry={handleSubmit}
          data-testid="home-error"
        />
      )}

      {/* Result Presentation */}
      {result && !isLoading && (
        <section data-testid="result-section" className="flex flex-col gap-6">
          {/* Verdict Banner Header */}
          <div className="border border-rule rounded-[4px] bg-surface p-6 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div className="flex flex-col gap-2">
              <span className="font-mono text-xs uppercase tracking-wider text-muted font-semibold">
                Evaluation Verdict
              </span>
              <VerdictStamp verdict={result.verdict} />
              <p data-testid="verdict-summary" className="text-sm font-sans text-ink leading-relaxed mt-1 max-w-2xl">
                {result.summary}
              </p>
            </div>
            <div className="flex flex-col items-start sm:items-end font-mono text-xs text-muted tabular-nums shrink-0">
              <span>Latency: {result.latency_ms} ms</span>
              <span>Evidence verified: {result.evidence_valid ? 'YES' : 'FLAGGED'}</span>
            </div>
          </div>

          {/* Dropped Claims Notice */}
          {result.dropped_claims && result.dropped_claims.length > 0 && (
            <div
              data-testid="dropped-claims-banner"
              className="border border-bad/40 bg-bad/5 text-ink p-4 rounded-[4px] flex items-center justify-between text-xs font-mono"
            >
              <div className="flex items-center gap-2">
                <span className="text-bad font-bold uppercase">Notice:</span>
                <span>
                  {result.dropped_claims.length} claims removed: evidence not found in resume
                </span>
              </div>
            </div>
          )}

          {/* Main 2-Column Evaluation Grid */}
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
            {/* Left Column: Requirements Table + Skill Evidence */}
            <div className="lg:col-span-7 flex flex-col gap-6">
              <div className="flex flex-col gap-2">
                <h3 className="font-mono text-xs uppercase tracking-wider font-semibold text-ink">
                  Requirements & Eligibility Verdict
                </h3>
                <RequirementTable
                  requirements={result.requirements_table}
                  onQuoteHover={setActiveQuote}
                  activeQuote={activeQuote}
                />
              </div>

              <div className="flex flex-col gap-2">
                <SkillEvidence evidence={result.skill_evidence} />
              </div>
            </div>

            {/* Right Column: Source Pane with Highlighted Spans */}
            <div className="lg:col-span-5 flex flex-col gap-2 sticky top-20">
              <div className="flex items-center justify-between">
                <h3 className="font-mono text-xs uppercase tracking-wider font-semibold text-ink">
                  Verified Source Evidence
                </h3>
                <span className="font-mono text-[11px] text-muted">
                  {result.highlights.length} verified quotes
                </span>
              </div>
              <SourcePane
                text={postingText}
                highlights={result.highlights}
                activeQuote={activeQuote}
              />
            </div>
          </div>

          {/* Similar Open Jobs Section */}
          <div className="flex flex-col gap-3 pt-6 border-t border-rule">
            <div className="flex items-center justify-between flex-wrap gap-2">
              <h3 data-testid="similar-jobs-heading" className="font-mono text-xs uppercase tracking-wider font-semibold text-ink">
                Open jobs you can apply to
              </h3>
              <span className="text-xs text-muted font-sans">
                Ranked by reciprocal rank fusion over current Greenhouse & Lever index
              </span>
            </div>

            <DataTable
              data={result.similar}
              columns={similarColumns}
              emptyMessage="No similar open jobs currently indexed."
              data-testid="similar-jobs-table"
            />
          </div>
        </section>
      )}
    </main>
  );
};
