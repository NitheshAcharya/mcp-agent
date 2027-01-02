import {
  useCallback,
  useEffect,
  useMemo,
  useState,
  type FormEvent,
  type ReactElement,
} from 'react';
import {
  ActivityIcon,
  AlertTriangleIcon,
  Badge,
  BoltIcon,
  Button,
  Card,
  CheckIcon,
  ClockIcon,
  CloseIcon,
  DashboardIcon,
  EmptyState,
  Modal,
  PlayIcon,
  RefreshIcon,
  Select,
  ShieldIcon,
  SparklesIcon,
  TerminalIcon,
  Textarea,
  type BadgeTone,
  type SelectOption,
} from '../components/ui';
import { useAppState } from '../hooks';
import {
  approveAgentTask,
  cancelAgentTask,
  createAgentTask,
  executeAgentTask,
  formatTimestamp,
  getAgentTask,
  getAiModels,
  getAiProviders,
  getErrorMessage,
  isAgentTaskActive,
  listProjectAgentTasks,
  rejectAgentTask,
  retryAgentTask,
} from '../services';
import type {
  AiProviderId,
  OperationCategory,
  ProviderInfo,
  ProviderModel,
  TaskApprovalStatus,
  TaskRun,
  TaskRunStatus,
  TaskStep,
} from '../types';
import './agentWorkspace.css';

const RUN_STATUS_META: Record<
  TaskRunStatus,
  { label: string; tone: BadgeTone }
> = {
  pending: { label: 'Pending', tone: 'neutral' },
  planning: { label: 'Planning', tone: 'info' },
  awaiting_approval: { label: 'Awaiting Approval', tone: 'warning' },
  running: { label: 'Running', tone: 'info' },
  completed: { label: 'Completed', tone: 'success' },
  failed: { label: 'Failed', tone: 'danger' },
  cancelled: { label: 'Cancelled', tone: 'neutral' },
};

const OPERATION_META: Record<
  OperationCategory,
  { label: string; tone: BadgeTone }
> = {
  read_only: { label: 'Read-Only', tone: 'info' },
  data_modification: { label: 'Data Modification', tone: 'warning' },
  destructive: { label: 'Destructive', tone: 'danger' },
  uncertain: { label: 'Uncertain', tone: 'warning' },
};

const APPROVAL_META: Record<
  TaskApprovalStatus,
  { label: string; tone: BadgeTone }
> = {
  not_required: { label: 'No Approval Needed', tone: 'neutral' },
  pending: { label: 'Pending Approval', tone: 'warning' },
  approved: { label: 'Approved', tone: 'success' },
  rejected: { label: 'Rejected', tone: 'danger' },
};

function getStepStatusMeta(status: string): { label: string; tone: BadgeTone } {
  switch (status) {
    case 'completed':
      return { label: 'Completed', tone: 'success' };
    case 'running':
      return { label: 'Running', tone: 'info' };
    case 'awaiting_approval':
      return { label: 'Awaiting Approval', tone: 'warning' };
    case 'failed':
      return { label: 'Failed', tone: 'danger' };
    case 'cancelled':
    case 'skipped':
      return { label: status.charAt(0).toUpperCase() + status.slice(1), tone: 'neutral' };
    default:
      return { label: 'Pending', tone: 'neutral' };
  }
}

function formatDuration(
  startedAt: string | null,
  completedAt: string | null,
): string | null {
  if (!startedAt) return null;
  const startMs = new Date(startedAt).getTime();
  if (Number.isNaN(startMs)) return null;
  const endMs = completedAt ? new Date(completedAt).getTime() : Date.now();
  if (Number.isNaN(endMs) || endMs < startMs) return null;
  const diffMs = endMs - startMs;
  if (diffMs < 1000) return `${diffMs}ms`;
  const seconds = diffMs / 1000;
  if (seconds < 60) return `${seconds.toFixed(1)}s`;
  const mins = Math.floor(seconds / 60);
  const remSec = Math.round(seconds % 60);
  return `${mins}m ${remSec}s`;
}

function formatJson(value: unknown): string {
  try {
    return JSON.stringify(value ?? {}, null, 2);
  } catch {
    return String(value);
  }
}

function upsertRunInList(runs: TaskRun[], updated: TaskRun): TaskRun[] {
  const idx = runs.findIndex((item) => item.id === updated.id);
  if (idx === -1) {
    return [updated, ...runs];
  }
  const next = [...runs];
  next[idx] = updated;
  return next;
}

