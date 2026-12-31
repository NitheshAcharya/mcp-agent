import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactElement,
} from 'react';
import {
  ApiError,
  cancelExecutionJob,
  formatTimestamp,
  getAgentsStatus,
  getErrorMessage,
  isExecutionJobActive,
  listProjectExecutionJobs,
  listProjectSetupPlans,
  retryExecutionJob,
} from '../../services';
import type {
  AgentsStatusResponse,
  ExecutionJob,
  ExecutionJobLogEntry,
  ExecutionJobStatus,
  LocalAgent,
  SetupPlan,
} from '../../types';
import {
  ActivityIcon,
  AlertTriangleIcon,
  Badge,
  Button,
  Card,
  CheckIcon,
  ClockIcon,
  EmptyState,
  InfoIcon,
  PlayIcon,
  ProgressBar,
  RefreshIcon,
  SectionHeader,
  ServerIcon,
  TerminalIcon,
  type BadgeTone,
} from '../ui';
import { ExecutionConfirmModal } from './ExecutionConfirmModal';
import { COMPLEXITY_META, INSTALL_METHOD_META } from './SetupPlanDetailModal';

export interface ExecutionPanelProps {
  projectId: string;
  planRevision?: number;
  onExecutionChanged?: () => void;
}

const POLL_INTERVAL_MS = 3000;
const CAPABILITY_ORDER = ['npm', 'pypi', 'docker', 'remote', 'keyring'] as const;

const JOB_STATUS_META: Record<
  ExecutionJobStatus,
  { label: string; tone: BadgeTone }
> = {
  pending: { label: 'Pending', tone: 'neutral' },
  queued: { label: 'Queued', tone: 'warning' },
  agent_connected: { label: 'Agent Connected', tone: 'info' },
  validating: { label: 'Validating', tone: 'info' },
  installing: { label: 'Installing', tone: 'info' },
  configuring: { label: 'Configuring', tone: 'info' },
  verifying: { label: 'Verifying', tone: 'info' },
  running: { label: 'Running', tone: 'info' },
  completed: { label: 'Completed', tone: 'success' },
  succeeded: { label: 'Succeeded', tone: 'success' },
  failed: { label: 'Failed', tone: 'danger' },
  cancelled: { label: 'Cancelled', tone: 'neutral' },
  requires_user_action: { label: 'Action Required', tone: 'warning' },
};

type TimelineStageState =
  | 'complete'
  | 'active'
  | 'failed'
  | 'attention'
  | 'cancelled'
  | 'pending';

interface TimelineStage {
  id: string;
  label: string;
  description: string;
  state: TimelineStageState;
  logTimestamp?: string;
  logMessage?: string;
}

interface ExecutionStageDef {
  id: string;
  label: string;
  description: string;
}

const EXECUTION_STAGE_DEFS: ReadonlyArray<ExecutionStageDef> = [
  {
    id: 'queued',
    label: 'Queued',
    description: 'Job queued for a connected Local Agent.',
  },
  {
    id: 'agent_connected',
    label: 'Agent connected',
    description: 'Local Agent authenticated and connected to the job.',
  },
  {
    id: 'validating',
    label: 'Validate plan',
    description: 'Approved plan and target client are validated.',
  },
  {
    id: 'installing',
    label: 'Install package',
    description: 'Package is installed into an isolated directory.',
  },
  {
    id: 'configuring',
    label: 'Configure client',
    description: 'Target client config is backed up and updated.',
  },
  {
    id: 'verifying',
    label: 'Verify connection',
    description: 'Server connection and health are verified.',
  },
  {
    id: 'completed',
    label: 'Completed',
    description: 'Installation and verification finished.',
  },
];

const STATUS_STAGE_INDEX: Partial<Record<ExecutionJobStatus, number>> = {
  pending: 0,
  queued: 0,
  agent_connected: 1,
  validating: 2,
  installing: 3,
  configuring: 4,
  verifying: 5,
  completed: 6,
  succeeded: 6,
};

const FAILURE_TERMINAL_STATUSES: ReadonlySet<string> = new Set([
  'failed',
  'cancelled',
  'requires_user_action',
]);

const FAILURE_LOG_STATUSES: ReadonlySet<string> = new Set([
  'failed',
  'cancelled',
  'requires_user_action',
]);

function stageIndexFromStatusValue(value: string | undefined): number | null {
  if (!value) return null;
  switch (value.trim().toLowerCase()) {
    case 'pending':
    case 'queued':
      return 0;
    case 'agent_connected':
      return 1;
    case 'validating':
      return 2;
    case 'installing':
      return 3;
    case 'configuring':
      return 4;
    case 'verifying':
      return 5;
    case 'completed':
    case 'succeeded':
      return 6;
    default:
      return null;
  }
}

function stageIndexFromText(text: string | undefined): number | null {
  if (!text) return null;
  const normalized = text.toLowerCase();
  if (/queue|pending|waiting/.test(normalized)) return 0;
  if (/agent[_ ]?connected|dispatched/.test(normalized)) return 1;
  if (/validat|preflight/.test(normalized)) return 2;
  if (/install|download|package/.test(normalized)) return 3;
  if (/config|backup/.test(normalized)) return 4;
  if (/verif|health/.test(normalized)) return 5;
  if (/complete|succeed|finish/.test(normalized)) return 6;
  return null;
}

