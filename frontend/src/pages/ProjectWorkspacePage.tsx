import {
  useEffect,
  useMemo,
  useState,
  type FormEvent,
  type ReactElement,
} from 'react';
import {
  Badge,
  Button,
  Card,
  CheckIcon,
  EmptyState,
  InfoIcon,
  Input,
  PlusIcon,
  SectionHeader,
  Select,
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
import '../components/workspace/workspace.css';
import { useAppState } from '../hooks';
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

export function ProjectWorkspacePage(): ReactElement {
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
  const [selectedServerIds, setSelectedServerIds] = useState<string[]>([]);
  const [selectedServerMetaMap, setSelectedServerMetaMap] = useState<
    Record<string, SelectedServerSummary>
  >({});

  useEffect(() => {
    setAnalysisRevision(0);
    setPlanRevision(0);
    setSelectedServerIds([]);
    setSelectedServerMetaMap({});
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

  const selectedServers = useMemo<SelectedServerSummary[]>(() => {
    const byId = new Map(mcpServers.map((server) => [server.id, server]));
    return selectedServerIds.map((id) => {
      const meta = selectedServerMetaMap[id];
      if (meta) return meta;
      const catalog = byId.get(id);
      if (catalog) {
        return {
          id: catalog.id,
          name: catalog.name,
          packageName: catalog.packageName,
        };
      }
      return { id, name: id };
    });
  }, [selectedServerIds, selectedServerMetaMap, mcpServers]);

  const handleToggleSelectServer = (
    serverId: string,
    serverMeta?: SelectedServerSummary,
  ) => {
    setSelectedServerIds((prev) =>
      prev.includes(serverId)
        ? prev.filter((id) => id !== serverId)
        : [...prev, serverId],
    );
    if (serverMeta) {
      setSelectedServerMetaMap((prev) => ({
        ...prev,
        [serverId]: serverMeta,
      }));
    }
  };

  const handleOpenSetupPlanning = () => {
    const target = document.getElementById('setup-plans-section');
    target?.scrollIntoView({ behavior: 'smooth', block: 'start' });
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

  return (
    <div className="page-stack">
      <div className="page-header">
        <div className="page-header-copy">
          <h2 className="page-title">Project Workspace</h2>
          <p className="page-subtitle">
            Edit persisted project metadata, save your development goal to
            PostgreSQL, run AI requirement analysis, and discover ranked MCP
            server recommendations.
          </p>
        </div>
        <div className="page-header-actions">
          <Button variant="secondary" onClick={() => navigate('dashboard')}>
            Back to Dashboard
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

      {/* Project Selector */}
      <Card className="section-card">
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
      ) : (
        <>
          {/* Editable Project Details & Development Goal */}
          <div className="page-grid-2">
            <Card className="section-card">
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
                  <div
                    className="callout"
                    role="alert"
                    style={{
                      backgroundColor: 'var(--status-danger-bg)',
                      borderColor: 'var(--status-danger-border)',
                      color: 'var(--status-danger-text)',
                    }}
                  >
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

            <Card className="section-card">
              <SectionHeader
                title="User Development-Goal Input"
                description="Capture workflow requirements and boundaries for future MCP recommendations."
                badge={<Badge tone="info">Persisted Goal</Badge>}
              />

              <form
                className="workspace-form-stack"
                onSubmit={(e) => void handleSaveGoal(e)}
              >
                {goalError ? (
                  <div
                    className="callout"
                    role="alert"
                    style={{
                      backgroundColor: 'var(--status-danger-bg)',
                      borderColor: 'var(--status-danger-border)',
                      color: 'var(--status-danger-text)',
                    }}
                  >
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

          {/* Phase 4: Live AI Requirement Analysis */}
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

          {/* Phase 5: Live MCP Server Discovery & Recommendations */}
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

          {/* Phase 6: Setup Plans & Approval Interface */}
          <SetupPlansPanel
            projectId={activeProject.id}
            selectedServers={selectedServers}
            onClearSelection={() => setSelectedServerIds([])}
            onPlansChanged={() => {
              setPlanRevision((rev) => rev + 1);
              void refreshActivity();
            }}
          />

          {/* Phase 7: Local Execution & Agent Status */}
          <ExecutionPanel
            projectId={activeProject.id}
            planRevision={planRevision}
            onExecutionChanged={() => {
              void refreshActivity();
            }}
          />
        </>
      )}

      <NewProjectModal
        open={newProjectOpen}
        onClose={() => setNewProjectOpen(false)}
      />
    </div>
  );
}
