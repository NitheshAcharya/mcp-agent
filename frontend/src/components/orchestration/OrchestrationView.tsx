import type { ReactElement, ReactNode } from 'react';
import {
  AlertTriangleIcon,
  Badge,
  BoxIcon,
  Button,
  Card,
  ChevronRightIcon,
  CpuIcon,
  DiscoverIcon,
  EmptyState,
  FlowIcon,
  InfoIcon,
  LayersIcon,
  LinkIcon,
  RefreshIcon,
  SectionHeader,
  Skeleton,
  SparklesIcon,
  WorkspaceIcon,
  type BadgeTone,
} from '../ui';
import { useAppState, useProjectInsights } from '../../hooks';
import { formatTimestamp } from '../../services';
import type { AppRoute, LocalAgent } from '../../types';
import './orchestration.css';

type OrchState =
  | 'complete'
  | 'active'
  | 'awaiting'
  | 'attention'
  | 'error'
  | 'offline'
  | 'busy'
  | 'not-configured'
  | 'loading';

type OrchTone = 'blue' | 'violet' | 'cyan' | 'green' | 'amber';

const STATE_META: Record<OrchState, { label: string; tone: BadgeTone }> = {
  complete: { label: 'Complete', tone: 'success' },
  active: { label: 'Active', tone: 'info' },
  awaiting: { label: 'Awaiting', tone: 'neutral' },
  attention: { label: 'Needs attention', tone: 'warning' },
  error: { label: 'Error', tone: 'danger' },
  offline: { label: 'Offline', tone: 'warning' },
  busy: { label: 'Busy', tone: 'warning' },
  'not-configured': { label: 'Not configured', tone: 'warning' },
  loading: { label: 'Loading', tone: 'neutral' },
};

const NODE_WIDTH = 224;
const NODE_CENTERS = {
  col1: 124,
  col2: 396,
  col3: 668,
  col4: 940,
} as const;
const ROW_TOP = { row1: 38, row2: 356 } as const;
const ROW_CENTER_Y = { row1: 148, row2: 466 } as const;

function nodeStyle(col: 1 | 2 | 3 | 4, row: 1 | 2): React.CSSProperties {
  const leftMap = { 1: 12, 2: 284, 3: 556, 4: 828 } as const;
  return {
    left: `${leftMap[col]}px`,
    top: `${ROW_TOP[row === 1 ? 'row1' : 'row2']}px`,
    width: `${NODE_WIDTH}px`,
  };
}

interface EdgeDef {
  id: string;
  path: string;
  dotX: number;
  dotY: number;
  state: 'active' | 'waiting' | 'error';
  tone: OrchTone;
}

function EdgeSvg({ edges }: { edges: ReadonlyArray<EdgeDef> }): ReactElement {
  return (
    <svg
      className="orch-edges"
      viewBox="0 0 1064 640"
      width="1064"
      height="640"
      aria-hidden="true"
      focusable="false"
    >
      {edges.map((edge) => (
        <g key={edge.id} className={`orch-edge is-${edge.state} tone-${edge.tone}`}>
          <path className="orch-edge-hit" d={edge.path} />
          <path className="orch-edge-path" d={edge.path} />
          <circle
            className="orch-edge-dot"
            cx={edge.dotX}
            cy={edge.dotY}
            r={4}
          />
        </g>
      ))}
    </svg>
  );
}

interface GraphNodeProps {
  col: 1 | 2 | 3 | 4;
  row: 1 | 2;
  tone: OrchTone;
  state: OrchState;
  icon: ReactNode;
  title: string;
  subtitle: string;
  children?: ReactNode;
  actionLabel: string;
  actionRoute: AppRoute;
  onNavigate: (route: AppRoute) => void;
}

function GraphNode({
  col,
  row,
  tone,
  state,
  icon,
  title,
  subtitle,
  children,
  actionLabel,
  actionRoute,
  onNavigate,
}: GraphNodeProps): ReactElement {
  const stateMeta = STATE_META[state];
  return (
    <article
      className={`orch-node tone-${tone} is-${state}`}
      style={nodeStyle(col, row)}
    >
      <div className="orch-node-top">
        <span className="orch-node-icon" aria-hidden="true">
          {icon}
        </span>
        <span className="orch-node-state-dot" aria-hidden="true" />
      </div>
      <div className="orch-node-title-row">
        <h3 className="orch-node-title">{title}</h3>
        <Badge tone={stateMeta.tone}>{stateMeta.label}</Badge>
      </div>
      <p className="orch-node-sub">{subtitle}</p>
      {children ? <div className="orch-node-body">{children}</div> : null}
      <button
        type="button"
        className="orch-node-link"
        onClick={() => onNavigate(actionRoute)}
      >
        <span>{actionLabel}</span>
        <ChevronRightIcon size={13} />
      </button>
    </article>
  );
}

