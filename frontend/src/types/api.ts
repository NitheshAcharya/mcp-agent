import type {
  McpConnectionStatus,
  McpCredentialRequirement,
} from './mcpRuntime';

export type ProjectType =
  | 'general'
  | 'web_app'
  | 'backend_api'
  | 'data_pipeline'
  | 'design_system'
  | 'automation'
  | 'cli_tool';

export type ProjectStatusApi = 'draft' | 'active' | 'archived';

export type DatabaseHealthStatus =
  | 'connected'
  | 'not_configured'
  | 'unavailable';

export interface DatabaseHealth {
  configured: boolean;
  status: DatabaseHealthStatus;
  message: string;
}

export interface BackendHealth {
  status: 'ok' | 'degraded';
  service: string;
  version: string;
  environment: string;
  database: DatabaseHealth;
}

export interface ProjectApi {
  id: string;
  name: string;
  description: string;
  project_type: ProjectType;
  status: ProjectStatusApi;
  natural_language_prompt: string;
  development_goal: string;
  created_at: string;
  updated_at: string;
}

export interface CreateProjectPayload {
  name: string;
  description?: string;
  project_type?: ProjectType;
  status?: ProjectStatusApi;
  natural_language_prompt?: string;
  development_goal?: string;
}

export interface UpdateProjectPayload {
  name?: string;
  description?: string;
  project_type?: ProjectType;
  status?: ProjectStatusApi;
  natural_language_prompt?: string;
  development_goal?: string;
}

export interface McpServerApi {
  id: string;
  name: string;
  description: string;
  package_name: string;
  runtime: string;
  transport: string;
  source_url: string;
  category: string;
  capabilities: string[];
  verified_status: string;
  created_at: string;
  registry_identifier?: string | null;
  title?: string;
  version?: string;
  repository_url?: string;
  documentation_url?: string;
  install_metadata?: Record<string, unknown>;
  registry_source?: string;
  last_discovered_at?: string | null;
}

export type ConfigurationStatus =
  | 'pending'
  | 'configured'
  | 'needs_attention'
  | 'disabled';

export interface InstallationSummaryApi {
  id: string;
  device_id: string;
  server_id: string;
  installation_status: string;
  installed_version: string | null;
  connection_status?: McpConnectionStatus | string;
  health_message?: string | null;
  last_health_check_at?: string | null;
  last_healthy_at?: string | null;
  tools_count?: number;
  tools_last_synced_at?: string | null;
  credential_requirements?: McpCredentialRequirement[];
  server: McpServerApi;
}

export interface ProjectIntegrationApi {
  id: string;
  project_id: string;
  installation_id: string;
  enabled: boolean;
  permissions: Record<string, unknown>;
  configuration_status: ConfigurationStatus | string;
  created_at: string;
  updated_at: string;
  installation: InstallationSummaryApi;
}

export interface UpsertProjectIntegrationPayload {
  enabled: boolean;
  permissions?: Record<string, unknown>;
  configuration_status?: ConfigurationStatus;
  device_id?: string | null;
}

export interface UpdateProjectIntegrationPayload {
  enabled?: boolean;
  permissions?: Record<string, unknown>;
  configuration_status?: ConfigurationStatus;
}

export interface ActivityLogApi {
  id: string;
  project_id: string | null;
  event_type: string;
  description: string;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface ExecutionJobApi {
  id: string;
  project_id: string | null;
  job_type: string;
  status: string;
  approval_status: string;
  result: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface ApiErrorDetail {
  code: string;
  message: string;
  details?: Record<string, unknown> | Array<Record<string, unknown>> | null;
}

export interface ApiErrorPayload {
  error: ApiErrorDetail;
}
