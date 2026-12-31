import type { McpServer, RecommendationItem } from '../../types';
import {
  AlertTriangleIcon,
  Badge,
  Button,
  Card,
  CheckIcon,
  PlusIcon,
  ShieldIcon,
  SparklesIcon,
} from '../ui';
import { ServerGlyph } from './ServerGlyph';
import {
  clampMatchScore,
  formatMatchScore,
  getCategoryTone,
  getConfigurationStatusMeta,
  getRecommendationCompatibilityMeta,
  getRegistrySourceLabel,
  getVerifiedStatusMeta,
} from './statusMeta';

export interface McpServerCardProps {
  server: McpServer;
  hasActiveProject: boolean;
  isBusy?: boolean;
  recommendation?: RecommendationItem | null;
  inSetupPlan?: boolean;
  onViewDetails: (server: McpServer) => void;
  onToggleEnabled: (server: McpServer) => void;
  onToggleSetupPlan?: (server: McpServer) => void;
}

export function McpServerCard({
  server,
  hasActiveProject,
  isBusy = false,
  recommendation = null,
  inSetupPlan = false,
  onViewDetails,
  onToggleEnabled,
  onToggleSetupPlan,
}: McpServerCardProps) {
  const verifiedMeta = getVerifiedStatusMeta(server.verifiedStatus);
  const categoryTone = getCategoryTone(server.category);
  const configMeta = server.configurationStatus
    ? getConfigurationStatusMeta(server.configurationStatus)
    : null;
  const registryLabel = getRegistrySourceLabel(server.registrySource);
  const compatibility = getRecommendationCompatibilityMeta(recommendation);
  const score = clampMatchScore(recommendation?.score);
  const matchedCapabilities = recommendation?.matched_capabilities ?? [];
  const missingCapabilities = recommendation?.missing_capabilities ?? [];
  const capabilityPreview = server.capabilities.slice(0, 5);
  const extraCapabilityCount = Math.max(
    0,
    server.capabilities.length - capabilityPreview.length,
  );

  return (
    <Card className="mcp-server-card" padding="none">
      <div className="mcp-server-card-glow" aria-hidden="true" />

      <div className="mcp-server-card-top">
        <div className="mcp-server-card-header">
          <div className="mcp-server-title-wrap">
            <ServerGlyph
              name={server.name}
              category={server.category}
              size="md"
            />
            <div className="mcp-server-title-text">
              <h3 className="mcp-server-name">{server.name}</h3>
              <span className="mcp-server-slug">{server.packageName}</span>
            </div>
          </div>
          <span
            className={`mcp-verified-tick ${
              verifiedMeta.value === 'verified'
                ? 'is-verified'
                : verifiedMeta.value === 'community'
                  ? 'is-community'
                  : 'is-unverified'
            }`}
            title={`Verification: ${verifiedMeta.label}`}
          >
            <Badge tone={verifiedMeta.tone}>{verifiedMeta.label}</Badge>
          </span>
        </div>

        <div className="mcp-card-badge-row">
          <Badge tone={categoryTone}>{server.category}</Badge>
          <span className="mcp-meta-chip">{server.runtime}</span>
          {server.version ? (
            <span className="mcp-meta-chip">v{server.version}</span>
          ) : null}
          {hasActiveProject ? (
            <span
              className={`mcp-project-status ${
                server.enabled ? 'is-enabled' : 'is-disabled'
              }`}
            >
              {server.enabled ? (
                <>
                  <CheckIcon size={12} />
                  Enabled in project
                </>
              ) : (
                'Not enabled'
              )}
            </span>
          ) : null}
          {configMeta && server.configurationStatus ? (
            <Badge tone={configMeta.tone}>{configMeta.label}</Badge>
          ) : null}
        </div>

        <p className="mcp-server-desc mcp-server-desc-clamped">
          {server.description || 'No catalog description provided.'}
        </p>

        {capabilityPreview.length > 0 ? (
          <div className="mcp-tag-list" aria-label="Capabilities">
            {capabilityPreview.map((capability) => (
              <span key={capability} className="mcp-capability-tag">
                {capability}
              </span>
            ))}
            {extraCapabilityCount > 0 ? (
              <span className="mcp-capability-tag mcp-capability-more">
                +{extraCapabilityCount} more
              </span>
            ) : null}
          </div>
        ) : null}

        <div
          className={`mcp-compat mcp-compat-${compatibility.variant}`}
          aria-label="Project compatibility"
        >
          {recommendation ? (
            <>
              <div className="mcp-compat-head">
                <span className="mcp-compat-label">
                  {compatibility.variant === 'full' ? (
                    <ShieldIcon size={14} />
                  ) : (
                    <SparklesIcon size={14} />
                  )}
                  {compatibility.label}
                </span>
                <span className="mcp-compat-score">
                  {formatMatchScore(score)}
                  <span className="mcp-compat-score-max">/100</span>
                </span>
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
              {matchedCapabilities.length > 0 ? (
                <div className="mcp-compat-signals">
                  <span className="mcp-compat-signals-label">Matched</span>
                  <div className="mcp-compat-signal-list">
                    {matchedCapabilities.slice(0, 4).map((capability) => (
                      <span
                        key={capability}
                        className="mcp-compat-signal is-matched"
                      >
                        <CheckIcon size={11} />
                        {capability}
                      </span>
                    ))}
                    {matchedCapabilities.length > 4 ? (
                      <span className="mcp-compat-signal is-matched">
                        +{matchedCapabilities.length - 4}
                      </span>
                    ) : null}
                  </div>
                </div>
              ) : null}
              {missingCapabilities.length > 0 ? (
                <div className="mcp-compat-signals">
                  <span className="mcp-compat-signals-label">Missing</span>
                  <div className="mcp-compat-signal-list">
                    {missingCapabilities.slice(0, 3).map((capability) => (
                      <span
                        key={capability}
                        className="mcp-compat-signal is-missing"
                      >
                        <AlertTriangleIcon size={11} />
                        {capability}
                      </span>
                    ))}
                    {missingCapabilities.length > 3 ? (
                      <span className="mcp-compat-signal is-missing">
                        +{missingCapabilities.length - 3}
                      </span>
                    ) : null}
                  </div>
                </div>
              ) : null}
            </>
          ) : (
            <div className="mcp-compat-unscored">
              <span className="mcp-compat-label mcp-compat-label-muted">
                <span className="mcp-compat-dot" aria-hidden="true" />
                {compatibility.label}
              </span>
              <span className="mcp-compat-unscored-copy">
                {hasActiveProject
                  ? 'No recommendation score for this project yet. Run discovery in the workspace to score it.'
                  : 'Select an active project to see compatibility scoring.'}
              </span>
            </div>
          )}
        </div>
      </div>

      <div className="mcp-server-card-footer">
        <div className="mcp-card-meta-row">
          <span className="mcp-card-meta-item">
            <span className="mcp-card-meta-key">Transport</span>
            <span className="mcp-card-meta-value">{server.transport}</span>
          </span>
          <span className="mcp-card-meta-item">
            <span className="mcp-card-meta-key">Registry</span>
            <span className="mcp-card-meta-value">{registryLabel}</span>
          </span>
          {server.installationStatus ? (
            <span className="mcp-card-meta-item">
              <span className="mcp-card-meta-key">Install</span>
              <span className="mcp-card-meta-value">
                {server.installationStatus.replace(/_/g, ' ')}
              </span>
            </span>
          ) : null}
        </div>

        <div className="mcp-server-actions">
          <Button
            variant="ghost"
            size="sm"
            className="mcp-card-action-btn"
            onClick={() => onViewDetails(server)}
          >
            Details
          </Button>
          {onToggleSetupPlan ? (
            <Button
              variant="secondary"
              size="sm"
              className={`mcp-card-action-btn mcp-plan-btn ${
                inSetupPlan ? 'is-added' : ''
              }`}
              aria-pressed={inSetupPlan}
              disabled={!hasActiveProject}
              title={
                hasActiveProject
                  ? inSetupPlan
                    ? 'Remove this server from the setup plan draft'
                    : 'Add this server to the setup plan draft'
                  : 'Select or create an active project first'
              }
              onClick={() => onToggleSetupPlan(server)}
            >
              {inSetupPlan ? (
                <>
                  <CheckIcon size={14} />
                  Added to plan
                </>
              ) : (
                <>
                  <PlusIcon size={14} />
                  Add to setup plan
                </>
              )}
            </Button>
          ) : null}
          <Button
            variant={server.enabled ? 'secondary' : 'primary'}
            size="sm"
            className={`mcp-card-action-btn mcp-enable-btn ${
              server.enabled ? 'is-enabled' : ''
            }`}
            aria-pressed={server.enabled}
            disabled={!hasActiveProject || isBusy}
            title={
              hasActiveProject
                ? 'Enable or disable this server for the active project'
                : 'Select or create an active project first'
            }
            onClick={() => onToggleEnabled(server)}
          >
            {isBusy ? (
              'Saving…'
            ) : server.enabled ? (
              <>
                <CheckIcon size={14} />
                Enabled
              </>
            ) : (
              'Enable'
            )}
          </Button>
        </div>
      </div>
    </Card>
  );
}
