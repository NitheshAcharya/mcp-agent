import type {
  ExecutionJob,
  GuidedEnvironmentReadiness,
  GuidedInstallResponse,
  GuidedPrepareResponse,
  GuidedRecommendationItem,
  GuidedRecoveryHint,
  GuidedStartResponse,
  GuidedStatusResponse,
} from '../types';
import { apiRequest } from './apiClient';
import { mapProjectApi } from './mappers';

interface RawRecoveryHint {
  title: string;
  description: string;
  action_type: GuidedRecoveryHint['actionType'];
  command_hint?: string | null;
}

interface RawEnvironmentReadiness {
  ai_ready: boolean;
  ai_provider: string | null;
  ai_model: string | null;
  ai_message: string;
  local_agent_connected: boolean;
  local_agent_id: string | null;
  local_agent_name: string | null;
  default_target_client: string;
  available_runtimes: Record<string, boolean>;
  keyring_available: boolean;
  recovery_hints: RawRecoveryHint[];
}

function mapRecoveryHint(raw: RawRecoveryHint): GuidedRecoveryHint {
  return {
    title: raw.title,
    description: raw.description,
    actionType: raw.action_type,
    commandHint: raw.command_hint ?? null,
  };
}

function mapEnvironmentReadiness(
  raw: RawEnvironmentReadiness,
): GuidedEnvironmentReadiness {
  return {
    aiReady: raw.ai_ready,
    aiProvider: raw.ai_provider,
    aiModel: raw.ai_model,
    aiMessage: raw.ai_message,
    localAgentConnected: raw.local_agent_connected,
    localAgentId: raw.local_agent_id,
    localAgentName: raw.local_agent_name,
    defaultTargetClient: raw.default_target_client,
    availableRuntimes: raw.available_runtimes ?? {},
    keyringAvailable: Boolean(raw.keyring_available),
    recoveryHints: (raw.recovery_hints ?? []).map(mapRecoveryHint),
  };
}

export async function getGuidedReadiness(): Promise<GuidedEnvironmentReadiness> {
  const raw = await apiRequest<RawEnvironmentReadiness>(
    '/guided-setup/readiness',
  );
  return mapEnvironmentReadiness(raw);
}

export async function startGuidedSetup(payload: {
  goal: string;
  projectId?: string;
  provider?: string;
  model?: string;
}): Promise<GuidedStartResponse> {
  const raw = await apiRequest<{
    project: Parameters<typeof mapProjectApi>[0];
    plain_english_understanding: string;
    detected_capabilities: string[];
    analysis: GuidedStartResponse['analysis'];
    recommendations: Array<{
      server_id: string;
      name: string;
      title: string;
      description: string;
      category: string;
      verified: boolean;
      score: number;
      match_level: GuidedRecommendationItem['matchLevel'];
      why_recommended: string;
      matched_capabilities: string[];
      missing_capabilities: string[];
      installation_method: string;
      is_recommended_pick: boolean;
      already_installed: boolean;
      already_connected: boolean;
    }>;
    environment: RawEnvironmentReadiness;
    warnings: string[];
  }>('/guided-setup/start', {
    method: 'POST',
    timeoutMs: 60000,
    body: {
      goal: payload.goal,
      ...(payload.projectId ? { project_id: payload.projectId } : {}),
      ...(payload.provider ? { provider: payload.provider } : {}),
      ...(payload.model ? { model: payload.model } : {}),
    },
  });

  return {
    project: mapProjectApi(raw.project),
    plainEnglishUnderstanding: raw.plain_english_understanding,
    detectedCapabilities: raw.detected_capabilities ?? [],
    analysis: raw.analysis,
    recommendations: (raw.recommendations ?? []).map((item) => ({
      serverId: item.server_id,
      name: item.name,
      title: item.title,
      description: item.description,
      category: item.category,
      verified: item.verified,
      score: item.score,
      matchLevel: item.match_level,
      whyRecommended: item.why_recommended,
      matchedCapabilities: item.matched_capabilities ?? [],
      missingCapabilities: item.missing_capabilities ?? [],
      installationMethod: item.installation_method,
      isRecommendedPick: item.is_recommended_pick,
      alreadyInstalled: item.already_installed,
      alreadyConnected: item.already_connected,
    })),
    environment: mapEnvironmentReadiness(raw.environment),
    warnings: raw.warnings ?? [],
  };
}

