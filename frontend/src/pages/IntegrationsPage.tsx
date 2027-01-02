import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactElement,
} from 'react';
import {
  getCategoryTone,
  getConfigurationStatusMeta,
  getConnectionStatusMeta,
  getInstallationStatusMeta,
  getVerifiedStatusMeta,
  McpCredentialsModal,
  McpServerDetailModal,
  McpToolsModal,
  ServerGlyph,
} from '../components/mcp';
import '../components/mcp/mcp.css';
import './integrations.css';
import {
  AlertTriangleIcon,
  Badge,
  Button,
  Card,
  CheckIcon,
  DiscoverIcon,
  EmptyState,
  InfoIcon,
  IntegrationsIcon,
  KeyIcon,
  LayersIcon,
  Modal,
  RefreshIcon,
  SectionHeader,
  ServerIcon,
  Toggle,
  WrenchIcon,
  type BadgeTone,
} from '../components/ui';
import { useAppState } from '../hooks';
import {
  ApiError,
  checkMcpServerHealth,
  formatTimestamp,
  getAgentsStatus,
  getErrorMessage,
  reconnectMcpServer,
} from '../services';
import type { AgentsStatusResponse, McpServer } from '../types';

type IntegrationFilter = 'all' | 'enabled' | 'disabled';

interface IntegrationPresentation {
  configMeta: ReturnType<typeof getConfigurationStatusMeta>;
  installMeta: ReturnType<typeof getInstallationStatusMeta>;
  needsAttention: boolean;
  fullyConfigured: boolean;
  statusLabel: string;
  statusTone: BadgeTone;
}

function getIntegrationPresentation(server: McpServer): IntegrationPresentation {
  const configMeta = getConfigurationStatusMeta(server.configurationStatus);
  const installMeta = getInstallationStatusMeta(server.installationStatus);
  const needsAttention =
    configMeta.value === 'needs_attention' || installMeta.value === 'failed';
  const fullyConfigured =
    configMeta.value === 'configured' && installMeta.value === 'installed';

  let statusLabel: string;
  let statusTone: BadgeTone;
  if (needsAttention) {
    statusLabel = 'Needs attention';
    statusTone = 'warning';
  } else if (!server.enabled) {
    statusLabel = 'Disabled';
    statusTone = 'neutral';
  } else if (!fullyConfigured) {
    statusLabel = 'Pending setup';
    statusTone = 'info';
  } else {
    statusLabel = 'Enabled';
    statusTone = 'success';
  }

  return {
    configMeta,
    installMeta,
    needsAttention,
    fullyConfigured,
    statusLabel,
    statusTone,
  };
}

