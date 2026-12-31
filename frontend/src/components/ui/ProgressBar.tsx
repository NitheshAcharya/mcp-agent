import type { BadgeTone } from './Badge';

export type ProgressBarTone =
  | BadgeTone
  | 'accent'
  | 'violet'
  | 'success'
  | 'info'
  | 'warning'
  | 'danger';

export interface ProgressBarProps {
  value: number;
  tone?: ProgressBarTone;
  size?: 'sm' | 'md';
  label?: string;
  showValue?: boolean;
  indeterminate?: boolean;
  className?: string;
}

export function ProgressBar({
  value,
  tone = 'accent',
  size = 'md',
  label,
  showValue = false,
  indeterminate = false,
  className = '',
}: ProgressBarProps) {
  const clampedValue = Number.isFinite(value)
    ? Math.min(100, Math.max(0, value))
    : 0;
  const classes = [
    'ui-progress',
    `ui-progress-${tone}`,
    `ui-progress-${size}`,
    indeterminate ? 'is-indeterminate' : '',
    className,
  ]
    .filter(Boolean)
    .join(' ');
  const hasMeta = Boolean(label) || (showValue && !indeterminate);

  return (
    <div className={classes}>
      {hasMeta ? (
        <div className="ui-progress-meta">
          {label ? <span className="ui-progress-label">{label}</span> : <span />}
          {showValue && !indeterminate ? (
            <span className="ui-progress-value">{Math.round(clampedValue)}%</span>
          ) : null}
        </div>
      ) : null}
      <div
        className="ui-progress-track"
        role="progressbar"
        aria-label={label ?? 'Progress'}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={indeterminate ? undefined : clampedValue}
      >
        <span
          className="ui-progress-bar ui-progress-fill"
          style={indeterminate ? undefined : { width: `${clampedValue}%` }}
        />
      </div>
    </div>
  );
}
