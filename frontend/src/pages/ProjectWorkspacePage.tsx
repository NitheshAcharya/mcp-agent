import {
  useEffect,
  useMemo,
  useState,
  type FormEvent,
  type ReactElement,
} from 'react';
import {
  ActivityIcon,
  Badge,
  Button,
  Card,
  CheckIcon,
  ChevronRightIcon,
  EmptyState,
  FlowIcon,
  InfoIcon,
  Input,
  LayersIcon,
  PlusIcon,
  SectionHeader,
  Select,
  SparklesIcon,
  Textarea,
  WorkspaceIcon,
  type BadgeTone,
} from '../components/ui';
import {
  ExecutionPanel,
  NewProjectModal,
  RecommendationsPanel,
  RequirementAnalysisPanel,
  SetupPlansPanel,
} from '../components/workspace';
import { OrchestrationView } from '../components/orchestration';
import '../components/workspace/workspace.css';
import { useAppState, useSetupPlanDraft } from '../hooks';
import {
  formatTimestamp,
  getErrorMessage,
  getProjectTypeLabel,
  PROJECT_TYPE_OPTIONS,
} from '../services';
import type {
  ProjectStatus,
  ProjectType,
  SelectedServerSummary,
  WorkspaceView,
} from '../types';

const STATUS_OPTIONS: ReadonlyArray<{ value: ProjectStatus; label: string }> = [
  { value: 'active', label: 'Active' },
  { value: 'draft', label: 'Draft' },
  { value: 'archived', label: 'Archived' },
];

const STATUS_BADGE_MAP: Record<
  ProjectStatus,
  { label: string; tone: BadgeTone }
> = {
  active: { label: 'Active', tone: 'success' },
  draft: { label: 'Draft', tone: 'neutral' },
  archived: { label: 'Archived', tone: 'warning' },
};

const VIEW_HEADER: Record<
  WorkspaceView,
  { title: string; subtitle: string }
> = {
  workspace: {
    title: 'Project Workspace',
    subtitle:
      'Shape your project brief and development goal, run AI requirement analysis, and shortlist MCP servers for setup planning.',
  },
  'setup-plans': {
    title: 'Setup Plans',
    subtitle:
      'Generate reviewable setup plans, inspect prerequisites, configuration and permissions, and approve plans before any local installation.',
  },
  execution: {
    title: 'Execution Monitor',
    subtitle:
      'Follow approved setup jobs through your Local Agent with live progress, step-by-step stages, and sanitised execution logs.',
  },
  orchestration: {
    title: 'Visual Orchestration',
    subtitle:
      'See how your project moves from requirements to discovery, setup planning, Local Agent execution, and connected MCP tools.',
  },
};

const WORKSPACE_STAGES: ReadonlyArray<{
  view: WorkspaceView;
  label: string;
  shortLabel: string;
}> = [
  { view: 'workspace', label: 'Project Brief & Discovery', shortLabel: 'Workspace' },
  { view: 'setup-plans', label: 'Setup Plans', shortLabel: 'Setup Plans' },
  { view: 'execution', label: 'Execution Monitor', shortLabel: 'Execution' },
  { view: 'orchestration', label: 'Visual Orchestration', shortLabel: 'Orchestration' },
];

function StageIcon({
  view,
  size = 16,
}: {
  view: WorkspaceView;
  size?: number;
}): ReactElement {
  switch (view) {
    case 'workspace':
      return <WorkspaceIcon size={size} />;
    case 'setup-plans':
      return <LayersIcon size={size} />;
    case 'execution':
      return <ActivityIcon size={size} />;
    case 'orchestration':
      return <FlowIcon size={size} />;
  }
}

export interface ProjectWorkspacePageProps {
  view?: WorkspaceView;
}