export function IntegrationsPage(): ReactElement {
  const {
    mcpServers,
    projectIntegrations,
    activeProject,
    settings,
    backendHealth,
    apiReachable,
    isLoading,
    isRefreshing,
    isIntegrationsLoading,
    error,
    refreshAll,
    navigate,
    toggleMcpServerEnabled,
  } = useAppState();

  const isBackendReady =
    apiReachable && backendHealth?.database.status === 'connected';

  const [filter, setFilter] = useState<IntegrationFilter>('all');
  const [detailServerId, setDetailServerId] = useState<string | null>(null);
  const [credentialsServerId, setCredentialsServerId] = useState<string | null>(
    null,
  );
  const [toolsServerId, setToolsServerId] = useState<string | null>(null);
  const [pendingDisableId, setPendingDisableId] = useState<string | null>(null);
  const [busyServerId, setBusyServerId] = useState<string | null>(null);
  const [runtimeActionByServer, setRuntimeActionByServer] = useState<
    Record<string, 'health-check' | 'reconnect' | undefined>
  >({});
  const [actionError, setActionError] = useState<string | null>(null);
  const [actionSuccess, setActionSuccess] = useState<string | null>(null);

  const [agentsStatus, setAgentsStatus] = useState<AgentsStatusResponse | null>(
    null,
  );
  const [agentLoading, setAgentLoading] = useState(true);
  const [agentError, setAgentError] = useState<string | null>(null);
  const agentAbortRef = useRef<AbortController | null>(null);

  const loadAgentStatus = useCallback(async () => {
    agentAbortRef.current?.abort();
    const controller = new AbortController();
    agentAbortRef.current = controller;

    setAgentLoading(true);
    setAgentError(null);

    try {
      const response = await getAgentsStatus(controller.signal);
      if (controller.signal.aborted) return;
      setAgentsStatus(response);
    } catch (err) {
      if (
        (err instanceof ApiError && err.code === 'aborted') ||
        controller.signal.aborted
      ) {
        return;
      }
      setAgentError(
        getErrorMessage(err, 'Unable to check Local Agent status.'),
      );
    } finally {
      if (agentAbortRef.current === controller) {
        agentAbortRef.current = null;
        setAgentLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    void loadAgentStatus();
    return () => {
      agentAbortRef.current?.abort();
    };
  }, [loadAgentStatus]);

  const primaryAgent = useMemo(() => {
    if (!agentsStatus?.agents.length) return null;
    return (
      agentsStatus.agents.find((agent) => agent.is_connected) ??
      agentsStatus.agents[0]
    );
  }, [agentsStatus]);

  const primaryCapabilities = useMemo(() => {
    if (!primaryAgent?.capabilities) return [];
    return Object.entries(primaryAgent.capabilities)
      .filter(([, enabled]) => Boolean(enabled))
      .map(([name]) => name);
  }, [primaryAgent]);

  const agentBadge: { label: string; tone: BadgeTone } = useMemo(() => {
    if (agentLoading && !agentsStatus) {
      return { label: 'Checking…', tone: 'neutral' };
    }
    if (agentError) {
      return { label: 'Unavailable', tone: 'danger' };
    }
    if (!agentsStatus || !agentsStatus.configured) {
      return { label: 'Auth Not Configured', tone: 'warning' };
    }
    if (agentsStatus.connected_count > 0) {
      return {
        label: `Connected (${agentsStatus.connected_count})`,
        tone: 'success',
      };
    }
    return { label: 'Disconnected', tone: 'danger' };
  }, [agentLoading, agentError, agentsStatus]);

  const attachedCount = projectIntegrations.length;
  const enabledCount = useMemo(
    () => mcpServers.filter((server) => server.enabled).length,
    [mcpServers],
  );
  const disabledCount = mcpServers.length - enabledCount;

  const configuredCount = useMemo(
    () =>
      mcpServers.filter(
        (server) =>
          getConfigurationStatusMeta(server.configurationStatus).value ===
          'configured',
      ).length,
    [mcpServers],
  );

  const needsAttentionCount = useMemo(
    () =>
      mcpServers.filter((server) => {
        const configMeta = getConfigurationStatusMeta(
          server.configurationStatus,
        );
        const installMeta = getInstallationStatusMeta(
          server.installationStatus,
        );
        return (
          configMeta.value === 'needs_attention' ||
          installMeta.value === 'failed'
        );
      }).length,
    [mcpServers],
  );

  const filteredServers = useMemo(() => {
    switch (filter) {
      case 'enabled':
        return mcpServers.filter((server) => server.enabled);
      case 'disabled':
        return mcpServers.filter((server) => !server.enabled);
      case 'all':
        return mcpServers;
    }
  }, [mcpServers, filter]);

  const detailServer = useMemo(
    () => mcpServers.find((server) => server.id === detailServerId) ?? null,
    [mcpServers, detailServerId],
  );

  const credentialsServer = useMemo(
    () =>
      mcpServers.find((server) => server.id === credentialsServerId) ?? null,
    [mcpServers, credentialsServerId],
  );

  const toolsServer = useMemo(
    () => mcpServers.find((server) => server.id === toolsServerId) ?? null,
    [mcpServers, toolsServerId],
  );

  const pendingDisableServer = useMemo(
    () => mcpServers.find((server) => server.id === pendingDisableId) ?? null,
    [mcpServers, pendingDisableId],
  );

  const performToggle = async (server: McpServer, nextEnabled: boolean) => {
    setActionError(null);
    setActionSuccess(null);
    setBusyServerId(server.id);
    try {
      await toggleMcpServerEnabled(server.id, nextEnabled);
      setActionSuccess(
        `${server.name} ${nextEnabled ? 'enabled' : 'disabled'} for ${activeProject?.name || 'active project'}.`,
      );
    } catch (err) {
      setActionError(getErrorMessage(err, 'Failed to update integration.'));
    } finally {
      setBusyServerId(null);
    }
  };

  const handleCheckConnection = async (server: McpServer) => {
    setActionError(null);
    setActionSuccess(null);
    setBusyServerId(server.id);
    setRuntimeActionByServer((prev) => ({
      ...prev,
      [server.id]: 'health-check',
    }));
    try {
      const result = await checkMcpServerHealth(server.id, {
        project_id: activeProject?.id ?? null,
      });
      await refreshAll();
      const statusLabel = getConnectionStatusMeta(result.connection_status).label;
      if (result.connection_status === 'connected') {
        setActionSuccess(
          `${server.name} is ${statusLabel} (${result.tools_count} tool${result.tools_count === 1 ? '' : 's'}).`,
        );
      } else {
        setActionError(
          result.health_message ||
            `${server.name} reported status: ${statusLabel}.`,
        );
      }
    } catch (err) {
      setActionError(
        getErrorMessage(err, `Health check failed for ${server.name}.`),
      );
    } finally {
      setRuntimeActionByServer((prev) => ({ ...prev, [server.id]: undefined }));
      setBusyServerId(null);
    }
  };

  const handleReconnect = async (server: McpServer) => {
    setActionError(null);
    setActionSuccess(null);
    setBusyServerId(server.id);
    setRuntimeActionByServer((prev) => ({
      ...prev,
      [server.id]: 'reconnect',
    }));
    try {
      const result = await reconnectMcpServer(server.id, {
        project_id: activeProject?.id ?? null,
      });
      await refreshAll();
      const statusLabel = getConnectionStatusMeta(result.connection_status).label;
      if (result.connection_status === 'connected') {
        setActionSuccess(
          `Reconnected ${server.name} (${result.tools_count} tool${result.tools_count === 1 ? '' : 's'} available).`,
        );
      } else {
        setActionError(
          result.health_message ||
            `Reconnect finished with status: ${statusLabel}.`,
        );
      }
    } catch (err) {
      setActionError(
        getErrorMessage(err, `Failed to reconnect ${server.name}.`),
      );
    } finally {
      setRuntimeActionByServer((prev) => ({ ...prev, [server.id]: undefined }));
      setBusyServerId(null);
    }
  };

  const handleToggleRequest = (server: McpServer, nextEnabled: boolean) => {
    if (
      !nextEnabled &&
      server.enabled &&
      settings.confirmBeforeDisableIntegration
    ) {
      setPendingDisableId(server.id);
      return;
    }
    void performToggle(server, nextEnabled);
  };

  const confirmDisable = async () => {
    if (pendingDisableServer) {
      const target = pendingDisableServer;
      setPendingDisableId(null);
      await performToggle(target, false);
    } else {
      setPendingDisableId(null);
    }
  };

  return (
    <div className="page-stack integrations-page">
      <header className="integrations-hero">
        <div className="integrations-hero-copy">
          <div className="integrations-hero-eyebrow">
            <Badge tone={isBackendReady ? 'info' : 'neutral'}>
              {activeProject
                ? `Project: ${activeProject.name}`
                : 'Project Scoped'}
            </Badge>
            <span className="integrations-hero-kicker">
              MCP Integration Control
            </span>
          </div>
          <h2 className="integrations-title">Integrations</h2>
          <p className="integrations-subtitle">
            Manage MCP server integrations attached to the active project.
            Changes persist to PostgreSQL via the FastAPI backend.
          </p>
        </div>
        <div className="integrations-hero-actions">
          <Button
            variant="secondary"
            disabled={isRefreshing || isLoading}
            onClick={() => {
              void refreshAll();
              void loadAgentStatus();
            }}
          >
            <RefreshIcon size={15} aria-hidden="true" />
            {isRefreshing ? 'Refreshing…' : 'Refresh'}
          </Button>
          <Button variant="primary" onClick={() => navigate('discover')}>
            <DiscoverIcon size={15} aria-hidden="true" />
            Browse MCP Discover
          </Button>
        </div>
      </header>

      {actionSuccess ? (
        <div className="integration-alert integration-alert--success" role="status">
          <span className="integration-alert-icon" aria-hidden="true">
            <CheckIcon size={16} />
          </span>
          <span className="integration-alert-copy">
            <strong>Action completed</strong>
            <span>{actionSuccess}</span>
          </span>
          <Button
            variant="ghost"
            size="sm"
            onClick={() => setActionSuccess(null)}
          >
            Dismiss
          </Button>
        </div>
      ) : null}

      {actionError ? (
        <div className="integration-alert" role="alert">
          <span className="integration-alert-icon" aria-hidden="true">
            <InfoIcon size={16} />
          </span>
          <span className="integration-alert-copy">
            <strong>Integration action failed</strong>
            <span>{actionError}</span>
          </span>
          <Button
            variant="ghost"
            size="sm"
            onClick={() => setActionError(null)}
          >
            Dismiss
          </Button>
        </div>
      ) : null}

      <section
        className={`agent-status-card agent-status-card--${agentBadge.tone}`}
        aria-labelledby="local-agent-status-title"
      >
        <div className="agent-status-head">
          <div className="agent-status-heading">
            <span
              className={`agent-status-orb agent-status-orb--${agentBadge.tone}`}
              aria-hidden="true"
            >
              <ServerIcon size={18} />
            </span>
            <div>
              <div className="agent-status-title-row">
                <h2 id="local-agent-status-title" className="agent-status-title">
                  Local Agent Status
                </h2>
                <Badge tone={agentBadge.tone}>{agentBadge.label}</Badge>
                {primaryAgent?.agent_version ? (
                  <Badge tone="neutral">v{primaryAgent.agent_version}</Badge>
                ) : null}
              </div>
              <p className="agent-status-subtitle">
                Outbound execution service for approved setup plans and local
                runtime handoff.
              </p>
            </div>
          </div>

          <div className="agent-status-actions">
            <Button
              variant="secondary"
              size="sm"
              disabled={agentLoading}
              onClick={() => void loadAgentStatus()}
            >
              {agentLoading ? 'Checking…' : 'Check Status'}
            </Button>
            <Button
              variant="primary"
              size="sm"
              onClick={() => navigate('execution')}
            >
              Open Execution Monitor
            </Button>
          </div>
        </div>

        <div className="agent-status-body">
          {agentError ? (
            <div className="agent-status-error" role="alert">
              <InfoIcon
                size={15}
                style={{ flexShrink: 0, marginTop: 1 }}
                aria-hidden="true"
              />
              <span>{agentError}</span>
            </div>
          ) : primaryAgent ? (
            <>
              <div className="agent-status-meta-grid">
                <div className="agent-status-meta-cell">
                  <span className="agent-status-meta-label">Agent</span>
                  <span className="agent-status-meta-value">
                    {primaryAgent.name}
                  </span>
                </div>
                <div className="agent-status-meta-cell">
                  <span className="agent-status-meta-label">OS</span>
                  <span className="agent-status-meta-value">
                    {primaryAgent.os_info || 'Unknown'}
                  </span>
                </div>
                <div className="agent-status-meta-cell">
                  <span className="agent-status-meta-label">Heartbeat</span>
                  <span className="agent-status-meta-value">
                    {primaryAgent.last_heartbeat_at
                      ? formatTimestamp(primaryAgent.last_heartbeat_at)
                      : 'Never'}
                  </span>
                </div>
              </div>
              <div className="agent-status-caps">
                <span className="agent-status-caps-label">Capabilities</span>
                {primaryCapabilities.length > 0 ? (
                  <div className="agent-status-caps-list">
                    {primaryCapabilities.map((cap) => (
                      <Badge key={cap} tone="info">
                        {cap}
                      </Badge>
                    ))}
                  </div>
                ) : (
                  <span className="text-caption text-muted">
                    No capabilities reported.
                  </span>
                )}
              </div>
            </>
          ) : agentLoading ? (
            <div className="agent-status-loading">
              <span
                className="agent-status-loading-dot"
                aria-hidden="true"
              />
              <span>Checking Local Agent connection…</span>
            </div>
          ) : (
            <div className="agent-status-empty">
              <InfoIcon
                size={15}
                style={{ flexShrink: 0, marginTop: 1 }}
                aria-hidden="true"
              />
              <span>
                {agentsStatus && !agentsStatus.configured
                  ? 'Local Agent authentication is not configured on the backend yet.'
                  : 'No Local Agent is currently connected. Start the Local Agent service to execute approved setup plans.'}
              </span>
            </div>
          )}
        </div>
      </section>

      {isBackendReady && !isLoading ? (
        <section
          className="integration-metrics"
          aria-label="Integration summary"
        >
          <article className="integration-metric integration-metric--green">
            <div className="integration-metric-top">
              <span
                className="integration-metric-icon"
                aria-hidden="true"
              >
                <CheckIcon size={15} />
              </span>
              <span className="integration-metric-label">
                Enabled integrations
              </span>
            </div>
            <div className="integration-metric-value">
              {enabledCount}
              <span className="integration-metric-denom">
                {' '}
                / {mcpServers.length}
              </span>
            </div>
            <p className="integration-metric-meta">
              Project integrations currently enabled in the backend.
            </p>
          </article>

          <article className="integration-metric integration-metric--violet">
            <div className="integration-metric-top">
              <span
                className="integration-metric-icon"
                aria-hidden="true"
              >
                <IntegrationsIcon size={15} />
              </span>
              <span className="integration-metric-label">
                Attached records
              </span>
            </div>
            <div className="integration-metric-value">{attachedCount}</div>
            <p className="integration-metric-meta">
              Persisted project integration records for the active project.
            </p>
          </article>

          <article className="integration-metric integration-metric--blue">
            <div className="integration-metric-top">
              <span
                className="integration-metric-icon"
                aria-hidden="true"
              >
                <LayersIcon size={15} />
              </span>
              <span className="integration-metric-label">Configured</span>
            </div>
            <div className="integration-metric-value">
              {configuredCount}
              <span className="integration-metric-denom">
                {' '}
                / {mcpServers.length}
              </span>
            </div>
            <p className="integration-metric-meta">
              Catalog servers marked configured by backend state.
            </p>
          </article>

          <article className="integration-metric integration-metric--amber">
            <div className="integration-metric-top">
              <span
                className="integration-metric-icon"
                aria-hidden="true"
              >
                <AlertTriangleIcon size={15} />
              </span>
              <span className="integration-metric-label">
                Needs attention
              </span>
            </div>
            <div className="integration-metric-value">
              {needsAttentionCount}
            </div>
            <p className="integration-metric-meta">
              Configuration flagged needs_attention or installation failed.
            </p>
          </article>
        </section>
      ) : null}

      <div className="callout callout-info" role="note">
        <InfoIcon
          size={16}
          style={{ flexShrink: 0, marginTop: 2 }}
          aria-hidden="true"
        />
        <span>
          <strong>Persisted Project Configuration:</strong> Toggling an
          integration calls <code className="text-mono">PUT</code> /{' '}
          <code className="text-mono">
            PATCH /projects/&#123;id&#125;/integrations
          </code>{' '}
          and records an activity log entry. Approved setup plans execute
          through the Local Agent in the Project Workspace.
        </span>
      </div>

      {isLoading || isIntegrationsLoading ? (
        <Card className="integrations-state-card" padding="lg">
          <div className="integration-loading-head">
            <span
              className="integration-loading-pulse"
              aria-hidden="true"
            />
            <div>
              <h2 className="integration-state-title">
                Loading integrations…
              </h2>
              <p className="integration-state-copy">
                Fetching project integration state from the FastAPI backend.
              </p>
            </div>
          </div>
          <div className="integration-skeleton-grid" aria-hidden="true">
            {[0, 1, 2, 3].map((item) => (
              <div key={item} className="integration-skeleton-card">
                <div className="integration-skeleton-line integration-skeleton-line--title" />
                <div className="integration-skeleton-line integration-skeleton-line--wide" />
                <div className="integration-skeleton-line integration-skeleton-line--mid" />
                <div className="integration-skeleton-line integration-skeleton-line--panel" />
                <div className="integration-skeleton-line integration-skeleton-line--short" />
              </div>
            ))}
          </div>
        </Card>
      ) : !isBackendReady ? (
        <Card className="integrations-state-card" padding="lg">
          <EmptyState
            icon={<InfoIcon size={20} />}
            title={
              !apiReachable
                ? 'Backend API unreachable'
                : backendHealth?.database.status === 'not_configured'
                  ? 'Database not configured'
                  : 'Database unavailable'
            }
            description={
              error ||
              'Connect to the FastAPI backend and PostgreSQL database to manage project integrations.'
            }
            action={
              <Button
                variant="primary"
                disabled={isRefreshing}
                onClick={() => void refreshAll()}
              >
                {isRefreshing ? 'Retrying…' : 'Retry Connection'}
              </Button>
            }
          />
        </Card>
      ) : !activeProject ? (
        <Card className="integrations-state-card" padding="lg">
          <EmptyState
            icon={<IntegrationsIcon size={20} />}
            title="No active project selected"
            description="Integrations are scoped to a project workspace. Create or select a project on the Dashboard to configure MCP servers."
            action={
              <Button
                variant="primary"
                onClick={() => navigate('dashboard')}
              >
                Go to Dashboard
              </Button>
            }
          />
        </Card>
      ) : (
        <Card
          className="section-card integrations-catalog-card"
          padding="lg"
        >
          <SectionHeader
            title={`Integrations for ${activeProject.name}`}
            description={`${enabledCount} enabled · ${attachedCount} persisted record${attachedCount === 1 ? '' : 's'} of ${mcpServers.length} catalog servers.`}
            badge={
              <Badge tone="info">
                {enabledCount} of {mcpServers.length} enabled
              </Badge>
            }
          />

          <div className="integrations-filter-bar">
            <div
              className="integration-tabs"
              role="tablist"
              aria-label="Filter integrations by project status"
            >
              <button
                type="button"
                role="tab"
                aria-selected={filter === 'all'}
                aria-label={`All (${mcpServers.length})`}
                className={`integration-tab ${filter === 'all' ? 'is-active' : ''}`}
                onClick={() => setFilter('all')}
              >
                <span>All</span>
                <span className="integration-tab-count">
                  {mcpServers.length}
                </span>
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={filter === 'enabled'}
                aria-label={`Enabled (${enabledCount})`}
                className={`integration-tab ${filter === 'enabled' ? 'is-active' : ''}`}
                onClick={() => setFilter('enabled')}
              >
                <span>Enabled</span>
                <span className="integration-tab-count">{enabledCount}</span>
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={filter === 'disabled'}
                aria-label={`Disabled (${disabledCount})`}
                className={`integration-tab ${filter === 'disabled' ? 'is-active' : ''}`}
                onClick={() => setFilter('disabled')}
              >
                <span>Disabled</span>
                <span className="integration-tab-count">{disabledCount}</span>
              </button>
            </div>

            <span className="integration-filter-note">
              {settings.confirmBeforeDisableIntegration
                ? 'Disable confirmation prompt is active (Settings)'
                : 'Instant toggle active (confirmations optional in Settings)'}
            </span>
          </div>

          {mcpServers.length === 0 ? (
            <EmptyState
              icon={<IntegrationsIcon size={20} />}
              title="MCP catalog is empty"
              description="Run database/supabase/seed/0001_mcp_servers_seed.sql to seed catalog servers before configuring project integrations."
              action={
                <Button variant="secondary" onClick={() => void refreshAll()}>
                  Refresh Catalog
                </Button>
              }
            />
          ) : filteredServers.length === 0 ? (
            <EmptyState
              icon={<IntegrationsIcon size={20} />}
              title={
                filter === 'enabled'
                  ? 'No integrations enabled in this project'
                  : 'No disabled integrations'
              }
              description={
                filter === 'enabled'
                  ? 'Enable one or more MCP servers from the All tab or MCP Discover catalog.'
                  : 'All catalog MCP servers are currently enabled for this project.'
              }
              action={
                <div className="action-row">
                  <Button variant="primary" onClick={() => setFilter('all')}>
                    Show All
                  </Button>
                  <Button
                    variant="secondary"
                    onClick={() => navigate('discover')}
                  >
                    Browse MCP Discover
                  </Button>
                </div>
              }
            />
          ) : (
            <div className="integration-grid">
              {filteredServers.map((server) => {
                const verifiedMeta = getVerifiedStatusMeta(
                  server.verifiedStatus,
                );
                const categoryTone = getCategoryTone(server.category);
                const {
                  configMeta,
                  installMeta,
                  needsAttention,
                  statusLabel,
                  statusTone,
                } = getIntegrationPresentation(server);
                const isBusy = busyServerId === server.id;
                const activeRuntimeAction = runtimeActionByServer[server.id];
                const connectionMeta = getConnectionStatusMeta(
                  server.connectionStatus,
                );
                const hasMissingCreds = Boolean(
                  server.credentialRequirements?.some(
                    (req) => req.required && !req.present,
                  ),
                );
                const toolsCount = server.toolsCount ?? 0;
                const lastCheckedLabel = server.lastHealthCheckAt
                  ? formatTimestamp(server.lastHealthCheckAt)
                  : 'Never checked';
                const updatedLabel = server.integrationUpdatedAt
                  ? formatTimestamp(server.integrationUpdatedAt)
                  : 'Not synced';
                const versionLabel =
                  server.version || server.installedVersion || 'Not listed';

                return (
                  <article
                    key={server.id}
                    className={`integration-card ${
                      server.enabled ? 'is-enabled' : 'is-disabled'
                    } ${
                      needsAttention ||
                      connectionMeta.value === 'unhealthy' ||
                      hasMissingCreds
                        ? 'is-attention'
                        : ''
                    } ${isBusy ? 'is-busy' : ''}`}
                    aria-labelledby={`integration-card-${server.id}`}
                    aria-busy={isBusy}
                  >
                    <div className="integration-card-top">
                      <div className="integration-card-head">
                        <div className="integration-card-identity">
                          <span className="integration-glyph-wrap">
                            <ServerGlyph
                              name={server.name}
                              category={server.category}
                              size="md"
                            />
                          </span>
                          <div className="integration-card-title-wrap">
                            <h3
                              id={`integration-card-${server.id}`}
                              className="integration-card-name"
                            >
                              {server.name}
                            </h3>
                            <span className="integration-card-package">
                              {server.packageName}
                            </span>
                          </div>
                        </div>

                        <div className="integration-card-badges">
                          <Badge tone={categoryTone}>{server.category}</Badge>
                          <Badge tone={verifiedMeta.tone}>
                            {verifiedMeta.label}
                          </Badge>
                          <Badge tone={installMeta.tone}>
                            {installMeta.label}
                          </Badge>
                          <Badge tone={connectionMeta.tone}>
                            {connectionMeta.label}
                          </Badge>
                          {hasMissingCreds ? (
                            <Badge tone="warning">Missing Credentials</Badge>
                          ) : null}
                          <Badge tone={statusTone}>{statusLabel}</Badge>
                        </div>
                      </div>

                      <p className="integration-card-desc">
                        {server.description ||
                          'No catalog description provided.'}
                      </p>

                      {server.healthMessage &&
                      connectionMeta.value !== 'connected' ? (
                        <div
                          className="integration-health-message"
                          role="note"
                        >
                          <AlertTriangleIcon size={14} aria-hidden="true" />
                          <span>{server.healthMessage}</span>
                        </div>
                      ) : null}
                    </div>

                    <div className="integration-health-panel">
                      <span className="integration-health-panel-title">
                        Runtime health &amp; readiness
                      </span>
                      <div className="integration-health-row">
                        <span className="integration-health-label">
                          <span
                            className={`integration-status-dot integration-status-dot--${connectionMeta.tone}`}
                            aria-hidden="true"
                          />
                          Connection status
                        </span>
                        <span className="integration-health-value">
                          {connectionMeta.label}
                        </span>
                      </div>
                      <div className="integration-health-row">
                        <span className="integration-health-label">
                          <span
                            className={`integration-status-dot integration-status-dot--${
                              server.lastHealthCheckAt ? 'info' : 'neutral'
                            }`}
                            aria-hidden="true"
                          />
                          Last checked
                        </span>
                        <span className="integration-health-value">
                          {lastCheckedLabel}
                        </span>
                      </div>
                      <div className="integration-health-row">
                        <span className="integration-health-label">
                          <span
                            className={`integration-status-dot integration-status-dot--${
                              toolsCount > 0 ? 'success' : 'neutral'
                            }`}
                            aria-hidden="true"
                          />
                          Available tools
                        </span>
                        <span className="integration-health-value">
                          {toolsCount} {toolsCount === 1 ? 'tool' : 'tools'}
                        </span>
                      </div>
                      <div className="integration-health-row">
                        <span className="integration-health-label">
                          <span
                            className={`integration-status-dot integration-status-dot--${configMeta.tone}`}
                            aria-hidden="true"
                          />
                          Configuration readiness
                        </span>
                        <span className="integration-health-value">
                          {configMeta.label}
                        </span>
                      </div>
                      <div className="integration-health-row">
                        <span className="integration-health-label">
                          <span
                            className={`integration-status-dot integration-status-dot--${installMeta.tone}`}
                            aria-hidden="true"
                          />
                          Installation status
                        </span>
                        <span className="integration-health-value">
                          {installMeta.label}
                        </span>
                      </div>
                    </div>

                    <div className="integration-capabilities">
                      <span className="integration-capabilities-label">
                        Available tools &amp; capabilities
                      </span>
                      {server.capabilities.length > 0 ? (
                        <div className="integration-capability-list">
                          {server.capabilities.map((capability) => (
                            <span
                              key={capability}
                              className="integration-capability-chip"
                            >
                              {capability}
                            </span>
                          ))}
                        </div>
                      ) : (
                        <span className="integration-capability-empty">
                          No capabilities listed in catalog.
                        </span>
                      )}
                      <span className="integration-capabilities-caption">
                        Catalog capabilities reported as available tools after
                        Local Agent setup.
                      </span>
                    </div>

                    <div className="integration-meta-grid">
                      <div className="integration-meta-item">
                        <span className="integration-meta-label">
                          Transport
                        </span>
                        <span className="integration-meta-value integration-meta-value--mono">
                          {server.transport}
                        </span>
                      </div>
                      <div className="integration-meta-item">
                        <span className="integration-meta-label">Runtime</span>
                        <span className="integration-meta-value">
                          {server.runtime}
                        </span>
                      </div>
                      <div className="integration-meta-item">
                        <span className="integration-meta-label">Version</span>
                        <span className="integration-meta-value integration-meta-value--mono">
                          {versionLabel}
                        </span>
                      </div>
                      <div className="integration-meta-item">
                        <span className="integration-meta-label">Updated</span>
                        <span className="integration-meta-value">
                          {updatedLabel}
                        </span>
                      </div>
                    </div>

                    <div className="integration-card-footer">
                      <div className="integration-card-actions">
                        <Button
                          variant="secondary"
                          size="sm"
                          disabled={isBusy}
                          onClick={() => void handleCheckConnection(server)}
                        >
                          <RefreshIcon size={13} aria-hidden="true" />
                          {activeRuntimeAction === 'health-check'
                            ? 'Checking…'
                            : 'Check Connection'}
                        </Button>

                        <Button
                          variant="secondary"
                          size="sm"
                          disabled={isBusy}
                          onClick={() => void handleReconnect(server)}
                        >
                          {activeRuntimeAction === 'reconnect'
                            ? 'Reconnecting…'
                            : 'Reconnect'}
                        </Button>

                        <Button
                          variant="secondary"
                          size="sm"
                          disabled={isBusy}
                          onClick={() => setCredentialsServerId(server.id)}
                        >
                          <KeyIcon size={13} aria-hidden="true" />
                          Credentials
                        </Button>

                        <Button
                          variant="secondary"
                          size="sm"
                          disabled={isBusy}
                          title={
                            toolsCount === 0
                              ? 'Run Check Connection to discover available tools'
                              : undefined
                          }
                          onClick={() => setToolsServerId(server.id)}
                        >
                          <WrenchIcon size={13} aria-hidden="true" />
                          View Tools ({toolsCount})
                        </Button>

                        <Button
                          variant="secondary"
                          size="sm"
                          disabled={isBusy}
                          onClick={() => setDetailServerId(server.id)}
                        >
                          Details
                        </Button>
                      </div>

                      <div className="integration-toggle-wrap">
                        <Toggle
                          checked={server.enabled}
                          disabled={isBusy}
                          onChange={(nextChecked) =>
                            handleToggleRequest(server, nextChecked)
                          }
                          label={
                            isBusy
                              ? 'Saving…'
                              : server.enabled
                                ? 'Enabled'
                                : 'Disabled'
                          }
                        />
                      </div>
                    </div>
                  </article>
                );
              })}
            </div>
          )}
        </Card>
      )}

      <section
        className="integration-roadmap"
        aria-labelledby="integration-roadmap-title"
      >
        <SectionHeader
          title="Planned Configuration Tools"
          description="Not yet available — planned for a later phase and not active in this build. These items are non-interactive placeholders only."
          badge={<Badge tone="neutral">Planned · Not active</Badge>}
        />

        <div className="integration-roadmap-list">
          <div className="integration-roadmap-item">
            <span className="integration-roadmap-item-title">
              Config diff previews
            </span>
            <span className="integration-roadmap-item-copy">
              Review generated MCP client configuration changes before applying
              them.
            </span>
          </div>
          <div className="integration-roadmap-item">
            <span className="integration-roadmap-item-title">
              Policy templates
            </span>
            <span className="integration-roadmap-item-copy">
              Reusable permission scoping templates for local tool access.
            </span>
          </div>
          <div className="integration-roadmap-item">
            <span className="integration-roadmap-item-title">
              Per-client sync targets
            </span>
            <span className="integration-roadmap-item-copy">
              Detection and sync targets for Claude Desktop, Cursor, and VS Code
              profiles.
            </span>
          </div>
        </div>
      </section>

      <McpServerDetailModal
        server={detailServer}
        open={detailServer !== null}
        hasActiveProject={Boolean(activeProject)}
        activeProjectName={activeProject?.name}
        isBusy={detailServer !== null && busyServerId === detailServer.id}
        onClose={() => setDetailServerId(null)}
        onToggleEnabled={handleToggleRequest}
      />

      <McpCredentialsModal
        server={credentialsServer}
        open={credentialsServer !== null}
        onClose={() => setCredentialsServerId(null)}
        onSaved={(status) => {
          setActionError(null);
          setActionSuccess(
            status.message ||
              `Updated credentials for ${credentialsServer?.name ?? 'MCP server'}.`,
          );
          void refreshAll();
        }}
      />

      <McpToolsModal
        server={toolsServer}
        projectId={activeProject?.id}
        open={toolsServer !== null}
        onClose={() => setToolsServerId(null)}
        onToolsDiscovered={(result) => {
          setActionError(null);
          setActionSuccess(
            `Discovered ${result.tools_count} tool${result.tools_count === 1 ? '' : 's'} for ${result.server_name}.`,
          );
          void refreshAll();
        }}
      />

      <Modal
        open={pendingDisableServer !== null}
        onClose={() => setPendingDisableId(null)}
        title="Disable Integration?"
        subtitle="Confirm project integration change"
        footer={
          <>
            <Button
              variant="secondary"
              onClick={() => setPendingDisableId(null)}
            >
              Cancel
            </Button>
            <Button variant="danger" onClick={() => void confirmDisable()}>
              Disable Integration
            </Button>
          </>
        }
      >
        <p className="mcp-server-desc">
          Are you sure you want to disable{' '}
          <strong>{pendingDisableServer?.name}</strong> for{' '}
          <strong>{activeProject?.name || 'this project'}</strong>? You can
          re-enable it at any time.
        </p>
      </Modal>
    </div>
  );
}
