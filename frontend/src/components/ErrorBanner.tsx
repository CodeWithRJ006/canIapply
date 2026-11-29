import React from 'react';
import { Button } from './Button';

export interface ErrorBannerProps {
  message: string;
  status?: number;
  onRetry?: () => void;
  className?: string;
  'data-testid'?: string;
}

export const ErrorBanner: React.FC<ErrorBannerProps> = ({
  message,
  status,
  onRetry,
  className = '',
  'data-testid': testId = 'error-banner',
}) => {
  const isBudgetError = status === 503 || message.toLowerCase().includes('budget');

  const displayMessage = isBudgetError
    ? 'Daily evaluation budget reached. The LLM provider capacity has been capped for today; please try again tomorrow or run with local fake provider.'
    : message;

  return (
    <div
      data-testid={testId}
      role="alert"
      className={`border border-bad/40 bg-bad/5 text-ink p-4 rounded-[4px] flex flex-col sm:flex-row sm:items-center justify-between gap-3 ${className}`}
    >
      <div className="flex items-start gap-2.5">
        <span className="font-mono text-xs uppercase font-bold text-bad px-1.5 py-0.5 border border-bad/40 rounded-[2px] bg-surface">
          Error
        </span>
        <div className="flex flex-col gap-0.5">
          <p className="text-xs text-ink font-sans leading-relaxed">
            {displayMessage}
          </p>
          {status && (
            <span className="font-mono text-[11px] text-muted tabular-nums">
              HTTP Status: {status}
            </span>
          )}
        </div>
      </div>

      {onRetry && (
        <Button
          variant="secondary"
          size="sm"
          onClick={onRetry}
          data-testid="retry-button"
          className="self-start sm:self-auto shrink-0"
        >
          Retry
        </Button>
      )}
    </div>
  );
};
