import { useMemo, useState, type FormEvent, type ReactElement } from 'react';
import {
  ActivityIcon,
  ArrowRightIcon,
  Badge,
  Button,
  Card,
  DiscoverIcon,
  EmptyState,
  InfoIcon,
  Modal,
  PlusIcon,
  RefreshIcon,
  SparklesIcon,
  Textarea,
  TrashIcon,
} from '../components/ui';
import { ActivityFeed, NewProjectModal } from '../components/workspace';
import {
  DashboardKpiRow,
  IntegrationHealthCard,
  LocalAgentCard,
  ProjectsCard,
  RecentExecutionsCard,
  SystemPulseCard,
  WorkflowOverview,
  deriveAgentState,
} from '../components/dashboard';
import '../components/workspace/workspace.css';
import './dashboard.css';
import { useAppState, useProjectInsights } from '../hooks';
import { getErrorMessage, isExecutionJobActive } from '../services';
import type { Project } from '../types';
import { GUIDED_INITIAL_GOAL_KEY } from './GuidedSetupPage';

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

  const isBackendReady =
    apiReachable && backendHealth?.database.status === 'connected';

  const insights = useProjectInsights(activeProject?.id ?? null, isBackendReady);

  const [promptInput, setPromptInput] = useState('');
  const [promptError, setPromptError] = useState<string | null>(null);
  const [newProjectOpen, setNewProjectOpen] = useState(false);
  const [projectToDelete, setProjectToDelete] = useState<Project | null>(null);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  const sortedProjects = useMemo(
    () =>
      [...projects].sort(
        (a, b) => Date.parse(b.updatedAt) - Date.parse(a.updatedAt),
      ),
    [projects],
  );

  const enabledIntegrationsCount = useMemo(
    () => mcpServers.filter((server) => server.enabled).length,
    [mcpServers],
  );

  const verifiedCount = useMemo(
    () =>
      mcpServers.filter(
        (server) => server.verifiedStatus.toLowerCase() === 'verified',
      ).length,
    [mcpServers],
  );

  const categoryCount = useMemo(
    () =>
      new Set(
        mcpServers
          .map((server) => server.category)
          .filter((category) => Boolean(category)),
      ).size,
    [mcpServers],
  );

  const activeJobsCount = useMemo(
    () => insights.jobs.filter((job) => isExecutionJobActive(job.status)).length,
    [insights.jobs],
  );

  const agentState = useMemo(
    () =>
      deriveAgentState(
        insights.agentsStatus,
        insights.agentsLoading,
        insights.agentsError,
      ),
    [insights.agentsStatus, insights.agentsLoading, insights.agentsError],
  );

  const refreshEverything = () => {
    void refreshAll();
    void insights.refresh();
  };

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
    <div className="page-stack dashboard-page">
      <div className="page-header dash-header">
        <div className="page-header-copy">
          <div className="dash-eyebrow">
            <span className="dash-eyebrow-dot" aria-hidden="true" />
            <span>Command Center</span>
          </div>
          <h2 className="page-title">Workspace Overview</h2>
          <p className="page-subtitle">
            Orchestrate MCP workspaces from one command center — describe a goal,
            track analysis and discovery, review setup plans, and monitor Local
            Agent execution.
          </p>
        </div>
        <div className="page-header-actions dash-header-actions">
          <Button
            variant="secondary"
            disabled={isRefreshing || isLoading}
            onClick={refreshEverything}
          >
            <RefreshIcon size={15} />
            {isRefreshing ? 'Refreshing…' : 'Refresh'}
          </Button>
          <Button variant="secondary" onClick={() => navigate('discover')}>
            <DiscoverIcon size={15} />
            Explore MCP Catalog
          </Button>
          <Button
            variant="secondary"
            onClick={() => navigate('guided')}
          >
            <SparklesIcon size={15} />
            Guided Setup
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

      {isBackendReady && !isLoading && enabledIntegrationsCount === 0 ? (
        <Card className="section-card">
          <div className="guided-recovery-item">
            <div>
              <strong>Next step: Connect your first MCP tool</strong>
              <p className="text-muted" style={{ marginTop: '0.25rem' }}>
                No integrations are enabled yet. Use Guided Setup to connect a
                tool in plain English before running AI Agent tasks.
              </p>
            </div>
            <Button variant="primary" onClick={() => navigate('guided')}>
              <SparklesIcon size={15} />
              Start Guided Setup
            </Button>
          </div>
        </Card>
      ) : null}

      {!isLoading && !isBackendReady ? (
        <Card className="section-card dash-offline-card">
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
                onClick={refreshEverything}
              >
                <RefreshIcon size={15} />
                {isRefreshing ? 'Retrying…' : 'Retry Connection'}
              </Button>
            }
          />
        </Card>
      ) : null}

      {/* Hero command bar + system pulse */}
      <div className="dash-command-grid">
        <Card className="dash-hero-card" padding="lg">
          <div className="dash-hero-backdrop" aria-hidden="true" />
          <div className="dash-hero-content">
            <div className="dash-hero-head">
              <span className="dash-icon-box dash-icon-violet" aria-hidden="true">
                <SparklesIcon size={17} />
              </span>
              <div>
                <div className="badge-row">
                  <h3 className="dash-hero-title">
                    Build a workspace from natural language
                  </h3>
                  <Badge tone="info">AI workspace builder</Badge>
                </div>
                <p className="dash-hero-subtitle">
                  Describe the outcome you need. The request is saved to
                  PostgreSQL as the project&apos;s development goal and opens the
                  Project Workspace ready for requirement analysis.
                </p>
              </div>
            </div>

            <form
              className="dash-prompt-form"
              onSubmit={(e) => void handlePromptSubmit(e)}
            >
              {promptError ? (
                <div className="dash-form-error" role="alert">
                  <span>{promptError}</span>
                </div>
              ) : null}

              <Textarea
                label="What would you like to build or automate?"
                placeholder="Describe what you want to build or automate with MCP tools..."
                rows={4}
                value={promptInput}
                disabled={!isBackendReady || isMutating}
                onChange={(event) => {
                  setPromptInput(event.target.value);
                  if (promptError) setPromptError(null);
                }}
              />

              <div className="dash-example-bar">
                <span className="dash-example-label">Try an example:</span>
                <div className="dash-example-list">
                  {PROMPT_EXAMPLES.map((example) => (
                    <Button
                      key={example.label}
                      size="sm"
                      variant="secondary"
                      className="dash-example-chip"
                      disabled={!isBackendReady || isMutating}
                      onClick={() => setPromptInput(example.prompt)}
                    >
                      <SparklesIcon size={13} />
                      {example.label}
                    </Button>
                  ))}
                </div>
              </div>

              <div className="dash-form-footer">
                <div className="dash-form-note">
                  <InfoIcon size={15} />
                  <span>
                    Use Guided Setup for automatic discovery, defaults, and
                    one-click installation, or create a workspace manually.
                  </span>
                </div>
                <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
                  <Button
                    type="button"
                    variant="secondary"
                    disabled={!isBackendReady || !promptInput.trim() || isMutating}
                    onClick={() => {
                      window.sessionStorage.setItem(
                        GUIDED_INITIAL_GOAL_KEY,
                        promptInput.trim(),
                      );
                      setPromptInput('');
                      navigate('guided');
                    }}
                  >
                    <SparklesIcon size={15} />
                    Start Guided Setup
                  </Button>
                  <Button
                    type="submit"
                    variant="primary"
                    disabled={
                      !isBackendReady || !promptInput.trim() || isMutating
                    }
                  >
                    {isMutating ? 'Creating…' : 'Create Project from Request'}
                    <ArrowRightIcon size={16} />
                  </Button>
                </div>
              </div>
            </form>
          </div>
        </Card>

        <SystemPulseCard
          apiReachable={apiReachable}
          backendHealth={backendHealth}
          backendLoading={isLoading}
          catalogCount={mcpServers.length}
          catalogLoading={isLoading}
          agentsStatus={insights.agentsStatus}
          agentsLoading={insights.agentsLoading}
          agentsError={insights.agentsError}
          isRefreshing={isRefreshing}
          onRetry={refreshEverything}
          onOpenSettings={() => navigate('settings')}
        />
      </div>

      <DashboardKpiRow
        isLoading={isLoading}
        isBackendReady={isBackendReady}
        categoryCount={categoryCount}
        catalogTotal={mcpServers.length}
        verifiedCount={verifiedCount}
        enabledCount={enabledIntegrationsCount}
        activeProject={activeProject}
        activeJobsCount={activeJobsCount}
        totalJobs={insights.jobs.length}
        jobsLoading={insights.jobsLoading}
        jobsError={insights.jobsError}
        agentState={agentState}
        onBrowseCatalog={() => navigate('discover')}
        onManageIntegrations={() => navigate('integrations')}
        onOpenWorkspace={() => navigate('workspace')}
        onCreateProject={() => setNewProjectOpen(true)}
        onOpenExecution={() => navigate('execution')}
      />

      <WorkflowOverview
        activeProject={activeProject}
        servers={mcpServers}
        insights={insights}
        isBackendReady={isBackendReady}
        isLoading={isLoading}
        onNavigate={navigate}
      />

      {/* Integration health + Local Agent */}
      <div className="dash-two-col">
        <IntegrationHealthCard
          servers={mcpServers}
          isLoading={isLoading}
          isBackendReady={isBackendReady}
          isRefreshing={isRefreshing}
          onManageIntegrations={() => navigate('integrations')}
          onBrowseCatalog={() => navigate('discover')}
          onRetry={refreshEverything}
        />
        <LocalAgentCard
          agentsStatus={insights.agentsStatus}
          loading={insights.agentsLoading}
          error={insights.agentsError}
          isBackendReady={isBackendReady}
          onRetry={() => void insights.refresh()}
          onOpenExecution={() => navigate('execution')}
        />
      </div>

      {/* Recent execution activity + backend activity timeline */}
      <div className="dash-two-col dash-two-col-even">
        <RecentExecutionsCard
          jobs={insights.jobs}
          loading={insights.jobsLoading}
          error={insights.jobsError}
          hasActiveProject={Boolean(activeProject)}
          servers={mcpServers}
          onRetry={() => void insights.refresh()}
          onOpenExecution={() => navigate('execution')}
        />
        <Card className="dash-panel-card dash-activity-card" padding="md">
          <div className="dash-card-head">
            <div className="dash-card-title-group">
              <span className="dash-icon-box dash-icon-cyan" aria-hidden="true">
                <ActivityIcon size={16} />
              </span>
              <div>
                <h3 className="dash-card-title">Recent Backend Activity</h3>
                <p className="dash-card-subtitle">
                  Persisted activity_logs for project and integration changes.
                </p>
              </div>
            </div>
            <Badge tone="neutral">{activityLog.length} events</Badge>
          </div>
          <ActivityFeed items={activityLog} maxItems={8} />
        </Card>
      </div>

      <ProjectsCard
        projects={sortedProjects}
        activeProjectId={activeProjectId}
        isLoading={isLoading}
        isBackendReady={isBackendReady}
        isMutating={isMutating}
        isRefreshing={isRefreshing}
        onOpenProject={(project) => {
          selectProject(project.id);
          navigate('workspace');
        }}
        onCreateProject={() => setNewProjectOpen(true)}
        onRequestDelete={(project) => {
          setDeleteError(null);
          setProjectToDelete(project);
        }}
        onRetry={refreshEverything}
      />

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
