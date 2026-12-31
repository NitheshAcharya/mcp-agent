import type { ReactElement, ReactNode } from 'react';
import type { ProjectInsights } from '../../hooks';
import type { AppRoute, McpServer, Project } from '../../types';
import {
  Badge,
  Button,
  Card,
  ChevronRightIcon,
  CpuIcon,
  DiscoverIcon,
  FlowIcon,
  IntegrationsIcon,
  SparklesIcon,
  WorkspaceIcon,
  WrenchIcon,
  type BadgeTone,
} from '../ui';
import { deriveAgentState } from './dashboardMeta';

export interface WorkflowOverviewProps {
  activeProject: Project | null;
  servers: ReadonlyArray<McpServer>;
  insights: ProjectInsights;
  isBackendReady: boolean;
  isLoading: boolean;
  onNavigate: (route: AppRoute) => void;
}

type StepState =
  | 'complete'
  | 'active'
  | 'pending'
  | 'offline'
  | 'error'
  | 'checking';

interface WorkflowStep {
  id: string;
  title: string;
  metric: string;
  state: StepState;
  stateLabel: string;
  tone: BadgeTone;
  icon: ReactNode;
  route: AppRoute;
}

const STATE_TONE: Record<StepState, BadgeTone> = {
  complete: 'success',
  active: 'info',
  pending: 'neutral',
  offline: 'neutral',
  error: 'danger',
  checking: 'neutral',
};

