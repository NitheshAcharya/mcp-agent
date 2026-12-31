import type {
  DiscoverMcpServersPayload,
  DiscoveryResultResponse,
  ProjectRecommendationsResponse,
} from '../types';
import { apiRequest } from './apiClient';

const DISCOVER_TIMEOUT_MS = 60000;
const RECOMMENDATIONS_TIMEOUT_MS = 15000;

export function discoverMcpServers(
  projectId: string,
  payload: DiscoverMcpServersPayload = {},
  signal?: AbortSignal,
): Promise<DiscoveryResultResponse> {
  return apiRequest<DiscoveryResultResponse>(
    `/projects/${encodeURIComponent(projectId)}/discover`,
    {
      method: 'POST',
      body: payload,
      signal,
      timeoutMs: DISCOVER_TIMEOUT_MS,
    },
  );
}

export function getProjectRecommendations(
  projectId: string,
  signal?: AbortSignal,
): Promise<ProjectRecommendationsResponse> {
  return apiRequest<ProjectRecommendationsResponse>(
    `/projects/${encodeURIComponent(projectId)}/recommendations`,
    {
      signal,
      timeoutMs: RECOMMENDATIONS_TIMEOUT_MS,
    },
  );
}
