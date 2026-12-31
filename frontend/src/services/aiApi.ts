import type {
  AiHealthResponse,
  AiModelsResponse,
  AiProviderId,
  AiProvidersResponse,
  AnalyzeProjectPayload,
  ProjectAnalysisRecord,
} from '../types';
import { apiRequest } from './apiClient';

const PROVIDER_TIMEOUT_MS = 15000;
const ANALYZE_TIMEOUT_MS = 120000;

export function getAiProviders(
  signal?: AbortSignal,
): Promise<AiProvidersResponse> {
  return apiRequest<AiProvidersResponse>('/ai/providers', {
    signal,
    timeoutMs: PROVIDER_TIMEOUT_MS,
  });
}

export function getAiModels(
  provider: AiProviderId,
  signal?: AbortSignal,
): Promise<AiModelsResponse> {
  const params = new URLSearchParams({ provider });
  return apiRequest<AiModelsResponse>(`/ai/models?${params.toString()}`, {
    signal,
    timeoutMs: PROVIDER_TIMEOUT_MS,
  });
}

export function getAiHealth(signal?: AbortSignal): Promise<AiHealthResponse> {
  return apiRequest<AiHealthResponse>('/ai/health', {
    signal,
    timeoutMs: PROVIDER_TIMEOUT_MS,
  });
}

export function analyzeProject(
  projectId: string,
  payload: AnalyzeProjectPayload,
  signal?: AbortSignal,
): Promise<ProjectAnalysisRecord> {
  return apiRequest<ProjectAnalysisRecord>(
    `/projects/${encodeURIComponent(projectId)}/analyze`,
    {
      method: 'POST',
      body: payload,
      signal,
      timeoutMs: ANALYZE_TIMEOUT_MS,
    },
  );
}

export function listProjectAnalyses(
  projectId: string,
  limit = 20,
  offset = 0,
  signal?: AbortSignal,
): Promise<ProjectAnalysisRecord[]> {
  const safeLimit = Math.max(1, Math.min(100, Math.floor(limit)));
  const safeOffset = Math.max(0, Math.floor(offset));
  return apiRequest<ProjectAnalysisRecord[]>(
    `/projects/${encodeURIComponent(projectId)}/analyses?limit=${safeLimit}&offset=${safeOffset}`,
    { signal },
  );
}