function buildSteps(
  activeProject: Project | null,
  servers: ReadonlyArray<McpServer>,
  insights: ProjectInsights,
  isBackendReady: boolean,
  isLoading: boolean,
): WorkflowStep[] {
  const backendChecking = isLoading && !isBackendReady;

  const offlineStep = (
    id: string,
    title: string,
    icon: ReactNode,
    route: AppRoute,
  ): WorkflowStep => ({
    id,
    title,
    metric: backendChecking
      ? 'Waiting for backend connection'
      : 'Backend or database offline',
    state: backendChecking ? 'checking' : 'offline',
    stateLabel: backendChecking ? 'Checking…' : 'Offline',
    tone: STATE_TONE[backendChecking ? 'checking' : 'offline'],
    icon,
    route,
  });

  if (!isBackendReady) {
    return [
      offlineStep('project', 'Project', <WorkspaceIcon size={17} />, 'workspace'),
      offlineStep(
        'analysis',
        'Requirement Analysis',
        <SparklesIcon size={17} />,
        'workspace',
      ),
      offlineStep('discovery', 'MCP Discovery', <DiscoverIcon size={17} />, 'workspace'),
      offlineStep('planning', 'Setup Planning', <WrenchIcon size={17} />, 'setup-plans'),
      offlineStep('agent', 'Local Agent', <CpuIcon size={17} />, 'execution'),
      offlineStep(
        'tools',
        'Connected Tools',
        <IntegrationsIcon size={17} />,
        'integrations',
      ),
    ];
  }

  const steps: WorkflowStep[] = [];

  // 1. Project
  steps.push({
    id: 'project',
    title: 'Project',
    metric: activeProject ? activeProject.name : 'No project selected',
    state: activeProject ? 'complete' : 'pending',
    stateLabel: activeProject ? 'Ready' : 'Awaiting project',
    tone: activeProject ? 'success' : 'neutral',
    icon: <WorkspaceIcon size={17} />,
    route: 'workspace',
  });

  // 2. Requirement Analysis
  if (insights.recommendationsLoading) {
    steps.push({
      id: 'analysis',
      title: 'Requirement Analysis',
      metric: 'Loading analysis state…',
      state: 'checking',
      stateLabel: 'Checking…',
      tone: 'neutral',
      icon: <SparklesIcon size={17} />,
      route: 'workspace',
    });
  } else if (insights.recommendationsError) {
    steps.push({
      id: 'analysis',
      title: 'Requirement Analysis',
      metric: 'Recommendations request failed',
      state: 'error',
      stateLabel: 'Unavailable',
      tone: 'danger',
      icon: <SparklesIcon size={17} />,
      route: 'workspace',
    });
  } else {
    const rec = insights.recommendations;
    const hasAnalysis = Boolean(
      rec &&
        (rec.analysis_id ||
          rec.analysis_summary ||
          rec.required_capabilities.length > 0),
    );
    steps.push({
      id: 'analysis',
      title: 'Requirement Analysis',
      metric: hasAnalysis
        ? `Analysis ready${
            rec?.required_capabilities.length
              ? ` · ${rec.required_capabilities.length} required capabilit${
                  rec.required_capabilities.length === 1 ? 'y' : 'ies'
                }`
              : ''
          }`
        : activeProject
          ? 'Not run yet'
          : 'Requires an active project',
      state: hasAnalysis ? 'complete' : 'pending',
      stateLabel: hasAnalysis ? 'Complete' : 'Awaiting analysis',
      tone: STATE_TONE[hasAnalysis ? 'complete' : 'pending'],
      icon: <SparklesIcon size={17} />,
      route: 'workspace',
    });
  }

  // 3. MCP Discovery
  if (insights.recommendationsLoading) {
    steps.push({
      id: 'discovery',
      title: 'MCP Discovery',
      metric: 'Loading recommendations…',
      state: 'checking',
      stateLabel: 'Checking…',
      tone: 'neutral',
      icon: <DiscoverIcon size={17} />,
      route: 'workspace',
    });
  } else if (insights.recommendationsError) {
    steps.push({
      id: 'discovery',
      title: 'MCP Discovery',
      metric: 'Recommendations request failed',
      state: 'error',
      stateLabel: 'Unavailable',
      tone: 'danger',
      icon: <DiscoverIcon size={17} />,
      route: 'workspace',
    });
  } else {
    const rec = insights.recommendations;
    const recommendationCount = rec?.recommendations.length ?? 0;
    const hasDiscovery = Boolean(
      rec && (rec.generated_at || recommendationCount > 0),
    );
    const uncoveredCount = rec?.uncovered_capabilities.length ?? 0;
    steps.push({
      id: 'discovery',
      title: 'MCP Discovery',
      metric: hasDiscovery
        ? `${recommendationCount} recommendation${
            recommendationCount === 1 ? '' : 's'
          }${
            uncoveredCount > 0
              ? ` · ${uncoveredCount} uncovered`
              : ''
          }`
        : activeProject
          ? 'No discovery results yet'
          : 'Requires an active project',
      state: hasDiscovery ? 'complete' : 'pending',
      stateLabel: hasDiscovery ? 'Complete' : 'Awaiting discovery',
      tone: STATE_TONE[hasDiscovery ? 'complete' : 'pending'],
      icon: <DiscoverIcon size={17} />,
      route: 'workspace',
    });
  }

  // 4. Setup Planning
  if (insights.plansLoading) {
    steps.push({
      id: 'planning',
      title: 'Setup Planning',
      metric: 'Loading setup plans…',
      state: 'checking',
      stateLabel: 'Checking…',
      tone: 'neutral',
      icon: <WrenchIcon size={17} />,
      route: 'setup-plans',
    });
  } else if (insights.plansError) {
    steps.push({
      id: 'planning',
      title: 'Setup Planning',
      metric: 'Setup plans request failed',
      state: 'error',
      stateLabel: 'Unavailable',
      tone: 'danger',
      icon: <WrenchIcon size={17} />,
      route: 'setup-plans',
    });
  } else {
    const planCount = insights.plans.length;
    const approvedCount = insights.plans.filter(
      (plan) => plan.status === 'approved',
    ).length;
    const state: StepState =
      planCount === 0 ? 'pending' : approvedCount > 0 ? 'complete' : 'active';
    steps.push({
      id: 'planning',
      title: 'Setup Planning',
      metric:
        planCount > 0
          ? `${planCount} plan${planCount === 1 ? '' : 's'} · ${approvedCount} approved`
          : activeProject
            ? 'No setup plans generated yet'
            : 'Requires an active project',
      state,
      stateLabel:
        planCount === 0
          ? 'Awaiting plans'
          : approvedCount > 0
            ? 'Approved'
            : 'In progress',
      tone: STATE_TONE[state],
      icon: <WrenchIcon size={17} />,
      route: 'setup-plans',
    });
  }

  // 5. Local Agent
  const agentState = deriveAgentState(
    insights.agentsStatus,
    insights.agentsLoading,
    insights.agentsError,
  );
  if (agentState.kind === 'checking') {
    steps.push({
      id: 'agent',
      title: 'Local Agent',
      metric: 'Loading agent status…',
      state: 'checking',
      stateLabel: 'Checking…',
      tone: 'neutral',
      icon: <CpuIcon size={17} />,
      route: 'execution',
    });
  } else if (agentState.kind === 'error') {
    steps.push({
      id: 'agent',
      title: 'Local Agent',
      metric: 'Agent status request failed',
      state: 'error',
      stateLabel: 'Unavailable',
      tone: 'danger',
      icon: <CpuIcon size={17} />,
      route: 'execution',
    });
  } else if (agentState.kind === 'online') {
    const agents = insights.agentsStatus?.agents ?? [];
    const connected = agents.filter((agent) => agent.is_connected).length;
    const busy = agents.some(
      (agent) => agent.is_connected && agent.status === 'busy',
    );
    steps.push({
      id: 'agent',
      title: 'Local Agent',
      metric: `${connected || insights.agentsStatus?.connected_count || 0} connected${
        busy ? ' · busy' : ''
      } · ${agents.length} registered`,
      state: 'complete',
      stateLabel: 'Online',
      tone: 'success',
      icon: <CpuIcon size={17} />,
      route: 'execution',
    });
  } else if (agentState.kind === 'not_configured') {
    steps.push({
      id: 'agent',
      title: 'Local Agent',
      metric: 'Agent authentication not configured',
      state: 'pending',
      stateLabel: 'Not configured',
      tone: 'warning',
      icon: <CpuIcon size={17} />,
      route: 'execution',
    });
  } else {
    steps.push({
      id: 'agent',
      title: 'Local Agent',
      metric: 'No Local Agent connected',
      state: 'pending',
      stateLabel: 'Offline',
      tone: STATE_TONE.pending,
      icon: <CpuIcon size={17} />,
      route: 'execution',
    });
  }

  // 6. Connected Tools
  const totalServers = servers.length;
  const enabledCount = servers.filter((server) => server.enabled).length;
  steps.push({
    id: 'tools',
    title: 'Connected Tools',
    metric: `${enabledCount} of ${totalServers} server${
      totalServers === 1 ? '' : 's'
    } enabled`,
    state: enabledCount > 0 ? 'complete' : 'pending',
    stateLabel: enabledCount > 0 ? 'Connected' : 'Awaiting setup',
    tone: enabledCount > 0 ? 'success' : 'neutral',
    icon: <IntegrationsIcon size={17} />,
    route: 'integrations',
  });

  return steps;
}

