import type { CSSProperties } from 'react';

export interface SkeletonProps {
  width?: string;
  height?: string;
  radius?: string;
  className?: string;
}

export function Skeleton({
  width = '100%',
  height = '1rem',
  radius = 'var(--radius-sm)',
  className = '',
}: SkeletonProps) {
  const classes = ['ui-skeleton', className].filter(Boolean).join(' ');
  const style: CSSProperties = {
    width,
    height,
    borderRadius: radius,
  };

  return <span className={classes} style={style} aria-hidden="true" />;
}
