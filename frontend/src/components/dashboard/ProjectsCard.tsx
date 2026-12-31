import type { ReactElement } from 'react';
import { formatTimestamp, getProjectTypeLabel } from '../../services';
import type { Project, ProjectStatus } from '../../types';
import {
  ArrowRightIcon,
  Badge,
  Button,
  Card,
  ClockIcon,
  EmptyState,
  PlusIcon,
  RefreshIcon,
  TrashIcon,
  WorkspaceIcon,
  type BadgeTone,
} from '../ui';

export interface ProjectsCardProps {
  projects: ReadonlyArray<Project>;
  activeProjectId: string | null;
  isLoading: boolean;
  isBackendReady: boolean;
  isMutating: boolean;
  isRefreshing: boolean;
  onOpenProject: (project: Project) => void;
  onCreateProject: () => void;
  onRequestDelete: (project: Project) => void;
  onRetry: () => void;
}

const STATUS_BADGE_MAP: Record<ProjectStatus, { label: string; tone: BadgeTone }> = {
  active: { label: 'Active', tone: 'success' },
  draft: { label: 'Draft', tone: 'neutral' },
  archived: { label: 'Archived', tone: 'warning' },
};

export function ProjectsCard({
  projects,
  activeProjectId,
  isLoading,
  isBackendReady,
  isMutating,
  isRefreshing,
  onOpenProject,
  onCreateProject,
  onRequestDelete,
  onRetry,
}: ProjectsCardProps): ReactElement {
  return (
    <Card className="dash-panel-card dash-projects-card" padding="md">
      <div className="dash-card-head">
        <div className="dash-card-title-group">
          <span className="dash-icon-box dash-icon-violet" aria-hidden="true">
            <WorkspaceIcon size={16} />
          </span>
          <div>
            <h3 className="dash-card-title">Projects</h3>
            <p className="dash-card-subtitle">
              Workspaces persisted in PostgreSQL, sorted by most recent update.
            </p>
          </div>
        </div>
        <div className="dash-card-head-actions">
          <Badge tone="neutral">{projects.length} total</Badge>
          <Button
            size="sm"
            variant="secondary"
            disabled={!isBackendReady}
            onClick={onCreateProject}
          >
            <PlusIcon size={14} />
            New Project
          </Button>
        </div>
      </div>

      {isLoading ? (
        <div className="dash-project-skeleton-list" aria-busy="true">
          {Array.from({ length: 3 }).map((_, index) => (
            <div key={index} className="dash-project-skeleton" aria-hidden="true">
              <span className="dash-skeleton-line is-title" />
              <span className="dash-skeleton-line is-short" />
              <span className="dash-skeleton-line" />
            </div>
          ))}
          <span className="sr-only">Loading projects…</span>
        </div>
      ) : projects.length === 0 ? (
        <EmptyState
          icon={<WorkspaceIcon size={18} />}
          title={
            isBackendReady ? 'No projects created yet' : 'Projects unavailable'
          }
          description={
            isBackendReady
              ? 'Create your first project to start capturing development goals and configuring MCP integrations.'
              : 'Connect to the backend API and PostgreSQL database to view or create projects.'
          }
          action={
            isBackendReady ? (
              <Button variant="primary" onClick={onCreateProject}>
                <PlusIcon size={16} />
                Create Project
              </Button>
            ) : (
              <Button
                variant="primary"
                disabled={isRefreshing}
                onClick={onRetry}
              >
                <RefreshIcon size={15} />
                {isRefreshing ? 'Retrying…' : 'Retry Connection'}
              </Button>
            )
          }
        />
      ) : (
        <div className="item-list dash-project-list">
          {projects.map((project) => {
            const isActive = project.id === activeProjectId;
            const statusMeta = STATUS_BADGE_MAP[project.status];
            const summary =
              project.developmentGoal ||
              project.naturalLanguagePrompt ||
              project.description ||
              'No description or development goal recorded yet.';

            return (
              <div
                key={project.id}
                className={[
                  'project-list-item',
                  'dash-project-item',
                  isActive ? 'is-active-project' : '',
                ]
                  .filter(Boolean)
                  .join(' ')}
              >
                <div className="project-list-header">
                  <div className="project-list-title-group">
                    <div className="badge-row">
                      <span className="project-list-title">{project.name}</span>
                      {isActive ? <Badge tone="info">Current Workspace</Badge> : null}
                    </div>
                    <div className="badge-row">
                      <Badge tone={statusMeta.tone}>{statusMeta.label}</Badge>
                      <Badge tone="neutral">
                        {getProjectTypeLabel(project.projectType)}
                      </Badge>
                      <span className="dash-project-updated">
                        <ClockIcon size={12} />
                        Updated {formatTimestamp(project.updatedAt)}
                      </span>
                    </div>
                  </div>

                  <div className="action-row dash-project-actions">
                    <Button
                      size="sm"
                      variant={isActive ? 'primary' : 'secondary'}
                      onClick={() => onOpenProject(project)}
                    >
                      Open Workspace
                      <ArrowRightIcon size={14} />
                    </Button>
                    <Button
                      size="sm"
                      variant="danger"
                      disabled={isMutating}
                      aria-label={`Delete ${project.name}`}
                      onClick={() => onRequestDelete(project)}
                    >
                      <TrashIcon size={14} />
                      Delete
                    </Button>
                  </div>
                </div>

                <p className="project-list-summary">{summary}</p>
              </div>
            );
          })}
        </div>
      )}
    </Card>
  );
}
