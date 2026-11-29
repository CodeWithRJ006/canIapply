import React from 'react';

export interface EmptyStateProps {
  title: string;
  description?: string;
  action?: React.ReactNode;
  className?: string;
  'data-testid'?: string;
}

export const EmptyState: React.FC<EmptyStateProps> = ({
  title,
  description,
  action,
  className = '',
  'data-testid': testId = 'empty-state',
}) => {
  return (
    <div
      data-testid={testId}
      className={`border border-dashed border-rule rounded-[4px] p-8 text-center bg-surface flex flex-col items-center justify-center gap-2 ${className}`}
    >
      <h3 className="font-mono text-xs uppercase tracking-wider font-semibold text-ink">
        {title}
      </h3>
      {description && (
        <p className="text-xs text-muted max-w-sm leading-relaxed font-sans">
          {description}
        </p>
      )}
      {action && <div className="mt-2">{action}</div>}
    </div>
  );
};
