import React from 'react';
import type { RequirementRow } from '../api/client';
import { QuoteMark } from './QuoteMark';

export interface RequirementTableProps {
  requirements: RequirementRow[];
  onQuoteHover?: (quote: string | null) => void;
  activeQuote?: string | null;
  className?: string;
  'data-testid'?: string;
}

export const RequirementTable: React.FC<RequirementTableProps> = ({
  requirements,
  onQuoteHover,
  activeQuote,
  className = '',
  'data-testid': testId = 'requirement-table',
}) => {
  if (!requirements || requirements.length === 0) {
    return (
      <div data-testid={testId} className={`p-4 border border-rule rounded-[4px] bg-surface text-muted text-xs font-mono ${className}`}>
        No specific requirements extracted.
      </div>
    );
  }

  return (
    <div className={`overflow-x-auto border border-rule rounded-[4px] bg-surface ${className}`} data-testid={testId}>
      <table className="w-full text-left text-xs border-collapse">
        <thead>
          <tr className="border-b border-rule bg-bg/50 text-muted font-mono uppercase tracking-wider text-[11px]">
            <th className="py-2.5 px-3 font-semibold">Requirement</th>
            <th className="py-2.5 px-3 font-semibold w-24">Importance</th>
            <th className="py-2.5 px-3 font-semibold w-32">Your Value</th>
            <th className="py-2.5 px-3 font-semibold w-24">Status</th>
            <th className="py-2.5 px-3 font-semibold">Posting Quote</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-rule font-sans">
          {requirements.map((req, idx) => {
            const statusConfig = {
              met: { text: 'MET', class: 'text-ok font-semibold' },
              not_met: { text: 'NOT MET', class: 'text-bad font-semibold' },
              unknown: { text: 'UNKNOWN', class: 'text-unknown font-semibold' },
            }[req.status] || { text: req.status.toUpperCase(), class: 'text-muted' };

            const isQuoteActive = activeQuote && req.posting_quote && activeQuote.includes(req.posting_quote);

            return (
              <tr
                key={idx}
                data-testid="requirement-row"
                className={`hover:bg-bg/40 transition-colors ${isQuoteActive ? 'bg-accent/5' : ''}`}
              >
                <td className="py-2.5 px-3 align-top">
                  <div className="flex flex-col gap-1">
                    <span className="font-medium text-ink">{req.requirement}</span>
                    <span className="font-mono text-[10px] uppercase text-muted tracking-wider">
                      {req.type}
                    </span>
                  </div>
                </td>
                <td className="py-2.5 px-3 align-top font-mono text-[11px]">
                  <span
                    className={`inline-block px-1.5 py-0.5 rounded-[2px] uppercase ${
                      req.importance === 'required'
                        ? 'bg-ink/5 text-ink font-medium border border-rule'
                        : 'text-muted'
                    }`}
                  >
                    {req.importance}
                  </span>
                </td>
                <td className="py-2.5 px-3 align-top font-mono text-xs">
                  {req.your_value ? (
                    <span className="text-ink font-medium">{req.your_value}</span>
                  ) : (
                    <span className="text-muted italic">Not found</span>
                  )}
                </td>
                <td className="py-2.5 px-3 align-top font-mono text-xs">
                  <span className={statusConfig.class}>{statusConfig.text}</span>
                </td>
                <td className="py-2.5 px-3 align-top">
                  {req.posting_quote ? (
                    <QuoteMark
                      quote={req.posting_quote}
                      onHover={onQuoteHover}
                      isActive={Boolean(isQuoteActive)}
                    />
                  ) : (
                    <span className="text-muted font-mono text-xs italic">—</span>
                  )}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
};
