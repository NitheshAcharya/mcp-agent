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
  getInstallationStatusMeta,
  getVerifiedStatusMeta,
  McpServerDetailModal,
} from '../components/mcp';
import '../components/mcp/mcp.css';
import '../components/workspace/workspace.css';
import {
  Badge,
  Button,
  Card,
  EmptyState,
  InfoIcon,
  IntegrationsIcon,
  Modal,
  SectionHeader,
  ServerIcon,
  Toggle,
  type BadgeTone,
} from '../components/ui';
import { useAppState } from '../hooks';
import {
  ApiError,
  formatTimestamp,
  getAgentsStatus,
  getErrorMessage,
} from '../services';
import type { AgentsStatusResponse, McpServer } from '../types';

type IntegrationFilter = 'all' | 'enabled' | 'disabled';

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
  const [pendingDisableId, setPendingDisableId] = useState<string | null>(null);
  const [busyServerId, setBusyServerId] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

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

  const pendingDisableServer = useMemo(
    () => mcpServers.find((server) => server.id === pendingDisableId) ?? null,
    [mcpServers, pendingDisableId],
  );

  const performToggle = async (server: McpServer, nextEnabled: boolean) => {
    setActionError(null);
    setBusyServerId(server.id);
    try {
      await toggleMcpServerEnabled(server.id, nextEnabled);
    } catch (err) {
      setActionError(
        getErrorMessage(err, 'Failed to update integration.'),
      );
    } finally {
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
    <div className="page-stack">
      <div className="page-header">
        <div className="page-header-copy">
          <div className="badge-row">
            <h2 className="page-title">Integrations</h2>
            <Badge tone={isBackendReady ? 'info' : 'neutral'}>
              {activeProject ? `Project: ${activeProject.name}` : 'Project Scoped'}
            </Badge>
          </div>
          <p className="page-subtitle">
            Manage MCP server integrations attached to the active project. Changes
            persist to PostgreSQL via the FastAPI backend.
          </p>
        </div>
        <div className="page-header-actions">
          <Button
            variant="secondary"
            disabled={isRefreshing || isLoading}
            onClick={() => {
              void refreshAll();
              void loadAgentStatus();
            }}
          >
            {isRefreshing ? 'Refreshing…' : 'Refresh'}
          </Button>
          <Button variant="secondary" onClick={() => navigate('discover')}>
            Browse MCP Discover
          </Button>
        </div>
      </div>

      {actionError ? (
        <div
          className="callout"
          role="alert"
          style={{
            backgroundColor: 'var(--status-danger-bg)',
            borderColor: 'var(--status-danger-border)',
            color: 'var(--status-danger-text)',
          }}
        >
          <InfoIcon size={16} style={{ flexShrink: 0, marginTop: 2 }} />
          <span>{actionError}</span>
        </div>
      ) : null}

      {/* Phase 7: Compact Local Agent Status Card */}
      <Card className="section-card" padding="md">
        <div className="exec-status-card-row">
          <div className="exec-status-card-meta">
            <div className="badge-row">
              <h2 className="exec-subsection-title">Local Agent Status</h2>
              <Badge tone={agentBadge.tone}>{agentBadge.label}</Badge>
              {primaryAgent?.agent_version ? (
                <Badge tone="neutral">v{primaryAgent.agent_version}</Badge>
              ) : null}
            </div>

            {agentError ? (
              <span className="text-caption" style={{ color: 'var(--status-danger-text)' }}>
                {agentError}
              </span>
            ) : primaryAgent ? (
              <div className="exec-agent-meta">
                <span>
                  <strong>Agent:</strong> {primaryAgent.name}
                </span>
                <span>
                  <strong>OS:</strong> {primaryAgent.os_info || 'Unknown'}
                </span>
                <span>
                  <strong>Heartbeat:</strong>{' '}
                  {primaryAgent.last_heartbeat_at
                    ? formatTimestamp(primaryAgent.last_heartbeat_at)
                    : 'Never'}
                </span>
              </div>
            ) : (
              <span className="text-caption text-muted">
                {agentsStatus && !agentsStatus.configured
                  ? 'Local Agent authentication is not configured on the backend yet.'
                  : 'No Local Agent is currently connected. Start the Local Agent service to execute approved setup plans.'}
              </span>
            )}

            {primaryCapabilities.length > 0 ? (
              <div className="exec-cap-row">
                <span className="text-caption text-muted">Capabilities:</span>
                {primaryCapabilities.map((cap) => (
                  <Badge key={cap} tone="info">
                    {cap}
                  </Badge>
                ))}
              </div>
            ) : null}
          </div>

          <div className="action-row">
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
              onClick={() => navigate('workspace')}
            >
              Go to Project Execution
            </Button>
          </div>
        </div>
      </Card>

      <div className="callout callout-info" role="note">
        <InfoIcon size={16} style={{ flexShrink: 0, marginTop: 2 }} />
        <span>
          <strong>Persisted Project Configuration:</strong> Toggling an integration
          calls <code className="text-mono">PUT</code> /{' '}
          <code className="text-mono">PATCH /projects/&#123;id&#125;/integrations</code>{' '}
          and records an activity log entry. Approved setup plans execute
          through the Local Agent in the Project Workspace.
        </span>
      </div>

      {isLoading || isIntegrationsLoading ? (
        <EmptyState
          icon={<IntegrationsIcon size={20} />}
          title="Loading integrations…"
          description="Fetching project integration state from the FastAPI backend."
        />
      ) : !isBackendReady ? (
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
      ) : !activeProject ? (
        <EmptyState
          icon={<IntegrationsIcon size={20} />}
          title="No active project selected"
          description="Integrations are scoped to a project workspace. Create or select a project on the Dashboard to configure MCP servers."
          action={
            <Button variant="primary" onClick={() => navigate('dashboard')}>
              Go to Dashboard
            </Button>
          }
        />
      ) : (
        <Card className="section-card">
          <SectionHeader
            title={`Integrations for ${activeProject.name}`}
            description={`${enabledCount} enabled · ${attachedCount} persisted record${attachedCount === 1 ? '' : 's'} of ${mcpServers.length} catalog servers.`}
            badge={
              <Badge tone="info">
                {enabledCount} of {mcpServers.length} enabled
              </Badge>
            }
          />

          <div className="filter-bar">
            <div
              className="filter-pills"
              role="tablist"
              aria-label="Filter integrations by project status"
            >
              <button
                type="button"
                role="tab"
                aria-selected={filter === 'all'}
                className={`filter-pill ${filter === 'all' ? 'is-active' : ''}`}
                onClick={() => setFilter('all')}
              >
                All ({mcpServers.length})
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={filter === 'enabled'}
                className={`filter-pill ${filter === 'enabled' ? 'is-active' : ''}`}
                onClick={() => setFilter('enabled')}
              >
                Enabled ({enabledCount})
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={filter === 'disabled'}
                className={`filter-pill ${filter === 'disabled' ? 'is-active' : ''}`}
                onClick={() => setFilter('disabled')}
              >
                Disabled ({disabledCount})
              </button>
            </div>

            <span className="text-caption text-muted">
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
            <div className="mcp-integration-list">
              {filteredServers.map((server) => {
                const verifiedMeta = getVerifiedStatusMeta(server.verifiedStatus);
                const categoryTone = getCategoryTone(server.category);
                const configMeta = getConfigurationStatusMeta(
                  server.configurationStatus,
                );
                const installMeta = getInstallationStatusMeta(
                  server.installationStatus,
                );
                const permissionCount = Object.keys(
                  server.permissions ?? {},
                ).length;

                return (
                  <Card key={server.id} padding="md">
                    <div className="mcp-integration-row">
                      <div className="mcp-integration-info">
                        <div className="badge-row">
                          <span className="mcp-server-icon-box" aria-hidden="true">
                            <ServerIcon size={16} />
                          </span>
                          <h3 className="mcp-server-name">{server.name}</h3>
                          <Badge tone={categoryTone}>{server.category}</Badge>
                          <Badge tone={verifiedMeta.tone}>
                            {verifiedMeta.label}
                          </Badge>
                          <Badge tone={server.enabled ? 'success' : 'neutral'}>
                            {server.enabled ? 'Enabled' : 'Disabled'}
                          </Badge>
                          {server.configurationStatus ? (
                            <Badge tone={configMeta.tone}>
                              {configMeta.label}
                            </Badge>
                          ) : null}
                        </div>

                        <p className="mcp-server-desc">
                          {server.description || 'No catalog description provided.'}
                        </p>

                        <div className="meta-row">
                          <span className="text-mono">{server.packageName}</span>
                          <span>Transport: {server.transport}</span>
                          <span>Runtime: {server.runtime}</span>
                          <span>Install: {installMeta.label}</span>
                          <span>
                            Permissions:{' '}
                            {permissionCount > 0
                              ? `${permissionCount} configured`
                              : 'Default (none)'}
                          </span>
                        </div>
                      </div>

                      <div className="mcp-integration-controls">
                        <Button
                          variant="secondary"
                          size="sm"
                          onClick={() => setDetailServerId(server.id)}
                        >
                          Details
                        </Button>
                        <div className="mcp-integration-toggle-wrap">
                          <Toggle
                            checked={server.enabled}
                            disabled={busyServerId === server.id}
                            onChange={(nextChecked) =>
                              handleToggleRequest(server, nextChecked)
                            }
                            label={
                              busyServerId === server.id
                                ? 'Saving…'
                                : server.enabled
                                  ? 'Enabled'
                                  : 'Disabled'
                            }
                          />
                        </div>
                      </div>
                    </div>
                  </Card>
                );
              })}
            </div>
          )}
        </Card>
      )}

      <Card className="section-card future-panel">
        <SectionHeader
          title="Future Configuration & Permissions"
          description="Reserved space for local MCP client configuration, permission scoping, and config diff review in a later phase."
          badge={<Badge tone="neutral">Future Phase — Not Active</Badge>}
        />

        <div className="future-slot-grid">
          <div className="future-slot">
            <span className="future-slot-title">Target MCP Clients</span>
            <span className="future-slot-copy">
              Reserved slots for Claude Desktop, Cursor, and VS Code profile
              detection and per-client sync targets.
            </span>
          </div>
          <div className="future-slot">
            <span className="future-slot-title">Permission Scopes</span>
            <span className="future-slot-copy">
              Reserved controls for read-only vs write tool policies, folder
              allowlists, and human-approval gates.
            </span>
          </div>
          <div className="future-slot">
            <span className="future-slot-title">Config Diff Previews</span>
            <span className="future-slot-copy">
              Reserved preview pane for reviewing generated JSON configuration
              diffs before applying changes via the local agent.
            </span>
          </div>
        </div>
      </Card>

      <McpServerDetailModal
        server={detailServer}
        open={detailServer !== null}
        hasActiveProject={Boolean(activeProject)}
        activeProjectName={activeProject?.name}
        isBusy={detailServer !== null && busyServerId === detailServer.id}
        onClose={() => setDetailServerId(null)}
        onToggleEnabled={handleToggleRequest}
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
