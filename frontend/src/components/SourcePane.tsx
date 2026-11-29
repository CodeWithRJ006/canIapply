import React, { useEffect, useRef } from 'react';
import type { HighlightItem } from '../api/client';

export interface SourcePaneProps {
  text: string;
  highlights: HighlightItem[];
  activeQuote?: string | null;
  className?: string;
  'data-testid'?: string;
}

export const SourcePane: React.FC<SourcePaneProps> = ({
  text,
  highlights = [],
  activeQuote,
  className = '',
  'data-testid': testId = 'source-pane',
}) => {
  const activeHighlightRef = useRef<HTMLElement | null>(null);

  // Scroll active highlight into view when it changes
  useEffect(() => {
    if (activeHighlightRef.current && typeof activeHighlightRef.current.scrollIntoView === 'function') {
      activeHighlightRef.current.scrollIntoView({
        behavior: 'smooth',
        block: 'nearest',
      });
    }
  }, [activeQuote]);

  if (!text) {
    return (
      <div data-testid={testId} className={`p-4 border border-rule rounded-[4px] bg-surface text-muted font-mono text-xs ${className}`}>
        No source text available.
      </div>
    );
  }

  // Sort and deduplicate highlights by start offset
  const sorted = [...highlights]
    .filter((h) => h.start >= 0 && h.end <= text.length && h.start < h.end)
    .sort((a, b) => a.start - b.start);

  const segments: React.ReactNode[] = [];
  let currentIndex = 0;

  sorted.forEach((h, idx) => {
    // If highlight starts after current index, add normal text
    if (h.start > currentIndex) {
      segments.push(
        <span key={`text-${currentIndex}`}>
          {text.slice(currentIndex, h.start)}
        </span>
      );
    }

    // Highlighted segment
    if (h.start >= currentIndex) {
      const isQuoteMatch = activeQuote && (h.quote.includes(activeQuote) || activeQuote.includes(h.quote));
      segments.push(
        <mark
          key={`highlight-${idx}`}
          ref={isQuoteMatch ? (el) => { activeHighlightRef.current = el; } : undefined}
          data-highlight-quote={h.quote}
          data-testid="highlight-span"
          className={`px-0.5 py-0.5 rounded-[2px] transition-colors ${
            isQuoteMatch
              ? 'bg-accent/30 text-ink ring-2 ring-accent font-medium'
              : 'bg-accent/15 text-ink border-b border-accent/60'
          }`}
          title={`Verified Quote (${h.type}): ${h.quote}`}
        >
          {text.slice(h.start, h.end)}
        </mark>
      );
      currentIndex = h.end;
    }
  });

  // Remainder of text
  if (currentIndex < text.length) {
    segments.push(
      <span key={`text-end`}>
        {text.slice(currentIndex)}
      </span>
    );
  }

  return (
    <div
      data-testid={testId}
      className={`border border-rule rounded-[4px] bg-surface p-4 max-h-[380px] overflow-y-auto font-mono text-xs leading-relaxed text-ink/90 whitespace-pre-wrap select-text ${className}`}
    >
      {segments}
    </div>
  );
};