function entryStageIndex(entry: ExecutionJobLogEntry): number | null {
  return (
    stageIndexFromStatusValue(entry.status) ??
    stageIndexFromText(entry.step) ??
    stageIndexFromText(entry.message)
  );
}

function buildExecutionTimeline(job: ExecutionJob): TimelineStage[] {
  const logs = job.logs ?? [];
  const status = job.status;
  const isFailureTerminal = FAILURE_TERMINAL_STATUSES.has(status);
  const isCompleted = status === 'completed' || status === 'succeeded';

  let furthest = -1;
  const lastLogByStage = new Map<number, ExecutionJobLogEntry>();

  logs.forEach((entry) => {
    const statusLower = (entry.status ?? '').trim().toLowerCase();
    const stageIdx = entryStageIndex(entry);
    if (stageIdx === null) return;
    if (!FAILURE_LOG_STATUSES.has(statusLower)) {
      furthest = Math.max(furthest, stageIdx);
    }
    lastLogByStage.set(stageIdx, entry);
  });

  let activeIndex = -1;
  let failureIndex = -1;
  let failureState: TimelineStageState = 'failed';

  if (isCompleted) {
    activeIndex = 6;
  } else if (isFailureTerminal) {
    if (status === 'failed') failureState = 'failed';
    else if (status === 'requires_user_action') failureState = 'attention';
    else failureState = 'cancelled';

    const stepStage = stageIndexFromText(job.current_step);
    if (stepStage !== null) {
      failureIndex = stepStage;
    } else {
      let lastFailureStage: number | null = null;
      for (let i = logs.length - 1; i >= 0; i -= 1) {
        const entry = logs[i];
        if (
          FAILURE_LOG_STATUSES.has((entry.status ?? '').trim().toLowerCase())
        ) {
          lastFailureStage =
            stageIndexFromText(entry.step) ??
            stageIndexFromText(entry.message);
          if (lastFailureStage !== null) break;
        }
      }
      if (lastFailureStage !== null) {
        failureIndex = lastFailureStage;
      } else if (furthest >= 6) {
        failureIndex = 6;
      } else {
        failureIndex = Math.min(6, Math.max(furthest + 1, 0));
      }
    }
  } else {
    const mapped = STATUS_STAGE_INDEX[status];
    if (mapped !== undefined) {
      activeIndex = mapped;
    } else {
      // Generic "running" status: infer from latest current_step / logs.
      const stepStage = stageIndexFromText(job.current_step);
      if (stepStage !== null) activeIndex = stepStage;
      else if (furthest >= 0) activeIndex = Math.min(furthest, 6);
      else activeIndex = 0;
    }
  }

  return EXECUTION_STAGE_DEFS.map((def, index) => {
    let state: TimelineStageState = 'pending';
    if (isCompleted) {
      state = 'complete';
    } else if (isFailureTerminal) {
      if (index < failureIndex) state = 'complete';
      else if (index === failureIndex) state = failureState;
      else state = 'pending';
    } else if (index < activeIndex) {
      state = 'complete';
    } else if (index === activeIndex) {
      state = 'active';
    }

    // Attach only real log metadata for the stage (never fabricate timestamps).
    const matchedEntry = lastLogByStage.get(index);
    const showLog =
      matchedEntry &&
      (state === 'complete' ||
        state === 'active' ||
        state === 'failed' ||
        state === 'attention' ||
        state === 'cancelled');

    return {
      ...def,
      state,
      ...(showLog
        ? {
            logTimestamp: matchedEntry.timestamp,
            logMessage: sanitizeLogText(matchedEntry.message),
          }
        : {}),
    };
  });
}

function isAbortedError(err: unknown): boolean {
  return err instanceof ApiError && err.code === 'aborted';
}

function getJobStatusMeta(status: string): { label: string; tone: BadgeTone } {
  if (status in JOB_STATUS_META) {
    return JOB_STATUS_META[status as ExecutionJobStatus];
  }
  return {
    label: status
      .split(/[_-]+/)
      .filter(Boolean)
      .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
      .join(' '),
    tone: 'neutral',
  };
}

function sanitizeLogText(raw: string): string {
  // Strip ANSI escape sequences and non-printable control characters
  return raw
    .replace(/\u001b\[[0-9;?]*[ -/]*[@-~]/g, '')
    .replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f]/g, '')
    .trim();
}

function formatCapabilityLabel(cap: string): string {
  switch (cap) {
    case 'npm':
      return 'npm';
    case 'pypi':
      return 'PyPI';
    case 'docker':
      return 'Docker';
    case 'remote':
      return 'Remote';
    case 'keyring':
      return 'Keyring';
    default:
      return cap;
  }
}

function getEnabledCapabilities(
  capabilities: Record<string, unknown>,
): string[] {
  const keys = Object.keys(capabilities ?? {});
  const ordered = [
    ...CAPABILITY_ORDER.filter((key) => keys.includes(key)),
    ...keys.filter(
      (key) =>
        !(CAPABILITY_ORDER as ReadonlyArray<string>).includes(key),
    ),
  ];
  return ordered.filter((key) => Boolean(capabilities[key]));
}

