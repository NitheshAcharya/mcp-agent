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

export interface ListProjectExecutionJobsParams {
  status?: ExecutionJobStatus | '';
  limit?: number;
}

export function getAgentsStatus(
  signal?: AbortSignal,
): Promise<AgentsStatusResponse> {
  return apiRequest<AgentsStatusResponse>('/agents/status', {
    signal,
    timeoutMs: EXECUTION_TIMEOUT_MS,
  });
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
