import { useMemo, type ReactElement } from 'react';
import { formatTimestamp } from '../../services';
import type { ExecutionJob, McpServer } from '../../types';
import {
  ActivityIcon,
  AlertTriangleIcon,
  ArrowRightIcon,
  Badge,
  Button,
  Card,
  ClockIcon,
  EmptyState,
  PlayIcon,
  ProgressBar,
  RefreshIcon,
} from '../ui';
import {
  clampProgress,
  getJobServerLabel,
  getJobStatusMeta,
  humanizeToken,
} from './dashboardMeta';

export interface RecentExecutionsCardProps {
  jobs: ReadonlyArray<ExecutionJob>;
  loading: boolean;
  error: string | null;
  hasActiveProject: boolean;
  servers: ReadonlyArray<McpServer>;
  onRetry: () => void;
  onOpenExecution: () => void;
}

function jobTimestamp(job: ExecutionJob): number {
  const raw = job.updated_at || job.created_at;
  const parsed = Date.parse(raw);
  return Number.isNaN(parsed) ? 0 : parsed;
}

export function RecentExecutionsCard({
  jobs,
  loading,
  error,
  hasActiveProject,
  servers,
  onRetry,
  onOpenExecution,
}: RecentExecutionsCardProps): ReactElement {
  const recentJobs = useMemo(
    () =>
      [...jobs].sort((a, b) => jobTimestamp(b) - jobTimestamp(a)).slice(0, 5),
    [jobs],
  );

  return (
    <Card className="dash-panel-card dash-executions-card" padding="md">
      <div className="dash-card-head">
        <div className="dash-card-title-group">
          <span className="dash-icon-box dash-icon-amber" aria-hidden="true">
            <ActivityIcon size={16} />
          </span>
          <div>
            <h3 className="dash-card-title">Recent Execution Activity</h3>
            <p className="dash-card-subtitle">
              Newest jobs from approved setup plans in the active project.
            </p>
          </div>
        </div>
        <Button size="sm" variant="ghost" onClick={onOpenExecution}>
          Execution monitor
          <ArrowRightIcon size={13} />
        </Button>
      </div>

      {!hasActiveProject ? (
        <EmptyState
          icon={<PlayIcon size={18} />}
          title="No active project"
          description="Select or create a project on the Dashboard to track its execution jobs."
        />
      ) : loading ? (
        <div className="dash-loading-rows" aria-busy="true">
          {Array.from({ length: 3 }).map((_, index) => (
            <div key={index} className="dash-loading-row" aria-hidden="true">
              <span className="dash-skeleton-line is-title" />
              <span className="dash-skeleton-line" />
              <span className="dash-skeleton-block is-bar" />
            </div>
          ))}
          <span className="sr-only">Loading execution jobs…</span>
        </div>
      ) : error ? (
        <div className="dash-panel-state is-error" role="alert">
          <AlertTriangleIcon size={18} />
          <div>
            <span className="dash-panel-state-title">
              Execution jobs unavailable
            </span>
            <span className="dash-panel-state-copy">{error}</span>
          </div>
          <Button size="sm" variant="secondary" onClick={onRetry}>
            <RefreshIcon size={14} />
            Retry
          </Button>
        </div>
      ) : recentJobs.length === 0 ? (
        <EmptyState
          icon={<PlayIcon size={18} />}
          title="No execution jobs yet"
          description="Approve a setup plan and launch it through the Local Agent to see live progress here."
          action={
            <Button size="sm" variant="secondary" onClick={onOpenExecution}>
              Open Execution Monitor
            </Button>
          }
        />
      ) : (
        <ul className="dash-exec-list">
          {recentJobs.map((job) => {
            const statusMeta = getJobStatusMeta(job.status);
            const progress = clampProgress(job.progress_pct);
            const label = getJobServerLabel(job, servers);
            const timestamp = job.updated_at || job.created_at;
            const isFailed = job.status === 'failed';
            const needsAction = job.status === 'requires_user_action';

            return (
              <li
                key={job.id}
                className={`dash-exec-item is-${job.status}`}
              >
                <div className="dash-exec-head">
                  <div className="dash-exec-title-group">
                    <span
                      className="dash-icon-box dash-icon-sm dash-icon-amber"
                      aria-hidden="true"
                    >
                      <PlayIcon size={13} />
                    </span>
                    <div className="dash-exec-title-text">
                      <span className="dash-exec-title">{label}</span>
                      <span className="dash-exec-type">
                        {humanizeToken(job.job_type || 'execution_job')}
                      </span>
                    </div>
                  </div>
                  <Badge tone={statusMeta.tone}>{statusMeta.label}</Badge>
                </div>

                <div className="dash-exec-progress-row">
                  <ProgressBar
                    value={progress}
                    tone={statusMeta.tone}
                    size="sm"
                    label={`Execution progress for ${label}`}
                    className="dash-exec-progress"
                  />
                  <span className="dash-exec-progress-value">
                    {Math.round(progress)}%
                  </span>
                </div>

                <div className="dash-exec-meta">
                  {job.current_step ? (
                    <span>Step: {humanizeToken(job.current_step)}</span>
                  ) : null}
                  <span className="dash-exec-time">
                    <ClockIcon size={11} />
                    Updated {formatTimestamp(timestamp)}
                  </span>
                </div>

                {isFailed ? (
                  <div className="dash-exec-alert is-danger" role="note">
                    <AlertTriangleIcon size={13} />
                    <span>
                      {job.error_message || 'Execution failed.'}
                    </span>
                  </div>
                ) : null}
                {needsAction ? (
                  <div className="dash-exec-alert is-warning" role="note">
                    <AlertTriangleIcon size={13} />
                    <span>
                      {job.error_message ||
                        'User action required before this job can continue.'}
                    </span>
                  </div>
                ) : null}
              </li>
            );
          })}
        </ul>
      )}
    </Card>
  );
}
