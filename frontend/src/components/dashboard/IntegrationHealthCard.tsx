import { useMemo, type ReactElement } from 'react';
import type { McpServer } from '../../types';
import {
  AlertTriangleIcon,
  ArrowRightIcon,
  Button,
  Card,
  DiscoverIcon,
  ProgressBar,
  RefreshIcon,
  ShieldIcon,
} from '../ui';
import { deriveIntegrationHealth } from './dashboardMeta';

export interface IntegrationHealthCardProps {
  servers: ReadonlyArray<McpServer>;
  isLoading: boolean;
  isBackendReady: boolean;
  isRefreshing: boolean;
  onManageIntegrations: () => void;
  onBrowseCatalog: () => void;
  onRetry: () => void;
}

export function IntegrationHealthCard({
  servers,
  isLoading,
  isBackendReady,
  isRefreshing,
  onManageIntegrations,
  onBrowseCatalog,
  onRetry,
}: IntegrationHealthCardProps): ReactElement {
  const health = useMemo(() => deriveIntegrationHealth(servers), [servers]);

  const metrics = [
    {
      key: 'enabled',
      label: 'Enabled',
      value: health.enabled,
      dotClass: 'is-enabled',
      toneClass: 'is-success',
    },
    {
      key: 'configured',
      label: 'Configured',
      value: health.configured,
      dotClass: 'is-configured',
      toneClass: 'is-success',
    },
    {
      key: 'pending',
      label: 'Pending setup',
      value: health.pending,
      dotClass: 'is-pending',
      toneClass: 'is-info',
    },
    {
      key: 'attention',
      label: 'Needs attention',
      value: health.needsAttention,
      dotClass: 'is-attention',
      toneClass: 'is-warning',
    },
    {
      key: 'disabled',
      label: 'Disabled',
      value: health.disabled,
      dotClass: 'is-disabled',
      toneClass: 'is-muted',
    },
  ];

  return (
    <Card className="dash-panel-card dash-health-card" padding="md">
      <div className="dash-card-head">
        <div className="dash-card-title-group">
          <span className="dash-icon-box dash-icon-cyan" aria-hidden="true">
            <ShieldIcon size={16} />
          </span>
          <div>
            <h3 className="dash-card-title">Integration Health</h3>
            <p className="dash-card-subtitle">
              Project-scoped readiness across catalog MCP servers.
            </p>
          </div>
        </div>
        <Button size="sm" variant="ghost" onClick={onManageIntegrations}>
          Manage
          <ArrowRightIcon size={13} />
        </Button>
      </div>

      {isLoading ? (
        <div className="dash-loading-panel" aria-busy="true">
          <span className="dash-skeleton-line is-lg" aria-hidden="true" />
          <span className="dash-skeleton-line" aria-hidden="true" />
          <span className="dash-skeleton-block" aria-hidden="true" />
          <span className="sr-only">Loading integration health…</span>
        </div>
      ) : !isBackendReady ? (
        <div className="dash-panel-state" role="status">
          <AlertTriangleIcon size={18} />
          <div>
            <span className="dash-panel-state-title">
              Integration health unavailable
            </span>
            <span className="dash-panel-state-copy">
              Connect to the FastAPI backend and PostgreSQL to evaluate project
              integrations.
            </span>
          </div>
          <Button
            size="sm"
            variant="secondary"
            disabled={isRefreshing}
            onClick={onRetry}
          >
            <RefreshIcon size={14} />
            {isRefreshing ? 'Retrying…' : 'Retry'}
          </Button>
        </div>
      ) : servers.length === 0 ? (
        <div className="dash-panel-state" role="status">
          <DiscoverIcon size={18} />
          <div>
            <span className="dash-panel-state-title">No catalog servers yet</span>
            <span className="dash-panel-state-copy">
              Seed the MCP catalog in PostgreSQL to start tracking integration
              readiness.
            </span>
          </div>
          <Button size="sm" variant="secondary" onClick={onBrowseCatalog}>
            Browse catalog
          </Button>
        </div>
      ) : (
        <>
          <div className="dash-health-summary">
            <div className="dash-health-figure">
              <span className="dash-health-big">
                {health.enabled}
                <span className="dash-health-big-denom">/{health.total}</span>
              </span>
              <span className="dash-health-caption">enabled integrations</span>
            </div>
            <div className="dash-health-readiness">
              <span className="dash-health-caption">
                {health.configured} of {health.total} configured
              </span>
              <span className="dash-health-caption">
                {health.enabled} enabled
              </span>
            </div>
          </div>

          <ProgressBar
            value={health.readinessPct}
            tone={
              health.needsAttention > 0
                ? 'warning'
                : health.readinessPct > 0
                  ? 'success'
                  : 'neutral'
            }
            size="sm"
            label="Integration readiness"
            showValue
            className="dash-health-progress"
          />

          <div className="dash-health-metrics">
            {metrics.map((metric) => (
              <div
                key={metric.key}
                className={`dash-health-metric ${metric.toneClass}`}
              >
                <span className="dash-health-metric-label">
                  <span
                    className={`dash-legend-dot ${metric.dotClass}`}
                    aria-hidden="true"
                  />
                  {metric.label}
                </span>
                <span className="dash-health-metric-value">{metric.value}</span>
              </div>
            ))}
          </div>

          {health.attentionServers.length > 0 ? (
            <div className="dash-attention-row" role="note">
              <AlertTriangleIcon size={14} />
              <span>
                <strong>Needs attention:</strong>{' '}
                {health.attentionServers.map((server) => server.name).join(', ')}
              </span>
            </div>
          ) : null}

          <div className="dash-card-footer-row">
            <Button
              size="sm"
              variant="secondary"
              onClick={onManageIntegrations}
            >
              Manage integrations
              <ArrowRightIcon size={13} />
            </Button>
            <Button size="sm" variant="ghost" onClick={onBrowseCatalog}>
              Browse catalog
            </Button>
          </div>
        </>
      )}
    </Card>
  );
}
