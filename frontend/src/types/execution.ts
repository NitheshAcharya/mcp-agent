export type LocalAgentStatus = 'online' | 'offline' | 'busy';

export type TargetMcpClient = 'vscode' | 'claude_desktop' | 'cursor';

export type ExecutionJobStatus =
  | 'pending'
  | 'queued'
  | 'agent_connected'
  | 'validating'
  | 'installing'
  | 'configuring'
  | 'verifying'
  | 'completed'
  | 'failed'
  | 'cancelled'
  | 'requires_user_action'
  | 'running'
  | 'succeeded';

export interface LocalAgent {
  id: string;
  name: string;
  status: LocalAgentStatus;
  agent_version: string;
  os_info: string;
  capabilities: Record<string, unknown>;
  last_heartbeat_at: string | null;
  connected_at: string | null;
  is_connected: boolean;
}

export type AgentAuthStatus =
  | 'not_configured'
  | 'configured'
  | 'auth_failed'
  | 'connected';

export interface AgentsStatusResponse {
  configured: boolean;
  connected_count: number;
  auth_status?: AgentAuthStatus;
  auth_error?: string | null;
  agents: LocalAgent[];
}

export interface ExecutionJobLogEntry {
  timestamp?: string;
  status?: string;
  step?: string;
  message: string;
}

export interface ExecutionJob {
  id: string;
  project_id: string | null;
  setup_plan_id: string | null;
  server_id: string | null;
  agent_id: string | null;
  job_type: string;
  status: ExecutionJobStatus;
  approval_status: string;
  current_step: string;
  progress_pct: number;
  logs: ExecutionJobLogEntry[];
  result: Record<string, unknown>;
  error_message: string;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface CreateExecutionJobPayload {
  setup_plan_id: string;
  target_client: TargetMcpClient;
  agent_id?: string;
  overwrite_approved: boolean;
}
