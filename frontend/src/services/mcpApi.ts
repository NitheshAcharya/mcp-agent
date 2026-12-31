import type {
  McpServerApi,
  ProjectIntegrationApi,
  UpdateProjectIntegrationPayload,
  UpsertProjectIntegrationPayload,
} from '../types';
import { apiRequest } from './apiClient';

export interface ListMcpServersParams {
  category?: string;
  verified_status?: string;
  search?: string;
}

export function listMcpServers(
  params?: ListMcpServersParams,
  signal?: AbortSignal,
): Promise<McpServerApi[]> {
  const query = new URLSearchParams();
  if (params?.category?.trim()) {
    query.set('category', params.category.trim());
  }
  if (params?.verified_status?.trim()) {
    query.set('verified_status', params.verified_status.trim());
  }
  if (params?.search?.trim()) {
    query.set('search', params.search.trim());
  }
  const suffix = query.toString() ? `?${query.toString()}` : '';
  return apiRequest<McpServerApi[]>(`/mcp-servers${suffix}`, { signal });
}

export function getMcpServer(
  id: string,
  signal?: AbortSignal,
): Promise<McpServerApi> {
  return apiRequest<McpServerApi>(`/mcp-servers/${encodeURIComponent(id)}`, {
    signal,
  });
}

export function listProjectIntegrations(
  projectId: string,
  signal?: AbortSignal,
): Promise<ProjectIntegrationApi[]> {
  return apiRequest<ProjectIntegrationApi[]>(
    `/projects/${encodeURIComponent(projectId)}/integrations`,
    { signal },
  );
}

export function upsertProjectIntegration(
  projectId: string,
  serverId: string,
  body: UpsertProjectIntegrationPayload,
  signal?: AbortSignal,
): Promise<ProjectIntegrationApi> {
  return apiRequest<ProjectIntegrationApi>(
    `/projects/${encodeURIComponent(projectId)}/integrations/${encodeURIComponent(serverId)}`,
    {
      method: 'PUT',
      body,
      signal,
    },
  );
}

export function updateProjectIntegration(
  projectId: string,
  integrationId: string,
  patch: UpdateProjectIntegrationPayload,
  signal?: AbortSignal,
): Promise<ProjectIntegrationApi> {
  return apiRequest<ProjectIntegrationApi>(
    `/projects/${encodeURIComponent(projectId)}/integrations/${encodeURIComponent(integrationId)}`,
    {
      method: 'PATCH',
      body: patch,
      signal,
    },
  );
}
