import type { McpServer } from '../../types';
import { Badge, Button, InfoIcon, Modal, Toggle } from '../ui';
import {
  getCategoryTone,
  getConfigurationStatusMeta,
  getInstallationStatusMeta,
  getVerifiedStatusMeta,
} from './statusMeta';

export interface McpServerDetailModalProps {
  server: McpServer | null;
  open: boolean;
  hasActiveProject: boolean;
  activeProjectName?: string;
  isBusy?: boolean;
  onClose: () => void;
  onToggleEnabled: (server: McpServer, nextEnabled: boolean) => void;
}

export function McpServerDetailModal({
  server,
  open,
  hasActiveProject,
  activeProjectName,
  isBusy = false,
  onClose,
  onToggleEnabled,
}: McpServerDetailModalProps) {
  if (!server) {
    return null;
  }

  const verifiedMeta = getVerifiedStatusMeta(server.verifiedStatus);
  const categoryTone = getCategoryTone(server.category);
  const configMeta = getConfigurationStatusMeta(server.configurationStatus);
  const installMeta = getInstallationStatusMeta(server.installationStatus);
  const permissionEntries = Object.entries(server.permissions ?? {});

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={server.name}
      subtitle={`${server.packageName} · ${server.runtime}`}
      size="lg"
      footer={
        <Button variant="secondary" onClick={onClose}>
          Close
        </Button>
      }
    >
      <div className="badge-row">
        <Badge tone={categoryTone}>{server.category}</Badge>
        <Badge tone={verifiedMeta.tone}>{verifiedMeta.label}</Badge>
        {hasActiveProject ? (
          <Badge tone={server.enabled ? 'success' : 'neutral'}>
            {server.enabled ? 'Enabled in Project' : 'Not Enabled'}
          </Badge>
        ) : null}
        {server.configurationStatus ? (
          <Badge tone={configMeta.tone}>{configMeta.label}</Badge>
        ) : null}
      </div>

      <div className="callout callout-info">
        <InfoIcon size={16} style={{ flexShrink: 0, marginTop: 2 }} />
        <span>
          <strong>Catalog Metadata:</strong> Records are loaded from PostgreSQL.
          Enabling a server records a project integration in the backend database
          without executing a live install or modifying local MCP client configs.
        </span>
      </div>

      <div className="mcp-detail-section">
        <h3 className="mcp-detail-heading">Overview</h3>
        <p className="mcp-server-desc">
          {server.description || 'No description provided in the catalog.'}
        </p>
      </div>

      <div className="mcp-meta-grid">
        <div className="mcp-meta-cell">
          <span className="mcp-meta-label">Package Name</span>
          <span className="mcp-meta-value text-mono">{server.packageName}</span>
        </div>
        <div className="mcp-meta-cell">
          <span className="mcp-meta-label">Runtime</span>
          <span className="mcp-meta-value">{server.runtime}</span>
        </div>
        <div className="mcp-meta-cell">
          <span className="mcp-meta-label">Transport</span>
          <span className="mcp-meta-value text-mono">{server.transport}</span>
        </div>
        <div className="mcp-meta-cell">
          <span className="mcp-meta-label">Verification Status</span>
          <span className="mcp-meta-value">{verifiedMeta.label}</span>
        </div>
        {server.sourceUrl ? (
          <div className="mcp-meta-cell">
            <span className="mcp-meta-label">Source URL</span>
            <a
              className="mcp-meta-value"
              href={server.sourceUrl}
              target="_blank"
              rel="noreferrer"
            >
              {server.sourceUrl}
            </a>
          </div>
        ) : null}
        {server.installationId ? (
          <>
            <div className="mcp-meta-cell">
              <span className="mcp-meta-label">Installation Status</span>
              <span className="mcp-meta-value">{installMeta.label}</span>
            </div>
            <div className="mcp-meta-cell">
              <span className="mcp-meta-label">Device ID</span>
              <span className="mcp-meta-value text-mono">
                {server.deviceId || 'default'}
              </span>
            </div>
            <div className="mcp-meta-cell">
              <span className="mcp-meta-label">Installed Version</span>
              <span className="mcp-meta-value">
                {server.installedVersion || 'Not installed'}
              </span>
            </div>
          </>
        ) : null}
      </div>

      {server.capabilities.length > 0 ? (
        <div className="mcp-detail-section">
          <h3 className="mcp-detail-heading">Capabilities</h3>
          <div className="mcp-tag-list">
            {server.capabilities.map((capability) => (
              <span key={capability} className="mcp-capability-tag">
                {capability}
              </span>
            ))}
          </div>
        </div>
      ) : null}

      <div className="mcp-detail-section">
        <h3 className="mcp-detail-heading">Project Permissions Metadata</h3>
        {permissionEntries.length === 0 ? (
          <p className="text-caption text-muted">
            No custom permission overrides recorded for this project integration.
          </p>
        ) : (
          <ul className="mcp-permission-list">
            {permissionEntries.map(([key, value]) => (
              <li key={key} className="mcp-permission-item">
                <span className="mcp-permission-dot" aria-hidden="true" />
                <span>
                  <strong className="text-mono">{key}</strong>: {String(value)}
                </span>
              </li>
            ))}
          </ul>
        )}
      </div>

      <div className="settings-divider-row">
        <Toggle
          checked={server.enabled}
          disabled={!hasActiveProject || isBusy}
          onChange={(nextChecked) => onToggleEnabled(server, nextChecked)}
          label={
            hasActiveProject
              ? `Enable for ${activeProjectName || 'Active Project'}`
              : 'Select an active project to enable'
          }
          description={
            hasActiveProject
              ? 'Persists this integration state in PostgreSQL and logs an activity event.'
              : 'Open Dashboard or Project Workspace to create or select a project first.'
          }
        />
      </div>
    </Modal>
  );
}
