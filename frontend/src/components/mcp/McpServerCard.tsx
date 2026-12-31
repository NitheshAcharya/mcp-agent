import type { McpServer } from '../../types';
import { Badge, Button, Card, CheckIcon, ServerIcon } from '../ui';
import {
  getCategoryTone,
  getConfigurationStatusMeta,
  getVerifiedStatusMeta,
} from './statusMeta';

export interface McpServerCardProps {
  server: McpServer;
  hasActiveProject: boolean;
  isBusy?: boolean;
  onViewDetails: (server: McpServer) => void;
  onToggleEnabled: (server: McpServer) => void;
}

export function McpServerCard({
  server,
  hasActiveProject,
  isBusy = false,
  onViewDetails,
  onToggleEnabled,
}: McpServerCardProps) {
  const verifiedMeta = getVerifiedStatusMeta(server.verifiedStatus);
  const categoryTone = getCategoryTone(server.category);
  const configMeta = server.configurationStatus
    ? getConfigurationStatusMeta(server.configurationStatus)
    : null;

  return (
    <Card className="mcp-server-card" interactive>
      <div className="mcp-server-card-top">
        <div className="mcp-server-card-header">
          <div className="mcp-server-title-wrap">
            <span className="mcp-server-icon-box" aria-hidden="true">
              <ServerIcon size={16} />
            </span>
            <div style={{ minWidth: 0 }}>
              <h3 className="mcp-server-name">{server.name}</h3>
              <span className="mcp-server-slug">{server.packageName}</span>
            </div>
          </div>
          <Badge tone={verifiedMeta.tone}>{verifiedMeta.label}</Badge>
        </div>

        <div className="badge-row">
          <Badge tone={categoryTone}>{server.category}</Badge>
          <Badge tone="neutral">{server.runtime}</Badge>
          {hasActiveProject ? (
            <Badge tone={server.enabled ? 'success' : 'neutral'}>
              {server.enabled ? 'Enabled in Project' : 'Not Enabled'}
            </Badge>
          ) : null}
          {configMeta ? (
            <Badge tone={configMeta.tone}>{configMeta.label}</Badge>
          ) : null}
        </div>

        <p className="mcp-server-desc">
          {server.description || 'No catalog description provided.'}
        </p>

        {server.capabilities.length > 0 ? (
          <div className="mcp-tag-list" aria-label="Capabilities">
            {server.capabilities.map((capability) => (
              <span key={capability} className="mcp-capability-tag">
                {capability}
              </span>
            ))}
          </div>
        ) : null}
      </div>

      <div className="mcp-server-card-footer">
        <div className="meta-row">
          <span>Transport: {server.transport}</span>
          <span>Runtime: {server.runtime}</span>
          {server.installationStatus ? (
            <span>Install: {server.installationStatus.replace(/_/g, ' ')}</span>
          ) : (
            <span>Not installed on device</span>
          )}
        </div>

        <div className="mcp-server-actions">
          <Button
            variant="secondary"
            size="sm"
            onClick={() => onViewDetails(server)}
          >
            View Details
          </Button>
          <Button
            variant={server.enabled ? 'secondary' : 'primary'}
            size="sm"
            aria-pressed={server.enabled}
            disabled={!hasActiveProject || isBusy}
            title={
              hasActiveProject
                ? 'Enable or disable this server for the active project'
                : 'Select or create an active project first'
            }
            onClick={() => onToggleEnabled(server)}
          >
            {server.enabled ? (
              <>
                <CheckIcon size={14} />
                Enabled
              </>
            ) : (
              'Enable for Project'
            )}
          </Button>
        </div>
      </div>
    </Card>
  );
}
