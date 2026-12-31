import type { ReactElement } from 'react';
import { formatTimestamp } from '../../services';
import type { ActivityItem } from '../../types';
import { Badge, ClockIcon, EmptyState, InfoIcon, type BadgeTone } from '../ui';
import '../dashboard/activity-feed.css';

export interface ActivityFeedProps {
  items: ActivityItem[];
  maxItems?: number;
}

function getActivityMeta(eventType: string): { label: string; tone: BadgeTone } {
  switch (eventType) {
    case 'project_created':
      return { label: 'Created', tone: 'success' };
    case 'project_updated':
      return { label: 'Updated', tone: 'info' };
    case 'project_deleted':
      return { label: 'Deleted', tone: 'danger' };
    case 'goal_saved':
      return { label: 'Goal Saved', tone: 'info' };
    case 'integration_enabled':
      return { label: 'Enabled', tone: 'success' };
    case 'integration_disabled':
      return { label: 'Disabled', tone: 'warning' };
    case 'integration_updated':
    case 'integration_toggled':
      return { label: 'Integration', tone: 'neutral' };
    default:
      return {
        label: (eventType || 'event').replace(/[._-]+/g, ' '),
        tone: 'neutral',
      };
  }
}

export function ActivityFeed({
  items,
  maxItems = 12,
}: ActivityFeedProps): ReactElement {
  const visibleItems = items.slice(0, maxItems);

  if (visibleItems.length === 0) {
    return (
      <EmptyState
        icon={<InfoIcon size={18} />}
        title="No activity logged yet"
        description="Backend events such as creating projects, saving goals, or updating project integrations will appear here."
      />
    );
  }

  return (
    <div className="activity-feed-list activity-timeline">
      {visibleItems.map((item) => {
        const meta = getActivityMeta(item.type);
        return (
          <div
            key={item.id}
            className={`activity-feed-item activity-timeline-item activity-tone-${meta.tone}`}
          >
            <span
              className={`activity-timeline-dot activity-dot-${meta.tone}`}
              aria-hidden="true"
            />
            <div className="activity-timeline-content">
              <div className="activity-feed-top">
                <div className="badge-row">
                  <Badge tone={meta.tone}>{meta.label}</Badge>
                </div>
                <span className="activity-feed-time">
                  <ClockIcon size={11} />
                  {formatTimestamp(item.timestamp)}
                </span>
              </div>
              <p className="activity-feed-title">{item.title}</p>
              {item.detail ? (
                <p className="activity-feed-detail">{item.detail}</p>
              ) : null}
            </div>
          </div>
        );
      })}
    </div>
  );
}
