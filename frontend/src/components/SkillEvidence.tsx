import React from 'react';
import type { SkillEvidencePayload } from '../api/client';

export interface SkillItemShape {
  name?: string;
  status?: string;
  evidenced?: boolean;
}

export interface SkillCountsShape {
  required_evidenced?: number;
  required_total?: number;
  preferred_evidenced?: number;
  preferred_total?: number;
}

export interface SkillEvidenceProps {
  evidence: SkillEvidencePayload | Record<string, unknown>;
  className?: string;
  'data-testid'?: string;
}

export const SkillEvidence: React.FC<SkillEvidenceProps> = ({
  evidence,
  className = '',
  'data-testid': testId = 'skill-evidence',
}) => {
  const ev = (evidence || {}) as Record<string, unknown>;
  const counts = (ev.counts || {}) as SkillCountsShape;
  const rawSkills = Array.isArray(ev.skills) ? (ev.skills as (SkillItemShape | string)[]) : [];

  const reqEvidenced = typeof ev.required_evidenced === 'number'
    ? ev.required_evidenced
    : counts.required_evidenced ?? 0;
  const reqTotal = typeof ev.required_total === 'number'
    ? ev.required_total
    : counts.required_total ?? 0;
  const prefEvidenced = typeof ev.preferred_evidenced === 'number'
    ? ev.preferred_evidenced
    : counts.preferred_evidenced ?? 0;
  const prefTotal = typeof ev.preferred_total === 'number'
    ? ev.preferred_total
    : counts.preferred_total ?? 0;

  const evidencedList: string[] = Array.isArray(ev.evidenced_skills)
    ? (ev.evidenced_skills as string[])
    : rawSkills
        .filter((s) => (typeof s === 'object' && s !== null && (s.status === 'evidenced' || s.evidenced === true)))
        .map((s) => (typeof s === 'object' && s !== null && s.name ? s.name : String(s)));

  const notEvidencedList: string[] = Array.isArray(ev.not_evidenced_skills)
    ? (ev.not_evidenced_skills as string[])
    : rawSkills
        .filter((s) => (typeof s === 'object' && s !== null && (s.status === 'not_evidenced' || s.evidenced === false)))
        .map((s) => (typeof s === 'object' && s !== null && s.name ? s.name : String(s)));

  return (
    <div
      data-testid={testId}
      className={`border border-rule rounded-[4px] bg-surface p-4 flex flex-col gap-4 ${className}`}
    >
      {/* Header and Counts (STRICT RULE 5: No percentages, only code-computed counts) */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-rule pb-3">
        <span className="font-mono text-xs uppercase tracking-wider text-muted font-semibold">
          Skill Evidence
        </span>
        <div className="flex items-center gap-4 text-xs font-mono">
          <span data-testid="required-skills-count" className="tabular-nums text-ink">
            Required:{' '}
            <strong className="font-semibold text-ok">{reqEvidenced}</strong> / {reqTotal} evidenced
          </span>
          {prefTotal > 0 && (
            <span data-testid="preferred-skills-count" className="tabular-nums text-muted">
              Preferred:{' '}
              <strong className="font-semibold text-ink">{prefEvidenced}</strong> / {prefTotal} evidenced
            </span>
          )}
        </div>
      </div>

      {/* Evidenced Skills List */}
      <div className="flex flex-col gap-2">
        <span className="font-mono text-[11px] uppercase tracking-wider text-ok font-medium">
          Evidenced Skills ({evidencedList.length})
        </span>
        {evidencedList.length > 0 ? (
          <div className="flex flex-wrap gap-1.5" data-testid="evidenced-skills-list">
            {evidencedList.map((skill, idx) => (
              <span
                key={idx}
                className="inline-flex items-center px-2 py-0.5 text-xs font-mono border border-ok/30 bg-ok/5 text-ok rounded-[3px]"
              >
                {skill}
              </span>
            ))}
          </div>
        ) : (
          <span className="text-xs text-muted font-sans italic">No required skills demonstrated in resume.</span>
        )}
      </div>

      {/* Not Evidenced Skills List */}
      {notEvidencedList.length > 0 && (
        <div className="flex flex-col gap-2">
          <span className="font-mono text-[11px] uppercase tracking-wider text-muted font-medium">
            Not Evidenced Skills ({notEvidencedList.length})
          </span>
          <div className="flex flex-wrap gap-1.5" data-testid="not-evidenced-skills-list">
            {notEvidencedList.map((skill, idx) => (
              <span
                key={idx}
                className="inline-flex items-center px-2 py-0.5 text-xs font-mono border border-rule bg-bg text-muted rounded-[3px]"
              >
                {skill}
              </span>
            ))}
          </div>
        </div>
      )}

      {/* Mandatory Rule 18 Disclaimer */}
      <div className="pt-1 text-[11px] text-muted font-sans border-t border-rule/60">
        Note: &ldquo;Not evidenced&rdquo; means the skill was not mentioned in the resume text, not that the candidate lacks the skill.
      </div>
    </div>
  );
};
