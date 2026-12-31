import { useMemo, useState, type ReactElement } from 'react';
import {
  McpServerCard,
  McpServerDetailModal,
  VERIFIED_STATUS_FILTER_OPTIONS,
} from '../components/mcp';
import '../components/mcp/mcp.css';
import './discover.css';
import {
  AlertTriangleIcon,
  Badge,
  BoltIcon,
  BoxIcon,
  Button,
  CloseIcon,
  DiscoverIcon,
  EmptyState,
  InfoIcon,
  Input,
  LayersIcon,
  LinkIcon,
  RefreshIcon,
  SearchIcon,
  ShieldIcon,
  SparklesIcon,
  TerminalIcon,
  WrenchIcon,
} from '../components/ui';
import {
  useAppState,
  useProjectInsights,
  useSetupPlanDraft,
} from '../hooks';
import { formatTimestamp, getErrorMessage, MCP_CATEGORIES } from '../services';
import type { McpServer, RecommendationItem } from '../types';

function CategoryGlyph({
  category,
  size = 15,
}: {
  category: string;
  size?: number;
}): ReactElement {
  switch (category) {
    case 'Development':
      return <TerminalIcon size={size} />;
    case 'Database':
      return <BoxIcon size={size} />;
    case 'Design':
      return <SparklesIcon size={size} />;
    case 'Productivity':
      return <BoltIcon size={size} />;
    default:
      return <WrenchIcon size={size} />;
  }
}

