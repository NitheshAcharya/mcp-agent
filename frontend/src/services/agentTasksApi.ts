import type {
  AgentTaskDecisionPayload,
  CreateAgentTaskPayload,
  TaskRun,
  TaskRunStatus,
  TaskStep,
} from '../types';
import { apiRequest } from './apiClient';

const AGENT_PLAN_TIMEOUT_MS = 120000;
const AGENT_ACTION_TIMEOUT_MS = 60000;

export const ACTIVE_AGENT_TASK_STATUSES: ReadonlySet<TaskRunStatus> =
  new Set<TaskRunStatus>(['planning', 'running']);

export function isAgentTaskActive(status: TaskRunStatus | string): boolean {
  return ACTIVE_AGENT_TASK_STATUSES.has(status as TaskRunStatus);
}

interface RawTaskStepApi extends Partial<TaskStep> {
  task_run_id?: string;
  output?: Record<string, unknown> | null;
}

interface RawTaskRunApi extends Omit<Partial<TaskRun>, 'steps'> {
  model?: string | null;
  result_summary?: string | null;
  required_capabilities?: string[];
  missing_capabilities?: string[];
  steps?: RawTaskStepApi[];
}

function mapTaskStep(raw: RawTaskStepApi): TaskStep {
  const outputObj = (
    raw.output_data ??
    (raw.output && typeof raw.output === 'object' ? raw.output : {})
  ) as Record<string, unknown>;
  const rawText =
    raw.raw_text_output ??
    (typeof outputObj.raw_text_output === 'string'
      ? outputObj.raw_text_output
      : typeof outputObj.text_output === 'string'
        ? outputObj.text_output
        : typeof outputObj.text === 'string'
          ? outputObj.text
          : '');

  return {
    id: raw.id ?? '',
    run_id: raw.run_id ?? raw.task_run_id ?? '',
    step_index: raw.step_index ?? 1,
    title: raw.title ?? '',
    step_type: raw.step_type ?? 'tool_call',
    server_id: raw.server_id ?? null,
    tool_name: raw.tool_name ?? '',
    arguments: raw.arguments ?? {},
    depends_on: raw.depends_on ?? [],
    operation_category: raw.operation_category ?? 'uncertain',
    requires_approval: raw.requires_approval ?? true,
    approval_status: raw.approval_status ?? 'pending',
    selection_reason: raw.selection_reason ?? '',
    expected_effect: raw.expected_effect ?? '',
    status: raw.status ?? 'pending',
    output_data: outputObj,
    raw_text_output: rawText,
    error_message: raw.error_message ?? '',
    started_at: raw.started_at ?? null,
    completed_at: raw.completed_at ?? null,
  };
}

function mapTaskRun(raw: RawTaskRunApi): TaskRun {
  const steps = Array.isArray(raw.steps) ? raw.steps.map(mapTaskStep) : [];
  const activeStep = steps.find((s) => s.status === 'running');
  return {
    id: raw.id ?? '',
    project_id: raw.project_id ?? '',
    user_task: raw.user_task ?? '',
    status: raw.status ?? 'pending',
    provider: raw.provider ?? '',
    model_name: raw.model_name ?? raw.model ?? '',
    plan_summary: raw.plan_summary ?? '',
    execution_plan: raw.execution_plan ?? {
      plan_summary: raw.plan_summary ?? '',
      required_capabilities: raw.required_capabilities ?? [],
      missing_capabilities: raw.missing_capabilities ?? [],
    },
    approval_status: raw.approval_status ?? 'pending',
    approval_notes: raw.approval_notes ?? '',
    approved_at: raw.approved_at ?? null,
    rejected_at: raw.rejected_at ?? null,
    current_step_index: raw.current_step_index ?? activeStep?.step_index ?? 0,
    final_summary: raw.final_summary ?? raw.result_summary ?? '',
    error_message: raw.error_message ?? '',
    started_at: raw.started_at ?? null,
    completed_at: raw.completed_at ?? null,
    created_at: raw.created_at ?? '',
    updated_at: raw.updated_at ?? '',
    steps,
  };
}