function formatTargetClient(client: unknown): string {
  switch (String(client ?? '').toLowerCase()) {
    case 'vscode':
      return 'VS Code';
    case 'claude_desktop':
      return 'Claude Desktop';
    case 'cursor':
      return 'Cursor';
    default:
      return client ? String(client) : '';
  }
}

function getJobSignature(jobs: ReadonlyArray<ExecutionJob>): string {
  return jobs
    .map(
      (job) =>
        `${job.id}:${job.status}:${job.progress_pct}:${job.updated_at}`,
    )
    .join('|');
}

function resolveJobServerTitle(
  job: ExecutionJob,
  planById: Map<string, SetupPlan>,
): string {
  const linkedPlan = job.setup_plan_id
    ? planById.get(job.setup_plan_id)
    : undefined;
  return (
    linkedPlan?.plan_data.server_name ||
    linkedPlan?.server.title ||
    linkedPlan?.server.name ||
    (typeof job.result?.server_name === 'string'
      ? job.result.server_name
      : '') ||
    job.job_type
  );
}

function getProgressPct(job: ExecutionJob): number {
  return Math.max(
    0,
    Math.min(100, Math.round(Number(job.progress_pct) || 0)),
  );
}

const TIMELINE_ICON_BY_STATE: Record<
  TimelineStageState,
  ReactElement | null
> = {
  complete: <CheckIcon size={12} />,
  active: null,
  failed: <AlertTriangleIcon size={12} />,
  attention: <AlertTriangleIcon size={12} />,
  cancelled: <ClockIcon size={12} />,
  pending: null,
};

