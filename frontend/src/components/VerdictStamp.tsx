import React from 'react';

export interface VerdictStampProps {
  verdict: 'eligible' | 'not_eligible' | 'unclear';
  className?: string;
  'data-testid'?: string;
}

export const VerdictStamp: React.FC<VerdictStampProps> = ({
  verdict,
  className = '',
  'data-testid': testId = 'verdict-stamp',
}) => {
  const configs = {
    eligible: {
      text: 'ELIGIBLE',
      label: 'Hard requirements verified',
      classes: 'border-ok text-ok bg-ok/5',
      indicatorClass: 'bg-ok',
    },
    not_eligible: {
      text: 'NOT ELIGIBLE',
      label: 'Disqualifying criteria found',
      classes: 'border-bad text-bad bg-bad/5',
      indicatorClass: 'bg-bad',
    },
    unclear: {
      text: 'UNCLEAR',
      label: 'Information not stated or inconclusive',
      classes: 'border-unknown text-unknown bg-unknown/5',
      indicatorClass: 'bg-unknown',
    },
  }[verdict] || {
    text: verdict.toUpperCase(),
    label: 'Status',
    classes: 'border-rule text-muted bg-surface',
    indicatorClass: 'bg-muted',
  };

  return (
    <div className={`inline-flex flex-col gap-1 items-start ${className}`} data-testid={testId}>
      <span
        data-testid={`${testId}-text`}
        className={`inline-flex items-center gap-2 px-3.5 py-1.5 font-mono text-sm tracking-widest font-bold uppercase border-2 rounded-[4px] ${configs.classes}`}
      >
        <span className={`w-2 h-2 rounded-full ${configs.indicatorClass}`} aria-hidden="true" />
        <span>{configs.text}</span>
      </span>
      <span className="text-xs font-mono text-muted pl-1">
        {configs.label}
      </span>
    </div>
  );
};