export function AgentWorkspacePage(): ReactElement {
  const { activeProject, mcpServers, apiReachable, navigate } = useAppState();

  const [taskInput, setTaskInput] = useState('');
  const [taskError, setTaskError] = useState<string | null>(null);
  const [showAdvancedAi, setShowAdvancedAi] = useState(false);

  const [providers, setProviders] = useState<ProviderInfo[]>([]);
  const [selectedProvider, setSelectedProvider] = useState<string>('');
  const [models, setModels] = useState<ProviderModel[]>([]);
  const [selectedModel, setSelectedModel] = useState<string>('');
  const [providersLoading, setProvidersLoading] = useState(false);

  const [historyRuns, setHistoryRuns] = useState<TaskRun[]>([]);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [selectedRun, setSelectedRun] = useState<TaskRun | null>(null);

  const [isPlanning, setIsPlanning] = useState(false);
  const [isActionLoading, setIsActionLoading] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  const [approvalNotes, setApprovalNotes] = useState('');
  const [confirmDecision, setConfirmDecision] = useState<
    'approve' | 'reject' | null
  >(null);

  const [expandedOutputs, setExpandedOutputs] = useState<
    Record<string, boolean>
  >({});

  // Load AI providers
  useEffect(() => {
    if (!apiReachable) return undefined;
    const controller = new AbortController();
    setProvidersLoading(true);
    getAiProviders(controller.signal)
      .then((res) => {
        setProviders(res.providers);
        const preferred =
          res.providers.find(
            (p) => p.provider === res.default_provider && p.status === 'ready',
          ) ??
          res.providers.find((p) => p.status === 'ready') ??
          res.providers.find((p) => p.provider === res.default_provider) ??
          res.providers.find((p) => p.available) ??
          res.providers[0];
        if (preferred) {
          setSelectedProvider(preferred.provider);
          setSelectedModel(preferred.default_model || '');
        }
      })
      .catch(() => {
        // Ignore transient provider fetch errors; user can still submit with backend defaults
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setProvidersLoading(false);
        }
      });

    return () => controller.abort();
  }, [apiReachable]);

  // Load models when provider changes
  useEffect(() => {
    if (!apiReachable || !selectedProvider) return undefined;
    const controller = new AbortController();
    getAiModels(selectedProvider as AiProviderId, controller.signal)
      .then((res) => {
        setModels(res.models);
        if (res.models.length > 0) {
          const currentExists = res.models.some((m) => m.id === selectedModel);
          if (!currentExists) {
            setSelectedModel(res.models[0].id);
          }
        }
      })
      .catch(() => {
        setModels([]);
      });
    return () => controller.abort();
  }, [apiReachable, selectedProvider]);

  const loadHistory = useCallback(
    async (projectId: string, signal?: AbortSignal) => {
      setHistoryLoading(true);
      try {
        const runs = await listProjectAgentTasks(projectId, 25, signal);
        setHistoryRuns(runs);
        setSelectedRun((prev) => {
          if (prev && prev.project_id === projectId) {
            return runs.find((r) => r.id === prev.id) ?? runs[0] ?? null;
          }
          return runs[0] ?? null;
        });
      } catch (err) {
        if (!(err instanceof Error && err.name === 'AbortError')) {
          setActionError(
            getErrorMessage(err, 'Failed to load agent task history.'),
          );
        }
      } finally {
        if (!signal?.aborted) {
          setHistoryLoading(false);
        }
      }
    },
    [],
  );

  // Load project task history when active project changes
  useEffect(() => {
    if (!activeProject) {
      setHistoryRuns([]);
      setSelectedRun(null);
      return undefined;
    }
    const controller = new AbortController();
    setActionError(null);
    void loadHistory(activeProject.id, controller.signal);
    return () => controller.abort();
  }, [activeProject?.id, loadHistory]);

  // Live 2s polling while selectedRun is running or planning
  const selectedRunId = selectedRun?.id ?? null;
  const selectedRunStatus = selectedRun?.status ?? null;
  const shouldPoll =
    selectedRunId !== null &&
    selectedRunStatus !== null &&
    isAgentTaskActive(selectedRunStatus);

  useEffect(() => {
    if (!shouldPoll || !selectedRunId) return undefined;

    let cancelled = false;
    const intervalId = globalThis.setInterval(() => {
      void getAgentTask(selectedRunId)
        .then((fresh) => {
          if (cancelled) return;
          setSelectedRun(fresh);
          setHistoryRuns((prev) => upsertRunInList(prev, fresh));
        })
        .catch(() => {
          // Keep polling on transient errors until terminal state or unmount
        });
    }, 2000);

    return () => {
      cancelled = true;
      globalThis.clearInterval(intervalId);
    };
  }, [shouldPoll, selectedRunId]);

  const providerOptions: SelectOption[] = useMemo(() => {
    if (providers.length === 0) {
      return [{ value: '', label: providersLoading ? 'Loading providers…' : 'Backend default' }];
    }
    return providers.map((p) => ({
      value: p.provider,
      label: p.available
        ? `${p.display_name} (${p.provider_type})`
        : `${p.display_name} (${p.status})`,
    }));
  }, [providers, providersLoading]);

  const modelOptions: SelectOption[] = useMemo(() => {
    const activeProvider = providers.find((p) => p.provider === selectedProvider);
    if (models.length === 0) {
      const fallback = activeProvider?.default_model || '';
      return [
        {
          value: fallback,
          label: fallback || 'Provider default model',
        },
      ];
    }
    return models.map((m) => ({
      value: m.id,
      label: m.name || m.id,
    }));
  }, [models, providers, selectedProvider]);

  const handlePlanSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!activeProject) return;

    const trimmed = taskInput.trim();
    if (trimmed.length < 3) {
      setTaskError('Please enter a task description of at least 3 characters.');
      return;
    }

    setTaskError(null);
    setActionError(null);
    setIsPlanning(true);
    try {
      const run = await createAgentTask(activeProject.id, {
        user_task: trimmed,
        provider: selectedProvider || undefined,
        model: selectedModel || undefined,
      });
      setSelectedRun(run);
      setHistoryRuns((prev) => upsertRunInList(prev, run));
      setApprovalNotes('');
    } catch (err) {
      setActionError(getErrorMessage(err, 'Failed to plan agent task.'));
    } finally {
      setIsPlanning(false);
    }
  };

  const applyRunUpdate = (updated: TaskRun) => {
    setSelectedRun(updated);
    setHistoryRuns((prev) => upsertRunInList(prev, updated));
  };

  const handleConfirmDecision = async () => {
    if (!selectedRun || !confirmDecision) return;
    setIsActionLoading(true);
    setActionError(null);
    try {
      const notes = approvalNotes.trim() || undefined;
      const updated =
        confirmDecision === 'approve'
          ? await approveAgentTask(selectedRun.id, { notes })
          : await rejectAgentTask(selectedRun.id, { notes });
      applyRunUpdate(updated);
      setConfirmDecision(null);
      setApprovalNotes('');
    } catch (err) {
      setActionError(
        getErrorMessage(
          err,
          `Failed to ${confirmDecision} agent task plan.`,
        ),
      );
    } finally {
      setIsActionLoading(false);
    }
  };

  const handleExecute = async () => {
    if (!selectedRun) return;
    setIsActionLoading(true);
    setActionError(null);
    try {
      const updated = await executeAgentTask(selectedRun.id);
      applyRunUpdate(updated);
    } catch (err) {
      setActionError(getErrorMessage(err, 'Failed to execute agent task.'));
    } finally {
      setIsActionLoading(false);
    }
  };

  const handleCancel = async () => {
    if (!selectedRun) return;
    setIsActionLoading(true);
    setActionError(null);
    try {
      const updated = await cancelAgentTask(selectedRun.id);
      applyRunUpdate(updated);
    } catch (err) {
      setActionError(getErrorMessage(err, 'Failed to cancel agent task.'));
    } finally {
      setIsActionLoading(false);
    }
  };

  const handleRetry = async () => {
    if (!selectedRun) return;
    setIsActionLoading(true);
    setActionError(null);
    try {
      const updated = await retryAgentTask(selectedRun.id);
      applyRunUpdate(updated);
    } catch (err) {
      setActionError(getErrorMessage(err, 'Failed to retry agent task.'));
    } finally {
      setIsActionLoading(false);
    }
  };

  const toggleOutput = (stepId: string) => {
    setExpandedOutputs((prev) => ({
      ...prev,
      [stepId]: !prev[stepId],
    }));
  };

  if (!activeProject) {
    return (
      <div className="page-stack agent-workspace-page">
        <div className="page-header agent-header">
          <div className="page-header-copy">
            <div className="agent-eyebrow">
              <span className="agent-eyebrow-dot" aria-hidden="true" />
              <span>AI Agent</span>
            </div>
            <h2 className="page-title">AI Agent Workspace</h2>
            <p className="page-subtitle">
              Select or create a project to plan, approve, and execute MCP tool
              workflows.
            </p>
          </div>
        </div>
        <Card>
          <EmptyState
            icon={<BoltIcon size={24} />}
            title="No active project selected"
            description="Choose a project from the Dashboard to run natural-language AI agent tasks against its connected MCP servers."
            action={
              <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', justifyContent: 'center' }}>
                <Button variant="primary" onClick={() => navigate('guided')}>
                  <SparklesIcon size={15} />
                  Start Guided Setup
                </Button>
                <Button variant="secondary" onClick={() => navigate('dashboard')}>
                  <DashboardIcon size={15} />
                  Open Dashboard
                </Button>
              </div>
            }
          />
        </Card>
      </div>
    );
  }

  const orderedSteps: TaskStep[] = selectedRun
    ? [...(selectedRun.steps ?? [])].sort(
        (a, b) => a.step_index - b.step_index,
      )
    : [];

  const needsApproval =
    selectedRun !== null &&
    (selectedRun.approval_status === 'pending' ||
      selectedRun.status === 'awaiting_approval');

  const approvalSteps = orderedSteps.filter((step) => step.requires_approval);
  const stepsForReview =
    approvalSteps.length > 0 ? approvalSteps : orderedSteps;

  const isRunningOrPlanning =
    selectedRun !== null && isAgentTaskActive(selectedRun.status);

  const canExecute =
    selectedRun !== null &&
    !needsApproval &&
    !isRunningOrPlanning &&
    selectedRun.approval_status !== 'rejected' &&
    selectedRun.status !== 'completed' &&
    selectedRun.status !== 'failed' &&
    selectedRun.status !== 'cancelled';

  const canCancel =
    selectedRun !== null &&
    (selectedRun.status === 'running' ||
      selectedRun.status === 'planning' ||
      selectedRun.status === 'pending' ||
      selectedRun.status === 'awaiting_approval');

  const canRetry =
    selectedRun !== null &&
    (selectedRun.status === 'failed' || selectedRun.status === 'cancelled');

  const planSummaryText =
    selectedRun?.plan_summary ||
    selectedRun?.execution_plan?.plan_summary ||
    '';
  const requiredCaps =
    selectedRun?.execution_plan?.required_capabilities ?? [];
  const missingCaps =
    selectedRun?.execution_plan?.missing_capabilities ?? [];
  const isMissingConnectedTools =
    missingCaps.includes('connected_mcp_tools') ||
    /no eligible mcp tools|connected_mcp_tools/i.test(
      selectedRun?.error_message ?? '',
    );

  return (
    <div className="page-stack agent-workspace-page">
      <div className="page-header agent-header">
        <div className="page-header-copy">
          <div className="agent-eyebrow">
            <span className="agent-eyebrow-dot" aria-hidden="true" />
            <span>Autonomous MCP Orchestrator</span>
          </div>
          <h2 className="page-title">AI Agent Workspace</h2>
          <p className="page-subtitle">
            Plan multi-step MCP tool workflows for{' '}
            <strong>{activeProject.name}</strong>, review sensitive arguments,
            and monitor live execution.
          </p>
        </div>
        <div className="agent-header-actions">
          <Button
            variant="secondary"
            disabled={historyLoading}
            onClick={() => void loadHistory(activeProject.id)}
          >
            <RefreshIcon size={15} />
            {historyLoading ? 'Refreshing…' : 'Refresh Runs'}
          </Button>
        </div>
      </div>

      {actionError ? (
        <div className="agent-error-banner" role="alert">
          <AlertTriangleIcon size={16} />
          <span>{actionError}</span>
        </div>
      ) : null}

      <div className="agent-layout">
        <div className="agent-main-col">
          {/* A. Task Input */}
          <Card className="agent-card">
            <div className="agent-card-head">
              <div>
                <h3 className="agent-card-title">Task Input</h3>
                <p className="agent-card-subtitle">
                  Describe what you want the AI agent to accomplish using
                  connected MCP tools.
                </p>
              </div>
              <Badge tone="info">{activeProject.name}</Badge>
            </div>

            <form className="agent-form" onSubmit={handlePlanSubmit}>
              {mcpServers.length > 0 &&
              mcpServers.every((server) => !server.enabled) ? (
                <div className="agent-error-banner" role="note">
                  <AlertTriangleIcon size={16} />
                  <div style={{ flex: 1 }}>
                    <span>
                      No MCP integrations are enabled yet. Connect at least one
                      tool so the AI Agent can plan and execute actions.
                    </span>
                    <div
                      style={{
                        display: 'flex',
                        flexWrap: 'wrap',
                        gap: '0.5rem',
                        marginTop: '0.5rem',
                      }}
                    >
                      <Button
                        size="sm"
                        variant="secondary"
                        onClick={() => navigate('guided')}
                      >
                        Start Guided Setup
                      </Button>
                      <Button
                        size="sm"
                        variant="secondary"
                        onClick={() => navigate('integrations')}
                      >
                        Go to Integrations
                      </Button>
                    </div>
                  </div>
                </div>
              ) : null}
              <Textarea
                label="Natural-language task"
                placeholder="e.g., Inspect open GitHub pull requests, check failing checks, and summarize blockers."
                rows={3}
                value={taskInput}
                error={taskError ?? undefined}
                onChange={(e) => {
                  setTaskInput(e.target.value);
                  if (taskError && e.target.value.trim().length >= 3) {
                    setTaskError(null);
                  }
                }}
              />
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.45rem', marginTop: '0.25rem' }}>
                {[
                  ...(mcpServers.some((s) => s.name.toLowerCase().includes('github'))
                    ? ['Summarize open pull requests and recent repository activity.']
                    : []),
                  ...(mcpServers.some((s) => s.name.toLowerCase().includes('postgres'))
                    ? ['List available tables and describe the database schema.']
                    : []),
                  'Check what connected tools are available and summarize what you can do.',
                  'Inspect open issues and list the top priorities.',
                ]
                  .slice(0, 3)
                  .map((suggestion) => (
                    <button
                      key={suggestion}
                      type="button"
                      className="guided-example-chip"
                      style={{
                        padding: '0.35rem 0.65rem',
                        borderRadius: '999px',
                        border: '1px solid rgba(255,255,255,0.12)',
                        background: 'rgba(255,255,255,0.03)',
                        color: 'inherit',
                        fontSize: '0.8rem',
                        cursor: 'pointer',
                      }}
                      onClick={() => {
                        setTaskInput(suggestion);
                        setTaskError(null);
                      }}
                    >
                      {suggestion}
                    </button>
                  ))}
              </div>
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: '0.5rem', marginTop: '0.5rem' }}>
                <button
                  type="button"
                  onClick={() => setShowAdvancedAi((prev) => !prev)}
                  style={{
                    background: 'none',
                    border: 'none',
                    color: 'var(--text-muted, #9ca3af)',
                    fontSize: '0.82rem',
                    cursor: 'pointer',
                    padding: 0,
                  }}
                >
                  {showAdvancedAi
                    ? 'Hide AI model settings'
                    : `AI: ${selectedProvider || 'Auto'} (${selectedModel || 'Default'}) · Change`}
                </button>
                <div className="agent-submit-wrap">
                  <Button
                    type="submit"
                    variant="primary"
                    disabled={isPlanning || !apiReachable}
                  >
                    <SparklesIcon size={15} />
                    {isPlanning ? 'Planning…' : 'Plan Task'}
                  </Button>
                </div>
              </div>
              {showAdvancedAi ? (
                <div className="agent-form-controls">
                  <Select
                    label="AI Provider"
                    options={providerOptions}
                    value={selectedProvider}
                    onChange={(e) => {
                      const nextProvider = e.target.value;
                      setSelectedProvider(nextProvider);
                      const info = providers.find(
                        (p) => p.provider === nextProvider,
                      );
                      if (info?.default_model) {
                        setSelectedModel(info.default_model);
                      }
                    }}
                  />
                  <Select
                    label="Model"
                    options={modelOptions}
                    value={selectedModel}
                    onChange={(e) => setSelectedModel(e.target.value)}
                  />
                </div>
              ) : null}
            </form>
          </Card>

          {selectedRun ? (
            <>
              {/* E. AI Summary (prominent when present) */}
              {selectedRun.final_summary ? (
                <Card className="agent-card agent-summary-card">
                  <div className="agent-card-head">
                    <div className="agent-card-title-row">
                      <CheckIcon size={18} />
                      <h3 className="agent-card-title">AI Summary</h3>
                    </div>
                    <Badge tone="success">Final Result</Badge>
                  </div>
                  <p className="agent-summary-body">
                    {selectedRun.final_summary}
                  </p>
                </Card>
              ) : null}

              {/* Run-level error banner */}
              {selectedRun.error_message ? (
                <div className="agent-error-banner" role="alert">
                  <AlertTriangleIcon size={16} />
                  <div style={{ flex: 1 }}>
                    <span>{selectedRun.error_message}</span>
                    {isMissingConnectedTools ? (
                      <div
                        style={{
                          display: 'flex',
                          flexWrap: 'wrap',
                          gap: '0.5rem',
                          marginTop: '0.6rem',
                        }}
                      >
                        <Button
                          size="sm"
                          variant="secondary"
                          onClick={() => navigate('integrations')}
                        >
                          Go to Integrations
                        </Button>
                        <Button
                          size="sm"
                          variant="secondary"
                          onClick={() => navigate('setup-plans')}
                        >
                          Open Setup Plans
                        </Button>
                      </div>
                    ) : null}
                  </div>
                </div>
              ) : null}

              {/* C. Approval Interface */}
              {needsApproval ? (
                <div className="agent-approval-banner" role="region" aria-label="Security approval required">
                  <div className="agent-approval-head">
                    <div>
                      <h3 className="agent-approval-title">
                        <ShieldIcon size={17} />
                        <span>Security Review &amp; Approval Required</span>
                      </h3>
                      <p className="agent-approval-desc">
                        Review the exact MCP tools and arguments below before
                        approving execution.
                      </p>
                    </div>
                    <Badge tone="warning">Awaiting Approval</Badge>
                  </div>

                  <div className="agent-approval-list">
                    {stepsForReview.map((step) => {
                      const opMeta =
                        OPERATION_META[step.operation_category] ??
                        OPERATION_META.uncertain;
                      return (
                        <div key={step.id} className="agent-approval-item">
                          <div className="agent-approval-item-head">
                            <strong>
                              Step #{step.step_index}: {step.title}
                            </strong>
                            <div className="agent-step-badges">
                              {step.tool_name ? (
                                <Badge tone="info">
                                  <span className="agent-mono">
                                    {step.tool_name}
                                  </span>
                                </Badge>
                              ) : null}
                              <Badge tone={opMeta.tone}>{opMeta.label}</Badge>
                            </div>
                          </div>
                          <pre className="agent-code-block">
                            <code>{formatJson(step.arguments)}</code>
                          </pre>
                        </div>
                      );
                    })}
                  </div>

                  <Textarea
                    label="Approval Notes (optional)"
                    placeholder="Add review notes or conditions for this run…"
                    rows={2}
                    value={approvalNotes}
                    onChange={(e) => setApprovalNotes(e.target.value)}
                  />

                  <div className="agent-approval-actions">
                    <Button
                      variant="primary"
                      disabled={isActionLoading}
                      onClick={() => setConfirmDecision('approve')}
                    >
                      <CheckIcon size={15} />
                      Approve Plan &amp; Arguments
                    </Button>
                    <Button
                      variant="danger"
                      disabled={isActionLoading}
                      onClick={() => setConfirmDecision('reject')}
                    >
                      <CloseIcon size={15} />
                      Reject Plan
                    </Button>
                  </div>
                </div>
              ) : null}

              {/* B & D. Execution Plan & Live Monitor */}
              <Card className="agent-card">
                <div className="agent-card-head">
                  <div>
                    <div className="agent-card-title-row">
                      <h3 className="agent-card-title">
                        Execution Plan &amp; Monitor
                      </h3>
                      <Badge tone={RUN_STATUS_META[selectedRun.status].tone}>
                        {RUN_STATUS_META[selectedRun.status].label}
                      </Badge>
                      <Badge
                        tone={APPROVAL_META[selectedRun.approval_status].tone}
                      >
                        {APPROVAL_META[selectedRun.approval_status].label}
                      </Badge>
                    </div>
                    <p className="agent-card-subtitle">
                      {planSummaryText || selectedRun.user_task}
                    </p>
                  </div>
                  <div className="agent-monitor-actions">
                    <Button
                      variant="primary"
                      size="sm"
                      disabled={!canExecute || isActionLoading}
                      onClick={() => void handleExecute()}
                    >
                      <PlayIcon size={14} />
                      Execute Task
                    </Button>
                    {canCancel ? (
                      <Button
                        variant="danger"
                        size="sm"
                        disabled={isActionLoading}
                        onClick={() => void handleCancel()}
                      >
                        <CloseIcon size={14} />
                        Cancel Execution
                      </Button>
                    ) : null}
                    {canRetry ? (
                      <Button
                        variant="secondary"
                        size="sm"
                        disabled={isActionLoading}
                        onClick={() => void handleRetry()}
                      >
                        <RefreshIcon size={14} />
                        Retry
                      </Button>
                    ) : null}
                  </div>
                </div>

                <div className="agent-monitor-bar">
                  <div className="agent-monitor-meta">
                    <span>
                      Provider:{' '}
                      <strong className="agent-mono">
                        {selectedRun.provider || 'default'}
                      </strong>
                    </span>
                    <span>
                      Model:{' '}
                      <strong className="agent-mono">
                        {selectedRun.model_name || 'default'}
                      </strong>
                    </span>
                    <span>
                      Step Progress:{' '}
                      <strong>
                        {Math.min(
                          selectedRun.current_step_index,
                          orderedSteps.length,
                        )}{' '}
                        / {orderedSteps.length}
                      </strong>
                    </span>
                    {isRunningOrPlanning ? (
                      <Badge tone="info">
                        <ActivityIcon size={12} /> Polling every 2s
                      </Badge>
                    ) : null}
                  </div>
                </div>

                {requiredCaps.length > 0 || missingCaps.length > 0 ? (
                  <div className="agent-capabilities-row">
                    {requiredCaps.length > 0 ? (
                      <>
                        <span className="agent-capabilities-label">
                          Required:
                        </span>
                        {requiredCaps.map((cap) => (
                          <Badge key={`req-${cap}`} tone="info">
                            {cap}
                          </Badge>
                        ))}
                      </>
                    ) : null}
                    {missingCaps.length > 0 ? (
                      <>
                        <span className="agent-capabilities-label">
                          Missing:
                        </span>
                        {missingCaps.map((cap) => (
                          <Badge key={`miss-${cap}`} tone="danger">
                            {cap}
                          </Badge>
                        ))}
                      </>
                    ) : null}
                  </div>
                ) : null}

                {orderedSteps.length === 0 ? (
                  <EmptyState
                    icon={<ClockIcon size={20} />}
                    title="No steps planned yet"
                    description="Steps will appear here once planning completes."
                  />
                ) : (
                  <div className="agent-steps-list">
                    {orderedSteps.map((step) => {
                      const stepStatus = getStepStatusMeta(step.status);
                      const opMeta =
                        OPERATION_META[step.operation_category] ??
                        OPERATION_META.uncertain;
                      const duration = formatDuration(
                        step.started_at,
                        step.completed_at,
                      );
                      const hasOutput =
                        Boolean(step.raw_text_output) ||
                        (step.output_data !== null &&
                          step.output_data !== undefined);
                      const isOutputOpen = Boolean(expandedOutputs[step.id]);

                      return (
                        <div
                          key={step.id}
                          className={[
                            'agent-step-card',
                            step.status === 'running' ? 'is-running' : '',
                            step.status === 'failed' ? 'is-failed' : '',
                          ]
                            .filter(Boolean)
                            .join(' ')}
                        >
                          <div className="agent-step-head">
                            <div className="agent-step-title-group">
                              <span className="agent-step-index">
                                #{step.step_index}
                              </span>
                              <h4 className="agent-step-title">{step.title}</h4>
                            </div>
                            <div className="agent-step-badges">
                              <Badge tone={opMeta.tone}>{opMeta.label}</Badge>
                              <Badge tone={stepStatus.tone}>
                                {stepStatus.label}
                              </Badge>
                              {duration ? (
                                <Badge tone="neutral">{duration}</Badge>
                              ) : null}
                            </div>
                          </div>

                          <div className="agent-step-meta-grid">
                            <div className="agent-step-meta-item">
                              <span className="agent-step-meta-label">
                                Tool
                              </span>
                              <span className="agent-step-meta-value agent-mono">
                                {step.tool_name || step.step_type || '—'}
                              </span>
                            </div>
                            <div className="agent-step-meta-item">
                              <span className="agent-step-meta-label">
                                Server ID
                              </span>
                              <span className="agent-step-meta-value agent-mono">
                                {step.server_id || '—'}
                              </span>
                            </div>
                            <div className="agent-step-meta-item">
                              <span className="agent-step-meta-label">
                                Selection Reason
                              </span>
                              <span className="agent-step-meta-value">
                                {step.selection_reason || '—'}
                              </span>
                            </div>
                            <div className="agent-step-meta-item">
                              <span className="agent-step-meta-label">
                                Expected Effect
                              </span>
                              <span className="agent-step-meta-value">
                                {step.expected_effect || '—'}
                              </span>
                            </div>
                          </div>

                          {step.depends_on && step.depends_on.length > 0 ? (
                            <div className="agent-capabilities-row">
                              {step.depends_on.map((dep) => (
                                <Badge
                                  key={`${step.id}-dep-${dep}`}
                                  tone="neutral"
                                >
                                  Depends on Step #{dep}
                                </Badge>
                              ))}
                            </div>
                          ) : null}

                          <div>
                            <span className="agent-step-meta-label">
                              Arguments
                            </span>
                            <pre className="agent-code-block">
                              <code>{formatJson(step.arguments)}</code>
                            </pre>
                          </div>

                          {step.error_message ? (
                            <div className="agent-error-banner" role="alert">
                              <AlertTriangleIcon size={15} />
                              <span>{step.error_message}</span>
                            </div>
                          ) : null}

                          {hasOutput ? (
                            <div className="agent-output-stack">
                              <div className="agent-output-toggle">
                                <span className="agent-step-meta-label">
                                  Step Output
                                </span>
                                <Button
                                  variant="ghost"
                                  size="sm"
                                  onClick={() => toggleOutput(step.id)}
                                >
                                  <TerminalIcon size={14} />
                                  {isOutputOpen
                                    ? 'Hide Output'
                                    : 'View Output'}
                                </Button>
                              </div>
                              {isOutputOpen ? (
                                <div className="agent-output-stack">
                                  {step.raw_text_output ? (
                                    <pre className="agent-code-block">
                                      {step.raw_text_output}
                                    </pre>
                                  ) : null}
                                  {step.output_data !== null &&
                                  step.output_data !== undefined ? (
                                    <pre className="agent-code-block">
                                      <code>{formatJson(step.output_data)}</code>
                                    </pre>
                                  ) : null}
                                </div>
                              ) : null}
                            </div>
                          ) : null}
                        </div>
                      );
                    })}
                  </div>
                )}
              </Card>
            </>
          ) : (
            <Card>
              <EmptyState
                icon={<SparklesIcon size={22} />}
                title="No task run selected"
                description="Submit a natural-language task above to generate an execution plan, or select a past run from Execution History."
              />
            </Card>
          )}
        </div>

        {/* E. Execution History Sidebar */}
        <aside className="agent-history-col" aria-label="Execution History">
          <Card className="agent-card">
            <div className="agent-card-head">
              <div>
                <h3 className="agent-card-title">Execution History</h3>
                <p className="agent-card-subtitle">
                  Recent agent runs for {activeProject.name}
                </p>
              </div>
              <Badge tone="neutral">{historyRuns.length}</Badge>
            </div>

            {historyLoading && historyRuns.length === 0 ? (
              <p className="agent-card-subtitle">Loading task runs…</p>
            ) : historyRuns.length === 0 ? (
              <EmptyState
                icon={<ClockIcon size={20} />}
                title="No past runs"
                description="Planned and executed agent tasks for this project will appear here."
              />
            ) : (
              <div className="agent-history-list">
                {historyRuns.map((run) => {
                  const statusMeta = RUN_STATUS_META[run.status];
                  const isSelected = selectedRun?.id === run.id;
                  return (
                    <button
                      key={run.id}
                      type="button"
                      className={[
                        'agent-history-item',
                        isSelected ? 'is-selected' : '',
                      ]
                        .filter(Boolean)
                        .join(' ')}
                      onClick={() => setSelectedRun(run)}
                    >
                      <div className="agent-history-item-top">
                        <Badge tone={statusMeta.tone}>{statusMeta.label}</Badge>
                        <span className="agent-history-time">
                          {formatTimestamp(run.created_at)}
                        </span>
                      </div>
                      <p className="agent-history-task">{run.user_task}</p>
                    </button>
                  );
                })}
              </div>
            )}
          </Card>
        </aside>
      </div>

      {/* Approval / Rejection Confirmation Modal */}
      <Modal
        open={confirmDecision !== null}
        onClose={() => {
          if (!isActionLoading) setConfirmDecision(null);
        }}
        title={
          confirmDecision === 'approve'
            ? 'Approve Execution Plan & Arguments'
            : 'Reject Execution Plan'
        }
        subtitle={
          confirmDecision === 'approve'
            ? 'Confirm that you have reviewed the tool calls and arguments and authorize execution.'
            : 'Confirm that you want to reject this execution plan.'
        }
        footer={
          <>
            <Button
              variant="secondary"
              disabled={isActionLoading}
              onClick={() => setConfirmDecision(null)}
            >
              Cancel
            </Button>
            <Button
              variant={confirmDecision === 'approve' ? 'primary' : 'danger'}
              disabled={isActionLoading}
              onClick={() => void handleConfirmDecision()}
            >
              {isActionLoading
                ? 'Submitting…'
                : confirmDecision === 'approve'
                  ? 'Confirm Approval'
                  : 'Confirm Rejection'}
            </Button>
          </>
        }
      >
        <p className="agent-card-subtitle">
          {confirmDecision === 'approve'
            ? `This will approve ${stepsForReview.length} step(s) for "${selectedRun?.user_task ?? ''}".`
            : `This will mark the plan for "${selectedRun?.user_task ?? ''}" as rejected and prevent execution.`}
        </p>
      </Modal>
    </div>
  );
}