function OrchestrationSkeleton(): ReactElement {
  return (
    <Card className="section-card ws-premium-card orch-panel-card">
      <div className="orch-skeleton-head">
        <Skeleton width="220px" height="22px" />
        <Skeleton width="110px" height="26px" radius="var(--radius-full)" />
      </div>
      <div className="orch-skeleton-layout">
        <div className="orch-skeleton-canvas">
          <Skeleton width="100%" height="460px" radius="var(--radius-lg)" />
        </div>
        <div className="orch-skeleton-side">
          <Skeleton width="100%" height="140px" radius="var(--radius-md)" />
          <Skeleton width="100%" height="140px" radius="var(--radius-md)" />
          <Skeleton width="100%" height="140px" radius="var(--radius-md)" />
        </div>
      </div>
    </Card>
  );
}

export function OrchestrationView(): ReactElement {
  const {
    activeProject,
    mcpServers,
    backendHealth,
    apiReachable,
    isLoading,
    isRefreshing,
    error,
    refreshAll,
    navigate,
  } = useAppState();

  const isBackendReady =
    apiReachable && backendHealth?.database.status === 'connected';

  const insights = useProjectInsights(activeProject?.id ?? null, isBackendReady);

  if (isLoading) {
    return <OrchestrationSkeleton />;
  }

  if (!isBackendReady) {
    return (
      <EmptyState
        icon={<InfoIcon size={18} />}
        title={
          !apiReachable
            ? 'Backend API unreachable'
            : backendHealth?.database.status === 'not_configured'
              ? 'Database not configured'
              : 'Database unavailable'
        }
        description={
          error ||
          'Connect to the FastAPI backend and PostgreSQL database to inspect the orchestration graph.'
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
    );
  }

  if (!activeProject) {
    return (
      <EmptyState
        icon={<WorkspaceIcon size={18} />}
        title="No active project selected"
        description="Choose or create a project in the Project Workspace to visualize its requirements, setup plans, Local Agent status, and connected MCP tools."
        action={
          <Button variant="primary" onClick={() => navigate('workspace')}>
            Open Project Workspace
          </Button>
        }
      />
    );
  }

  if (insights.isAnyLoading) {
    return <OrchestrationSkeleton />;
  }

  const { recommendations, plans, agentsStatus } = insights;

  // --- Requirements / Analysis ---
  const analysisReady = Boolean(recommendations?.analysis_id);
  const requiredCapabilities = recommendations?.required_capabilities ?? [];
  const uncoveredCapabilities = recommendations?.uncovered_capabilities ?? [];
  const analysisState: OrchState = analysisReady ? 'complete' : 'awaiting';

  // --- Discovery ---
  const discoveryComplete = Boolean(recommendations?.generated_at);
  const discoveryState: OrchState = discoveryComplete ? 'complete' : 'awaiting';
  const sortedRecommendations = [...(recommendations?.recommendations ?? [])].sort(
    (a, b) => a.rank - b.rank,
  );
  const topRecommendations = sortedRecommendations.slice(0, 4);
  const recommendationsState: OrchState =
    topRecommendations.length > 0 ? 'complete' : 'awaiting';

  // --- Setup planning ---
  const planCounts = {
    draft: 0,
    needs_information: 0,
    under_review: 0,
    approved: 0,
    rejected: 0,
  };
  for (const plan of plans) {
    planCounts[plan.status] += 1;
  }
  const totalPlans = plans.length;
  const decidedPlans = planCounts.approved + planCounts.rejected;
  let setupState: OrchState = 'awaiting';
  if (insights.plansError) setupState = 'error';
  else if (totalPlans > 0) {
    if (planCounts.needs_information > 0) setupState = 'attention';
    else if (decidedPlans === totalPlans) setupState = 'complete';
    else setupState = 'active';
  }

  // --- Local Agent ---
  const connectedAgents: LocalAgent[] = (agentsStatus?.agents ?? []).filter(
    (agent) => agent.is_connected,
  );
  let agentState: OrchState = 'awaiting';
  if (insights.agentsError) {
    agentState = 'error';
  } else if (!agentsStatus) {
    agentState = 'awaiting';
  } else if (!agentsStatus.configured) {
    agentState = 'not-configured';
  } else if (agentsStatus.connected_count === 0) {
    agentState = 'offline';
  } else if (
    connectedAgents.length > 0 &&
    connectedAgents.every((agent) => agent.status === 'busy')
  ) {
    agentState = 'busy';
  } else {
    agentState = 'active';
  }

  // --- Connected MCP tools ---
  const enabledServers = mcpServers.filter((server) => server.enabled);
  const enabledCapabilities = Array.from(
    new Set(
      enabledServers.flatMap((server) =>
        (server.capabilities ?? [])
          .map((cap) => cap.trim())
          .filter(Boolean),
      ),
    ),
  );
  const toolsState: OrchState = enabledServers.length > 0 ? 'complete' : 'awaiting';

  const edges: EdgeDef[] = [
    {
      id: 'e-project-analysis',
      path: `M ${NODE_CENTERS.col1} ${ROW_CENTER_Y.row1} L ${NODE_CENTERS.col2} ${ROW_CENTER_Y.row1}`,
      dotX: (NODE_CENTERS.col1 + NODE_CENTERS.col2) / 2,
      dotY: ROW_CENTER_Y.row1,
      state: analysisReady ? 'active' : 'waiting',
      tone: 'violet',
    },
    {
      id: 'e-analysis-discovery',
      path: `M ${NODE_CENTERS.col2} ${ROW_CENTER_Y.row1} L ${NODE_CENTERS.col3} ${ROW_CENTER_Y.row1}`,
      dotX: (NODE_CENTERS.col2 + NODE_CENTERS.col3) / 2,
      dotY: ROW_CENTER_Y.row1,
      state: analysisReady ? 'active' : 'waiting',
      tone: 'cyan',
    },
    {
      id: 'e-discovery-recommended',
      path: `M ${NODE_CENTERS.col3} ${ROW_CENTER_Y.row1} L ${NODE_CENTERS.col4} ${ROW_CENTER_Y.row1}`,
      dotX: (NODE_CENTERS.col3 + NODE_CENTERS.col4) / 2,
      dotY: ROW_CENTER_Y.row1,
      state:
        discoveryComplete && topRecommendations.length > 0
          ? 'active'
          : 'waiting',
      tone: 'green',
    },
    {
      id: 'e-recommended-setup',
      path: `M ${NODE_CENTERS.col4} ${ROW_CENTER_Y.row1} L ${NODE_CENTERS.col4} ${ROW_CENTER_Y.row2}`,
      dotX: NODE_CENTERS.col4,
      dotY: (ROW_CENTER_Y.row1 + ROW_CENTER_Y.row2) / 2,
      state: totalPlans > 0 ? 'active' : 'waiting',
      tone: 'amber',
    },
    {
      id: 'e-setup-agent',
      path: `M ${NODE_CENTERS.col4} ${ROW_CENTER_Y.row2} L ${NODE_CENTERS.col3} ${ROW_CENTER_Y.row2}`,
      dotX: (NODE_CENTERS.col3 + NODE_CENTERS.col4) / 2,
      dotY: ROW_CENTER_Y.row2,
      state:
        insights.agentsError || agentState === 'error'
          ? 'error'
          : agentState === 'active' && planCounts.approved > 0
            ? 'active'
            : 'waiting',
      tone: 'blue',
    },
    {
      id: 'e-agent-tools',
      path: `M ${NODE_CENTERS.col3} ${ROW_CENTER_Y.row2} L ${NODE_CENTERS.col2} ${ROW_CENTER_Y.row2}`,
      dotX: (NODE_CENTERS.col2 + NODE_CENTERS.col3) / 2,
      dotY: ROW_CENTER_Y.row2,
      state: enabledServers.length > 0 ? 'active' : 'waiting',
      tone: 'green',
    },
  ];

  const sourceErrors: Array<{ label: string; message: string }> = [];
  if (insights.recommendationsError)
    sourceErrors.push({
      label: 'Recommendations',
      message: insights.recommendationsError,
    });
  if (insights.plansError)
    sourceErrors.push({ label: 'Setup plans', message: insights.plansError });
  if (insights.jobsError)
    sourceErrors.push({ label: 'Execution jobs', message: insights.jobsError });
  if (insights.agentsError)
    sourceErrors.push({ label: 'Local Agent', message: insights.agentsError });

  const agentDetail = (() => {
    if (insights.agentsError) return 'Unable to read Local Agent status.';
    if (!agentsStatus) return 'Local Agent status not available yet.';
    if (!agentsStatus.configured)
      return 'Local Agent authentication is not configured on the backend.';
    if (agentsStatus.connected_count === 0)
      return 'No Local Agent is connected right now.';
    const onlineCount = connectedAgents.filter(
      (agent) => agent.status !== 'busy',
    ).length;
    const busyCount = connectedAgents.filter(
      (agent) => agent.status === 'busy',
    ).length;
    return `${agentsStatus.connected_count} connected${onlineCount > 0 ? ` · ${onlineCount} online` : ''}${busyCount > 0 ? ` · ${busyCount} busy` : ''}`;
  })();

  const isRefreshingAny = isRefreshing || insights.isAnyLoading;

  const handleRefresh = () => {
    void insights.refresh();
    void refreshAll();
  };

  return (
    <Card className="section-card ws-premium-card orch-panel-card">
      <SectionHeader
        title="Workflow Graph"
        description="User Project → Requirement Analyzer → MCP Discovery → Recommended MCP Servers → Setup Planning → Local Agent → Connected MCP Tools."
        badge={
          <Badge tone={activeProject.status === 'active' ? 'success' : 'neutral'}>
            {activeProject.name}
          </Badge>
        }
        actions={
          <Button
            variant="secondary"
            size="sm"
            disabled={isRefreshingAny}
            onClick={handleRefresh}
          >
            <RefreshIcon size={14} />
            {isRefreshingAny ? 'Refreshing…' : 'Refresh'}
          </Button>
        }
      />

      {sourceErrors.length > 0 ? (
        <div className="callout ai-callout-warning" role="alert">
          <AlertTriangleIcon size={16} className="ws-callout-icon" />
          <div className="ai-callout-content">
            <strong>Some live sources could not be loaded</strong>
            <span>
              {sourceErrors.map((item) => `${item.label}: ${item.message}`).join(' · ')}
            </span>
          </div>
        </div>
      ) : null}

      <div className="orch-layout">
        <div className="orch-canvas-wrap">
          <div className="orch-canvas-scroll">
            <div className="orch-graph">
              <EdgeSvg edges={edges} />

              <GraphNode
                col={1}
                row={1}
                tone="blue"
                state="active"
                icon={<WorkspaceIcon size={18} />}
                title="User Project"
                subtitle={activeProject.description || 'Active project workspace'}
                actionLabel="Open Workspace"
                actionRoute="workspace"
                onNavigate={navigate}
              >
                <div className="orch-chip-row">
                  <Badge tone="info">
                    {activeProject.projectType}
                  </Badge>
                  <Badge
                    tone={activeProject.status === 'active' ? 'success' : 'neutral'}
                  >
                    {activeProject.status}
                  </Badge>
                </div>
                <span className="orch-node-note">
                  Updated {formatTimestamp(activeProject.updatedAt)}
                </span>
              </GraphNode>

              <GraphNode
                col={2}
                row={1}
                tone="violet"
                state={analysisState}
                icon={<SparklesIcon size={18} />}
                title="Requirement Analyzer"
                subtitle={
                  analysisReady
                    ? recommendations?.analysis_summary ||
                      'Saved requirement analysis is linked to recommendations.'
                    : 'No saved requirement analysis linked yet.'
                }
                actionLabel="Run Analysis"
                actionRoute="workspace"
                onNavigate={navigate}
              >
                {analysisReady && requiredCapabilities.length > 0 ? (
                  <div className="orch-chip-row">
                    {requiredCapabilities.slice(0, 4).map((cap) => (
                      <Badge key={cap} tone="neutral">
                        {cap.replace(/[_-]+/g, ' ')}
                      </Badge>
                    ))}
                    {requiredCapabilities.length > 4 ? (
                      <span className="orch-more-chip">
                        +{requiredCapabilities.length - 4}
                      </span>
                    ) : null}
                  </div>
                ) : (
                  <span className="orch-node-note">
                    {analysisReady
                      ? 'Analysis saved with no capability tags.'
                      : 'Run AI Requirement Analysis in the workspace.'}
                  </span>
                )}
                {uncoveredCapabilities.length > 0 ? (
                  <span className="orch-node-note is-warning">
                    {uncoveredCapabilities.length} uncovered capabilit
                    {uncoveredCapabilities.length === 1 ? 'y' : 'ies'}
                  </span>
                ) : null}
              </GraphNode>

              <GraphNode
                col={3}
                row={1}
                tone="cyan"
                state={discoveryState}
                icon={<DiscoverIcon size={18} />}
                title="MCP Discovery"
                subtitle={
                  discoveryComplete
                    ? `${sortedRecommendations.length} server${sortedRecommendations.length === 1 ? '' : 's'} ranked from the registry & catalog.`
                    : 'No discovery run recorded for this project yet.'
                }
                actionLabel="Open Workspace"
                actionRoute="workspace"
                onNavigate={navigate}
              >
                {discoveryComplete && recommendations?.generated_at ? (
                  <span className="orch-node-note">
                    Generated {formatTimestamp(recommendations.generated_at)}
                  </span>
                ) : (
                  <span className="orch-node-note">
                    Run discovery after saving requirement analysis.
                  </span>
                )}
              </GraphNode>

              <GraphNode
                col={4}
                row={1}
                tone="green"
                state={recommendationsState}
                icon={<BoxIcon size={18} />}
                title="Recommended MCP Servers"
                subtitle={
                  topRecommendations.length > 0
                    ? `${sortedRecommendations.length} recommended · top ${topRecommendations.length} shown`
                    : 'No ranked MCP servers yet.'
                }
                actionLabel="Open Workspace"
                actionRoute="workspace"
                onNavigate={navigate}
              >
                {topRecommendations.length > 0 ? (
                  <ul className="orch-rec-list">
                    {topRecommendations.map((rec) => (
                      <li key={rec.id} className="orch-rec-item">
                        <span className="orch-rec-rank">#{rec.rank}</span>
                        <span className="orch-rec-name">
                          {rec.server.title?.trim() || rec.server.name}
                        </span>
                        <span className="orch-rec-score">
                          {Math.round(rec.score)}
                        </span>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <span className="orch-node-note">
                    Select servers from recommendations to plan setup.
                  </span>
                )}
              </GraphNode>

              <GraphNode
                col={4}
                row={2}
                tone="amber"
                state={setupState}
                icon={<LayersIcon size={18} />}
                title="Setup Planning"
                subtitle={
                  totalPlans > 0
                    ? `${totalPlans} setup plan${totalPlans === 1 ? '' : 's'} persisted`
                    : 'No setup plans generated yet.'
                }
                actionLabel="Open Setup Plans"
                actionRoute="setup-plans"
                onNavigate={navigate}
              >
                {insights.plansError ? (
                  <span className="orch-node-note is-danger">
                    Plans could not be loaded.
                  </span>
                ) : totalPlans > 0 ? (
                  <div className="orch-plan-stats">
                    <span className="orch-plan-stat is-approved">
                      {planCounts.approved} approved
                    </span>
                    <span className="orch-plan-stat">
                      {planCounts.under_review + planCounts.draft} in review
                    </span>
                    <span className="orch-plan-stat is-attention">
                      {planCounts.needs_information} needs info
                    </span>
                    <span className="orch-plan-stat">
                      {planCounts.rejected} rejected
                    </span>
                  </div>
                ) : (
                  <span className="orch-node-note">
                    Select servers in Workspace and generate setup plans.
                  </span>
                )}
              </GraphNode>

              <GraphNode
                col={3}
                row={2}
                tone="blue"
                state={agentState}
                icon={<CpuIcon size={18} />}
                title="Local Agent"
                subtitle={agentDetail}
                actionLabel="Open Execution Monitor"
                actionRoute="execution"
                onNavigate={navigate}
              >
                <div className="orch-agent-list">
                  {(agentsStatus?.agents ?? []).slice(0, 2).map((agent) => (
                    <span key={agent.id} className="orch-agent-item">
                      <span
                        className={`orch-agent-dot ${
                          !agent.is_connected
                            ? 'is-offline'
                            : agent.status === 'busy'
                              ? 'is-busy'
                              : 'is-online'
                        }`}
                        aria-hidden="true"
                      />
                      <span className="orch-agent-name">{agent.name}</span>
                      <span className="orch-agent-state">
                        {!agent.is_connected
                          ? 'Offline'
                          : agent.status === 'busy'
                            ? 'Busy'
                            : 'Online'}
                      </span>
                    </span>
                  ))}
                  {agentsStatus && agentsStatus.agents.length === 0 ? (
                    <span className="orch-node-note">
                      No agents registered with the backend.
                    </span>
                  ) : null}
                </div>
              </GraphNode>

              <GraphNode
                col={2}
                row={2}
                tone="green"
                state={toolsState}
                icon={<LinkIcon size={18} />}
                title="Connected MCP Tools"
                subtitle={
                  enabledServers.length > 0
                    ? `${enabledServers.length} enabled integration${enabledServers.length === 1 ? '' : 's'} for this project`
                    : 'No MCP integrations enabled yet.'
                }
                actionLabel="Open Integrations"
                actionRoute="integrations"
                onNavigate={navigate}
              >
                {enabledCapabilities.length > 0 ? (
                  <div className="orch-chip-row">
                    {enabledCapabilities.slice(0, 5).map((cap) => (
                      <Badge key={cap} tone="info">
                        {cap.replace(/[_-]+/g, ' ')}
                      </Badge>
                    ))}
                    {enabledCapabilities.length > 5 ? (
                      <span className="orch-more-chip">
                        +{enabledCapabilities.length - 5}
                      </span>
                    ) : null}
                  </div>
                ) : enabledServers.length > 0 ? (
                  <div className="orch-chip-row">
                    {enabledServers.slice(0, 4).map((server) => (
                      <Badge key={server.id} tone="success">
                        {server.title?.trim() || server.name}
                      </Badge>
                    ))}
                    {enabledServers.length > 4 ? (
                      <span className="orch-more-chip">
                        +{enabledServers.length - 4}
                      </span>
                    ) : null}
                  </div>
                ) : (
                  <span className="orch-node-note">
                    Enable installed servers in Integrations.
                  </span>
                )}
              </GraphNode>

              <aside className="orch-legend" style={nodeStyle(1, 2)}>
                <span className="orch-legend-title">Live state legend</span>
                <div className="orch-legend-items">
                  <span className="orch-legend-item">
                    <span className="orch-legend-dot is-complete" />
                    Complete / connected
                  </span>
                  <span className="orch-legend-item">
                    <span className="orch-legend-dot is-active" />
                    Active / in progress
                  </span>
                  <span className="orch-legend-item">
                    <span className="orch-legend-dot is-awaiting" />
                    Awaiting input
                  </span>
                  <span className="orch-legend-item">
                    <span className="orch-legend-dot is-attention" />
                    Needs attention / error
                  </span>
                </div>
                <p className="orch-legend-note">
                  <InfoIcon size={13} />
                  <span>
                    States reflect live backend data. Grey or amber connectors
                    indicate stages awaiting input, a connection, or
                    attention — they are not operational yet.
                  </span>
                </p>
              </aside>
            </div>
          </div>
          <span className="orch-scroll-hint">
            Scroll horizontally to explore the full graph
          </span>
        </div>

        {/* Inspector side panel */}
        <aside className="orch-inspector" aria-label="Workflow inspector">
          <div className="orch-inspector-head">
            <span className="orch-inspector-icon" aria-hidden="true">
              <FlowIcon size={15} />
            </span>
            <h3 className="orch-inspector-title">Inspector</h3>
          </div>

          <InspectorSection
            title="Active Project"
            badge={<Badge tone="info">{activeProject.projectType}</Badge>}
          >
            <span className="orch-inspector-strong">{activeProject.name}</span>
            <p className="orch-inspector-copy">
              {activeProject.description || 'No project description provided.'}
            </p>
            <div className="orch-chip-row">
              <Badge
                tone={activeProject.status === 'active' ? 'success' : 'neutral'}
              >
                {activeProject.status}
              </Badge>
            </div>
          </InspectorSection>

          <InspectorSection
            title="Requirement Analysis"
            badge={
              <Badge tone={analysisReady ? 'success' : 'neutral'}>
                {analysisReady ? 'Linked' : 'Awaiting'}
              </Badge>
            }
          >
            <p className="orch-inspector-copy">
              {analysisReady
                ? recommendations?.analysis_summary ||
                  'Saved requirement analysis linked to recommendations.'
                : 'No saved analysis is linked to recommendations yet.'}
            </p>
            {requiredCapabilities.length > 0 ? (
              <div className="orch-chip-row">
                {requiredCapabilities.map((cap) => (
                  <Badge key={cap} tone="neutral">
                    {cap.replace(/[_-]+/g, ' ')}
                  </Badge>
                ))}
              </div>
            ) : null}
            {uncoveredCapabilities.length > 0 ? (
              <div className="orch-chip-row">
                {uncoveredCapabilities.map((cap) => (
                  <Badge key={cap} tone="warning">
                    Uncovered: {cap.replace(/[_-]+/g, ' ')}
                  </Badge>
                ))}
              </div>
            ) : null}
          </InspectorSection>

          <InspectorSection
            title="Setup Plans"
            badge={
              <Badge tone={totalPlans > 0 ? 'info' : 'neutral'}>
                {totalPlans} total
              </Badge>
            }
          >
            <div className="orch-inspector-stats">
              <span>
                <strong>{planCounts.approved}</strong> approved
              </span>
              <span>
                <strong>{planCounts.under_review}</strong> under review
              </span>
              <span>
                <strong>{planCounts.draft}</strong> draft
              </span>
              <span>
                <strong>{planCounts.needs_information}</strong> needs info
              </span>
              <span>
                <strong>{planCounts.rejected}</strong> rejected
              </span>
            </div>
            <span className="orch-inspector-note">
              {insights.jobs.length} execution job
              {insights.jobs.length === 1 ? '' : 's'} recorded in the recent
              insights window.
            </span>
          </InspectorSection>

          <InspectorSection
            title="Local Agent"
            badge={
              <Badge tone={STATE_META[agentState].tone}>
                {STATE_META[agentState].label}
              </Badge>
            }
          >
            <p className="orch-inspector-copy">{agentDetail}</p>
            {(agentsStatus?.agents ?? []).map((agent) => (
              <div key={agent.id} className="orch-inspector-agent">
                <span className="orch-inspector-strong">
                  {agent.name}
                  {agent.agent_version ? ` · v${agent.agent_version}` : ''}
                </span>
                <span className="orch-inspector-note">
                  {agent.os_info || 'Unknown OS'} ·{' '}
                  {!agent.is_connected
                    ? 'Offline'
                    : agent.status === 'busy'
                      ? 'Busy'
                      : 'Online'}
                  {agent.last_heartbeat_at
                    ? ` · heartbeat ${formatTimestamp(agent.last_heartbeat_at)}`
                    : ' · no heartbeat'}
                </span>
              </div>
            ))}
          </InspectorSection>

          <InspectorSection
            title="Connected MCP Tools"
            badge={
              <Badge tone={enabledServers.length > 0 ? 'success' : 'neutral'}>
                {enabledServers.length} enabled
              </Badge>
            }
          >
            {enabledServers.length > 0 ? (
              <>
                <div className="orch-chip-row">
                  {enabledServers.map((server) => (
                    <Badge key={server.id} tone="success">
                      {server.title?.trim() || server.name}
                    </Badge>
                  ))}
                </div>
                {enabledCapabilities.length > 0 ? (
                  <div className="orch-chip-row">
                    {enabledCapabilities.map((cap) => (
                      <Badge key={cap} tone="info">
                        {cap.replace(/[_-]+/g, ' ')}
                      </Badge>
                    ))}
                  </div>
                ) : null}
              </>
            ) : (
              <p className="orch-inspector-copy">
                No MCP integrations are enabled for this project yet.
              </p>
            )}
          </InspectorSection>

          <p className="orch-inspector-footnote">
            <InfoIcon size={13} />
            <span>
              All states are derived from live backend data. Nothing is
              simulated; pending steps remain clearly labeled until real
              execution occurs.
            </span>
          </p>
        </aside>
      </div>
    </Card>
  );
}

function InspectorSection({
  title,
  badge,
  children,
}: {
  title: string;
  badge?: ReactNode;
  children: ReactNode;
}): ReactElement {
  return (
    <section className="orch-inspector-section">
      <div className="orch-inspector-section-head">
        <h4 className="orch-inspector-section-title">{title}</h4>
        {badge}
      </div>
      {children}
    </section>
  );
}
