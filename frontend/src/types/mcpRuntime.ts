export type McpConnectionStatus = 'connected' | 'disconnected' | 'unhealthy';

export type McpToolDiscoveryStatus = 'discovered' | 'stale' | 'unavailable';

export interface McpHealthCheckPayload {
  agent_id?: string | null;
  project_id?: string | null;
  target_client?: string | null;
}

export interface McpHealthHistoryItem {
  id: string;
  installation_id: string;
  agent_id: string | null;
  connection_status: McpConnectionStatus | string;
  transport: string | null;
  latency_ms: number | null;
  initialized_ok: boolean;
  error_message: string | null;
  checked_at: string;
}

export interface McpServerHealthResponse {
  server_id: string;
  installation_id: string | null;
  installation_status: string;
  connection_status: McpConnectionStatus | string;
  health_message: string | null;
  last_health_check_at: string | null;
  last_healthy_at: string | null;
  tools_count: number;
  history: McpHealthHistoryItem[];
}

export interface McpCredentialRequirement {
  name: string;
  required: boolean;
  present: boolean;
  backend: string | null;
}

export interface McpCredentialsStatusResponse {
  server_id: string;
  server_key: string;
  agent_connected: boolean;
  requirements: McpCredentialRequirement[];
  missing_credentials: string[];
  message: string;
}

export interface UpdateMcpCredentialPayload {
  env_var_name: string;
  value: string;
  agent_id?: string | null;
}

export interface McpToolDiscoverPayload {
  agent_id?: string | null;
  project_id?: string | null;
  target_client?: string | null;
  refresh?: boolean;
}

export interface McpDiscoveredTool {
  id: string;
  server_id: string;
  installation_id: string | null;
  tool_name: string;
  description: string | null;
  input_schema: Record<string, unknown> | null;
  discovery_status: McpToolDiscoveryStatus | string;
  discovered_at: string | null;
  updated_at: string | null;
}

export interface McpToolsListResponse {
  server_id: string;
  server_name: string;
  tools_count: number;
  tools_last_synced_at: string | null;
  tools: McpDiscoveredTool[];
  message: string;
}
