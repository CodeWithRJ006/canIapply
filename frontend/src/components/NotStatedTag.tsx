import React from 'react';

export interface NotStatedTagProps {
  className?: string;
  'data-testid'?: string;
}

export const NotStatedTag: React.FC<NotStatedTagProps> = ({
  className = '',
  'data-testid': testId = 'not-stated-tag',
}) => {
  return (
    <span
      data-testid={testId}
      className={`inline-flex items-center px-2 py-0.5 text-[11px] font-mono uppercase tracking-wider text-muted border border-rule bg-bg/80 rounded-[2px] select-none ${className}`}
      title="This job posting does not state graduation year bounds"
    >
      Eligibility not stated
    </span>
  );
};