function getVerificationIcon(value: string, size = 15): ReactElement {
  switch (value) {
    case 'verified':
      return <ShieldIcon size={size} />;
    case 'community':
      return <LinkIcon size={size} />;
    case 'unverified':
      return <AlertTriangleIcon size={size} />;
    default:
      return <LayersIcon size={size} />;
  }
}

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

  const insights = useProjectInsights(activeProject?.id ?? null, isBackendReady);
  const draft = useSetupPlanDraft(activeProject?.id ?? null);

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

  const categoryCounts = useMemo(() => {
    const counts = new Map<string, number>();
    for (const server of mcpServers) {
      const key = server.category || 'Uncategorized';
      counts.set(key, (counts.get(key) ?? 0) + 1);
    }
    return counts;
  }, [mcpServers]);

  const verificationCounts = useMemo(() => {
    const counts: Record<string, number> = { all: mcpServers.length };
    for (const option of VERIFIED_STATUS_FILTER_OPTIONS) {
      counts[option.value] = 0;
    }
    for (const server of mcpServers) {
      const key = server.verifiedStatus.toLowerCase();
      counts[key] = (counts[key] ?? 0) + 1;
    }
    return counts;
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

  const recommendationMap = useMemo(() => {
    const map = new Map<string, RecommendationItem>();
    const items = insights.recommendations?.recommendations ?? [];
    for (const item of items) {
      map.set(item.server_id, item);
    }
    return map;
  }, [insights.recommendations]);

  const recommendationCount = insights.recommendations?.recommendations.length ?? 0;
  const analysisReady = Boolean(
    insights.recommendations?.analysis_id ||
      insights.recommendations?.analysis_summary,
  );

  const draftServerIds = useMemo(
    () => new Set(draft.selectedServerIds),
    [draft.selectedServerIds],
  );
  const draftCount = draft.selectedServerIds.length;

  const detailServer = useMemo(
    () => mcpServers.find((server) => server.id === detailServerId) ?? null,
    [mcpServers, detailServerId],
  );

  const detailRecommendation = detailServer
    ? (recommendationMap.get(detailServer.id) ?? null)
    : null;

  const enabledCount = useMemo(
    () => mcpServers.filter((server) => server.enabled).length,
    [mcpServers],
  );

  const verifiedCount = verificationCounts.verified ?? 0;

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

  const activeFilterChips = useMemo(() => {
    const chips: Array<{ key: string; label: string; onRemove: () => void }> = [];
    if (normalizedQuery.length > 0) {
      chips.push({
        key: 'search',
        label: `Search: “${searchQuery.trim()}”`,
        onRemove: () => setSearchQuery(''),
      });
    }
    if (categoryFilter !== 'All') {
      chips.push({
        key: 'category',
        label: `Category: ${categoryFilter}`,
        onRemove: () => setCategoryFilter('All'),
      });
    }
    if (statusFilter !== 'All') {
      const option = VERIFIED_STATUS_FILTER_OPTIONS.find(
        (item) => item.value === statusFilter,
      );
      chips.push({
        key: 'status',
        label: `Verification: ${option?.label ?? statusFilter}`,
        onRemove: () => setStatusFilter('All'),
      });
    }
    return chips;
  }, [normalizedQuery, searchQuery, categoryFilter, statusFilter]);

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

  const handleToggleSetupPlan = (server: McpServer) => {
    if (!activeProject) return;
    draft.toggleServer({
      id: server.id,
      name: server.name,
      packageName: server.packageName,
    });
  };

  return (
    <div className="page-stack discover-page">
      <div className="page-header discover-header">
        <div className="page-header-copy">
          <div className="discover-eyebrow">
            <DiscoverIcon size={14} />
            <span>MCP Marketplace</span>
          </div>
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
            Browse verified MCP servers from PostgreSQL, score them against your
            active project, and assemble a setup plan across the workspace.
          </p>
        </div>
        <div className="page-header-actions discover-header-actions">
          {activeProject ? (
            <>
              <Button variant="primary" onClick={() => navigate('workspace')}>
                Open Workspace
              </Button>
              <Button
                variant={draftCount > 0 ? 'primary' : 'secondary'}
                className={draftCount > 0 ? 'discover-plan-cta' : undefined}
                onClick={() => navigate('setup-plans')}
              >
                <WrenchIcon size={15} />
                Review setup plan ({draftCount})
              </Button>
            </>
          ) : null}
          <Button variant="secondary" onClick={() => navigate('integrations')}>
            Manage Integrations ({enabledCount})
          </Button>
          <Button
            variant="secondary"
            disabled={isRefreshing || isLoading}
            onClick={() => void refreshAll()}
          >
            <RefreshIcon size={15} />
            {isRefreshing ? 'Refreshing…' : 'Refresh'}
          </Button>
        </div>
      </div>

      {!activeProject && isBackendReady ? (
        <div className="callout callout-info discover-callout" role="note">
          <InfoIcon size={16} style={{ flexShrink: 0, marginTop: 2 }} />
          <span>
            <strong>No Active Project Selected:</strong> You can browse the MCP
            catalog below. Create or select a project on the Dashboard to enable
            integrations and score compatibility for a workspace.
          </span>
        </div>
      ) : null}

      {actionError ? (
        <div
          className="callout discover-callout discover-callout-danger"
          role="alert"
        >
          <AlertTriangleIcon size={16} style={{ flexShrink: 0, marginTop: 2 }} />
          <span>{actionError}</span>
        </div>
      ) : null}

      <div className="discover-shell">
        <aside className="discover-rail" aria-label="Catalog navigation and filters">
          <div className="discover-rail-panel">
            <div className="discover-rail-group">
              <h3 className="discover-rail-title">Categories</h3>
              <div
                className="discover-rail-list"
                role="group"
                aria-label="Filter by category"
              >
                <button
                  type="button"
                  className={`discover-rail-item ${
                    categoryFilter === 'All' ? 'is-active' : ''
                  }`}
                  aria-pressed={categoryFilter === 'All'}
                  onClick={() => setCategoryFilter('All')}
                >
                  <span className="discover-rail-item-main">
                    <LayersIcon size={15} />
                    <span>All</span>
                  </span>
                  <span className="discover-rail-count">{mcpServers.length}</span>
                </button>
                {availableCategories.map((category) => (
                  <button
                    key={category}
                    type="button"
                    className={`discover-rail-item ${
                      categoryFilter === category ? 'is-active' : ''
                    }`}
                    aria-pressed={categoryFilter === category}
                    onClick={() => setCategoryFilter(category)}
                  >
                    <span className="discover-rail-item-main">
                      <CategoryGlyph category={category} />
                      <span>{category}</span>
                    </span>
                    <span className="discover-rail-count">
                      {categoryCounts.get(category) ?? 0}
                    </span>
                  </button>
                ))}
              </div>
            </div>

            <div className="discover-rail-group">
              <h3 className="discover-rail-title">Verification</h3>
              <div
                className="discover-rail-list"
                role="group"
                aria-label="Filter by verification status"
              >
                <button
                  type="button"
                  className={`discover-rail-item ${
                    statusFilter === 'All' ? 'is-active' : ''
                  }`}
                  aria-pressed={statusFilter === 'All'}
                  onClick={() => setStatusFilter('All')}
                >
                  <span className="discover-rail-item-main">
                    <LayersIcon size={15} />
                    <span>All</span>
                  </span>
                  <span className="discover-rail-count">{mcpServers.length}</span>
                </button>
                {VERIFIED_STATUS_FILTER_OPTIONS.map((statusOption) => (
                  <button
                    key={statusOption.value}
                    type="button"
                    className={`discover-rail-item ${
                      statusFilter === statusOption.value ? 'is-active' : ''
                    }`}
                    aria-pressed={statusFilter === statusOption.value}
                    onClick={() => setStatusFilter(statusOption.value)}
                  >
                    <span className="discover-rail-item-main">
                      {getVerificationIcon(statusOption.value)}
                      <span>{statusOption.label}</span>
                    </span>
                    <span className="discover-rail-count">
                      {verificationCounts[statusOption.value] ?? 0}
                    </span>
                  </button>
                ))}
              </div>
            </div>
          </div>

          <div className="discover-rail-panel discover-snapshot">
            <h3 className="discover-rail-title">Catalog snapshot</h3>
            <dl className="discover-snapshot-grid">
              <div className="discover-snapshot-cell">
                <dt>Total</dt>
                <dd>{isLoading ? '—' : mcpServers.length}</dd>
              </div>
              <div className="discover-snapshot-cell">
                <dt>Verified</dt>
                <dd>{isLoading ? '—' : verifiedCount}</dd>
              </div>
              <div className="discover-snapshot-cell">
                <dt>Enabled</dt>
                <dd>{isLoading ? '—' : enabledCount}</dd>
              </div>
              <div className="discover-snapshot-cell">
                <dt>In plan</dt>
                <dd>{activeProject && isBackendReady ? draftCount : '—'}</dd>
              </div>
            </dl>
            {hasActiveFilters ? (
              <Button variant="secondary" size="sm" onClick={clearFilters}>
                <CloseIcon size={14} />
                Clear filters
              </Button>
            ) : null}
            {activeProject ? (
              <Button
                variant="secondary"
                size="sm"
                onClick={() => navigate('setup-plans')}
              >
                <WrenchIcon size={14} />
                Review setup plan ({draftCount})
              </Button>
            ) : null}
          </div>
        </aside>

        <section className="discover-main" aria-label="MCP server catalog">
          <div className="discover-toolbar">
            <div className="mcp-search-field">
              <div className="mcp-search-input-wrap">
                <span className="mcp-search-icon" aria-hidden="true">
                  <SearchIcon size={17} />
                </span>
                <Input
                  id="mcp-discover-search"
                  type="search"
                  className="mcp-search-input"
                  value={searchQuery}
                  onChange={(event) => setSearchQuery(event.target.value)}
                  placeholder="Search by server, package, capability, or description..."
                  aria-label="Search MCP catalog servers"
                />
              </div>
            </div>
            <div className="discover-toolbar-meta">
              <span className="discover-result-count" aria-live="polite">
                Showing <strong>{filteredServers.length}</strong> of{' '}
                <strong>{mcpServers.length}</strong> catalog servers
              </span>
              {hasActiveFilters ? (
                <button
                  type="button"
                  className="discover-clear-link"
                  onClick={clearFilters}
                >
                  Clear filters
                </button>
              ) : null}
            </div>
          </div>

          {activeFilterChips.length > 0 ? (
            <div className="discover-chip-row" aria-label="Active filters">
              {activeFilterChips.map((chip) => (
                <button
                  key={chip.key}
                  type="button"
                  className="discover-filter-chip"
                  onClick={chip.onRemove}
                  aria-label={`Remove filter ${chip.label}`}
                >
                  <span>{chip.label}</span>
                  <CloseIcon size={12} />
                </button>
              ))}
            </div>
          ) : null}

          {activeProject && isBackendReady ? (
            <div className="discover-match-bar" role="status" aria-live="polite">
              <div className="discover-match-main">
                <span className="discover-match-icon" aria-hidden="true">
                  <SparklesIcon size={17} />
                </span>
                <div className="discover-match-copy">
                  <div className="discover-match-title-row">
                    <span className="discover-match-title">
                      Project match · {activeProject.name}
                    </span>
                    {insights.recommendationsLoading ? (
                      <Badge tone="neutral">Scoring…</Badge>
                    ) : insights.recommendationsError ? (
                      <Badge tone="danger">Unavailable</Badge>
                    ) : analysisReady ? (
                      <Badge tone="success">Analysis ready</Badge>
                    ) : (
                      <Badge tone="neutral">Analysis not run</Badge>
                    )}
                    {!insights.recommendationsLoading &&
                    !insights.recommendationsError &&
                    recommendationCount > 0 ? (
                      <Badge tone="info">
                        {recommendationCount} recommendation
                        {recommendationCount === 1 ? '' : 's'}
                      </Badge>
                    ) : null}
                  </div>
                  <p className="discover-match-meta">
                    {insights.recommendationsLoading
                      ? 'Loading project recommendations…'
                      : insights.recommendationsError
                        ? insights.recommendationsError
                        : recommendationCount > 0
                          ? `Ranked against your saved requirements${
                              insights.recommendations?.generated_at
                                ? ` · generated ${formatTimestamp(
                                    insights.recommendations.generated_at,
                                  )}`
                                : ''
                            }${
                              (insights.recommendations?.uncovered_capabilities
                                ?.length ?? 0) > 0
                                ? ` · ${
                                    insights.recommendations?.uncovered_capabilities
                                      .length
                                  } uncovered capabilit${
                                    insights.recommendations?.uncovered_capabilities
                                      .length === 1
                                      ? 'y'
                                      : 'ies'
                                  }`
                                : ''
                            }`
                          : 'No compatibility scores yet. Run requirement analysis and MCP discovery in the project workspace to match servers to this project.'}
                  </p>
                </div>
              </div>
              <div className="discover-match-actions">
                {insights.recommendationsError ? (
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={() => void insights.refresh()}
                  >
                    <RefreshIcon size={14} />
                    Retry
                  </Button>
                ) : null}
                <Button
                  variant={
                    recommendationCount === 0 && !insights.recommendationsLoading
                      ? 'primary'
                      : 'secondary'
                  }
                  size="sm"
                  onClick={() => navigate('workspace')}
                >
                  {recommendationCount === 0
                    ? 'Run discovery in Workspace'
                    : 'Open Workspace'}
                </Button>
              </div>
            </div>
          ) : null}

          {isLoading ? (
            <div
              className="mcp-card-grid"
              aria-busy="true"
              aria-label="Loading MCP catalog"
            >
              {Array.from({ length: 6 }).map((_, index) => (
                <div
                  key={index}
                  className="discover-skeleton-card"
                  aria-hidden="true"
                >
                  <div className="discover-skeleton-head">
                    <span className="discover-skeleton-block is-glyph" />
                    <div className="discover-skeleton-copy">
                      <span className="discover-skeleton-line is-title" />
                      <span className="discover-skeleton-line is-short" />
                    </div>
                  </div>
                  <span className="discover-skeleton-line" />
                  <span className="discover-skeleton-line" />
                  <span className="discover-skeleton-line is-medium" />
                  <span className="discover-skeleton-block is-panel" />
                </div>
              ))}
            </div>
          ) : !isBackendReady ? (
            <div className="discover-state-card">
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
                    <RefreshIcon size={15} />
                    {isRefreshing ? 'Retrying…' : 'Retry Connection'}
                  </Button>
                }
              />
            </div>
          ) : mcpServers.length === 0 ? (
            <div className="discover-state-card">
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
                    <RefreshIcon size={15} />
                    {isRefreshing ? 'Refreshing…' : 'Refresh Catalog'}
                  </Button>
                }
              />
            </div>
          ) : filteredServers.length === 0 ? (
            <div className="discover-state-card">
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
            </div>
          ) : (
            <div className="mcp-card-grid">
              {filteredServers.map((server) => (
                <McpServerCard
                  key={server.id}
                  server={server}
                  hasActiveProject={Boolean(activeProject)}
                  isBusy={busyServerId === server.id}
                  recommendation={recommendationMap.get(server.id) ?? null}
                  inSetupPlan={draftServerIds.has(server.id)}
                  onViewDetails={(selected) => setDetailServerId(selected.id)}
                  onToggleEnabled={(selected) =>
                    void handleToggle(selected, !selected.enabled)
                  }
                  onToggleSetupPlan={handleToggleSetupPlan}
                />
              ))}
            </div>
          )}
        </section>
      </div>

      <McpServerDetailModal
        server={detailServer}
        open={detailServer !== null}
        hasActiveProject={Boolean(activeProject)}
        activeProjectName={activeProject?.name}
        isBusy={detailServer !== null && busyServerId === detailServer.id}
        recommendation={detailRecommendation}
        inSetupPlan={
          detailServer ? draftServerIds.has(detailServer.id) : false
        }
        onClose={() => setDetailServerId(null)}
        onToggleEnabled={(server, nextEnabled) =>
          void handleToggle(server, nextEnabled)
        }
        onToggleSetupPlan={handleToggleSetupPlan}
      />
    </div>
  );
}
