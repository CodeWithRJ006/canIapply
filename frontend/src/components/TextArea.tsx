import React, { useState } from 'react';

export interface TextAreaProps extends React.TextareaHTMLAttributes<HTMLTextAreaElement> {
  label: string;
  minChars?: number;
  maxChars?: number;
  error?: string;
  mono?: boolean;
  'data-testid'?: string;
}

export const TextArea: React.FC<TextAreaProps> = ({
  label,
  value = '',
  onChange,
  minChars = 200,
  maxChars = 20000,
  error,
  mono = true,
  className = '',
  id,
  'data-testid': testId = 'textarea',
  ...props
}) => {
  const [touched, setTouched] = useState(false);
  const textVal = String(value ?? '');
  const length = textVal.length;

  const isTooShort = touched && length > 0 && length < minChars;
  const isTooLong = length > maxChars;
  const showInlineError = error || (isTooShort ? `Minimum ${minChars} characters required (${minChars - length} more needed).` : isTooLong ? `Maximum ${maxChars} characters exceeded.` : null);

  const inputId = id || label.toLowerCase().replace(/\s+/g, '-');

  return (
    <div className={`flex flex-col gap-1.5 ${className}`}>
      <div className="flex items-center justify-between text-xs">
        <label htmlFor={inputId} className="font-mono uppercase tracking-wider text-muted font-medium">
          {label}
        </label>
        <span
          data-testid={`${testId}-counter`}
          className={`font-mono text-xs tabular-nums ${
            length > maxChars
              ? 'text-bad font-medium'
              : length > 0 && length < minChars
              ? 'text-unknown'
              : 'text-muted'
          }`}
        >
          {length.toLocaleString()} / {maxChars.toLocaleString()} chars
        </span>
      </div>

      <textarea
        {...props}
        id={inputId}
        value={value}
        onChange={onChange}
        onBlur={() => setTouched(true)}
        data-testid={testId}
        className={`w-full min-h-[160px] p-3 text-xs leading-relaxed bg-surface text-ink border rounded-[4px] transition-colors focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-accent ${
          mono ? 'font-mono' : 'font-sans'
        } ${showInlineError ? 'border-bad focus-visible:ring-bad' : 'border-rule hover:border-muted focus-visible:border-accent'}`}
      />

      {showInlineError && (
        <span data-testid={`${testId}-error`} className="text-xs text-bad font-mono flex items-center gap-1">
          {showInlineError}
        </span>
      )}
    </div>
  );
};