export function ProjectWorkspacePage({
  view = 'workspace',
}: ProjectWorkspacePageProps): ReactElement {
  const {
    projects,
    activeProject,
    mcpServers,
    backendHealth,
    apiReachable,
    isLoading,
    isRefreshing,
    error,
    refreshAll,
    refreshActivity,
    navigate,
    selectProject,
    updateProject,
  } = useAppState();

  const isBackendReady =
    apiReachable && backendHealth?.database.status === 'connected';

  const [newProjectOpen, setNewProjectOpen] = useState(false);

  const [nameDraft, setNameDraft] = useState('');
  const [projectTypeDraft, setProjectTypeDraft] = useState<ProjectType>('general');
  const [descriptionDraft, setDescriptionDraft] = useState('');
  const [statusDraft, setStatusDraft] = useState<ProjectStatus>('active');
  const [nameError, setNameError] = useState<string | undefined>(undefined);
  const [detailsError, setDetailsError] = useState<string | null>(null);
  const [detailsSaving, setDetailsSaving] = useState(false);
  const [detailsSaved, setDetailsSaved] = useState(false);

  const [goalDraft, setGoalDraft] = useState('');
  const [goalError, setGoalError] = useState<string | null>(null);
  const [goalSaving, setGoalSaving] = useState(false);
  const [goalSaved, setGoalSaved] = useState(false);
  const [showInitialPrompt, setShowInitialPrompt] = useState(false);
  const [analysisRevision, setAnalysisRevision] = useState(0);
  const [planRevision, setPlanRevision] = useState(0);

  const {
    selectedServers,
    selectedServerIds,
    toggleServer,
    removeServer,
    clearSelection,
  } = useSetupPlanDraft(activeProject?.id ?? null);

  useEffect(() => {
    setAnalysisRevision(0);
    setPlanRevision(0);
    if (!activeProject) {
      setNameDraft('');
      setProjectTypeDraft('general');
      setDescriptionDraft('');
      setStatusDraft('active');
      setGoalDraft('');
      setNameError(undefined);
      setDetailsError(null);
      setDetailsSaved(false);
      setGoalError(null);
      setGoalSaved(false);
      setShowInitialPrompt(false);
      return;
    }

    setNameDraft(activeProject.name);
    setProjectTypeDraft(activeProject.projectType);
    setDescriptionDraft(activeProject.description);
    setStatusDraft(activeProject.status);
    setGoalDraft(activeProject.developmentGoal);
    setNameError(undefined);
    setDetailsError(null);
    setDetailsSaved(false);
    setGoalError(null);
    setGoalSaved(false);
    setShowInitialPrompt(false);
  }, [activeProject?.id]);

  const projectOptions = useMemo(
    () =>
      projects.map((project) => ({
        value: project.id,
        label: project.name,
      })),
    [projects],
  );

  const handleToggleSelectServer = (
    serverId: string,
    serverMeta?: SelectedServerSummary,
  ) => {
    if (serverMeta) {
      toggleServer(serverMeta);
      return;
    }
    const catalog = mcpServers.find((server) => server.id === serverId);
    const summary: SelectedServerSummary = catalog
      ? {
          id: catalog.id,
          name: catalog.title?.trim() || catalog.name,
          packageName: catalog.packageName,
        }
      : { id: serverId, name: serverId };
    toggleServer(summary);
  };

  const handleOpenSetupPlanning = () => {
    navigate('setup-plans');
  };

  const handleSaveDetails = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!activeProject) return;

    const trimmedName = nameDraft.trim();
    if (!trimmedName) {
      setNameError('Project name is required.');
      setDetailsSaved(false);
      return;
    }

    setNameError(undefined);
    setDetailsError(null);
    setDetailsSaved(false);
    setDetailsSaving(true);

    try {
      await updateProject(activeProject.id, {
        name: trimmedName,
        projectType: projectTypeDraft,
        description: descriptionDraft.trim(),
        status: statusDraft,
      });
      setDetailsSaved(true);
    } catch (err) {
      setDetailsError(
        getErrorMessage(err, 'Failed to save project details.'),
      );
    } finally {
      setDetailsSaving(false);
    }
  };

  const handleSaveGoal = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!activeProject) return;

    setGoalError(null);
    setGoalSaved(false);
    setGoalSaving(true);

    try {
      await updateProject(activeProject.id, {
        developmentGoal: goalDraft.trim(),
      });
      setGoalSaved(true);
    } catch (err) {
      setGoalError(
        getErrorMessage(err, 'Failed to save development goal.'),
      );
    } finally {
      setGoalSaving(false);
    }
  };

  const header = VIEW_HEADER[view];

  return (
    <div className="page-stack ws-page" data-workspace-view={view}>
      <div className="page-header ws-page-header">
        <div className="page-header-copy">
          <h2 className="page-title">{header.title}</h2>
          <p className="page-subtitle">{header.subtitle}</p>
        </div>
        <div className="page-header-actions">
          <Button variant="secondary" onClick={() => navigate('dashboard')}>
            Back to Dashboard
          </Button>
          {view === 'setup-plans' ? (
            <Button
              variant="secondary"
              onClick={() => navigate('execution')}
            >
              <ActivityIcon size={16} />
              Execution Monitor
            </Button>
          ) : null}
          {view === 'execution' ? (
            <Button
              variant="secondary"
              onClick={() => navigate('setup-plans')}
            >
              <LayersIcon size={16} />
              Setup Plans
            </Button>
          ) : null}
          {view === 'orchestration' ? (
            <Button
              variant="secondary"
              onClick={() => navigate('workspace')}
            >
              <SparklesIcon size={16} />
              Open Workspace
            </Button>
          ) : null}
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

      {/* Project Selector */}
      <Card className="section-card ws-selector-card">
        <div className="workspace-selector-bar">
          <div className="workspace-selector-field">
            <Select
              label="Active Project"
              options={
                projectOptions.length > 0
                  ? projectOptions
                  : [
                      {
                        value: '',
                        label: isLoading
                          ? 'Loading projects…'
                          : 'No projects available',
                      },
                    ]
              }
              value={activeProject?.id ?? ''}
              disabled={projectOptions.length === 0}
              onChange={(event) => selectProject(event.target.value || null)}
            />
          </div>

          {activeProject ? (
            <div className="workspace-selector-meta">
              <Badge tone={STATUS_BADGE_MAP[activeProject.status].tone}>
                {STATUS_BADGE_MAP[activeProject.status].label}
              </Badge>
              <Badge tone="neutral">
                {getProjectTypeLabel(activeProject.projectType)}
              </Badge>
              <span className="text-caption text-muted">
                Last saved {formatTimestamp(activeProject.updatedAt)}
              </span>
            </div>
          ) : null}
        </div>
      </Card>

      {/* Workspace Stage Navigation Strip */}
      {isBackendReady && !isLoading ? (
        <nav className="ws-stage-nav" aria-label="Workspace views">
          {WORKSPACE_STAGES.map((stage, index) => {
            const isActive = stage.view === view;
            return (
              <div key={stage.view} className="ws-stage-nav-item">
                <button
                  type="button"
                  className={`ws-stage-tab ${isActive ? 'is-active' : ''}`}
                  aria-current={isActive ? 'page' : undefined}
                  onClick={() => navigate(stage.view)}
                >
                  <span className="ws-stage-tab-icon" aria-hidden="true">
                    <StageIcon view={stage.view} size={15} />
                  </span>
                  <span className="ws-stage-tab-copy">
                    <span className="ws-stage-tab-index">Step {index + 1}</span>
                    <span className="ws-stage-tab-label">{stage.label}</span>
                  </span>
                </button>
                {index < WORKSPACE_STAGES.length - 1 ? (
                  <span className="ws-stage-chevron" aria-hidden="true">
                    <ChevronRightIcon size={14} />
                  </span>
                ) : null}
              </div>
            );
          })}
        </nav>
      ) : null}

      {isLoading ? (
        <EmptyState
          icon={<WorkspaceIcon size={18} />}
          title="Loading workspace…"
          description="Fetching projects from the FastAPI backend."
        />
      ) : !isBackendReady ? (
        <EmptyState
          icon={<InfoIcon size={18} />}
          title={
            !apiReachable
              ? 'Backend API unreachable'
              : backendHealth?.database.status === 'not_configured'
                ? 'Database not configured'
                : 'Database unavailable'
          }
          description={
            error ||
            'Connect to the FastAPI backend and PostgreSQL database to edit projects.'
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
      ) : !activeProject ? (
        <EmptyState
          icon={<WorkspaceIcon size={18} />}
          title="No active project selected"
          description="Create a new project to edit project details, development goals, and project-scoped MCP integrations."
          action={
            <>
              <Button variant="primary" onClick={() => setNewProjectOpen(true)}>
                <PlusIcon size={16} />
                Create Project
              </Button>
              <Button variant="secondary" onClick={() => navigate('dashboard')}>
                Go to Dashboard
              </Button>
            </>
          }
        />
      ) : view === 'workspace' ? (
        <>
          {/* Editable Project Details & Development Goal */}
          <div className="page-grid-2 ws-brief-grid">
            <Card className="section-card ws-form-card">
              <SectionHeader
                title="Project Details"
                description="Changes persist to PostgreSQL via PATCH /api/v1/projects/{id}."
                badge={<Badge tone="neutral">Persisted</Badge>}
              />

              <form
                className="workspace-form-stack"
                onSubmit={(e) => void handleSaveDetails(e)}
                noValidate
              >
                {detailsError ? (
                  <div className="callout ai-callout-danger" role="alert">
                    <InfoIcon size={16} />
                    <span>{detailsError}</span>
                  </div>
                ) : null}

                <Input
                  label="Project Name"
                  value={nameDraft}
                  disabled={detailsSaving}
                  onChange={(event) => {
                    setNameDraft(event.target.value);
                    setDetailsSaved(false);
                    setDetailsError(null);
                    if (nameError && event.target.value.trim()) {
                      setNameError(undefined);
                    }
                  }}
                  error={nameError}
                  required
                />

                <Select
                  label="Project Type"
                  options={PROJECT_TYPE_OPTIONS.map((opt) => ({
                    value: opt.value,
                    label: opt.label,
                  }))}
                  value={projectTypeDraft}
                  disabled={detailsSaving}
                  onChange={(event) => {
                    setProjectTypeDraft(event.target.value as ProjectType);
                    setDetailsSaved(false);
                    setDetailsError(null);
                  }}
                />

                <Select
                  label="Workspace Status"
                  options={STATUS_OPTIONS}
                  value={statusDraft}
                  disabled={detailsSaving}
                  onChange={(event) => {
                    setStatusDraft(event.target.value as ProjectStatus);
                    setDetailsSaved(false);
                    setDetailsError(null);
                  }}
                />

                <Textarea
                  label="Description"
                  placeholder="Summarize the scope, target repositories, or team workflow..."
                  rows={4}
                  value={descriptionDraft}
                  disabled={detailsSaving}
                  onChange={(event) => {
                    setDescriptionDraft(event.target.value);
                    setDetailsSaved(false);
                    setDetailsError(null);
                  }}
                />

                <div className="workspace-save-row">
                  <Button
                    type="submit"
                    variant="primary"
                    disabled={detailsSaving}
                  >
                    {detailsSaving ? 'Saving…' : 'Save Project Details'}
                  </Button>
                  {detailsSaved ? (
                    <span className="workspace-saved-feedback" role="status">
                      <CheckIcon size={14} />
                      Saved to PostgreSQL
                    </span>
                  ) : null}
                </div>
              </form>
            </Card>

            <Card className="section-card ws-form-card">
              <SectionHeader
                title="User Development-Goal Input"
                description="Capture workflow requirements and boundaries that guide AI requirement analysis and MCP recommendations."
                badge={<Badge tone="info">Persisted Goal</Badge>}
              />

              <form
                className="workspace-form-stack"
                onSubmit={(e) => void handleSaveGoal(e)}
              >
                {goalError ? (
                  <div className="callout ai-callout-danger" role="alert">
                    <InfoIcon size={16} />
                    <span>{goalError}</span>
                  </div>
                ) : null}

                <Textarea
                  label="Development Goal"
                  placeholder="Describe the tools, data sources, read/write limits, and outcome expected from your MCP setup..."
                  rows={6}
                  hint="Saved to PostgreSQL and logged in activity_logs. Used as the default prompt for AI Requirement Analysis below."
                  value={goalDraft}
                  disabled={goalSaving}
                  onChange={(event) => {
                    setGoalDraft(event.target.value);
                    setGoalSaved(false);
                    setGoalError(null);
                  }}
                />

                {activeProject.naturalLanguagePrompt ? (
                  <div className="workspace-prompt-reference">
                    <div className="split-row">
                      <span className="ui-field-label">
                        Initial Natural-Language Request
                      </span>
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() =>
                          setShowInitialPrompt((current) => !current)
                        }
                      >
                        {showInitialPrompt
                          ? 'Hide Initial Request'
                          : 'Show Initial Request'}
                      </Button>
                    </div>
                    {showInitialPrompt ? (
                      <p className="workspace-prompt-reference-text">
                        {activeProject.naturalLanguagePrompt}
                      </p>
                    ) : null}
                  </div>
                ) : null}

                <div className="workspace-save-row">
                  <Button
                    type="submit"
                    variant="primary"
                    disabled={goalSaving}
                  >
                    {goalSaving ? 'Saving…' : 'Save Development Goal'}
                  </Button>
                  {goalSaved ? (
                    <span className="workspace-saved-feedback" role="status">
                      <CheckIcon size={14} />
                      Saved to PostgreSQL
                    </span>
                  ) : null}
                </div>
              </form>
            </Card>
          </div>

          <RequirementAnalysisPanel
            projectId={activeProject.id}
            defaultPrompt={
              goalDraft ||
              activeProject.naturalLanguagePrompt ||
              activeProject.description
            }
            onAnalysisSaved={() => {
              setAnalysisRevision((rev) => rev + 1);
              void refreshActivity();
            }}
          />

          <RecommendationsPanel
            projectId={activeProject.id}
            analysisRevision={analysisRevision}
            selectedServerIds={selectedServerIds}
            onToggleSelectServer={handleToggleSelectServer}
            onOpenSetupPlanning={handleOpenSetupPlanning}
            onDiscoveryCompleted={() => {
              void refreshActivity();
              void refreshAll();
            }}
          />
        </>
      ) : view === 'setup-plans' ? (
        <SetupPlansPanel
          projectId={activeProject.id}
          selectedServers={selectedServers}
          onClearSelection={clearSelection}
          onRemoveServer={removeServer}
          onOpenExecution={() => navigate('execution')}
          onPlansChanged={() => {
            setPlanRevision((rev) => rev + 1);
            void refreshActivity();
          }}
        />
      ) : view === 'execution' ? (
        <ExecutionPanel
          projectId={activeProject.id}
          planRevision={planRevision}
          onExecutionChanged={() => {
            void refreshActivity();
          }}
        />
      ) : (
        <OrchestrationView />
      )}

      <NewProjectModal
        open={newProjectOpen}
        onClose={() => setNewProjectOpen(false)}
      />
    </div>
  );
}
