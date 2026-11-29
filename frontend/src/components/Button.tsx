import React from 'react';

export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: 'primary' | 'secondary' | 'tertiary' | 'danger';
  size?: 'sm' | 'md';
  loading?: boolean;
  'data-testid'?: string;
}

export const Button: React.FC<ButtonProps> = ({
  variant = 'primary',
  size = 'md',
  loading = false,
  disabled,
  children,
  className = '',
  'data-testid': testId = 'button',
  ...props
}) => {
  const baseClasses =
    'inline-flex items-center justify-center font-mono uppercase tracking-wider transition-colors rounded-[4px] select-none focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-1';

  const sizeClasses = {
    sm: 'text-xs px-2.5 py-1 min-h-[28px]',
    md: 'text-xs px-4 py-2 min-h-[36px]',
  }[size];

  const variantClasses = {
    primary:
      'bg-accent text-white dark:text-[#111214] border border-accent hover:bg-accent/90 active:bg-accent/80 font-medium',
    secondary:
      'bg-surface text-ink border border-rule hover:border-muted hover:bg-bg active:bg-surface font-normal',
    tertiary:
      'bg-transparent text-muted hover:text-ink border border-transparent hover:border-rule active:bg-bg font-normal',
    danger:
      'bg-bad/10 text-bad border border-bad hover:bg-bad/20 active:bg-bad/30 font-medium',
  }[variant];

  const stateClasses = disabled || loading ? 'opacity-40 cursor-not-allowed pointer-events-none' : '';

  return (
    <button
      {...props}
      disabled={disabled || loading}
      data-testid={testId}
      className={`${baseClasses} ${sizeClasses} ${variantClasses} ${stateClasses} ${className}`}
    >
      {loading ? (
        <span className="inline-flex items-center gap-2">
          <span className="w-3 h-3 border-2 border-current border-t-transparent rounded-full animate-spin" />
          <span>Loading...</span>
        </span>
      ) : (
        children
      )}
    </button>
  );
};
