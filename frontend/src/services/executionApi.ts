import type {
  AgentsStatusResponse,
  CreateExecutionJobPayload,
  ExecutionJob,
  ExecutionJobStatus,
} from '../types';
import { apiRequest } from './apiClient';

const EXECUTION_TIMEOUT_MS = 30000;

export const ACTIVE_EXECUTION_STATUSES: ReadonlySet<ExecutionJobStatus> =
  new Set<ExecutionJobStatus>([
    'pending',
    'queued',
    'agent_connected',
    'validating',
    'installing',
    'configuring',
    'verifying',
    'running',
  ]);

export function isExecutionJobActive(status: string): boolean {
  return ACTIVE_EXECUTION_STATUSES.has(status as ExecutionJobStatus);
}

export interface AgentPairCodeResponse {
  code: string;
  expires_in_seconds: number;
  expires_at: string;
}

export function createAgentPairCode(
  signal?: AbortSignal,
): Promise<AgentPairCodeResponse> {
  return apiRequest<AgentPairCodeResponse>('/agents/pair-code', {
    method: 'POST',
    signal,
    timeoutMs: EXECUTION_TIMEOUT_MS,
  });
}

export interface ListProjectExecutionJobsParams {
  status?: ExecutionJobStatus | '';
  limit?: number;
}

interface RawLocalAgentApi {
  id: string;
  name?: string;
  status: AgentsStatusResponse['agents'][number]['status'];
  agent_version?: string;
  os_info?: string;
  capabilities?: Record<string, unknown>;
  last_heartbeat_at?: string | null;
  connected_at?: string | null;
  connected?: boolean;
  is_connected?: boolean;
}

interface RawAgentsStatusApi {
  configured?: boolean;
  auth_configured?: boolean;
  connected_count?: number;
  online_count?: number;
  auth_status?: AgentsStatusResponse['auth_status'];
  auth_error?: string | null;
  agents?: RawLocalAgentApi[];
}

export async function getAgentsStatus(
  signal?: AbortSignal,
): Promise<AgentsStatusResponse> {
  const raw = await apiRequest<RawAgentsStatusApi>('/agents/status', {
    signal,
    timeoutMs: EXECUTION_TIMEOUT_MS,
  });
  const agents = (raw.agents ?? []).map((agent) => ({
    id: agent.id,
    name: agent.name ?? '',
    status: agent.status,
    agent_version: agent.agent_version ?? '',
    os_info: agent.os_info ?? '',
    capabilities: agent.capabilities ?? {},
    last_heartbeat_at: agent.last_heartbeat_at ?? null,
    connected_at: agent.connected_at ?? null,
    is_connected: Boolean(agent.is_connected ?? agent.connected ?? false),
  }));
  const connectedCount =
    raw.connected_count ??
    raw.online_count ??
    agents.filter((a) => a.is_connected).length;
  const configured = Boolean(raw.configured ?? raw.auth_configured ?? false);

  return {
    configured,
    connected_count: connectedCount,
    auth_status: raw.auth_status,
    auth_error: raw.auth_error ?? null,
    agents,
  };
}

export function createExecutionJob(
  projectId: string,
  payload: CreateExecutionJobPayload,
  signal?: AbortSignal,
): Promise<ExecutionJob> {
  return apiRequest<ExecutionJob>(
    `/projects/${encodeURIComponent(projectId)}/execution-jobs`,
    {
      method: 'POST',
      body: payload,
      signal,
      timeoutMs: EXECUTION_TIMEOUT_MS,
    },
  );
}

export function listProjectExecutionJobs(
  projectId: string,
  params?: ListProjectExecutionJobsParams,
  signal?: AbortSignal,
): Promise<ExecutionJob[]> {
  const query = new URLSearchParams();
  if (params?.status) {
    query.set('status', params.status);
  }
  const limit = params?.limit ?? 50;
  query.set('limit', String(limit));
  const suffix = query.toString() ? `?${query.toString()}` : '';
  return apiRequest<ExecutionJob[]>(
    `/projects/${encodeURIComponent(projectId)}/execution-jobs${suffix}`,
    {
      signal,
      timeoutMs: EXECUTION_TIMEOUT_MS,
    },
  );
}

export function getExecutionJob(
  jobId: string,
  signal?: AbortSignal,
): Promise<ExecutionJob> {
  return apiRequest<ExecutionJob>(
    `/execution-jobs/${encodeURIComponent(jobId)}`,
    {
      signal,
      timeoutMs: EXECUTION_TIMEOUT_MS,
    },
  );
}

export function cancelExecutionJob(
  jobId: string,
  signal?: AbortSignal,
): Promise<ExecutionJob> {
  return apiRequest<ExecutionJob>(
    `/execution-jobs/${encodeURIComponent(jobId)}/cancel`,
    {
      method: 'POST',
      signal,
      timeoutMs: EXECUTION_TIMEOUT_MS,
    },
  );
}

export function retryExecutionJob(
  jobId: string,
  signal?: AbortSignal,
): Promise<ExecutionJob> {
  return apiRequest<ExecutionJob>(
    `/execution-jobs/${encodeURIComponent(jobId)}/retry`,
    {
      method: 'POST',
      signal,
      timeoutMs: EXECUTION_TIMEOUT_MS,
    },
  );
}
