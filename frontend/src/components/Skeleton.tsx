import React from 'react';

export interface SkeletonProps {
  className?: string;
  counter?: number;
  message?: string;
  'data-testid'?: string;
}

export const Skeleton: React.FC<SkeletonProps> = ({
  className = '',
  counter,
  message = 'Processing fit check with verified evidence...',
  'data-testid': testId = 'skeleton',
}) => {
  return (
    <div
      data-testid={testId}
      className={`border border-rule rounded-[4px] bg-surface p-6 flex flex-col gap-4 ${className}`}
    >
      <div className="flex items-center gap-3">
        <div className="w-4 h-4 border-2 border-accent border-t-transparent rounded-full animate-spin" />
        <span className="font-mono text-xs uppercase tracking-wider text-ink font-semibold">
          {message}
        </span>
      </div>

      {counter !== undefined && (
        <div className="flex items-center gap-2 text-xs font-mono text-muted tabular-nums">
          <span>Elapsed: </span>
          <strong className="text-ink">{counter}s</strong>
          <span className="text-[11px] text-muted/80">(first load may take up to a minute)</span>
        </div>
      )}

      {/* Hairline shimmer blocks */}
      <div className="space-y-2.5 pt-2">
        <div className="h-4 bg-rule/50 rounded-[2px] w-3/4 animate-pulse" />
        <div className="h-4 bg-rule/40 rounded-[2px] w-full animate-pulse" />
        <div className="h-4 bg-rule/30 rounded-[2px] w-5/6 animate-pulse" />
      </div>
    </div>
  );
};