export function WorkflowOverview({
  activeProject,
  servers,
  insights,
  isBackendReady,
  isLoading,
  onNavigate,
}: WorkflowOverviewProps): ReactElement {
  const steps = buildSteps(
    activeProject,
    servers,
    insights,
    isBackendReady,
    isLoading,
  );
  const completedCount = steps.filter((step) => step.state === 'complete').length;

  return (
    <Card className="dash-workflow-card" padding="md">
      <div className="dash-card-head">
        <div className="dash-card-title-group">
          <span className="dash-icon-box dash-icon-violet" aria-hidden="true">
            <FlowIcon size={16} />
          </span>
          <div>
            <h3 className="dash-card-title">Workflow Overview</h3>
            <p className="dash-card-subtitle">
              Live MCP lifecycle state derived from your active project.
            </p>
          </div>
        </div>
        <div className="dash-card-head-actions">
          <Badge tone={completedCount === steps.length ? 'success' : 'neutral'}>
            {completedCount} / {steps.length} complete
          </Badge>
          <Button
            size="sm"
            variant="secondary"
            onClick={() => onNavigate('orchestration')}
          >
            Open orchestration
            <ChevronRightIcon size={14} />
          </Button>
        </div>
      </div>

      <ol className="wf-steps">
        {steps.map((step, index) => (
          <li key={step.id} className="wf-step-item">
            <button
              type="button"
              className={`wf-step wf-step-${step.state}`}
              onClick={() => onNavigate(step.route)}
              aria-label={`${step.title}: ${step.stateLabel}. ${step.metric}. Open ${step.title}.`}
            >
              <span className="wf-step-top">
                <span className="wf-step-index" aria-hidden="true">
                  {String(index + 1).padStart(2, '0')}
                </span>
                <span className="wf-step-icon" aria-hidden="true">
                  {step.icon}
                </span>
              </span>
              <span className="wf-step-title">{step.title}</span>
              <span className="wf-step-metric">{step.metric}</span>
              <span className="wf-step-state-row">
                <Badge tone={step.tone}>{step.stateLabel}</Badge>
                <ChevronRightIcon size={14} className="wf-step-chevron" />
              </span>
            </button>
          </li>
        ))}
      </ol>
    </Card>
  );
}
