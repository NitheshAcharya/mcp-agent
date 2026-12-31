import { useMemo, useState, type ReactElement } from 'react';
import {
  McpServerCard,
  McpServerDetailModal,
  VERIFIED_STATUS_FILTER_OPTIONS,
} from '../components/mcp';
import '../components/mcp/mcp.css';
import {
  Badge,
  Button,
  Card,
  DiscoverIcon,
  EmptyState,
  InfoIcon,
  Input,
  SearchIcon,
  SectionHeader,
} from '../components/ui';
import { useAppState } from '../hooks';
import { getErrorMessage, MCP_CATEGORIES } from '../services';
import type { McpServer } from '../types';

export function McpDiscoverPage(): ReactElement {
  const {
    mcpServers,
    activeProject,
    backendHealth,
    apiReachable,
    isLoading,
    isRefreshing,
    error,
    refreshAll,
    navigate,
    toggleMcpServerEnabled,
  } = useAppState();

  const isBackendReady =
    apiReachable && backendHealth?.database.status === 'connected';

  const [searchQuery, setSearchQuery] = useState('');
  const [categoryFilter, setCategoryFilter] = useState<string>('All');
  const [statusFilter, setStatusFilter] = useState<string>('All');
  const [detailServerId, setDetailServerId] = useState<string | null>(null);
  const [busyServerId, setBusyServerId] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const normalizedQuery = searchQuery.trim().toLowerCase();
  const hasActiveFilters =
    normalizedQuery.length > 0 ||
    categoryFilter !== 'All' ||
    statusFilter !== 'All';

  const availableCategories = useMemo(() => {
    const set = new Set<string>(MCP_CATEGORIES);
    for (const server of mcpServers) {
      if (server.category) set.add(server.category);
    }
    return Array.from(set);
  }, [mcpServers]);

  const filteredServers = useMemo(() => {
    return mcpServers.filter((server) => {
      if (categoryFilter !== 'All' && server.category !== categoryFilter) {
        return false;
      }
      if (
        statusFilter !== 'All' &&
        server.verifiedStatus.toLowerCase() !== statusFilter
      ) {
        return false;
      }
      if (normalizedQuery.length > 0) {
        const matchesName = server.name.toLowerCase().includes(normalizedQuery);
        const matchesPackage = server.packageName
          .toLowerCase()
          .includes(normalizedQuery);
        const matchesDescription = server.description
          .toLowerCase()
          .includes(normalizedQuery);
        const matchesCapabilities = server.capabilities.some((capability) =>
          capability.toLowerCase().includes(normalizedQuery),
        );
        if (
          !matchesName &&
          !matchesPackage &&
          !matchesDescription &&
          !matchesCapabilities
        ) {
          return false;
        }
      }
      return true;
    });
  }, [mcpServers, categoryFilter, statusFilter, normalizedQuery]);

  const detailServer = useMemo(
    () => mcpServers.find((server) => server.id === detailServerId) ?? null,
    [mcpServers, detailServerId],
  );

  const enabledCount = useMemo(
    () => mcpServers.filter((server) => server.enabled).length,
    [mcpServers],
  );

  const registrySourceSummary = useMemo(() => {
    let officialRegistryCount = 0;
    let versionedCount = 0;
    for (const server of mcpServers) {
      const source = (server.registrySource ?? '').toLowerCase();
      if (source === 'official_registry' || source === 'mcp_registry') {
        officialRegistryCount += 1;
      }
      if (server.version?.trim()) {
        versionedCount += 1;
      }
    }
    return { officialRegistryCount, versionedCount };
  }, [mcpServers]);

  const clearFilters = () => {
    setSearchQuery('');
    setCategoryFilter('All');
    setStatusFilter('All');
  };

  const handleToggle = async (server: McpServer, nextEnabled: boolean) => {
    setActionError(null);
    setBusyServerId(server.id);
    try {
      await toggleMcpServerEnabled(server.id, nextEnabled);
    } catch (err) {
      setActionError(
        getErrorMessage(err, 'Failed to update project integration.'),
      );
    } finally {
      setBusyServerId(null);
    }
  };

  return (
    <div className="page-stack">
      <div className="page-header">
        <div className="page-header-copy">
          <div className="badge-row">
            <h2 className="page-title">MCP Discover</h2>
            <Badge tone={isBackendReady ? 'success' : 'neutral'}>
              {isBackendReady ? 'PostgreSQL Catalog' : 'Offline'}
            </Badge>
            {isBackendReady && registrySourceSummary.officialRegistryCount > 0 ? (
              <Badge tone="info">
                {registrySourceSummary.officialRegistryCount} Official Registry
              </Badge>
            ) : null}
            {isBackendReady && registrySourceSummary.versionedCount > 0 ? (
              <Badge tone="neutral">
                {registrySourceSummary.versionedCount} Versioned
              </Badge>
            ) : null}
          </div>
          <p className="page-subtitle">
            Browse MCP server catalog metadata from PostgreSQL and enable servers
            for your active project workspace.
          </p>
        </div>
        <div className="page-header-actions">
          {activeProject ? (
            <>
              <Button variant="primary" onClick={() => navigate('workspace')}>
                View Project Recommendations
              </Button>
              <Button variant="secondary" onClick={() => navigate('workspace')}>
                Setup Plans
              </Button>
            </>
          ) : null}
          <Button
            variant="secondary"
            disabled={isRefreshing || isLoading}
            onClick={() => void refreshAll()}
          >
            {isRefreshing ? 'Refreshing…' : 'Refresh'}
          </Button>
          <Button variant="secondary" onClick={() => navigate('integrations')}>
            Manage Integrations ({enabledCount} enabled)
          </Button>
        </div>
      </div>

      {!activeProject && isBackendReady ? (
        <div className="callout callout-info" role="note">
          <InfoIcon size={16} style={{ flexShrink: 0, marginTop: 2 }} />
          <span>
            <strong>No Active Project Selected:</strong> You can browse the MCP
            catalog below. Create or select a project on the Dashboard to enable
            integrations for a workspace.
          </span>
        </div>
      ) : activeProject && isBackendReady ? (
        <div className="callout callout-info" role="note">
          <InfoIcon size={16} style={{ flexShrink: 0, marginTop: 2 }} />
          <div className="split-row" style={{ flex: '1 1 auto', gap: 'var(--space-3)' }}>
            <span>
              <strong>Project Recommendations:</strong> Discover ranked MCP
              servers tailored to <strong>{activeProject.name}</strong> from the
              official MCP Registry and local catalog.
            </span>
            <Button
              size="sm"
              variant="secondary"
              onClick={() => navigate('workspace')}
            >
              Open Recommendations
            </Button>
          </div>
        </div>
      ) : null}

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

      <Card className="section-card">
        <SectionHeader
          title="Filter Catalog"
          description="Search by name, package, description, or capability, or filter by category and verification status."
          actions={
            hasActiveFilters ? (
              <Button variant="secondary" size="sm" onClick={clearFilters}>
                Clear Filters
              </Button>
            ) : undefined
          }
        />

        <div className="mcp-toolbar">
          <div className="mcp-search-row">
            <div className="mcp-search-field">
              <div className="ui-field">
                <label className="ui-field-label" htmlFor="mcp-discover-search">
                  Search MCP catalog
                </label>
                <div className="mcp-search-input-wrap">
                  <span className="mcp-search-icon" aria-hidden="true">
                    <SearchIcon size={16} />
                  </span>
                  <Input
                    id="mcp-discover-search"
                    type="search"
                    className="mcp-search-input"
                    value={searchQuery}
                    onChange={(event) => setSearchQuery(event.target.value)}
                    placeholder="Search by name, package, description, or capability..."
                    aria-label="Search MCP catalog servers"
                  />
                </div>
              </div>
            </div>
          </div>

          <div className="mcp-filter-groups">
            <div
              className="mcp-filter-group"
              role="group"
              aria-label="Filter by category"
            >
              <span className="mcp-filter-label">Category</span>
              <div className="filter-pills">
                <button
                  type="button"
                  className={`filter-pill ${categoryFilter === 'All' ? 'is-active' : ''}`}
                  aria-pressed={categoryFilter === 'All'}
                  onClick={() => setCategoryFilter('All')}
                >
                  All
                </button>
                {availableCategories.map((category) => (
                  <button
                    key={category}
                    type="button"
                    className={`filter-pill ${categoryFilter === category ? 'is-active' : ''}`}
                    aria-pressed={categoryFilter === category}
                    onClick={() => setCategoryFilter(category)}
                  >
                    {category}
                  </button>
                ))}
              </div>
            </div>

            <div
              className="mcp-filter-group"
              role="group"
              aria-label="Filter by verification status"
            >
              <span className="mcp-filter-label">Verified</span>
              <div className="filter-pills">
                <button
                  type="button"
                  className={`filter-pill ${statusFilter === 'All' ? 'is-active' : ''}`}
                  aria-pressed={statusFilter === 'All'}
                  onClick={() => setStatusFilter('All')}
                >
                  All
                </button>
                {VERIFIED_STATUS_FILTER_OPTIONS.map((statusOption) => (
                  <button
                    key={statusOption.value}
                    type="button"
                    className={`filter-pill ${statusFilter === statusOption.value ? 'is-active' : ''}`}
                    aria-pressed={statusFilter === statusOption.value}
                    onClick={() => setStatusFilter(statusOption.value)}
                  >
                    {statusOption.label}
                  </button>
                ))}
              </div>
            </div>
          </div>
        </div>
      </Card>

      <div className="mcp-results-bar">
        <span className="text-caption text-secondary">
          Showing {filteredServers.length} of {mcpServers.length} catalog MCP
          servers
        </span>
        {hasActiveFilters ? (
          <Button variant="ghost" size="sm" onClick={clearFilters}>
            Clear Filters
          </Button>
        ) : null}
      </div>

      {isLoading ? (
        <EmptyState
          icon={<DiscoverIcon size={20} />}
          title="Loading MCP catalog…"
          description="Fetching server metadata from the FastAPI backend."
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
            'Connect to the FastAPI backend and PostgreSQL database to browse the MCP catalog.'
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
      ) : mcpServers.length === 0 ? (
        <EmptyState
          icon={<DiscoverIcon size={20} />}
          title="MCP catalog is empty"
          description="No records found in public.mcp_servers. Run database/supabase/seed/0001_mcp_servers_seed.sql against your Supabase PostgreSQL database and click Refresh."
          action={
            <Button
              variant="primary"
              disabled={isRefreshing}
              onClick={() => void refreshAll()}
            >
              {isRefreshing ? 'Refreshing…' : 'Refresh Catalog'}
            </Button>
          }
        />
      ) : filteredServers.length === 0 ? (
        <EmptyState
          icon={<DiscoverIcon size={20} />}
          title="No matching servers"
          description="No MCP catalog entries match your current search query or filters."
          action={
            <Button variant="primary" onClick={clearFilters}>
              Clear Filters
            </Button>
          }
        />
      ) : (
        <div className="mcp-card-grid">
          {filteredServers.map((server) => (
            <McpServerCard
              key={server.id}
              server={server}
              hasActiveProject={Boolean(activeProject)}
              isBusy={busyServerId === server.id}
              onViewDetails={(selected) => setDetailServerId(selected.id)}
              onToggleEnabled={(selected) =>
                void handleToggle(selected, !selected.enabled)
              }
            />
          ))}
        </div>
      )}

      <McpServerDetailModal
        server={detailServer}
        open={detailServer !== null}
        hasActiveProject={Boolean(activeProject)}
        activeProjectName={activeProject?.name}
        isBusy={detailServer !== null && busyServerId === detailServer.id}
        onClose={() => setDetailServerId(null)}
        onToggleEnabled={(server, nextEnabled) =>
          void handleToggle(server, nextEnabled)
        }
      />
    </div>
  );
}
