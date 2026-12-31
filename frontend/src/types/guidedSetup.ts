import type { ProjectAnalysisRecord } from './ai';
import type { ProjectApi, ProjectStatusApi, ProjectType } from './api';
import type { ExecutionJob } from './execution';
import type { McpDiscoveredTool } from './mcpRuntime';
import type { SetupPlan } from './setupPlans';

export type GuidedStage =
  | 'installing'
  | 'configuring'
  | 'verifying'
  | 'discovering_tools'
  | 'ready'
  | 'failed'
  | 'cancelled';

export interface GuidedRecoveryHint {
  title: string;
  description: string;
  actionType:
    | 'start_local_agent'
    | 'install_runtime'
    | 'configure_ai'
    | 'enter_credentials'
    | 'retry'
    | 'check_network';
  commandHint?: string | null;
}

export interface GuidedEnvironmentReadiness {
  aiReady: boolean;
  aiProvider: string | null;
  aiModel: string | null;
  aiMessage: string;
  localAgentConnected: boolean;
  localAgentId: string | null;
  localAgentName: string | null;
  defaultTargetClient: string;
  availableRuntimes: Record<string, boolean>;
  keyringAvailable: boolean;
  recoveryHints: GuidedRecoveryHint[];
}

export interface GuidedRecommendationItem {
  serverId: string;
  name: string;
  title: string;
  description: string;
  category: string;
  verified: boolean;
  score: number;
  matchLevel: 'strong' | 'good' | 'partial';
  whyRecommended: string;
  matchedCapabilities: string[];
  missingCapabilities: string[];
  installationMethod: string;
  isRecommendedPick: boolean;
  alreadyInstalled: boolean;
  alreadyConnected: boolean;
}

export interface GuidedStartResponse {
  project: {
    id: string;
    name: string;
    description: string;
    projectType: ProjectType;
    status: ProjectStatusApi;
    naturalLanguagePrompt: string;
    developmentGoal: string;
    createdAt: string;
    updatedAt: string;
  };
  plainEnglishUnderstanding: string;
  detectedCapabilities: string[];
  analysis: ProjectAnalysisRecord;
  recommendations: GuidedRecommendationItem[];
  environment: GuidedEnvironmentReadiness;
  warnings: string[];
}

export interface GuidedPrerequisiteItem {
  name: string;
  satisfied: boolean;
  required: boolean;
  detail: string;
  recoveryHint?: string | null;
}

export interface GuidedRequirementField {
  key: string;
  label: string;
  description: string;
  fieldType: 'secret' | 'string' | 'path_list' | 'url' | 'boolean' | 'number';
  required: boolean;
  isSecret: boolean;
  alreadyConfigured: boolean;
  defaultValue: unknown;
  helpText: string;
  placeholder: string;
}

export interface GuidedPermissionSummary {
  plainSummary: string;
  riskLevel: 'low' | 'medium' | 'high';
  technicalName: string;
}

export interface GuidedPrepareResponse {
  projectId: string;
  serverId: string;
  serverName: string;
  serverTitle: string;
  category: string;
  verified: boolean;
  plan: SetupPlan;
  installationMethod: string;
  targetClient: string;
  prerequisitesOk: boolean;
  prerequisites: GuidedPrerequisiteItem[];
  requiredInputs: GuidedRequirementField[];
  alreadySatisfiedCount: number;
  permissions: GuidedPermissionSummary[];
  securitySummary: string;
  readyForApproval: boolean;
  recoveryHints: GuidedRecoveryHint[];
}

export interface GuidedInstallResponse {
  job: ExecutionJob;
  plan: SetupPlan;
  credentialsSaved: string[];
  stage: GuidedStage;
  message: string;
}

export interface GuidedStatusResponse {
  job: ExecutionJob;
  stage: GuidedStage;
  progressPercent: number;
  plainMessage: string;
  healthStatus: string | null;
  toolsDiscoveredCount: number;
  tools: McpDiscoveredTool[];
  recoveryHints: GuidedRecoveryHint[];
  error: string | null;
}

export type { ProjectApi };
