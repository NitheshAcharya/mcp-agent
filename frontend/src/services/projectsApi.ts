import type {
  ActivityLogApi,
  BackendHealth,
  CreateProjectPayload,
  ProjectApi,
  UpdateProjectPayload,
} from '../types';
import { apiRequest } from './apiClient';

export function getHealth(signal?: AbortSignal): Promise<BackendHealth> {
  return apiRequest<BackendHealth>('/health', { signal, timeoutMs: 20000 });
}

export function listProjects(signal?: AbortSignal): Promise<ProjectApi[]> {
  return apiRequest<ProjectApi[]>('/projects', { signal });
}

export function getProject(id: string, signal?: AbortSignal): Promise<ProjectApi> {
  return apiRequest<ProjectApi>(`/projects/${encodeURIComponent(id)}`, { signal });
}

export function createProject(
  input: CreateProjectPayload,
  signal?: AbortSignal,
): Promise<ProjectApi> {
  return apiRequest<ProjectApi>('/projects', {
    method: 'POST',
    body: input,
    signal,
  });
}

export function updateProject(
  id: string,
  patch: UpdateProjectPayload,
  signal?: AbortSignal,
): Promise<ProjectApi> {
  return apiRequest<ProjectApi>(`/projects/${encodeURIComponent(id)}`, {
    method: 'PATCH',
    body: patch,
    signal,
  });
}

export function deleteProject(id: string, signal?: AbortSignal): Promise<void> {
  return apiRequest<void>(`/projects/${encodeURIComponent(id)}`, {
    method: 'DELETE',
    signal,
  });
}

export function listActivityLogs(
  limit = 50,
  signal?: AbortSignal,
): Promise<ActivityLogApi[]> {
  const safeLimit = Math.max(1, Math.min(200, Math.floor(limit)));
  return apiRequest<ActivityLogApi[]>(`/activity?limit=${safeLimit}`, { signal });
}

export function listProjectActivity(
  projectId: string,
  limit = 50,
  signal?: AbortSignal,
): Promise<ActivityLogApi[]> {
  const safeLimit = Math.max(1, Math.min(200, Math.floor(limit)));
  return apiRequest<ActivityLogApi[]>(
    `/projects/${encodeURIComponent(projectId)}/activity?limit=${safeLimit}`,
    { signal },
  );
}
