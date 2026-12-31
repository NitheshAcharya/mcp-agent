export type TaskRunStatus =
  | 'pending'
  | 'planning'
  | 'awaiting_approval'
  | 'running'
  | 'completed'
  | 'failed'
  | 'cancelled';

export type TaskApprovalStatus =
  | 'not_required'
  | 'pending'
  | 'approved'
  | 'rejected';

export type OperationCategory =
  | 'read_only'
  | 'data_modification'
  | 'destructive'
  | 'uncertain';

export type TaskStepStatus =
  | 'pending'
  | 'awaiting_approval'
  | 'running'
  | 'completed'
  | 'failed'
  | 'skipped'
  | 'cancelled'
  | string;

export interface TaskStep {
  id: string;
  run_id: string;
  step_index: number;
  title: string;
  step_type: string;
  server_id: string | null;
  tool_name: string | null;
  arguments: Record<string, unknown>;
  depends_on: number[];
  operation_category: OperationCategory;
  requires_approval: boolean;
  approval_status: TaskApprovalStatus;
  selection_reason: string;
  expected_effect: string;
  status: TaskStepStatus;
  output_data: unknown;
  raw_text_output: string | null;
  error_message: string | null;
  started_at: string | null;
  completed_at: string | null;
}

export interface ExecutionPlanMeta {
  plan_summary?: string;
  required_capabilities?: string[];
  missing_capabilities?: string[];
}

export interface TaskRun {
  id: string;
  project_id: string;
  user_task: string;
  status: TaskRunStatus;
  provider: string;
  model_name: string;
  plan_summary: string;
  execution_plan: ExecutionPlanMeta;
  approval_status: TaskApprovalStatus;
  approval_notes: string;
  approved_at: string | null;
  rejected_at: string | null;
  current_step_index: number;
  final_summary: string;
  error_message: string;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
  steps: TaskStep[];
}

export interface CreateAgentTaskPayload {
  user_task: string;
  provider?: string;
  model?: string;
}

export interface AgentTaskDecisionPayload {
  notes?: string;
}
