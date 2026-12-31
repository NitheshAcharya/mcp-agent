import { useMemo, useState, type FormEvent, type ReactElement } from 'react';
import {
  ArrowRightIcon,
  Badge,
  Button,
  Card,
  EmptyState,
  InfoIcon,
  Modal,
  PlusIcon,
  SectionHeader,
  SparklesIcon,
  Textarea,
  TrashIcon,
  WorkspaceIcon,
  type BadgeTone,
} from '../components/ui';
import { ActivityFeed, NewProjectModal } from '../components/workspace';
import '../components/workspace/workspace.css';
import { useAppState } from '../hooks';
import { formatTimestamp, getErrorMessage, getProjectTypeLabel } from '../services';
import type { Project, ProjectStatus } from '../types';

const PROMPT_EXAMPLES: ReadonlyArray<{ label: string; prompt: string }> = [
  {
    label: 'PR & Slack Triage',
    prompt:
      'Monitor open TypeScript pull requests, summarize failing CI checks, and prepare daily Slack triage notes without modifying branches.',
  },
  {
    label: 'Postgres Schema Audit',
    prompt:
      'Inspect staging PostgreSQL table schemas and index usage in read-only mode, then document findings in Notion.',
  },
  {
    label: 'Figma Token Drift',
    prompt:
      'Compare Figma design tokens against repository CSS variables and draft Linear follow-up tickets for mismatches.',
  },
];

const STATUS_BADGE_MAP: Record<
  ProjectStatus,
  { label: string; tone: BadgeTone }
> = {
  active: { label: 'Active', tone: 'success' },
  draft: { label: 'Draft', tone: 'neutral' },
  archived: { label: 'Archived', tone: 'warning' },
};

function deriveProjectTitle(prompt: string): string {
  const normalized = prompt.replace(/\s+/g, ' ').trim();
  if (!normalized) {
    return 'New MCP Request';
  }
  const firstClause = normalized.split(/[\r\n.!?]/)[0]?.trim() || normalized;
  if (firstClause.length <= 48) {
    return firstClause;
  }
  const sliced = firstClause.slice(0, 45);
  const lastSpace = sliced.lastIndexOf(' ');
  const cleanCut = lastSpace > 20 ? sliced.slice(0, lastSpace) : sliced;
  return `${cleanCut.trimEnd()}…`;
}

