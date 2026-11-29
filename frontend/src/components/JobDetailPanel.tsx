import React, { useEffect, useState, useMemo } from 'react';
import { Button } from './Button';
import { Skeleton } from './Skeleton';
import { SourcePane } from './SourcePane';
import {
  fetchJobDetails,
  type JobDetailOut,
  type HighlightItem,
} from '../api/client';

export interface JobDetailPanelProps {
  jobId: number | null;
  onClose: () => void;
  isSaved?: boolean;
  onToggleSave?: (jobId: number) => void;
  'data-testid'?: string;
}

export const JobDetailPanel: React.FC<JobDetailPanelProps> = ({
  jobId,
  onClose,
  isSaved = false,
  onToggleSave,
  'data-testid': testId = 'job-detail-panel',
}) => {
  const [job, setJob] = useState<JobDetailOut | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!jobId) {
      setJob(null);
      return;
    }

    let isMounted = true;
    setLoading(true);
    setError(null);

    fetchJobDetails(jobId)
      .then((data) => {
        if (isMounted) {
          setJob(data);
          setLoading(false);
        }
      })
      .catch((err) => {
        if (isMounted) {
          setError(err?.message || 'Failed to load job details');
          setLoading(false);
        }
      });

    return () => {
      isMounted = false;
    };
  }, [jobId]);

  const highlights: HighlightItem[] = useMemo(() => {
    if (!job?.evidence) return [];
    return Object.values(job.evidence)
      .filter((ev) => ev.verified && ev.start >= 0 && ev.end > ev.start)
      .map((ev) => ({
        start: ev.start,
        end: ev.end,
        quote: ev.quote,
        type: 'evidence',
      }));
  }, [job?.evidence]);

  if (!jobId) return null;

  return (
    <aside
      data-testid={testId}
      className="fixed inset-y-0 right-0 z-40 w-full sm:w-[500px] md:w-[560px] bg-surface border-l border-rule shadow-xl flex flex-col transition-transform transform translate-x-0"
      aria-label="Job Details"
    >
      {/* Header */}
      <div className="p-4 border-b border-rule flex items-start justify-between gap-3 bg-bg/50">
        <div className="min-w-0">
          <span className="font-mono text-[10px] text-muted uppercase tracking-wider block mb-1">
            Job #{jobId}
          </span>
          <h2 className="text-base font-semibold text-ink leading-snug truncate">
            {job?.title || `Loading Job #${jobId}...`}
          </h2>
          {job && (
            <p className="text-xs text-muted font-sans mt-0.5">
              <span className="font-medium text-ink/80">{job.company}</span>
              {job.location_raw && <span> • {job.location_raw}</span>}
            </p>
          )}
        </div>
        <button
          type="button"
          data-testid="job-panel-close-btn"
          onClick={onClose}
          className="p-1 rounded-[3px] text-muted hover:text-ink hover:bg-bg border border-transparent hover:border-rule text-sm font-mono"
          aria-label="Close panel"
        >
          ✕
        </button>
      </div>

      {/* Content Area */}
      <div className="flex-1 overflow-y-auto p-4 flex flex-col gap-5">
        {loading ? (
          <div className="flex flex-col gap-3" data-testid="job-panel-loading">
            <Skeleton message="Loading job posting & verified evidence..." />
          </div>
        ) : error ? (
          <div className="p-3 border border-bad/30 rounded-[4px] bg-bad/5 text-bad text-xs font-mono">
            {error}
          </div>
        ) : job ? (
          <>
            {/* Actions Bar */}
            <div className="flex items-center justify-between gap-2 pb-3 border-b border-rule">
              <div className="flex items-center gap-2">
                {onToggleSave && (
                  <Button
                    variant={isSaved ? 'secondary' : 'primary'}
                    size="sm"
                    data-testid="job-panel-save-btn"
                    onClick={() => onToggleSave(job.id)}
                  >
                    {isSaved ? '★ Saved' : '☆ Save Job'}
                  </Button>
                )}
                {job.url && (
                  <a
                    href={job.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    data-testid="job-panel-original-link"
                    className="inline-flex items-center gap-1 text-xs font-mono text-accent hover:underline py-1 px-2 border border-rule rounded-[3px] bg-bg hover:bg-bg/80"
                  >
                    Open original ↗
                  </a>
                )}
              </div>
              {job.posted_at && (
                <span className="text-[11px] font-mono text-muted tabular-nums">
                  Posted: {new Date(job.posted_at).toLocaleDateString()}
                </span>
              )}
            </div>

            {/* Extracted Facts Table */}
            <div className="flex flex-col gap-2">
              <h3 className="font-mono text-xs font-semibold uppercase tracking-wider text-muted">
                Extracted Eligibility Facts
              </h3>
              {job.facts ? (
                <div className="border border-rule rounded-[4px] overflow-hidden bg-bg/30 text-xs font-mono">
                  <table className="w-full border-collapse">
                    <tbody className="divide-y divide-rule">
                      <tr>
                        <td className="py-1.5 px-3 font-medium text-muted bg-bg/40 w-1/3">City</td>
                        <td className="py-1.5 px-3 text-ink">
                          {job.facts.city || 'Not stated'}
                          {job.facts.confidence.city !== undefined && (
                            <span className="ml-2 text-[10px] text-muted">
                              ({Math.round(job.facts.confidence.city * 100)}% conf)
                            </span>
                          )}
                        </td>
                      </tr>
                      <tr>
                        <td className="py-1.5 px-3 font-medium text-muted bg-bg/40">Remote</td>
                        <td className="py-1.5 px-3 text-ink">
                          {job.facts.is_remote === true
                            ? 'Yes'
                            : job.facts.is_remote === false
                            ? 'No'
                            : 'Not stated'}
                        </td>
                      </tr>
                      <tr>
                        <td className="py-1.5 px-3 font-medium text-muted bg-bg/40">Type</td>
                        <td className="py-1.5 px-3 text-ink capitalize">
                          {job.facts.employment_type?.replace('_', ' ') || 'Unknown'}
                        </td>
                      </tr>
                      <tr>
                        <td className="py-1.5 px-3 font-medium text-muted bg-bg/40">Grad Years</td>
                        <td className="py-1.5 px-3 text-ink">
                          {job.facts.grad_year_min || job.facts.grad_year_max
                            ? `${job.facts.grad_year_min || 'Any'} - ${job.facts.grad_year_max || 'Any'}`
                            : 'Eligibility not stated'}
                        </td>
                      </tr>
                      {job.facts.degree_requirements && job.facts.degree_requirements.length > 0 && (
                        <tr>
                          <td className="py-1.5 px-3 font-medium text-muted bg-bg/40">Degree</td>
                          <td className="py-1.5 px-3 text-ink">
                            {job.facts.degree_requirements.join(', ')}
                          </td>
                        </tr>
                      )}
                      {job.facts.stipend_text && (
                        <tr>
                          <td className="py-1.5 px-3 font-medium text-muted bg-bg/40">Compensation</td>
                          <td className="py-1.5 px-3 text-ink">{job.facts.stipend_text}</td>
                        </tr>
                      )}
                    </tbody>
                  </table>
                </div>
              ) : (
                <p className="text-xs text-muted font-mono italic">No facts extracted yet.</p>
              )}
            </div>

            {/* Posting Source Text with Evidence Highlights */}
            <div className="flex flex-col gap-2">
              <div className="flex items-center justify-between">
                <h3 className="font-mono text-xs font-semibold uppercase tracking-wider text-muted">
                  Full Posting with Verified Evidence
                </h3>
                <span className="text-[10px] font-mono text-ok">
                  {highlights.length} quote{highlights.length === 1 ? '' : 's'} highlighted
                </span>
              </div>
              <SourcePane
                text={job.description_text || ''}
                highlights={highlights}
                className="max-h-[380px] overflow-y-auto"
                data-testid="job-panel-source-pane"
              />
            </div>
          </>
        ) : null}
      </div>
    </aside>
  );
};
