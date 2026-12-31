import type {
  ActivityItem,
  ActivityLogApi,
  McpServer,
  McpServerApi,
  Project,
  ProjectApi,
  ProjectIntegrationApi,
  ProjectType,
} from '../types';

const PROJECT_TYPE_LABELS: Record<ProjectType, string> = {
  general: 'General',
  web_app: 'Web App',
  backend_api: 'Backend API',
  data_pipeline: 'Data Pipeline',
  design_system: 'Design System',
  automation: 'Automation',
  cli_tool: 'CLI Tool',
};

export function getProjectTypeLabel(type: ProjectType): string {
  return PROJECT_TYPE_LABELS[type] ?? type;
}

export function mapProjectApi(dto: ProjectApi): Project {
  return {
    id: dto.id,
    name: dto.name,
    description: dto.description ?? '',
    projectType: dto.project_type ?? 'general',
    naturalLanguagePrompt: dto.natural_language_prompt ?? '',
    developmentGoal: dto.development_goal ?? '',
    status: dto.status ?? 'active',
    createdAt: dto.created_at,
    updatedAt: dto.updated_at,
  };
}

export function mapMcpServerApi(
  dto: McpServerApi,
  integration?: ProjectIntegrationApi,
): McpServer {
  const capabilities = Array.isArray(dto.capabilities)
    ? dto.capabilities.map((cap) => String(cap))
    : [];

  return {
    id: dto.id,
    name: dto.name,
    packageName: dto.package_name,
    runtime: dto.runtime,
    description: dto.description ?? '',
    category: dto.category || 'Development',
    transport: dto.transport || 'stdio',
    sourceUrl: dto.source_url ?? '',
    capabilities,
    verifiedStatus: dto.verified_status || 'unverified',
    createdAt: dto.created_at,
    registryIdentifier: dto.registry_identifier ?? null,
    title: dto.title,
    version: dto.version,
    repositoryUrl: dto.repository_url,
    documentationUrl: dto.documentation_url,
    installMetadata:
      dto.install_metadata && typeof dto.install_metadata === 'object'
        ? dto.install_metadata
        : undefined,
    registrySource: dto.registry_source,
    lastDiscoveredAt: dto.last_discovered_at ?? null,
    enabled: Boolean(integration?.enabled),
    integrationId: integration?.id,
    installationId: integration?.installation_id,
    installationStatus: integration?.installation?.installation_status,
    installedVersion: integration?.installation?.installed_version ?? null,
    deviceId: integration?.installation?.device_id,
    configurationStatus: integration?.configuration_status,
    permissions: integration?.permissions,
    integrationUpdatedAt: integration?.updated_at,
    connectionStatus: integration?.installation?.connection_status,
    healthMessage: integration?.installation?.health_message ?? null,
    lastHealthCheckAt: integration?.installation?.last_health_check_at ?? null,
    lastHealthyAt: integration?.installation?.last_healthy_at ?? null,
    toolsCount:
      typeof integration?.installation?.tools_count === 'number'
        ? integration.installation.tools_count
        : undefined,
    toolsLastSyncedAt: integration?.installation?.tools_last_synced_at ?? null,
    credentialRequirements: Array.isArray(
      integration?.installation?.credential_requirements,
    )
      ? integration.installation.credential_requirements
      : undefined,
  };
}

function humanizeEventType(eventType: string): string {
  if (!eventType) return 'Workspace Event';
  return eventType
    .replace(/[._-]+/g, ' ')
    .replace(/\b\w/g, (ch) => ch.toUpperCase());
}

export function mapActivityLogApi(dto: ActivityLogApi): ActivityItem {
  const metadata =
    dto.metadata && typeof dto.metadata === 'object' ? dto.metadata : {};
  const projectName =
    typeof metadata.project_name === 'string' ? metadata.project_name : undefined;

  let title = humanizeEventType(dto.event_type);
  switch (dto.event_type) {
    case 'project_created':
      title = projectName ? `Created ${projectName}` : 'Project created';
      break;
    case 'project_updated':
      title = projectName ? `Updated ${projectName}` : 'Project updated';
      break;
    case 'project_deleted':
      title = projectName ? `Deleted ${projectName}` : 'Project deleted';
      break;
    case 'goal_saved':
      title = projectName
        ? `Saved goal for ${projectName}`
        : 'Development goal saved';
      break;
    case 'integration_enabled':
      title = 'Integration enabled';
      break;
    case 'integration_disabled':
      title = 'Integration disabled';
      break;
    case 'integration_updated':
      title = 'Integration updated';
      break;
    default:
      break;
  }

  return {
    id: dto.id,
    projectId: dto.project_id ?? null,
    type: dto.event_type,
    title,
    detail: dto.description || '',
    metadata,
    timestamp: dto.created_at,
  };
}
