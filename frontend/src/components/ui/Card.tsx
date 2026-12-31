import type { ReactNode } from 'react';

export interface CardProps {
  children: ReactNode;
  className?: string;
  padding?: 'sm' | 'md' | 'lg' | 'none';
  interactive?: boolean;
}

export function Card({
  children,
  className = '',
  padding = 'md',
  interactive = false,
}: CardProps) {
  const classes = [
    'ui-card',
    `ui-card-pad-${padding}`,
    interactive ? 'ui-card-interactive' : '',
    className,
  ]
    .filter(Boolean)
    .join(' ');

  return <div className={classes}>{children}</div>;
}