export function ExecutionPanel({
  projectId,
  planRevision = 0,
  onExecutionChanged,
}: ExecutionPanelProps): ReactElement {
  const [agentsStatus, setAgentsStatus] = useState<AgentsStatusResponse | null>(
    null,
  );
  const [approvedPlans, setApprovedPlans] = useState<SetupPlan[]>([]);
  const [jobs, setJobs] = useState<ExecutionJob[]>([]);

  const [isLoading, setIsLoading] = useState(true);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [actionSuccess, setActionSuccess] = useState<string | null>(null);

  const [confirmPlan, setConfirmPlan] = useState<SetupPlan | null>(null);
  const [busyJobId, setBusyJobId] = useState<string | null>(null);
  const [selectedJobId, setSelectedJobId] = useState<string | null>(null);

  const loadAbortRef = useRef<AbortController | null>(null);
  const pollAbortRef = useRef<AbortController | null>(null);
  const actionAbortRef = useRef<AbortController | null>(null);
  const prevProjectIdRef = useRef(projectId);
  const lastJobsSigRef = useRef('');
  const onExecutionChangedRef = useRef(onExecutionChanged);

  useEffect(() => {
    onExecutionChangedRef.current = onExecutionChanged;
  }, [onExecutionChanged]);

  const loadAll = useCallback(
    async (targetProjectId: string, silent = false) => {
      loadAbortRef.current?.abort();
      const controller = new AbortController();
      loadAbortRef.current = controller;

      if (silent) {
        setIsRefreshing(true);
      } else {
        setIsLoading(true);
      }
      setLoadError(null);

      try {
        const [agentsRes, plansRes, jobsRes] = await Promise.all([
          getAgentsStatus(controller.signal),
          listProjectSetupPlans(targetProjectId, 'approved', controller.signal),
          listProjectExecutionJobs(targetProjectId, { limit: 50 }, controller.signal),
        ]);
        if (controller.signal.aborted) return;
        setAgentsStatus(agentsRes);
        setApprovedPlans(plansRes);
        setJobs(jobsRes);
        lastJobsSigRef.current = getJobSignature(jobsRes);
      } catch (err) {
        if (isAbortedError(err) || controller.signal.aborted) return;
        setLoadError(
          getErrorMessage(
            err,
            'Unable to load local agent status and execution jobs.',
          ),
        );
      } finally {
        if (loadAbortRef.current === controller) {
          loadAbortRef.current = null;
          setIsLoading(false);
          setIsRefreshing(false);
        }
      }
    },
    [],
  );

  useEffect(() => {
    if (prevProjectIdRef.current !== projectId) {
      prevProjectIdRef.current = projectId;
      actionAbortRef.current?.abort();
      pollAbortRef.current?.abort();
      setConfirmPlan(null);
      setActionError(null);
      setActionSuccess(null);
      setSelectedJobId(null);
      setApprovedPlans([]);
      setJobs([]);
      setBusyJobId(null);
      lastJobsSigRef.current = '';
    }

    void loadAll(projectId, false);

    return () => {
      loadAbortRef.current?.abort();
      pollAbortRef.current?.abort();
      actionAbortRef.current?.abort();
    };
  }, [projectId, planRevision, loadAll]);

  const hasActiveJobs = useMemo(
    () => jobs.some((job) => isExecutionJobActive(job.status)),
    [jobs],
  );

  // Gentle 3s polling strictly while at least one job is non-terminal active
  useEffect(() => {
    if (!hasActiveJobs) {
      pollAbortRef.current?.abort();
      pollAbortRef.current = null;
      return;
    }

    let cancelled = false;
    const intervalId = globalThis.setInterval(() => {
      if (cancelled) return;
      pollAbortRef.current?.abort();
      const controller = new AbortController();
      pollAbortRef.current = controller;

      void Promise.all([
        listProjectExecutionJobs(projectId, { limit: 50 }, controller.signal),
        getAgentsStatus(controller.signal),
      ])
        .then(([nextJobs, nextAgents]) => {
          if (cancelled || controller.signal.aborted) return;
          setAgentsStatus(nextAgents);
          setJobs(nextJobs);
          const nextSig = getJobSignature(nextJobs);
          if (nextSig !== lastJobsSigRef.current) {
            lastJobsSigRef.current = nextSig;
            onExecutionChangedRef.current?.();
          }
        })
        .catch(() => {
          // Ignore transient poll errors; user still sees latest state and can manually refresh
        })
        .finally(() => {
          if (pollAbortRef.current === controller) {
            pollAbortRef.current = null;
          }
        });
    }, POLL_INTERVAL_MS);

    return () => {
      cancelled = true;
      globalThis.clearInterval(intervalId);
      pollAbortRef.current?.abort();
      pollAbortRef.current = null;
    };
  }, [hasActiveJobs, projectId]);

  const connectedAgents = useMemo<LocalAgent[]>(
    () => (agentsStatus?.agents ?? []).filter((agent) => agent.is_connected),
    [agentsStatus],
  );

  const planById = useMemo(() => {
    const map = new Map<string, SetupPlan>();
    for (const plan of approvedPlans) {
      map.set(plan.id, plan);
    }
    return map;
  }, [approvedPlans]);

  const activeJobCount = useMemo(
    () => jobs.filter((job) => isExecutionJobActive(job.status)).length,
    [jobs],
  );

  const orderedJobs = useMemo(
    () =>
      [...jobs].sort((a, b) => b.updated_at.localeCompare(a.updated_at)),
    [jobs],
  );

  const defaultSelectedJob = useMemo(() => {
    return (
      orderedJobs.find((job) => isExecutionJobActive(job.status)) ??
      orderedJobs[0] ??
      null
    );
  }, [orderedJobs]);

  const selectedJob = useMemo(() => {
    if (selectedJobId) {
      const explicit = orderedJobs.find((job) => job.id === selectedJobId);
      if (explicit) return explicit;
    }
    return defaultSelectedJob;
  }, [orderedJobs, selectedJobId, defaultSelectedJob]);

  const selectedTimeline = useMemo(
    () => (selectedJob ? buildExecutionTimeline(selectedJob) : []),
    [selectedJob],
  );

  const handleJobCreated = useCallback((job: ExecutionJob) => {
    setConfirmPlan(null);
    setActionError(null);
    setActionSuccess(
      `Execution job created (${getJobStatusMeta(job.status).label}). Progress updates automatically while active.`,
    );
    setSelectedJobId(job.id);
    setJobs((prev) => {
      const next = [job, ...prev.filter((item) => item.id !== job.id)];
      lastJobsSigRef.current = getJobSignature(next);
      return next;
    });
    onExecutionChangedRef.current?.();
  }, []);

  const handleCancelJob = async (job: ExecutionJob) => {
    actionAbortRef.current?.abort();
    const controller = new AbortController();
    actionAbortRef.current = controller;

    setBusyJobId(job.id);
    setActionError(null);
    setActionSuccess(null);

    try {
      const updated = await cancelExecutionJob(job.id, controller.signal);
      if (controller.signal.aborted) return;
      setJobs((prev) => {
        const next = prev.map((item) =>
          item.id === updated.id ? updated : item,
        );
        lastJobsSigRef.current = getJobSignature(next);
        return next;
      });
      setActionSuccess('Execution job cancelled.');
      onExecutionChangedRef.current?.();
    } catch (err) {
      if (isAbortedError(err) || controller.signal.aborted) return;
      setActionError(
        getErrorMessage(err, 'Failed to cancel execution job.'),
      );
    } finally {
      if (actionAbortRef.current === controller) {
        actionAbortRef.current = null;
        setBusyJobId(null);
      }
    }
  };

  const handleRetryJob = async (job: ExecutionJob) => {
    actionAbortRef.current?.abort();
    const controller = new AbortController();
    actionAbortRef.current = controller;

    setBusyJobId(job.id);
    setActionError(null);
    setActionSuccess(null);

    try {
      const retried = await retryExecutionJob(job.id, controller.signal);
      if (controller.signal.aborted) return;
      setJobs((prev) => {
        const next = [
          retried,
          ...prev.filter((item) => item.id !== retried.id),
        ];
        lastJobsSigRef.current = getJobSignature(next);
        return next;
      });
      setSelectedJobId(retried.id);
      setActionSuccess('Retry execution job queued.');
      onExecutionChangedRef.current?.();
    } catch (err) {
      if (isAbortedError(err) || controller.signal.aborted) return;
      setActionError(
        getErrorMessage(err, 'Failed to retry execution job.'),
      );
    } finally {
      if (actionAbortRef.current === controller) {
        actionAbortRef.current = null;
        setBusyJobId(null);
      }
    }
  };

  const agentBadge = useMemo<{ label: string; tone: BadgeTone }>(() => {
    if (!agentsStatus) {
      return { label: 'Checking Agent…', tone: 'neutral' };
    }
    if (!agentsStatus.configured) {
      return { label: 'Auth Not Configured', tone: 'warning' };
    }
    if (agentsStatus.connected_count > 0) {
      return {
        label: `Connected (${agentsStatus.connected_count})`,
        tone: 'success',
      };
    }
    return { label: 'Disconnected', tone: 'danger' };
  }, [agentsStatus]);

  const selectedProgressPct = selectedJob ? getProgressPct(selectedJob) : 0;
  const selectedStatusMeta = selectedJob
    ? getJobStatusMeta(selectedJob.status)
    : null;
  const selectedIsActive = selectedJob
    ? isExecutionJobActive(selectedJob.status)
    : false;
  const selectedCanRetry = selectedJob
    ? selectedJob.status === 'failed' || selectedJob.status === 'cancelled'
    : false;
  const selectedIsBusy = selectedJob ? busyJobId === selectedJob.id : false;
  const selectedServerTitle = selectedJob
    ? resolveJobServerTitle(selectedJob, planById)
    : '';
  const selectedTargetClientLabel = selectedJob
    ? formatTargetClient(selectedJob.result?.target_client)
    : '';
  const selectedShowErrorBanner = Boolean(
    selectedJob &&
      (selectedJob.status === 'failed' ||
        selectedJob.status === 'requires_user_action') &&
      selectedJob.error_message,
  );
  const selectedLogs = selectedJob?.logs ?? [];

  return (
    <section
      id="local-execution-section"
      aria-label="Local Execution and Agent Status"
    >
      <Card className="section-card exec-panel-card ws-premium-card">
        <SectionHeader
          title="Execution Trace"
          description="Dispatch approved setup plans to your paired Local Agent for isolated installation, backup-first client config updates, and live progress tracking."
          badge={
            <div className="badge-row">
              <Badge tone={agentBadge.tone}>{agentBadge.label}</Badge>
              {activeJobCount > 0 ? (
                <Badge tone="info">
                  <span className="exec-poll-dot" aria-hidden="true" />
                  {activeJobCount} Active · Polling
                </Badge>
              ) : null}
            </div>
          }
          actions={
            <Button
              variant="secondary"
              size="sm"
              disabled={isLoading || isRefreshing}
              onClick={() => void loadAll(projectId, true)}
            >
              <RefreshIcon size={14} />
              {isRefreshing ? 'Refreshing…' : 'Refresh'}
            </Button>
          }
        />

        {loadError ? (
          <div className="callout ai-callout-danger" role="alert">
            <InfoIcon size={16} className="ws-callout-icon" />
            <div className="ai-callout-content">
              <strong>Failed to Load Execution State</strong>
              <span>{loadError}</span>
              <div className="ai-error-actions">
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={isLoading || isRefreshing}
                  onClick={() => void loadAll(projectId, false)}
                >
                  Retry Loading
                </Button>
              </div>
            </div>
          </div>
        ) : null}

        {actionError ? (
          <div className="callout ai-callout-danger" role="alert">
            <InfoIcon size={16} className="ws-callout-icon" />
            <div className="ai-callout-content">
              <strong>Execution Action Failed</strong>
              <span>{actionError}</span>
            </div>
          </div>
        ) : null}

        {actionSuccess ? (
          <div className="callout rec-callout-success" role="status">
            <CheckIcon size={16} className="ws-callout-icon" />
            <span>{actionSuccess}</span>
          </div>
        ) : null}

        <div className="exec-monitor-grid">
          {/* LEFT COLUMN: Agent + selected job trace */}
          <div className="exec-col exec-col-primary">
            {/* A. Local Agent Status */}
            <section
              className="exec-surface exec-agent-surface"
              aria-label="Local Agent status"
            >
              <div className="exec-surface-head">
                <div className="exec-surface-title-group">
                  <span className="exec-surface-icon is-agent" aria-hidden="true">
                    <ActivityIcon size={15} />
                  </span>
                  <h3 className="exec-subsection-title">Local Agent Status</h3>
                </div>
                <Badge tone={agentBadge.tone}>{agentBadge.label}</Badge>
              </div>

              {isLoading ? (
                <div className="exec-muted-box">
                  <span className="text-caption text-muted">
                    Checking connected Local Agent status…
                  </span>
                </div>
              ) : !agentsStatus || !agentsStatus.configured ? (
                <div className="callout ai-callout-warning" role="status">
                  <InfoIcon size={16} className="ws-callout-icon" />
                  <div className="ai-callout-content">
                    <strong>Local Agent Authentication Not Configured</strong>
                    <span>
                      Configure the shared Local Agent authentication secret on
                      the backend and Local Agent service before dispatching
                      local installations.
                    </span>
                  </div>
                </div>
              ) : agentsStatus.agents.length === 0 ||
                agentsStatus.connected_count === 0 ? (
                <div className="callout ai-callout-warning" role="status">
                  <InfoIcon size={16} className="ws-callout-icon" />
                  <div className="ai-callout-content">
                    <strong>Local Agent Offline</strong>
                    <span>
                      Start the Local Agent service on your machine with its
                      configured agent token. You can still confirm and queue
                      setup jobs; they will run automatically once the agent
                      connects.
                    </span>
                  </div>
                </div>
              ) : null}

              {agentsStatus && agentsStatus.agents.length > 0 ? (
                <div className="exec-agent-grid">
                  {agentsStatus.agents.map((agent) => {
                    const enabledCaps = getEnabledCapabilities(
                      agent.capabilities,
                    );
                    const statusTone: BadgeTone = !agent.is_connected
                      ? 'neutral'
                      : agent.status === 'busy'
                        ? 'warning'
                        : 'success';
                    const statusLabel = !agent.is_connected
                      ? 'Offline'
                      : agent.status === 'busy'
                        ? 'Busy'
                        : 'Online';
                    const statusClass = !agent.is_connected
                      ? 'is-offline'
                      : agent.status === 'busy'
                        ? 'is-busy'
                        : 'is-online';

                    return (
                      <div key={agent.id} className="exec-agent-card">
                        <div className="split-row">
                          <div className="exec-agent-title-group">
                            <span
                              className={`exec-agent-status-dot ${statusClass}`}
                              aria-hidden="true"
                            />
                            <span className="exec-agent-name">{agent.name}</span>
                            {agent.agent_version ? (
                              <code className="sp-inline-code">
                                v{agent.agent_version}
                              </code>
                            ) : null}
                          </div>
                          <Badge tone={statusTone}>{statusLabel}</Badge>
                        </div>

                        <div className="exec-agent-meta">
                          <span>
                            <strong>OS:</strong> {agent.os_info || 'Unknown'}
                          </span>
                          <span>
                            <strong>Last Heartbeat:</strong>{' '}
                            {agent.last_heartbeat_at
                              ? formatTimestamp(agent.last_heartbeat_at)
                              : 'Never'}
                          </span>
                        </div>

                        <div className="exec-cap-row">
                          <span className="text-caption text-muted">
                            Capabilities:
                          </span>
                          {enabledCaps.length > 0 ? (
                            enabledCaps.map((cap) => (
                              <Badge key={cap} tone="info">
                                {formatCapabilityLabel(cap)}
                              </Badge>
                            ))
                          ) : (
                            <span className="text-caption text-muted">
                              None reported
                            </span>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
              ) : null}
            </section>

            {/* B. Selected Job Trace Hero + Timeline */}
            <section
              className="exec-surface exec-trace-surface"
              aria-label="Execution trace"
            >
              <div className="exec-surface-head">
                <div className="exec-surface-title-group">
                  <span className="exec-surface-icon is-trace" aria-hidden="true">
                    <PlayIcon size={15} />
                  </span>
                  <h3 className="exec-subsection-title">Execution Trace</h3>
                </div>
                <Badge tone="neutral">
                  {jobs.length} Job{jobs.length === 1 ? '' : 's'}
                </Badge>
              </div>

              {isLoading ? (
                <EmptyState
                  icon={<ServerIcon size={18} />}
                  title="Loading execution trace…"
                  description="Fetching local execution jobs and logs from PostgreSQL."
                />
              ) : orderedJobs.length === 0 ? (
                <EmptyState
                  icon={<ServerIcon size={18} />}
                  title="No execution jobs yet"
                  description="Confirm and execute an approved setup plan to track installation progress, backups, and sanitised logs here."
                />
              ) : (
                <>
                  <div
                    className="exec-job-selector"
                    role="group"
                    aria-label="Select an execution job"
                  >
                    {orderedJobs.map((job) => {
                      const meta = getJobStatusMeta(job.status);
                      const pct = getProgressPct(job);
                      const isSelected = selectedJob?.id === job.id;
                      const title = resolveJobServerTitle(job, planById);
                      return (
                        <button
                          key={job.id}
                          type="button"
                          aria-pressed={isSelected}
                          className={`exec-job-select-item ${isSelected ? 'is-selected' : ''}`}
                          onClick={() => setSelectedJobId(job.id)}
                        >
                          <span className="exec-job-select-top">
                            <span className="exec-job-select-name">{title}</span>
                            <span
                              className={`exec-job-select-dot is-${meta.tone}`}
                              aria-hidden="true"
                            />
                          </span>
                          <span className="exec-job-select-meta">
                            <Badge tone={meta.tone}>{meta.label}</Badge>
                            <span className="text-mono">{pct}%</span>
                          </span>
                          <span className="exec-job-select-time">
                            Updated {formatTimestamp(job.updated_at)}
                          </span>
                        </button>
                      );
                    })}
                  </div>

                  {selectedJob && selectedStatusMeta ? (
                    <div className="exec-trace-hero">
                      <div className="exec-job-header">
                        <div className="rec-card-heading">
                          <div className="badge-row">
                            <h4 className="exec-plan-name">
                              {selectedServerTitle}
                            </h4>
                            <Badge tone={selectedStatusMeta.tone}>
                              {selectedStatusMeta.label}
                            </Badge>
                            {selectedTargetClientLabel ? (
                              <Badge tone="neutral">
                                {selectedTargetClientLabel}
                              </Badge>
                            ) : null}
                          </div>
                          <span className="rec-card-identifier text-mono">
                            Job {selectedJob.id.slice(0, 8)}
                            {selectedJob.current_step
                              ? ` · ${selectedJob.current_step}`
                              : ''}
                          </span>
                        </div>

                        <span className="exec-job-pct text-mono">
                          {selectedProgressPct}%
                        </span>
                      </div>

                      <ProgressBar
                        className="exec-trace-progress"
                        value={selectedProgressPct}
                        tone={selectedStatusMeta.tone}
                        size="md"
                        label={`Execution progress for ${selectedServerTitle}`}
                      />

                      <div className="exec-job-timestamps">
                        <span>
                          <strong>Created:</strong>{' '}
                          {formatTimestamp(selectedJob.created_at)}
                        </span>
                        {selectedJob.started_at ? (
                          <span>
                            <strong>Started:</strong>{' '}
                            {formatTimestamp(selectedJob.started_at)}
                          </span>
                        ) : null}
                        {selectedJob.completed_at ? (
                          <span>
                            <strong>Completed:</strong>{' '}
                            {formatTimestamp(selectedJob.completed_at)}
                          </span>
                        ) : null}
                        <span>
                          <strong>Updated:</strong>{' '}
                          {formatTimestamp(selectedJob.updated_at)}
                        </span>
                      </div>

                      {selectedShowErrorBanner ? (
                        <div
                          className={`callout ${selectedJob.status === 'failed' ? 'ai-callout-danger' : 'ai-callout-warning'}`}
                          role="alert"
                        >
                          <AlertTriangleIcon size={16} className="ws-callout-icon" />
                          <div className="ai-callout-content">
                            <strong>
                              {selectedJob.status === 'failed'
                                ? 'Execution Failed'
                                : 'User Action Required'}
                            </strong>
                            <span>
                              {sanitizeLogText(selectedJob.error_message)}
                            </span>
                          </div>
                        </div>
                      ) : null}

                      <div className="exec-trace-actions">
                        <span className="text-caption text-muted">
                          {selectedIsActive
                            ? 'Live updates every 3s while this job is active.'
                            : 'Job is in a terminal state.'}
                        </span>
                        <div className="action-row">
                          {selectedIsActive ? (
                            <Button
                              size="sm"
                              variant="danger"
                              disabled={selectedIsBusy}
                              onClick={() =>
                                void handleCancelJob(selectedJob)
                              }
                            >
                              {selectedIsBusy ? 'Cancelling…' : 'Cancel'}
                            </Button>
                          ) : null}
                          {selectedCanRetry ? (
                            <Button
                              size="sm"
                              variant="secondary"
                              disabled={selectedIsBusy}
                              onClick={() =>
                                void handleRetryJob(selectedJob)
                              }
                            >
                              {selectedIsBusy ? 'Retrying…' : 'Retry'}
                            </Button>
                          ) : null}
                        </div>
                      </div>

                      <ol
                        className="exec-timeline"
                        aria-label="Execution timeline"
                      >
                        {selectedTimeline.map((stage, index) => (
                          <li
                            key={stage.id}
                            className={`exec-timeline-item is-${stage.state}`}
                            aria-current={
                              stage.state === 'active' ? 'step' : undefined
                            }
                          >
                            <span
                              className="exec-timeline-marker"
                              aria-hidden="true"
                            >
                              {TIMELINE_ICON_BY_STATE[stage.state]}
                            </span>
                            {index < selectedTimeline.length - 1 ? (
                              <span
                                className="exec-timeline-connector"
                                aria-hidden="true"
                              />
                            ) : null}
                            <div className="exec-timeline-body">
                              <div className="exec-timeline-head">
                                <span className="exec-timeline-label">
                                  {stage.label}
                                </span>
                                {stage.logTimestamp ? (
                                  <span className="exec-timeline-time text-mono">
                                    {formatTimestamp(stage.logTimestamp)}
                                  </span>
                                ) : null}
                              </div>
                              <span className="exec-timeline-desc">
                                {stage.logMessage || stage.description}
                              </span>
                            </div>
                          </li>
                        ))}
                      </ol>
                    </div>
                  ) : null}
                </>
              )}
            </section>
          </div>

          {/* RIGHT COLUMN: Logs + Error details + Approved plans */}
          <div className="exec-col exec-col-secondary">
            {/* C. Execution Logs Terminal */}
            <section
              className="exec-surface exec-terminal-surface"
              aria-label="Execution logs"
            >
              <div className="exec-terminal-head">
                <div className="exec-terminal-head-left">
                  <span className="exec-terminal-dots" aria-hidden="true">
                    <span />
                    <span />
                    <span />
                  </span>
                  <span className="exec-surface-title-group">
                    <TerminalIcon size={15} />
                    <h3 className="exec-subsection-title">Execution Logs</h3>
                  </span>
                </div>
                <Badge tone="neutral">
                  {selectedLogs.length} Line
                  {selectedLogs.length === 1 ? '' : 's'}
                </Badge>
              </div>

              {!selectedJob ? (
                <div className="exec-terminal-empty">
                  <span className="text-caption text-muted">
                    {isLoading
                      ? 'Loading execution logs…'
                      : 'No job selected. Execute an approved setup plan to record logs.'}
                  </span>
                </div>
              ) : selectedLogs.length === 0 ? (
                <div className="exec-terminal-empty">
                  <span className="text-caption text-muted">
                    No logs recorded yet for this job.
                  </span>
                </div>
              ) : (
                <div
                  className="exec-terminal-body"
                  role="log"
                  aria-label={`Sanitised logs for ${selectedServerTitle}`}
                >
                  {selectedLogs.map((entry, idx) => {
                    const statusLower = (entry.status ?? '').toLowerCase();
                    const isErrorLine =
                      statusLower === 'failed' ||
                      statusLower === 'requires_user_action';
                    return (
                      <div
                        key={`${selectedJob.id}-log-${idx}`}
                        className={`exec-log-line ${isErrorLine ? 'is-error' : ''}`}
                      >
                        {entry.timestamp ? (
                          <span className="exec-log-time text-mono">
                            {formatTimestamp(entry.timestamp)}
                          </span>
                        ) : null}
                        {entry.step ? (
                          <span className="exec-log-step text-mono">
                            [{sanitizeLogText(entry.step)}]
                          </span>
                        ) : null}
                        <span className="exec-log-msg">
                          {sanitizeLogText(entry.message)}
                        </span>
                      </div>
                    );
                  })}
                </div>
              )}

              {selectedJob && selectedJob.error_message ? (
                <div
                  className={`exec-error-panel ${selectedJob.status === 'failed' ? 'is-danger' : 'is-warning'}`}
                  role="alert"
                >
                  <div className="exec-error-panel-head">
                    <AlertTriangleIcon size={15} />
                    <strong>Error Details</strong>
                    <Badge
                      tone={
                        selectedJob.status === 'failed' ? 'danger' : 'warning'
                      }
                    >
                      {selectedStatusMeta?.label ?? selectedJob.status}
                    </Badge>
                  </div>
                  <p className="exec-error-panel-msg">
                    {sanitizeLogText(selectedJob.error_message)}
                  </p>
                  {selectedJob.current_step ? (
                    <span className="exec-error-panel-step text-mono">
                      Step: {sanitizeLogText(selectedJob.current_step)}
                    </span>
                  ) : null}
                </div>
              ) : null}
            </section>

            {/* D. Approved Setup Plans */}
            <section
              className="exec-surface exec-plans-surface"
              aria-label="Approved setup plans"
            >
              <div className="exec-surface-head">
                <div className="exec-surface-title-group">
                  <span className="exec-surface-icon is-plan" aria-hidden="true">
                    <ServerIcon size={15} />
                  </span>
                  <h3 className="exec-subsection-title">
                    Approved Setup Plans
                  </h3>
                </div>
                <Badge tone={approvedPlans.length > 0 ? 'success' : 'neutral'}>
                  {approvedPlans.length} Ready
                </Badge>
              </div>

              {!isLoading &&
              connectedAgents.length === 0 &&
              approvedPlans.length > 0 ? (
                <div className="callout callout-info" role="note">
                  <InfoIcon size={16} className="ws-callout-icon" />
                  <span>
                    No Local Agent is currently connected. Clicking{' '}
                    <strong>Execute Setup</strong> will queue the job until your
                    Local Agent reconnects.
                  </span>
                </div>
              ) : null}

              {isLoading ? (
                <EmptyState
                  icon={<ServerIcon size={18} />}
                  title="Loading approved plans…"
                  description="Checking approved setup plans ready for local execution."
                />
              ) : approvedPlans.length === 0 ? (
                <EmptyState
                  icon={<ServerIcon size={18} />}
                  title="No approved setup plans yet"
                  description="Approve one or more setup plans in Setup Plans to enable local installation and configuration."
                />
              ) : (
                <div className="exec-plan-list">
                  {approvedPlans.map((plan) => {
                    const { plan_data: planData, server } = plan;
                    const serverName =
                      planData.server_name || server.title || server.name;
                    const serverIdentifier =
                      planData.server_identifier ||
                      server.registry_identifier ||
                      server.package_name;
                    const methodMeta =
                      INSTALL_METHOD_META[plan.installation_method] ??
                      INSTALL_METHOD_META.unknown;
                    const complexityMeta =
                      COMPLEXITY_META[plan.setup_complexity] ??
                      COMPLEXITY_META.medium;
                    const secretCount = planData.required_env_vars.filter(
                      (envVar) => envVar.is_secret,
                    ).length;

                    return (
                      <article key={plan.id} className="exec-plan-row">
                        <div className="exec-plan-info">
                          <div className="rec-card-heading">
                            <h4 className="exec-plan-name">{serverName}</h4>
                            <span className="rec-card-identifier text-mono">
                              {serverIdentifier}
                            </span>
                          </div>
                          <div className="badge-row">
                            <Badge tone="success">Approved</Badge>
                            <Badge tone={methodMeta.tone}>
                              {methodMeta.label}
                            </Badge>
                            <Badge tone={complexityMeta.tone}>
                              {complexityMeta.label}
                            </Badge>
                            {planData.installation_method_verified ? (
                              <Badge tone="success">Verified Target</Badge>
                            ) : null}
                            {secretCount > 0 ? (
                              <Badge tone="neutral">
                                {secretCount} Local Secret
                                {secretCount === 1 ? '' : 's'}
                              </Badge>
                            ) : null}
                          </div>
                        </div>

                        <div className="action-row">
                          <Button
                            size="sm"
                            variant="primary"
                            onClick={() => setConfirmPlan(plan)}
                          >
                            <PlayIcon size={13} />
                            Execute Setup
                          </Button>
                        </div>
                      </article>
                    );
                  })}
                </div>
              )}
            </section>
          </div>
        </div>

        <ExecutionConfirmModal
          open={confirmPlan !== null}
          projectId={projectId}
          plan={confirmPlan}
          connectedAgents={connectedAgents}
          onClose={() => setConfirmPlan(null)}
          onJobCreated={handleJobCreated}
        />
      </Card>
    </section>
  );
}
