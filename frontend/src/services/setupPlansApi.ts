import type {
  GenerateSetupPlansPayload,
  RegenerateSetupPlanPayload,
  SetupPlan,
  SetupPlanDecisionPayload,
  SetupPlanStatus,
  UpdateSetupPlanPayload,
} from '../types';
import { apiRequest } from './apiClient';

const SETUP_PLAN_TIMEOUT_MS = 30000;

export function generateSetupPlans(
  projectId: string,
  payload: GenerateSetupPlansPayload,
  signal?: AbortSignal,
): Promise<SetupPlan[]> {
  return apiRequest<SetupPlan[]>(
    `/projects/${encodeURIComponent(projectId)}/setup-plans`,
    {
      method: 'POST',
      body: payload,
      signal,
      timeoutMs: SETUP_PLAN_TIMEOUT_MS,
    },
  );
}

export function listProjectSetupPlans(
  projectId: string,
  status?: SetupPlanStatus | '',
  signal?: AbortSignal,
): Promise<SetupPlan[]> {
  const query = new URLSearchParams();
  if (status) {
    query.set('status', status);
  }
  const suffix = query.toString() ? `?${query.toString()}` : '';
  return apiRequest<SetupPlan[]>(
    `/projects/${encodeURIComponent(projectId)}/setup-plans${suffix}`,
    {
      signal,
      timeoutMs: SETUP_PLAN_TIMEOUT_MS,
    },
  );
}

export function getSetupPlan(
  planId: string,
  signal?: AbortSignal,
): Promise<SetupPlan> {
  return apiRequest<SetupPlan>(`/setup-plans/${encodeURIComponent(planId)}`, {
    signal,
    timeoutMs: SETUP_PLAN_TIMEOUT_MS,
  });
}

export function updateSetupPlan(
  planId: string,
  payload: UpdateSetupPlanPayload,
  signal?: AbortSignal,
): Promise<SetupPlan> {
  return apiRequest<SetupPlan>(`/setup-plans/${encodeURIComponent(planId)}`, {
    method: 'PATCH',
    body: payload,
    signal,
    timeoutMs: SETUP_PLAN_TIMEOUT_MS,
  });
}

export function regenerateSetupPlan(
  planId: string,
  payload: RegenerateSetupPlanPayload = {},
  signal?: AbortSignal,
): Promise<SetupPlan> {
  return apiRequest<SetupPlan>(
    `/setup-plans/${encodeURIComponent(planId)}/regenerate`,
    {
      method: 'POST',
      body: payload,
      signal,
      timeoutMs: SETUP_PLAN_TIMEOUT_MS,
    },
  );
}

export function approveSetupPlan(
  planId: string,
  payload: SetupPlanDecisionPayload = {},
  signal?: AbortSignal,
): Promise<SetupPlan> {
  return apiRequest<SetupPlan>(
    `/setup-plans/${encodeURIComponent(planId)}/approve`,
    {
      method: 'POST',
      body: payload,
      signal,
      timeoutMs: SETUP_PLAN_TIMEOUT_MS,
    },
  );
}

export function rejectSetupPlan(
  planId: string,
  payload: SetupPlanDecisionPayload = {},
  signal?: AbortSignal,
): Promise<SetupPlan> {
  return apiRequest<SetupPlan>(
    `/setup-plans/${encodeURIComponent(planId)}/reject`,
    {
      method: 'POST',
      body: payload,
      signal,
      timeoutMs: SETUP_PLAN_TIMEOUT_MS,
    },
  );
}
