import type { ReactElement } from 'react';
import type { Project } from '../../types';
import {
  ActivityIcon,
  ArrowRightIcon,
  Button,
  Card,
  IntegrationsIcon,
  LayersIcon,
  WorkspaceIcon,
} from '../ui';
import type { AgentStateSummary } from './dashboardMeta';

export interface DashboardKpiRowProps {
  isLoading: boolean;
  isBackendReady: boolean;
  categoryCount: number;
  catalogTotal: number;
  verifiedCount: number;
  enabledCount: number;
  activeProject: Project | null;
  activeJobsCount: number;
  totalJobs: number;
  jobsLoading: boolean;
  jobsError: string | null;
  agentState: AgentStateSummary;
  onBrowseCatalog: () => void;
  onManageIntegrations: () => void;
  onOpenWorkspace: () => void;
  onCreateProject: () => void;
  onOpenExecution: () => void;
}

function formatUpdated(iso: string): string {
  const timestamp = Date.parse(iso);
  if (Number.isNaN(timestamp)) return iso;
  return new Date(timestamp).toLocaleDateString(undefined, {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  });
}

export function DashboardKpiRow({
  isLoading,
  isBackendReady,
  categoryCount,
  catalogTotal,
  verifiedCount,
  enabledCount,
  activeProject,
  activeJobsCount,
  totalJobs,
  jobsLoading,
  jobsError,
  agentState,
  onBrowseCatalog,
  onManageIntegrations,
  onOpenWorkspace,
  onCreateProject,
  onOpenExecution,
}: DashboardKpiRowProps): ReactElement {
  const catalogLoading = isLoading || !isBackendReady;
  const integrationsLoading = isLoading || !isBackendReady;
  const projectLoading = isLoading;
  const executionLoading = jobsLoading || isLoading;

  const agentLabel = agentState.label.toLowerCase();

  return (
    <div className="dash-kpi-grid">
      <Card className="kpi-card dash-kpi-card" padding="md">
        <div className="dash-kpi-head">
          <span className="dash-kpi-label">MCP Catalog</span>
          <span className="dash-icon-box dash-icon-cyan" aria-hidden="true">
            <LayersIcon size={16} />
          </span>
        </div>
        <span
          className={`dash-kpi-value ${
            catalogLoading ? 'is-loading' : ''
          }`}
        >
          {catalogLoading ? '—' : catalogTotal}
        </span>
        <span className="dash-kpi-meta">
          {catalogLoading
            ? !isBackendReady && !isLoading
              ? 'Catalog offline'
              : 'Loading catalog…'
            : `${verifiedCount} verified · ${categoryCount} categor${
                categoryCount === 1 ? 'y' : 'ies'
              }`}
        </span>
        <div className="dash-kpi-action">
          <Button size="sm" variant="ghost" onClick={onBrowseCatalog}>
            Browse catalog
            <ArrowRightIcon size={13} />
          </Button>
        </div>
      </Card>

      <Card className="kpi-card dash-kpi-card" padding="md">
        <div className="dash-kpi-head">
          <span className="dash-kpi-label">Project Integrations</span>
          <span className="dash-icon-box dash-icon-violet" aria-hidden="true">
            <IntegrationsIcon size={16} />
          </span>
        </div>
        <span
          className={`dash-kpi-value ${
            integrationsLoading ? 'is-loading' : ''
          }`}
        >
          {integrationsLoading ? '—' : `${enabledCount} / ${catalogTotal}`}
        </span>
        <span className="dash-kpi-meta">
          {integrationsLoading
            ? !isBackendReady && !isLoading
              ? 'Integrations offline'
              : 'Loading integration state…'
            : activeProject
              ? `Enabled on ${activeProject.name}`
              : 'No active project selected'}
        </span>
        <div className="dash-kpi-action">
          <Button size="sm" variant="ghost" onClick={onManageIntegrations}>
            Manage integrations
            <ArrowRightIcon size={13} />
          </Button>
        </div>
      </Card>

      <Card className="kpi-card dash-kpi-card" padding="md">
        <div className="dash-kpi-head">
          <span className="dash-kpi-label">Active Project</span>
          <span className="dash-icon-box dash-icon-green" aria-hidden="true">
            <WorkspaceIcon size={16} />
          </span>
        </div>
        <span
          className={`dash-kpi-value dash-kpi-value-project ${
            projectLoading ? 'is-loading' : ''
          }`}
          title={activeProject?.name}
        >
          {projectLoading
            ? '—'
            : activeProject
              ? activeProject.name
              : 'None selected'}
        </span>
        <span className="dash-kpi-meta">
          {projectLoading
            ? 'Loading workspaces…'
            : activeProject
              ? `Updated ${formatUpdated(activeProject.updatedAt)}`
              : isBackendReady
                ? 'Select or create a workspace project'
                : 'Backend offline'}
        </span>
        <div className="dash-kpi-action">
          <Button
            size="sm"
            variant="ghost"
            disabled={!isBackendReady && !activeProject}
            onClick={activeProject ? onOpenWorkspace : onCreateProject}
          >
            {activeProject ? 'Open workspace' : 'Create project'}
            <ArrowRightIcon size={13} />
          </Button>
        </div>
      </Card>

      <Card className="kpi-card dash-kpi-card" padding="md">
        <div className="dash-kpi-head">
          <span className="dash-kpi-label">Execution Activity</span>
          <span className="dash-icon-box dash-icon-amber" aria-hidden="true">
            <ActivityIcon size={16} />
          </span>
        </div>
        <span
          className={`dash-kpi-value ${
            executionLoading || !activeProject || jobsError ? 'is-loading' : ''
          }`}
        >
          {executionLoading || !activeProject || jobsError
            ? '—'
            : activeJobsCount}
        </span>
        <span className="dash-kpi-meta">
          {!activeProject
            ? 'Select a project to track jobs'
            : executionLoading
              ? 'Checking execution jobs…'
              : jobsError
                ? 'Execution jobs unavailable'
                : `${activeJobsCount} active · ${totalJobs} total job${
                    totalJobs === 1 ? '' : 's'
                  } · Agent ${agentLabel}`}
        </span>
        <div className="dash-kpi-action">
          <Button size="sm" variant="ghost" onClick={onOpenExecution}>
            Execution monitor
            <ArrowRightIcon size={13} />
          </Button>
        </div>
      </Card>
    </div>
  );
}
