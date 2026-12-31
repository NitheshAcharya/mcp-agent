import type { ConfigurationStatus, ProjectStatusApi, ProjectType } from './api';
import type {
  McpConnectionStatus,
  McpCredentialRequirement,
} from './mcpRuntime';

export type WorkspaceView =
  | 'workspace'
  | 'setup-plans'
  | 'execution';

export type AppRoute =
  | 'dashboard'
  | 'guided'
  | WorkspaceView
  | 'agent'
  | 'discover'
  | 'integrations'
  | 'activity'
  | 'settings';

export type ProjectStatus = ProjectStatusApi;

export type { ProjectType, ConfigurationStatus };

export interface Project {
  id: string;
  name: string;
  description: string;
  projectType: ProjectType;
  naturalLanguagePrompt: string;
  developmentGoal: string;
  status: ProjectStatus;
  createdAt: string;
  updatedAt: string;
}

export type ActivityType =
  | 'project_created'
  | 'project_updated'
  | 'project_deleted'
  | 'goal_saved'
  | 'integration_enabled'
  | 'integration_disabled'
  | 'integration_updated'
  | 'integration_toggled'
  | string;

export interface ActivityItem {
  id: string;
  projectId: string | null;
  type: ActivityType;
  title: string;
  detail: string;
  metadata: Record<string, unknown>;
  timestamp: string;
}

export type McpCategory =
  | 'Development'
  | 'Database'
  | 'Design'
  | 'Productivity';

export type VerifiedStatus = 'verified' | 'community' | 'unverified' | string;

export interface McpServer {
  id: string;
  name: string;
  packageName: string;
  runtime: string;
  description: string;
  category: string;
  transport: string;
  sourceUrl: string;
  capabilities: string[];
  verifiedStatus: VerifiedStatus;
  createdAt: string;
  // Phase 5 additive discovery / registry metadata
  registryIdentifier?: string | null;
  title?: string;
  version?: string;
  repositoryUrl?: string;
  documentationUrl?: string;
  installMetadata?: Record<string, unknown>;
  registrySource?: string;
  lastDiscoveredAt?: string | null;
  // Project-scoped integration overlay (when attached to active project)
  enabled: boolean;
  integrationId?: string;
  installationId?: string;
  installationStatus?: string;
  installedVersion?: string | null;
  deviceId?: string;
  configurationStatus?: ConfigurationStatus | string;
  permissions?: Record<string, unknown>;
  integrationUpdatedAt?: string;
  // Phase 8 runtime health, credentials & tools metadata
  connectionStatus?: McpConnectionStatus | string;
  healthMessage?: string | null;
  lastHealthCheckAt?: string | null;
  lastHealthyAt?: string | null;
  toolsCount?: number;
  toolsLastSyncedAt?: string | null;
  credentialRequirements?: McpCredentialRequirement[];
}

export type AiProviderMode = 'local' | 'cloud' | 'hybrid';
export type AppearanceMode = 'light' | 'dark' | 'system';

export interface AppSettings {
  aiProvider: AiProviderMode;
  localModel: string;
  cloudModel: string;
  appearance: AppearanceMode;
  compactDensity: boolean;
  confirmBeforeDisableIntegration: boolean;
  showDemoBanners: boolean;
}