export async function prepareGuidedSetup(payload: {
  projectId: string;
  serverId: string;
}): Promise<GuidedPrepareResponse> {
  const raw = await apiRequest<{
    project_id: string;
    server_id: string;
    server_name: string;
    server_title: string;
    category: string;
    verified: boolean;
    plan: GuidedPrepareResponse['plan'];
    installation_method: string;
    target_client: string;
    prerequisites_ok: boolean;
    prerequisites: Array<{
      name: string;
      satisfied: boolean;
      required: boolean;
      detail: string;
      recovery_hint?: string | null;
    }>;
    required_inputs: Array<{
      key: string;
      label: string;
      description: string;
      field_type: GuidedPrepareResponse['requiredInputs'][number]['fieldType'];
      required: boolean;
      is_secret: boolean;
      already_configured: boolean;
      default_value: unknown;
      help_text: string;
      placeholder: string;
    }>;
    already_satisfied_count: number;
    permissions: Array<{
      plain_summary: string;
      risk_level: 'low' | 'medium' | 'high';
      technical_name: string;
    }>;
    security_summary: string;
    ready_for_approval: boolean;
    recovery_hints: RawRecoveryHint[];
  }>('/guided-setup/prepare', {
    method: 'POST',
    body: {
      project_id: payload.projectId,
      server_id: payload.serverId,
    },
  });

  return {
    projectId: raw.project_id,
    serverId: raw.server_id,
    serverName: raw.server_name,
    serverTitle: raw.server_title,
    category: raw.category,
    verified: raw.verified,
    plan: raw.plan,
    installationMethod: raw.installation_method,
    targetClient: raw.target_client,
    prerequisitesOk: raw.prerequisites_ok,
    prerequisites: (raw.prerequisites ?? []).map((item) => ({
      name: item.name,
      satisfied: item.satisfied,
      required: item.required,
      detail: item.detail,
      recoveryHint: item.recovery_hint ?? null,
    })),
    requiredInputs: (raw.required_inputs ?? []).map((field) => ({
      key: field.key,
      label: field.label,
      description: field.description,
      fieldType: field.field_type,
      required: field.required,
      isSecret: field.is_secret,
      alreadyConfigured: field.already_configured,
      defaultValue: field.default_value,
      helpText: field.help_text,
      placeholder: field.placeholder,
    })),
    alreadySatisfiedCount: raw.already_satisfied_count ?? 0,
    permissions: (raw.permissions ?? []).map((p) => ({
      plainSummary: p.plain_summary,
      riskLevel: p.risk_level,
      technicalName: p.technical_name,
    })),
    securitySummary: raw.security_summary,
    readyForApproval: raw.ready_for_approval,
    recoveryHints: (raw.recovery_hints ?? []).map(mapRecoveryHint),
  };
}

export async function installGuidedSetup(payload: {
  projectId: string;
  planId: string;
  nonSecretConfig?: Record<string, unknown>;
  credentials?: Record<string, string>;
  targetClient?: string;
  approved: boolean;
}): Promise<GuidedInstallResponse> {
  const raw = await apiRequest<{
    job: ExecutionJob;
    plan: GuidedInstallResponse['plan'];
    credentials_saved: string[];
    stage: GuidedInstallResponse['stage'];
    message: string;
  }>('/guided-setup/install', {
    method: 'POST',
    body: {
      project_id: payload.projectId,
      plan_id: payload.planId,
      non_secret_config: payload.nonSecretConfig ?? {},
      credentials: payload.credentials ?? {},
      ...(payload.targetClient ? { target_client: payload.targetClient } : {}),
      approved: payload.approved,
    },
  });

  return {
    job: raw.job,
    plan: raw.plan,
    credentialsSaved: raw.credentials_saved ?? [],
    stage: raw.stage,
    message: raw.message,
  };
}

export async function getGuidedInstallStatus(
  jobId: string,
  finalize = true,
): Promise<GuidedStatusResponse> {
  const raw = await apiRequest<{
    job: ExecutionJob;
    stage: GuidedStatusResponse['stage'];
    progress_percent: number;
    plain_message: string;
    health_status: string | null;
    tools_discovered_count: number;
    tools: GuidedStatusResponse['tools'];
    recovery_hints: RawRecoveryHint[];
    error: string | null;
  }>(`/guided-setup/status/${encodeURIComponent(jobId)}?finalize=${finalize ? 'true' : 'false'}`);

  return {
    job: raw.job,
    stage: raw.stage,
    progressPercent: raw.progress_percent,
    plainMessage: raw.plain_message,
    healthStatus: raw.health_status,
    toolsDiscoveredCount: raw.tools_discovered_count ?? 0,
    tools: raw.tools ?? [],
    recoveryHints: (raw.recovery_hints ?? []).map(mapRecoveryHint),
    error: raw.error,
  };
}
