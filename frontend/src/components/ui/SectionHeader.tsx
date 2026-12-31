import type { ReactNode } from 'react';

export interface SectionHeaderProps {
  title: string;
  description?: string;
  actions?: ReactNode;
  badge?: ReactNode;
}

export function SectionHeader({
  title,
  description,
  actions,
  badge,
}: SectionHeaderProps) {
  return (
    <div className="ui-section-header">
      <div className="ui-section-header-main">
        <div className="ui-section-header-title-row">
          <h2 className="ui-section-title">{title}</h2>
          {badge}
        </div>
        {description ? (
          <p className="ui-section-description">{description}</p>
        ) : null}
      </div>
      {actions ? <div className="ui-section-actions">{actions}</div> : null}
    </div>
  );
}
