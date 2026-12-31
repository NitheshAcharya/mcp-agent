import { useMemo, useState, type ReactElement } from 'react';
import {
  ActivityIcon,
  Badge,
  Button,
  Card,
  EmptyState,
  RefreshIcon,
  SparklesIcon,
  type BadgeTone,
} from '../components/ui';
import { useAppState, useProjectInsights } from '../hooks';
import { formatTimestamp } from '../services';

type ActivityFilter = 'all' | 'jobs' | 'events';

function jobTone(status: string): BadgeTone {
  switch (status) {
    case 'completed':
    case 'succeeded':
      return 'success';
    case 'failed':
      return 'danger';
    case 'cancelled':
      return 'neutral';
    default:
      return 'info';
  }
}

export function ActivityPage(): ReactElement {
  const {
    projects,
    activeProject,
    activityLog,
    backendHealth,
    apiReachable,
    isRefreshing,
    refreshAll,
    navigate,
    selectProject,
  } = useAppState();

  const isBackendReady =
    apiReachable && backendHealth?.database.status === 'connected';
  const insights = useProjectInsights(activeProject?.id ?? null, isBackendReady);
  const [filter, setFilter] = useState<ActivityFilter>('all');

  const sortedEvents = useMemo(
    () =>
      [...activityLog].sort(
        (a, b) => Date.parse(b.timestamp) - Date.parse(a.timestamp),
      ),
    [activityLog],
  );

  const sortedJobs = useMemo(
    () =>
      [...insights.jobs].sort(
        (a, b) => Date.parse(b.updated_at) - Date.parse(a.updated_at),
      ),
    [insights.jobs],
  );

  return (
    <div className="page-stack">
      <div className="page-header">
        <div className="page-header-copy">
          <h2 className="page-title">Activity History</h2>
          <p className="page-subtitle">
            Review past projects, AI analyses, MCP recommendations, setup jobs,
            execution results, and errors.
          </p>
        </div>
        <div className="page-header-actions">
          <Button
            variant="secondary"
            disabled={isRefreshing}
            onClick={() => {
              void refreshAll();
              void insights.refresh();
            }}
          >
            <RefreshIcon size={15} />
            Refresh
          </Button>
          <Button variant="primary" onClick={() => navigate('guided')}>
            <SparklesIcon size={15} />
            Guided Setup
          </Button>
        </div>
      </div>

      <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
        <Button
          size="sm"
          variant={filter === 'all' ? 'primary' : 'secondary'}
          onClick={() => setFilter('all')}
        >
          All ({sortedJobs.length + sortedEvents.length})
        </Button>
        <Button
          size="sm"
          variant={filter === 'jobs' ? 'primary' : 'secondary'}
          onClick={() => setFilter('jobs')}
        >
          Setup & Execution Jobs ({sortedJobs.length})
        </Button>
        <Button
          size="sm"
          variant={filter === 'events' ? 'primary' : 'secondary'}
          onClick={() => setFilter('events')}
        >
          Workspace Events ({sortedEvents.length})
        </Button>
      </div>

      {projects.length > 0 ? (
        <Card className="section-card">
          <h3 style={{ marginBottom: '0.75rem' }}>Projects ({projects.length})</h3>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.5rem' }}>
            {projects.map((proj) => (
              <Button
                key={proj.id}
                size="sm"
                variant={activeProject?.id === proj.id ? 'primary' : 'secondary'}
                onClick={() => selectProject(proj.id)}
              >
                {proj.name}
              </Button>
            ))}
          </div>
        </Card>
      ) : null}

      {filter !== 'events' ? (
        <Card className="section-card">
          <h3 style={{ marginBottom: '0.75rem' }}>
            Setup & Installation Jobs
            {activeProject ? ` — ${activeProject.name}` : ''}
          </h3>
          {sortedJobs.length === 0 ? (
            <EmptyState
              icon={<ActivityIcon size={20} />}
              title="No setup jobs yet"
              description="Run Guided Setup to install and verify an MCP integration."
            />
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.65rem' }}>
              {sortedJobs.map((job) => (
                <div
                  key={job.id}
                  style={{
                    display: 'flex',
                    justifyContent: 'space-between',
                    alignItems: 'flex-start',
                    gap: '0.75rem',
                    padding: '0.75rem',
                    borderRadius: '8px',
                    border: '1px solid rgba(255,255,255,0.08)',
                  }}
                >
                  <div>
                    <strong>{job.current_step || job.job_type}</strong>
                    <div className="text-muted" style={{ fontSize: '0.84rem' }}>
                      Updated {formatTimestamp(job.updated_at)} · Progress {job.progress_pct}%
                    </div>
                    {job.error_message ? (
                      <div style={{ color: '#f87171', fontSize: '0.85rem', marginTop: '0.25rem' }}>
                        {job.error_message}
                      </div>
                    ) : null}
                  </div>
                  <Badge tone={jobTone(job.status)}>{job.status}</Badge>
                </div>
              ))}
            </div>
          )}
        </Card>
      ) : null}

      {filter !== 'jobs' ? (
        <Card className="section-card">
          <h3 style={{ marginBottom: '0.75rem' }}>Workspace Activity Log</h3>
          {sortedEvents.length === 0 ? (
            <EmptyState
              icon={<ActivityIcon size={20} />}
              title="No activity recorded yet"
              description="Create a project, analyze requirements, or run an AI task to see activity here."
            />
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.65rem' }}>
              {sortedEvents.map((ev) => (
                <div
                  key={ev.id}
                  style={{
                    display: 'flex',
                    justifyContent: 'space-between',
                    alignItems: 'flex-start',
                    gap: '0.75rem',
                    padding: '0.75rem',
                    borderRadius: '8px',
                    border: '1px solid rgba(255,255,255,0.08)',
                  }}
                >
                  <div>
                    <strong>{ev.title}</strong>
                    {ev.detail ? (
                      <p className="text-muted" style={{ fontSize: '0.85rem', marginTop: '0.2rem' }}>
                        {ev.detail}
                      </p>
                    ) : null}
                    <span className="text-muted" style={{ fontSize: '0.8rem' }}>
                      {formatTimestamp(ev.timestamp)}
                    </span>
                  </div>
                  <Badge tone="neutral">{ev.type}</Badge>
                </div>
              ))}
            </div>
          )}
        </Card>
      ) : null}
    </div>
  );
}
