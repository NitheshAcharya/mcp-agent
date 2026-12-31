import type {
  McpCredentialsStatusResponse,
  McpHealthCheckPayload,
  McpServerHealthResponse,
  McpToolDiscoverPayload,
  McpToolsListResponse,
  UpdateMcpCredentialPayload,
} from '../types';
import { apiRequest } from './apiClient';

const RUNTIME_RPC_TIMEOUT_MS = 30000;

export function checkMcpServerHealth(
  serverId: string,
  body: McpHealthCheckPayload = {},
  signal?: AbortSignal,
): Promise<McpServerHealthResponse> {
  return apiRequest<McpServerHealthResponse>(
    `/mcp/servers/${encodeURIComponent(serverId)}/health-check`,
    {
      method: 'POST',
      body,
      signal,
      timeoutMs: RUNTIME_RPC_TIMEOUT_MS,
    },
  );
}

export function getMcpServerHealth(
  serverId: string,
  signal?: AbortSignal,
): Promise<McpServerHealthResponse> {
  return apiRequest<McpServerHealthResponse>(
    `/mcp/servers/${encodeURIComponent(serverId)}/health`,
    { signal },
  );
}

export function reconnectMcpServer(
  serverId: string,
  body: McpHealthCheckPayload = {},
  signal?: AbortSignal,
): Promise<McpServerHealthResponse> {
  return apiRequest<McpServerHealthResponse>(
    `/mcp/servers/${encodeURIComponent(serverId)}/reconnect`,
    {
      method: 'POST',
      body,
      signal,
      timeoutMs: RUNTIME_RPC_TIMEOUT_MS,
    },
  );
}

export function getMcpCredentialsStatus(
  serverId: string,
  signal?: AbortSignal,
): Promise<McpCredentialsStatusResponse> {
  return apiRequest<McpCredentialsStatusResponse>(
    `/mcp/servers/${encodeURIComponent(serverId)}/credentials`,
    { signal },
  );
}

export function updateMcpCredential(
  serverId: string,
  body: UpdateMcpCredentialPayload,
  signal?: AbortSignal,
): Promise<McpCredentialsStatusResponse> {
  return apiRequest<McpCredentialsStatusResponse>(
    `/mcp/servers/${encodeURIComponent(serverId)}/credentials`,
    {
      method: 'PUT',
      body,
      signal,
    },
  );
}

export function discoverMcpServerTools(
  serverId: string,
  body: McpToolDiscoverPayload = {},
  signal?: AbortSignal,
): Promise<McpToolsListResponse> {
  return apiRequest<McpToolsListResponse>(
    `/mcp/servers/${encodeURIComponent(serverId)}/tools/discover`,
    {
      method: 'POST',
      body,
      signal,
      timeoutMs: RUNTIME_RPC_TIMEOUT_MS,
    },
  );
}

export function listMcpServerTools(
  serverId: string,
  signal?: AbortSignal,
): Promise<McpToolsListResponse> {
  return apiRequest<McpToolsListResponse>(
    `/mcp/servers/${encodeURIComponent(serverId)}/tools`,
    { signal },
  );
}