export async function createAgentTask(
  projectId: string,
  payload: CreateAgentTaskPayload,
  signal?: AbortSignal,
): Promise<TaskRun> {
  const raw = await apiRequest<RawTaskRunApi>(
    `/projects/${encodeURIComponent(projectId)}/agent-tasks`,
    {
      method: 'POST',
      body: {
        task: payload.user_task,
        provider: payload.provider ?? null,
        model: payload.model ?? null,
      },
      signal,
      timeoutMs: AGENT_PLAN_TIMEOUT_MS,
    },
  );
  return mapTaskRun(raw);
}

export async function listProjectAgentTasks(
  projectId: string,
  limit = 25,
  signal?: AbortSignal,
): Promise<TaskRun[]> {
  const safeLimit = Math.max(1, Math.min(100, Math.floor(limit)));
  const rows = await apiRequest<RawTaskRunApi[]>(
    `/projects/${encodeURIComponent(projectId)}/agent-tasks?limit=${safeLimit}`,
    {
      signal,
      timeoutMs: AGENT_ACTION_TIMEOUT_MS,
    },
  );
  return rows.map(mapTaskRun);
}

export async function getAgentTask(
  runId: string,
  signal?: AbortSignal,
): Promise<TaskRun> {
  const raw = await apiRequest<RawTaskRunApi>(
    `/agent-tasks/${encodeURIComponent(runId)}`,
    {
      signal,
      timeoutMs: AGENT_ACTION_TIMEOUT_MS,
    },
  );
  return mapTaskRun(raw);
}

export async function approveAgentTask(
  runId: string,
  payload: AgentTaskDecisionPayload = {},
  signal?: AbortSignal,
): Promise<TaskRun> {
  const raw = await apiRequest<RawTaskRunApi>(
    `/agent-tasks/${encodeURIComponent(runId)}/approve`,
    {
      method: 'POST',
      body: {
        approved: true,
        comment: payload.notes ?? null,
      },
      signal,
      timeoutMs: AGENT_ACTION_TIMEOUT_MS,
    },
  );
  return mapTaskRun(raw);
}

export async function rejectAgentTask(
  runId: string,
  payload: AgentTaskDecisionPayload = {},
  signal?: AbortSignal,
): Promise<TaskRun> {
  const raw = await apiRequest<RawTaskRunApi>(
    `/agent-tasks/${encodeURIComponent(runId)}/reject`,
    {
      method: 'POST',
      body: {
        approved: false,
        comment: payload.notes ?? null,
      },
      signal,
      timeoutMs: AGENT_ACTION_TIMEOUT_MS,
    },
  );
  return mapTaskRun(raw);
}

export async function executeAgentTask(
  runId: string,
  signal?: AbortSignal,
): Promise<TaskRun> {
  const raw = await apiRequest<RawTaskRunApi>(
    `/agent-tasks/${encodeURIComponent(runId)}/execute`,
    {
      method: 'POST',
      signal,
      timeoutMs: AGENT_PLAN_TIMEOUT_MS,
    },
  );
  return mapTaskRun(raw);
}

export async function cancelAgentTask(
  runId: string,
  signal?: AbortSignal,
): Promise<TaskRun> {
  const raw = await apiRequest<RawTaskRunApi>(
    `/agent-tasks/${encodeURIComponent(runId)}/cancel`,
    {
      method: 'POST',
      signal,
      timeoutMs: AGENT_ACTION_TIMEOUT_MS,
    },
  );
  return mapTaskRun(raw);
}

export async function retryAgentTask(
  runId: string,
  signal?: AbortSignal,
): Promise<TaskRun> {
  const raw = await apiRequest<RawTaskRunApi>(
    `/agent-tasks/${encodeURIComponent(runId)}/retry`,
    {
      method: 'POST',
      signal,
      timeoutMs: AGENT_PLAN_TIMEOUT_MS,
    },
  );
  return mapTaskRun(raw);
}
