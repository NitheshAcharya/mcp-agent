import type {
  AgentsStatusResponse,
  ExecutionJob,
  ExecutionJobStatus,
  LocalAgent,
  McpServer,
} from '../../types';
import type { BadgeTone } from '../ui';

export const JOB_STATUS_META: Record<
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

export function humanizeToken(value: string): string {
  return value
    .split(/[_-]+/)
    .filter(Boolean)
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(' ');
}

export function getJobStatusMeta(status: string): {
  label: string;
  tone: BadgeTone;
} {
  if (status in JOB_STATUS_META) {
    return JOB_STATUS_META[status as ExecutionJobStatus];
  }
  return {
    label: status ? humanizeToken(status) : 'Unknown',
    tone: 'neutral',
  };
}

export function clampProgress(value: number | null | undefined): number {
  if (typeof value !== 'number' || !Number.isFinite(value)) return 0;
  return Math.max(0, Math.min(100, value));
}

export function getJobServerLabel(
  job: ExecutionJob,
  servers: ReadonlyArray<McpServer>,
): string {
  if (job.server_id) {
    const server = servers.find((item) => item.id === job.server_id);
    if (server) return server.name;
  }
  return humanizeToken(job.job_type || 'Execution Job');
}

export type AgentStateKind =
  | 'checking'
  | 'error'
  | 'not_configured'
  | 'auth_failed'
  | 'online'
  | 'offline';

export interface AgentStateSummary {
  kind: AgentStateKind;
  label: string;
  tone: BadgeTone;
  detail: string;
}

export function deriveAgentState(
  agentsStatus: AgentsStatusResponse | null,
  loading: boolean,
  error: string | null,
): AgentStateSummary {
  if (loading && !agentsStatus) {
    return {
      kind: 'checking',
      label: 'Checking…',
      tone: 'neutral',
      detail: 'Checking the Local Agent status endpoint.',
    };
  }
  if (error) {
    return {
      kind: 'error',
      label: 'Unavailable',
      tone: 'danger',
      detail: error,
    };
  }
  if (!agentsStatus) {
    return {
      kind: 'offline',
      label: 'Offline',
      tone: 'neutral',
      detail: 'Local Agent status is not available yet.',
    };
  }
  if (!agentsStatus.configured || agentsStatus.auth_status === 'not_configured') {
    return {
      kind: 'not_configured',
      label: 'Not configured',
      tone: 'warning',
      detail:
        'Local Agent authentication is not configured on the backend yet.',
    };
  }
  const connectedCount = Math.max(
    agentsStatus.connected_count,
    agentsStatus.agents.filter((agent) => agent.is_connected).length,
  );
  if (connectedCount > 0) {
    return {
      kind: 'online',
      label: 'Online',
      tone: 'success',
      detail: `${connectedCount} agent${connectedCount === 1 ? '' : 's'} connected`,
    };
  }
  if (agentsStatus.auth_status === 'auth_failed') {
    return {
      kind: 'auth_failed',
      label: 'Auth failed',
      tone: 'danger',
      detail:
        agentsStatus.auth_error ||
        'Local Agent authentication failed. Verify LOCAL_AGENT_TOKEN matches in backend/.env and local-agent/.env.',
    };
  }
  return {
    kind: 'offline',
    label: 'Offline',
    tone: 'warning',
    detail:
      'Authentication is configured, but no Local Agent is connected yet. Start local-agent to connect.',
  };
}

export function getAgentDisplayStatus(agent: LocalAgent): {
  label: string;
  tone: BadgeTone;
} {
  if (!agent.is_connected) {
    return { label: 'Offline', tone: 'neutral' };
  }
  switch (agent.status) {
    case 'online':
      return { label: 'Online', tone: 'success' };
    case 'busy':
      return { label: 'Busy', tone: 'warning' };
    case 'offline':
      return { label: 'Offline', tone: 'danger' };
    default:
      return { label: humanizeToken(agent.status || 'unknown'), tone: 'neutral' };
  }
}

const CAPABILITY_ORDER = ['npm', 'pypi', 'docker', 'remote', 'keyring'] as const;

export function getAgentCapabilityNames(
  capabilities: Record<string, unknown> | null | undefined,
): string[] {
  const record = capabilities ?? {};
  const keys = Object.keys(record);
  const ordered = [
    ...CAPABILITY_ORDER.filter((key) => keys.includes(key)),
    ...keys.filter(
      (key) => !(CAPABILITY_ORDER as ReadonlyArray<string>).includes(key),
    ),
  ];
  return ordered.filter((key) => Boolean(record[key]));
}

export interface IntegrationHealth {
  total: number;
  enabled: number;
  disabled: number;
  configured: number;
  pending: number;
  needsAttention: number;
  enabledOther: number;
  readinessPct: number;
  attentionServers: McpServer[];
}

export function deriveIntegrationHealth(
  servers: ReadonlyArray<McpServer>,
): IntegrationHealth {
  let enabled = 0;
  let disabled = 0;
  let configured = 0;
  let pending = 0;
  let needsAttention = 0;
  let enabledOther = 0;
  const attentionServers: McpServer[] = [];

  for (const server of servers) {
    if (!server.enabled) {
      disabled += 1;
      continue;
    }
    enabled += 1;
    const status = (server.configurationStatus ?? '').toLowerCase();
    if (status === 'configured') {
      configured += 1;
    } else if (status === 'pending') {
      pending += 1;
    } else if (status === 'needs_attention') {
      needsAttention += 1;
      attentionServers.push(server);
    } else {
      enabledOther += 1;
    }
  }

  const total = servers.length;
  const readinessPct =
    total > 0 ? Math.round((configured / total) * 100) : 0;

  return {
    total,
    enabled,
    disabled,
    configured,
    pending,
    needsAttention,
    enabledOther,
    readinessPct,
    attentionServers,
  };
}
