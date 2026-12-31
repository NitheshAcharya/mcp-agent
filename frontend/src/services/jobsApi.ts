import type { ExecutionJobApi } from '../types';
import { apiRequest } from './apiClient';

export interface ListJobsParams {
  project_id?: string;
  status?: string;
}

export function listJobs(
  params?: ListJobsParams,
  signal?: AbortSignal,
): Promise<ExecutionJobApi[]> {
  const query = new URLSearchParams();
  if (params?.project_id?.trim()) {
    query.set('project_id', params.project_id.trim());
  }
  if (params?.status?.trim()) {
    query.set('status', params.status.trim());
  }
  const suffix = query.toString() ? `?${query.toString()}` : '';
  return apiRequest<ExecutionJobApi[]>(`/jobs${suffix}`, { signal });
}

export function getJob(
  id: string,
  signal?: AbortSignal,
): Promise<ExecutionJobApi> {
  return apiRequest<ExecutionJobApi>(`/jobs/${encodeURIComponent(id)}`, {
    signal,
  });
}
