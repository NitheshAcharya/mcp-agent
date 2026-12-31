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
  ExecutionJobStatus,
  LocalAgent,
  SetupPlan,
} from '../../types';
import {
  Badge,
  Button,
  Card,
  CheckIcon,
  EmptyState,
  InfoIcon,
  SectionHeader,
  ServerIcon,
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
  const [expandedLogIds, setExpandedLogIds] = useState<Record<string, boolean>>(
    {},
  );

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
      setExpandedLogIds({});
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

  const handleJobCreated = useCallback((job: ExecutionJob) => {
    setConfirmPlan(null);
    setActionError(null);
    setActionSuccess(
      `Execution job created (${getJobStatusMeta(job.status).label}). Progress updates automatically while active.`,
    );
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

  const toggleLogs = (jobId: string) => {
    setExpandedLogIds((prev) => ({
      ...prev,
      [jobId]: !prev[jobId],
    }));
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

  return (
    <section
      id="local-execution-section"
      aria-label="Local Execution and Agent Status"
    >
      <Card className="section-card exec-panel-card">
        <SectionHeader
          title="Local Execution & Agent"
          description="Dispatch approved Phase 6 setup plans to your paired Local Agent for isolated installation, backup-first client config updates, and live progress tracking."
          badge={
            <div className="badge-row">
              <Badge tone={agentBadge.tone}>{agentBadge.label}</Badge>
              {activeJobCount > 0 ? (
                <Badge tone="info">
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
              {isRefreshing ? 'Refreshing…' : 'Refresh'}
            </Button>
          }
        />

        {loadError ? (
          <div className="callout ai-callout-danger" role="alert">
            <InfoIcon size={16} style={{ flexShrink: 0, marginTop: 2 }} />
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
            <InfoIcon size={16} style={{ flexShrink: 0, marginTop: 2 }} />
            <div className="ai-callout-content">
              <strong>Execution Action Failed</strong>
              <span>{actionError}</span>
            </div>
          </div>
        ) : null}

        {actionSuccess ? (
          <div className="callout rec-callout-success" role="status">
            <CheckIcon size={16} style={{ flexShrink: 0, marginTop: 2 }} />
            <span>{actionSuccess}</span>
          </div>
        ) : null}

        {/* A. Local Agent Status */}
        <div className="exec-subsection">
          <div className="split-row">
            <h3 className="exec-subsection-title">Local Agent Status</h3>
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
              <InfoIcon size={16} style={{ flexShrink: 0, marginTop: 2 }} />
              <div className="ai-callout-content">
                <strong>Local Agent Authentication Not Configured</strong>
                <span>
                  Configure the shared Local Agent authentication secret on the
                  backend and Local Agent service before dispatching local
                  installations.
                </span>
              </div>
            </div>
          ) : agentsStatus.agents.length === 0 ||
            agentsStatus.connected_count === 0 ? (
            <div className="callout ai-callout-warning" role="status">
              <InfoIcon size={16} style={{ flexShrink: 0, marginTop: 2 }} />
              <div className="ai-callout-content">
                <strong>Local Agent Offline</strong>
                <span>
                  Start the Local Agent service on your machine with its
                  configured agent token. You can still confirm and queue setup
                  jobs; they will run automatically once the agent connects.
                </span>
              </div>
            </div>
          ) : null}

          {agentsStatus && agentsStatus.agents.length > 0 ? (
            <div className="exec-agent-grid">
              {agentsStatus.agents.map((agent) => {
                const enabledCaps = getEnabledCapabilities(agent.capabilities);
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

                return (
                  <div key={agent.id} className="exec-agent-card">
                    <div className="split-row">
                      <div className="exec-agent-title-group">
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
        </div>

        {/* B. Approved Setup Plans */}
        <div className="exec-subsection">
          <div className="split-row">
            <h3 className="exec-subsection-title">Approved Setup Plans</h3>
            <Badge tone={approvedPlans.length > 0 ? 'success' : 'neutral'}>
              {approvedPlans.length} Ready
            </Badge>
          </div>

          {!isLoading &&
          connectedAgents.length === 0 &&
          approvedPlans.length > 0 ? (
            <div className="callout callout-info" role="note">
              <InfoIcon size={16} style={{ flexShrink: 0, marginTop: 2 }} />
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
              description="Checking Phase 6 approved setup plans ready for local execution."
            />
          ) : approvedPlans.length === 0 ? (
            <EmptyState
              icon={<ServerIcon size={18} />}
              title="No approved setup plans yet"
              description="Approve one or more setup plans in Setup Plans & Approval above to enable local installation and configuration."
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
                        <Badge tone={methodMeta.tone}>{methodMeta.label}</Badge>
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
                        Execute Setup
                      </Button>
                    </div>
                  </article>
                );
              })}
            </div>
          )}
        </div>

        {/* C. Execution History & Progress */}
        <div className="exec-subsection">
          <div className="split-row">
            <h3 className="exec-subsection-title">
              Execution History &amp; Progress
            </h3>
            <Badge tone="neutral">
              {jobs.length} Job{jobs.length === 1 ? '' : 's'}
            </Badge>
          </div>

          {isLoading ? (
            <EmptyState
              icon={<ServerIcon size={18} />}
              title="Loading execution history…"
              description="Fetching local execution jobs and logs from PostgreSQL."
            />
          ) : jobs.length === 0 ? (
            <EmptyState
              icon={<ServerIcon size={18} />}
              title="No execution jobs yet"
              description="Confirm and execute an approved setup plan above to track installation progress, backups, and sanitised logs here."
            />
          ) : (
            <div className="exec-job-list" aria-label="Execution jobs">
              {jobs.map((job) => {
                const statusMeta = getJobStatusMeta(job.status);
                const isActive = isExecutionJobActive(job.status);
                const canRetry =
                  job.status === 'failed' || job.status === 'cancelled';
                const showErrorBanner =
                  (job.status === 'failed' ||
                    job.status === 'requires_user_action') &&
                  Boolean(job.error_message);
                const progressPct = Math.max(
                  0,
                  Math.min(100, Math.round(Number(job.progress_pct) || 0)),
                );
                const linkedPlan = job.setup_plan_id
                  ? planById.get(job.setup_plan_id)
                  : undefined;
                const serverTitle =
                  linkedPlan?.plan_data.server_name ||
                  linkedPlan?.server.title ||
                  linkedPlan?.server.name ||
                  (typeof job.result?.server_name === 'string'
                    ? job.result.server_name
                    : '') ||
                  job.job_type;
                const targetClientLabel = formatTargetClient(
                  job.result?.target_client,
                );
                const logsOpen = Boolean(expandedLogIds[job.id]);
                const isBusy = busyJobId === job.id;

                return (
                  <article key={job.id} className="exec-job-card">
                    <div className="exec-job-header">
                      <div className="rec-card-heading">
                        <div className="badge-row">
                          <h4 className="exec-plan-name">{serverTitle}</h4>
                          <Badge tone={statusMeta.tone}>
                            {statusMeta.label}
                          </Badge>
                          {targetClientLabel ? (
                            <Badge tone="neutral">{targetClientLabel}</Badge>
                          ) : null}
                        </div>
                        <span className="rec-card-identifier text-mono">
                          Job {job.id.slice(0, 8)}
                          {job.current_step ? ` · ${job.current_step}` : ''}
                        </span>
                      </div>

                      <span className="exec-job-pct text-mono">
                        {progressPct}%
                      </span>
                    </div>

                    {/* Progress Bar */}
                    <div
                      className="exec-progress-track"
                      role="progressbar"
                      aria-valuenow={progressPct}
                      aria-valuemin={0}
                      aria-valuemax={100}
                      aria-label={`Execution progress for ${serverTitle}`}
                    >
                      <div
                        className={`exec-progress-fill is-${statusMeta.tone}`}
                        style={{ width: `${progressPct}%` }}
                      />
                    </div>

                    {/* Error / User Action Banner */}
                    {showErrorBanner ? (
                      <div
                        className={`callout ${job.status === 'failed' ? 'ai-callout-danger' : 'ai-callout-warning'}`}
                        role="alert"
                      >
                        <InfoIcon
                          size={16}
                          style={{ flexShrink: 0, marginTop: 2 }}
                        />
                        <div className="ai-callout-content">
                          <strong>
                            {job.status === 'failed'
                              ? 'Execution Failed'
                              : 'User Action Required'}
                          </strong>
                          <span>{sanitizeLogText(job.error_message)}</span>
                        </div>
                      </div>
                    ) : null}

                    {/* Timestamps */}
                    <div className="exec-job-timestamps">
                      <span>
                        <strong>Created:</strong>{' '}
                        {formatTimestamp(job.created_at)}
                      </span>
                      {job.started_at ? (
                        <span>
                          <strong>Started:</strong>{' '}
                          {formatTimestamp(job.started_at)}
                        </span>
                      ) : null}
                      {job.completed_at ? (
                        <span>
                          <strong>Completed:</strong>{' '}
                          {formatTimestamp(job.completed_at)}
                        </span>
                      ) : null}
                    </div>

                    {/* Collapsible Sanitised Logs */}
                    {job.logs && job.logs.length > 0 ? (
                      <div className="exec-logs-wrapper">
                        <button
                          type="button"
                          className="exec-logs-toggle"
                          aria-expanded={logsOpen}
                          onClick={() => toggleLogs(job.id)}
                        >
                          {logsOpen ? 'Hide Logs' : 'Show Logs'} (
                          {job.logs.length})
                        </button>
                        {logsOpen ? (
                          <div className="exec-logs-viewer" role="log">
                            {job.logs.map((entry, idx) => (
                              <div key={`${job.id}-log-${idx}`} className="exec-log-line">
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
                            ))}
                          </div>
                        ) : null}
                      </div>
                    ) : null}

                    {/* Job Actions */}
                    <div className="exec-job-footer">
                      <span className="text-caption text-muted">
                        Updated {formatTimestamp(job.updated_at)}
                      </span>
                      <div className="action-row">
                        {isActive ? (
                          <Button
                            size="sm"
                            variant="danger"
                            disabled={isBusy}
                            onClick={() => void handleCancelJob(job)}
                          >
                            {isBusy ? 'Cancelling…' : 'Cancel'}
                          </Button>
                        ) : null}
                        {canRetry ? (
                          <Button
                            size="sm"
                            variant="secondary"
                            disabled={isBusy}
                            onClick={() => void handleRetryJob(job)}
                          >
                            {isBusy ? 'Retrying…' : 'Retry'}
                          </Button>
                        ) : null}
                      </div>
                    </div>
                  </article>
                );
              })}
            </div>
          )}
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
