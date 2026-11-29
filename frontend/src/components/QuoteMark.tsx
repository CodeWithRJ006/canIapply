import React from 'react';

export interface QuoteMarkProps {
  quote: string;
  onHover?: (quote: string | null) => void;
  onClick?: () => void;
  isActive?: boolean;
  'data-testid'?: string;
}

export const QuoteMark: React.FC<QuoteMarkProps> = ({
  quote,
  onHover,
  onClick,
  isActive = false,
  'data-testid': testId = 'quote-mark',
}) => {
  return (
    <button
      type="button"
      data-testid={testId}
      onMouseEnter={() => onHover?.(quote)}
      onMouseLeave={() => onHover?.(null)}
      onFocus={() => onHover?.(quote)}
      onBlur={() => onHover?.(null)}
      onClick={onClick}
      className={`text-left font-mono text-xs inline-block max-w-full break-words px-1.5 py-0.5 rounded-[2px] transition-colors focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-accent ${
        isActive
          ? 'bg-accent/20 text-ink ring-1 ring-accent'
          : 'bg-surface text-muted hover:text-ink hover:bg-bg border border-rule/60'
      }`}
      title="Hover or click to highlight in source posting"
    >
      <span className="text-accent/80 font-bold mr-0.5">“</span>
      <span>{quote}</span>
      <span className="text-accent/80 font-bold ml-0.5">”</span>
    </button>
  );
};
