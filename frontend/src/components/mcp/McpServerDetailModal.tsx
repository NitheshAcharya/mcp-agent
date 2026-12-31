import type { McpServer, RecommendationItem } from '../../types';
import {
  AlertTriangleIcon,
  Badge,
  Button,
  CheckIcon,
  ExternalLinkIcon,
  InfoIcon,
  Modal,
  PlusIcon,
  ShieldIcon,
  SparklesIcon,
  Toggle,
} from '../ui';
import { ServerGlyph } from './ServerGlyph';
import {
  clampMatchScore,
  formatMatchScore,
  getCategoryTone,
  getConfigurationStatusMeta,
  getInstallationStatusMeta,
  getRecommendationCompatibilityMeta,
  getRegistrySourceLabel,
  getVerifiedStatusMeta,
} from './statusMeta';

export interface McpServerDetailModalProps {
  server: McpServer | null;
  open: boolean;
  hasActiveProject: boolean;
  activeProjectName?: string;
  isBusy?: boolean;
  recommendation?: RecommendationItem | null;
  inSetupPlan?: boolean;
  onClose: () => void;
  onToggleEnabled: (server: McpServer, nextEnabled: boolean) => void;
  onToggleSetupPlan?: (server: McpServer) => void;
}

export function McpServerDetailModal({
  server,
  open,
  hasActiveProject,
  activeProjectName,
  isBusy = false,
  recommendation = null,
  inSetupPlan = false,
  onClose,
  onToggleEnabled,
  onToggleSetupPlan,
}: McpServerDetailModalProps) {
  if (!server) {
    return null;
  }

  const verifiedMeta = getVerifiedStatusMeta(server.verifiedStatus);
  const categoryTone = getCategoryTone(server.category);
  const configMeta = getConfigurationStatusMeta(server.configurationStatus);
  const installMeta = getInstallationStatusMeta(server.installationStatus);
  const permissionEntries = Object.entries(server.permissions ?? {});
  const compatibility = getRecommendationCompatibilityMeta(recommendation);
  const score = clampMatchScore(recommendation?.score);
  const matchedCapabilities = recommendation?.matched_capabilities ?? [];
  const missingCapabilities = recommendation?.missing_capabilities ?? [];
  const registryLabel = getRegistrySourceLabel(server.registrySource);

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={server.name}
      subtitle={`${server.packageName} · ${server.runtime}`}
      size="lg"
      footer={
        <>
          {onToggleSetupPlan ? (
            <Button
              variant={inSetupPlan ? 'secondary' : 'primary'}
              disabled={!hasActiveProject}
              title={
                hasActiveProject
                  ? 'Toggle this server in the setup plan draft'
                  : 'Select or create an active project first'
              }
              onClick={() => onToggleSetupPlan(server)}
            >
              {inSetupPlan ? (
                <>
                  <CheckIcon size={16} />
                  Added to plan
                </>
              ) : (
                <>
                  <PlusIcon size={16} />
                  Add to setup plan
                </>
              )}
            </Button>
          ) : null}
          <Button variant="secondary" onClick={onClose}>
            Close
          </Button>
        </>
      }
    >
      <div className="mcp-detail-hero">
        <ServerGlyph
          name={server.name}
          category={server.category}
          size="lg"
        />
        <div className="mcp-detail-hero-badges">
          <Badge tone={categoryTone}>{server.category}</Badge>
          <Badge tone={verifiedMeta.tone}>{verifiedMeta.label}</Badge>
          {server.version ? (
            <span className="mcp-meta-chip">v{server.version}</span>
          ) : null}
          <span className="mcp-meta-chip">{registryLabel}</span>
          {hasActiveProject ? (
            <Badge tone={server.enabled ? 'success' : 'neutral'}>
              {server.enabled ? 'Enabled in Project' : 'Not Enabled'}
            </Badge>
          ) : null}
          {server.configurationStatus ? (
            <Badge tone={configMeta.tone}>{configMeta.label}</Badge>
          ) : null}
        </div>
      </div>

      {recommendation ? (
        <section
          className={`mcp-detail-section mcp-detail-compat mcp-compat-${compatibility.variant}`}
          aria-label="Project compatibility"
        >
          <div className="mcp-detail-compat-head">
            <h3 className="mcp-detail-heading">
              {compatibility.variant === 'full' ? (
                <ShieldIcon size={14} />
              ) : (
                <SparklesIcon size={14} />
              )}
              Project Match
            </h3>
            <div className="mcp-detail-compat-score">
              <Badge tone={compatibility.tone}>{compatibility.label}</Badge>
              <span className="mcp-compat-score">
                {formatMatchScore(score)}
                <span className="mcp-compat-score-max">/100</span>
              </span>
            </div>
          </div>
          <div
            className="mcp-compat-track"
            role="progressbar"
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={Math.round(score)}
            aria-label={`Compatibility score for ${server.name}`}
          >
            <span
              className="mcp-compat-fill"
              style={{ width: `${score}%` }}
            />
          </div>
          <p className="mcp-compat-explanation">
            <span className="mcp-compat-why">Why recommended:</span>{' '}
            {recommendation.explanation ||
              'Matched against your saved project requirements.'}
          </p>
          {matchedCapabilities.length > 0 || missingCapabilities.length > 0 ? (
            <div className="mcp-detail-compat-grid">
              <div className="mcp-compat-signals">
                <span className="mcp-compat-signals-label">
                  Matched capabilities
                </span>
                {matchedCapabilities.length > 0 ? (
                  <div className="mcp-compat-signal-list">
                    {matchedCapabilities.map((capability) => (
                      <span
                        key={capability}
                        className="mcp-compat-signal is-matched"
                      >
                        <CheckIcon size={11} />
                        {capability}
                      </span>
                    ))}
                  </div>
                ) : (
                  <span className="text-caption text-muted">
                    None recorded in this recommendation.
                  </span>
                )}
              </div>
              <div className="mcp-compat-signals">
                <span className="mcp-compat-signals-label">
                  Missing capabilities
                </span>
                {missingCapabilities.length > 0 ? (
                  <div className="mcp-compat-signal-list">
                    {missingCapabilities.map((capability) => (
                      <span
                        key={capability}
                        className="mcp-compat-signal is-missing"
                      >
                        <AlertTriangleIcon size={11} />
                        {capability}
                      </span>
                    ))}
                  </div>
                ) : (
                  <span className="text-caption text-muted">
                    No capability gaps recorded.
                  </span>
                )}
              </div>
            </div>
          ) : null}
        </section>
      ) : hasActiveProject ? (
        <div className="mcp-detail-unscored">
          <SparklesIcon size={15} />
          <span>
            Not scored for{' '}
            <strong>{activeProjectName || 'the active project'}</strong> yet.
            Run MCP discovery in Project Workspace to generate compatibility
            scoring.
          </span>
        </div>
      ) : null}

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
        {server.version ? (
          <div className="mcp-meta-cell">
            <span className="mcp-meta-label">Version</span>
            <span className="mcp-meta-value text-mono">{server.version}</span>
          </div>
        ) : null}
        {server.registrySource ? (
          <div className="mcp-meta-cell">
            <span className="mcp-meta-label">Registry Source</span>
            <span className="mcp-meta-value">{registryLabel}</span>
          </div>
        ) : null}
        {server.sourceUrl ? (
          <div className="mcp-meta-cell mcp-meta-cell-wide">
            <span className="mcp-meta-label">Source URL</span>
            <a
              className="mcp-meta-value mcp-meta-link"
              href={server.sourceUrl}
              target="_blank"
              rel="noreferrer"
            >
              <span>{server.sourceUrl}</span>
              <ExternalLinkIcon size={13} />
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

      <div className="settings-divider-row mcp-detail-toggle-row">
        <Toggle
          checked={server.enabled}
          disabled={!hasActiveProject || isBusy}
          onChange={(nextChecked) => onToggleEnabled(server, nextChecked)}
          label={
            isBusy
              ? 'Saving…'
              : hasActiveProject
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
