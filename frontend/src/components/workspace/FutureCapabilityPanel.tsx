import type { ReactElement, ReactNode } from 'react';
import { Badge, Card, InfoIcon, SectionHeader } from '../ui';

export interface FutureSlotItem {
  title: string;
  description: string;
  reservedLabel?: string;
}

export interface FutureCapabilityPanelProps {
  title: string;
  description: string;
  notice: string;
  slots: ReadonlyArray<FutureSlotItem>;
  actions?: ReactNode;
}

export function FutureCapabilityPanel({
  title,
  description,
  notice,
  slots,
  actions,
}: FutureCapabilityPanelProps): ReactElement {
  return (
    <Card className="section-card future-panel">
      <SectionHeader
        title={title}
        description={description}
        badge={<Badge tone="warning">Planned Capability — Not Active</Badge>}
        actions={actions}
      />

      <div className="callout">
        <InfoIcon size={16} />
        <span>{notice}</span>
      </div>

      <div className="future-slot-grid">
        {slots.map((slot) => (
          <div key={slot.title} className="future-slot">
            <span className="future-slot-title">{slot.title}</span>
            <p className="future-slot-copy">{slot.description}</p>
            <span className="future-slot-status">
              {slot.reservedLabel ?? 'Awaiting future phase'}
            </span>
          </div>
        ))}
      </div>
    </Card>
  );
}