export function DashboardPage(): ReactElement {
  const {
    projects,
    activeProject,
    activeProjectId,
    mcpServers,
    activityLog,
    backendHealth,
    apiReachable,
    isLoading,
    isRefreshing,
    isMutating,
    error,
    refreshAll,
    navigate,
    selectProject,
    createProject,
    deleteProject,
  } = useAppState();

  const [promptInput, setPromptInput] = useState('');
  const [promptError, setPromptError] = useState<string | null>(null);
  const [newProjectOpen, setNewProjectOpen] = useState(false);
  const [projectToDelete, setProjectToDelete] = useState<Project | null>(null);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  const isBackendReady =
    apiReachable && backendHealth?.database.status === 'connected';

  const sortedProjects = useMemo(
    () =>
      [...projects].sort(
        (a, b) => Date.parse(b.updatedAt) - Date.parse(a.updatedAt),
      ),
    [projects],
  );

  const activeStatusCount = useMemo(
    () => projects.filter((project) => project.status === 'active').length,
    [projects],
  );

  const enabledIntegrationsCount = useMemo(
    () => mcpServers.filter((server) => server.enabled).length,
    [mcpServers],
  );

  const handlePromptSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const trimmedPrompt = promptInput.trim();
    if (!trimmedPrompt) {
      return;
    }

    setPromptError(null);
    try {
      await createProject({
        name: deriveProjectTitle(trimmedPrompt),
        description: 'Created from a natural-language workspace request.',
        projectType: 'general',
        naturalLanguagePrompt: trimmedPrompt,
        developmentGoal: trimmedPrompt,
        openWorkspace: true,
      });
      setPromptInput('');
    } catch (err) {
      setPromptError(getErrorMessage(err, 'Failed to create project.'));
    }
  };

  const handleConfirmDelete = async () => {
    if (!projectToDelete) return;
    setDeleteError(null);
    try {
      await deleteProject(projectToDelete.id);
      setProjectToDelete(null);
    } catch (err) {
      setDeleteError(getErrorMessage(err, 'Failed to delete project.'));
    }
  };

  return (
    <div className="page-stack">
      <div className="page-header">
        <div className="page-header-copy">
          <h2 className="page-title">Workspace Overview</h2>
          <p className="page-subtitle">
            Manage MCP workspaces persisted in PostgreSQL, capture natural-language
            goals, and review live backend activity logs.
          </p>
        </div>
        <div className="page-header-actions">
          <Button
            variant="secondary"
            disabled={isRefreshing || isLoading}
            onClick={() => void refreshAll()}
          >
            {isRefreshing ? 'Refreshing…' : 'Refresh'}
          </Button>
          <Button variant="secondary" onClick={() => navigate('discover')}>
            Explore MCP Catalog
          </Button>
          <Button
            variant="primary"
            disabled={!isBackendReady}
            onClick={() => setNewProjectOpen(true)}
          >
            <PlusIcon size={16} />
            New Project
          </Button>
        </div>
      </div>

      {!isLoading && !isBackendReady ? (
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
              'Start the FastAPI backend and ensure DATABASE_URL points to a reachable PostgreSQL database to load persisted projects.'
            }
            action={
              <Button
                variant="primary"
                disabled={isRefreshing}
                onClick={() => void refreshAll()}
              >
                {isRefreshing ? 'Retrying…' : 'Retry Connection'}
              </Button>
            }
          />
        </Card>
      ) : null}

      {/* 4 KPI Summary Cards */}
      <div className="page-grid-4">
        <Card className="kpi-card">
          <span className="kpi-label">Total Projects</span>
          <span className="kpi-value">{isLoading ? '—' : projects.length}</span>
          <span className="kpi-meta">
            {isLoading
              ? 'Loading from backend…'
              : `${activeStatusCount} active · ${projects.length - activeStatusCount} other`}
          </span>
          <div className="workspace-kpi-link">
            <Button
              size="sm"
              variant="ghost"
              disabled={!isBackendReady}
              onClick={() => setNewProjectOpen(true)}
            >
              Create Project
              <PlusIcon size={14} />
            </Button>
          </div>
        </Card>

        <Card className="kpi-card">
          <span className="kpi-label">Active Workspace</span>
          <span className="kpi-value">
            {isLoading
              ? '—'
              : activeProject
                ? activeProject.name
                : 'None selected'}
          </span>
          <span className="kpi-meta">
            {activeProject
              ? `Updated ${formatTimestamp(activeProject.updatedAt)}`
              : 'Select or create a workspace project'}
          </span>
          <div className="workspace-kpi-link">
            <Button
              size="sm"
              variant="ghost"
              disabled={!isBackendReady}
              onClick={() =>
                activeProject ? navigate('workspace') : setNewProjectOpen(true)
              }
            >
              {activeProject ? 'Open Workspace' : 'New Project'}
              <ArrowRightIcon size={14} />
            </Button>
          </div>
        </Card>

        <Card className="kpi-card">
          <span className="kpi-label">Project Integrations</span>
          <span className="kpi-value">
            {isLoading ? '—' : `${enabledIntegrationsCount} / ${mcpServers.length}`}
          </span>
          <span className="kpi-meta">
            {activeProject
              ? `Enabled on ${activeProject.name}`
              : 'Select a project to manage toggles'}
          </span>
          <div className="workspace-kpi-link">
            <Button
              size="sm"
              variant="ghost"
              onClick={() => navigate('integrations')}
            >
              Manage Integrations
              <ArrowRightIcon size={14} />
            </Button>
          </div>
        </Card>

        <Card className="kpi-card">
          <span className="kpi-label">Activity Log Events</span>
          <span className="kpi-value">{isLoading ? '—' : activityLog.length}</span>
          <span className="kpi-meta">Persisted in PostgreSQL activity_logs</span>
          <div className="workspace-kpi-link">
            <Button
              size="sm"
              variant="ghost"
              onClick={() => navigate('settings')}
            >
              System Status
              <ArrowRightIcon size={14} />
            </Button>
          </div>
        </Card>
      </div>

      {/* Natural-Language Project Request Input */}
      <Card className="section-card">
        <SectionHeader
          title="Natural-Language Project Request"
          description="Describe your workflow goal to create a persisted project workspace in PostgreSQL."
          badge={<Badge tone="info">Backend Persistence</Badge>}
        />

        <form
          className="workspace-prompt-form"
          onSubmit={(e) => void handlePromptSubmit(e)}
        >
          {promptError ? (
            <div
              className="callout"
              role="alert"
              style={{
                backgroundColor: 'var(--status-danger-bg)',
                borderColor: 'var(--status-danger-border)',
                color: 'var(--status-danger-text)',
              }}
            >
              <span>{promptError}</span>
            </div>
          ) : null}

          <Textarea
            label="What would you like to build or automate?"
            placeholder="Describe what you want to build or automate with MCP tools..."
            rows={3}
            value={promptInput}
            disabled={!isBackendReady || isMutating}
            onChange={(event) => {
              setPromptInput(event.target.value);
              if (promptError) setPromptError(null);
            }}
          />

          <div className="workspace-example-bar">
            <span className="workspace-example-label">Fill a sample:</span>
            {PROMPT_EXAMPLES.map((example) => (
              <Button
                key={example.label}
                size="sm"
                variant="secondary"
                disabled={!isBackendReady || isMutating}
                onClick={() => setPromptInput(example.prompt)}
              >
                <SparklesIcon size={14} />
                {example.label}
              </Button>
            ))}
          </div>

          <div className="workspace-form-footer">
            <div className="callout">
              <InfoIcon size={16} />
              <span>
                Saves your request to PostgreSQL as the starting development goal
                and opens Project Workspace. AI requirement analysis runs in a future
                phase.
              </span>
            </div>
            <Button
              type="submit"
              variant="primary"
              disabled={!isBackendReady || !promptInput.trim() || isMutating}
            >
              {isMutating ? 'Creating…' : 'Create Project from Request'}
              <ArrowRightIcon size={16} />
            </Button>
          </div>
        </form>
      </Card>

      {/* Recent Projects & Recent Activity */}
      <div className="page-split-main">
        <Card className="section-card">
          <SectionHeader
            title="Projects"
            description="Workspaces loaded from FastAPI and sorted by most recent update."
            badge={<Badge tone="neutral">{sortedProjects.length} total</Badge>}
            actions={
              <Button
                size="sm"
                variant="secondary"
                disabled={!isBackendReady}
                onClick={() => setNewProjectOpen(true)}
              >
                <PlusIcon size={14} />
                New Project
              </Button>
            }
          />

          {isLoading ? (
            <EmptyState
              icon={<WorkspaceIcon size={18} />}
              title="Loading projects…"
              description="Fetching persisted workspaces from the FastAPI backend."
            />
          ) : sortedProjects.length === 0 ? (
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
                  <Button
                    variant="primary"
                    onClick={() => setNewProjectOpen(true)}
                  >
                    <PlusIcon size={16} />
                    Create Project
                  </Button>
                ) : (
                  <Button
                    variant="primary"
                    disabled={isRefreshing}
                    onClick={() => void refreshAll()}
                  >
                    {isRefreshing ? 'Retrying…' : 'Retry Connection'}
                  </Button>
                )
              }
            />
          ) : (
            <div className="item-list">
              {sortedProjects.map((project) => {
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
                      isActive ? 'is-active-project' : '',
                    ]
                      .filter(Boolean)
                      .join(' ')}
                  >
                    <div className="project-list-header">
                      <div className="project-list-title-group">
                        <div className="badge-row">
                          <span className="project-list-title">{project.name}</span>
                          {isActive ? (
                            <Badge tone="info">Current Workspace</Badge>
                          ) : null}
                        </div>
                        <div className="badge-row">
                          <Badge tone={statusMeta.tone}>{statusMeta.label}</Badge>
                          <Badge tone="neutral">
                            {getProjectTypeLabel(project.projectType)}
                          </Badge>
                          <span className="text-caption text-muted">
                            Updated {formatTimestamp(project.updatedAt)}
                          </span>
                        </div>
                      </div>

                      <div className="action-row">
                        <Button
                          size="sm"
                          variant={isActive ? 'primary' : 'secondary'}
                          onClick={() => {
                            selectProject(project.id);
                            navigate('workspace');
                          }}
                        >
                          Open Workspace
                          <ArrowRightIcon size={14} />
                        </Button>
                        <Button
                          size="sm"
                          variant="danger"
                          disabled={isMutating}
                          aria-label={`Delete ${project.name}`}
                          onClick={() => {
                            setDeleteError(null);
                            setProjectToDelete(project);
                          }}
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

        <Card className="section-card">
          <SectionHeader
            title="Recent Activity"
            description="Persisted backend activity_logs for project and integration changes."
            badge={<Badge tone="neutral">{activityLog.length} events</Badge>}
          />
          <ActivityFeed items={activityLog} />
        </Card>
      </div>

      <NewProjectModal
        open={newProjectOpen}
        onClose={() => setNewProjectOpen(false)}
      />

      <Modal
        open={Boolean(projectToDelete)}
        onClose={() => {
          if (!isMutating) {
            setProjectToDelete(null);
            setDeleteError(null);
          }
        }}
        title="Delete Project"
        subtitle="Permanently deletes this project from PostgreSQL."
        footer={
          <>
            <Button
              variant="ghost"
              disabled={isMutating}
              onClick={() => {
                setProjectToDelete(null);
                setDeleteError(null);
              }}
            >
              Cancel
            </Button>
            <Button
              variant="danger"
              disabled={isMutating}
              onClick={() => void handleConfirmDelete()}
            >
              <TrashIcon size={16} />
              {isMutating ? 'Deleting…' : 'Delete Project'}
            </Button>
          </>
        }
      >
        {deleteError ? (
          <div
            className="callout"
            role="alert"
            style={{
              backgroundColor: 'var(--status-danger-bg)',
              borderColor: 'var(--status-danger-border)',
              color: 'var(--status-danger-text)',
            }}
          >
            <span>{deleteError}</span>
          </div>
        ) : null}
        <p className="text-secondary">
          Are you sure you want to delete{' '}
          <strong>{projectToDelete?.name}</strong>? This removes the project and
          its project-scoped integrations from the backend database.
        </p>
      </Modal>
    </div>
  );
}
