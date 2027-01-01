import { useMemo, useState, type ReactElement } from 'react';
import {
  ActivityIcon,
  Badge,
  Button,
  Card,
  EmptyState,
  InfoIcon,
  RefreshIcon,
  Select,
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
    case 'queued':
    case 'pending':
    case 'requires_user_action':
      return 'warning';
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
    isLoading,
    isRefreshing,
    error,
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

  const isRefreshingView = isRefreshing || insights.isAnyLoading;
  const isInitialLoading =
    isLoading ||
    (isBackendReady && Boolean(activeProject) && insights.jobsLoading && sortedJobs.length === 0);

  const handleRefresh = () => {
    void refreshAll();
    void insights.refresh();
  };

  const projectOptions = projects.map((project) => ({
    value: project.id,
    label: project.name,
  }));

  return (
    <div className="page-stack">
      <div className="page-header">
        <div className="page-header-copy">
          <h2 className="page-title">Activity History</h2>
          <p className="page-subtitle">
            Review projects, AI analyses, MCP recommendations, setup jobs,
            execution results, and workspace events persisted in PostgreSQL.
          </p>
        </div>
        <div className="page-header-actions">
          <Button
            variant="secondary"
            disabled={isRefreshingView}
            onClick={handleRefresh}
          >
            <RefreshIcon size={15} />
            {isRefreshingView ? 'Refreshing…' : 'Refresh'}
          </Button>
          <Button variant="primary" onClick={() => navigate('guided')}>
            <SparklesIcon size={15} />
            Guided Setup
          </Button>
        </div>
      </div>

      {isInitialLoading ? (
        <Card className="section-card">
          <EmptyState
            icon={<ActivityIcon size={20} />}
            title="Loading activity…"
            description="Fetching persisted projects, setup jobs, and workspace events from the backend."
          />
        </Card>
      ) : !isBackendReady ? (
        <Card className="section-card">
          <EmptyState
            icon={<InfoIcon size={20} />}
            title={
              !apiReachable
                ? 'Backend API unreachable'
                : backendHealth?.database.status === 'not_configured'
                  ? 'Database not configured'
                  : 'Database unavailable'
            }
            description={
              error ||
              backendHealth?.database.message ||
              'Connect the FastAPI backend and PostgreSQL database to view activity history.'
            }
            action={
              <Button
                variant="primary"
                disabled={isRefreshingView}
                onClick={handleRefresh}
              >
                <RefreshIcon size={15} />
                {isRefreshingView ? 'Retrying…' : 'Retry Connection'}
              </Button>
            }
          />
        </Card>
      ) : (
        <>
          {error ? (
            <div className="callout ai-callout-danger" role="alert">
              <InfoIcon size={16} />
              <div className="ai-callout-content">
                <strong>Activity Refresh Failed</strong>
                <span>{error}</span>
              </div>
            </div>
          ) : null}

          <Card className="section-card">
            <div className="split-row">
              <div>
                <h3>Project Filter</h3>
                <span className="text-caption text-muted">
                  Setup and execution jobs below are scoped to the selected project.
                </span>
              </div>
              {projects.length > 0 ? (
                <Select
                  aria-label="Select project to filter activity"
                  options={projectOptions}
                  value={activeProject?.id ?? projects[0].id}
                  disabled={isRefreshingView}
                  onChange={(event) => selectProject(event.target.value)}
                />
              ) : null}
            </div>
          </Card>

          <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
            <Button
              size="sm"
              variant={filter === 'all' ? 'primary' : 'secondary'}
              aria-pressed={filter === 'all'}
              onClick={() => setFilter('all')}
            >
              All ({sortedJobs.length + sortedEvents.length})
            </Button>
            <Button
              size="sm"
              variant={filter === 'jobs' ? 'primary' : 'secondary'}
              aria-pressed={filter === 'jobs'}
              onClick={() => setFilter('jobs')}
            >
              Setup &amp; Execution Jobs ({sortedJobs.length})
            </Button>
            <Button
              size="sm"
              variant={filter === 'events' ? 'primary' : 'secondary'}
              aria-pressed={filter === 'events'}
              onClick={() => setFilter('events')}
            >
              Workspace Events ({sortedEvents.length})
            </Button>
          </div>

          {filter !== 'events' ? (
            <Card className="section-card">
              <h3 style={{ marginBottom: '0.75rem' }}>
                Setup &amp; Execution Jobs
                {activeProject ? ` — ${activeProject.name}` : ''}
              </h3>
              {insights.jobsLoading && sortedJobs.length === 0 ? (
                <EmptyState
                  icon={<ActivityIcon size={20} />}
                  title="Loading setup jobs…"
                  description="Fetching setup plans, installation health, and execution jobs for the selected project."
                />
              ) : insights.jobsError ? (
                <div className="callout ai-callout-danger" role="alert">
                  <InfoIcon size={16} />
                  <div className="ai-callout-content">
                    <strong>Unable to Load Setup &amp; Execution Jobs</strong>
                    <span>{insights.jobsError}</span>
                  </div>
                </div>
              ) : !activeProject ? (
                <EmptyState
                  icon={<ActivityIcon size={20} />}
                  title="No project selected"
                  description="Create or select a project to view its setup and execution jobs."
                />
              ) : sortedJobs.length === 0 ? (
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
                        border: '1px solid var(--border-default, rgba(255,255,255,0.08))',
                      }}
                    >
                      <div>
                        <strong>{job.current_step || job.job_type}</strong>
                        <div className="text-muted" style={{ fontSize: '0.84rem' }}>
                          Updated {formatTimestamp(job.updated_at)} · Progress{' '}
                          {job.progress_pct}%
                        </div>
                        {job.error_message ? (
                          <div
                            style={{
                              color: 'var(--status-danger-text, #f87171)',
                              fontSize: '0.85rem',
                              marginTop: '0.25rem',
                            }}
                          >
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
                  {sortedEvents.map((event) => (
                    <div
                      key={event.id}
                      style={{
                        display: 'flex',
                        justifyContent: 'space-between',
                        alignItems: 'flex-start',
                        gap: '0.75rem',
                        padding: '0.75rem',
                        borderRadius: '8px',
                        border: '1px solid var(--border-default, rgba(255,255,255,0.08))',
                      }}
                    >
                      <div>
                        <strong>{event.title}</strong>
                        {event.detail ? (
                          <p
                            className="text-muted"
                            style={{ fontSize: '0.85rem', marginTop: '0.2rem' }}
                          >
                            {event.detail}
                          </p>
                        ) : null}
                        <span className="text-muted" style={{ fontSize: '0.8rem' }}>
                          {formatTimestamp(event.timestamp)}
                        </span>
                      </div>
                      <Badge tone="neutral">{event.type}</Badge>
                    </div>
                  ))}
                </div>
              )}
            </Card>
          ) : null}
        </>
      )}
    </div>
  );
}
