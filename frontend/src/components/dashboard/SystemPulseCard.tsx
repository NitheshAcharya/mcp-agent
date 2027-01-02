import type { ReactElement } from 'react';
import type { AgentsStatusResponse, BackendHealth } from '../../types';
import { Badge, Button, Card, RefreshIcon, ZapIcon } from '../ui';
import { deriveAgentState } from './dashboardMeta';

export interface SystemPulseCardProps {
  apiReachable: boolean;
  backendHealth: BackendHealth | null;
  backendLoading: boolean;
  catalogCount: number;
  catalogLoading: boolean;
  agentsStatus: AgentsStatusResponse | null;
  agentsLoading: boolean;
  agentsError: string | null;
  isRefreshing: boolean;
  onRetry: () => void;
  onOpenSettings: () => void;
}

type PulseKind = 'online' | 'warning' | 'danger' | 'neutral' | 'checking';

interface PulseItem {
  id: string;
  label: string;
  value: string;
  detail: string;
  kind: PulseKind;
}

function kindLabel(kind: PulseKind): string {
  switch (kind) {
    case 'online':
      return 'Operational';
    case 'warning':
      return 'Needs attention';
    case 'danger':
      return 'Unavailable';
    case 'checking':
      return 'Checking';
    default:
      return 'Inactive';
  }
}

export function SystemPulseCard({
  apiReachable,
  backendHealth,
  backendLoading,
  catalogCount,
  catalogLoading,
  agentsStatus,
  agentsLoading,
  agentsError,
  isRefreshing,
  onRetry,
  onOpenSettings,
}: SystemPulseCardProps): ReactElement {
  const dbStatus = backendHealth?.database.status;
  const rawDbReady = apiReachable && dbStatus === 'connected';

  const apiItem: PulseItem = backendLoading
    ? {
        id: 'api',
        label: 'API',
        value: 'Checking…',
        detail: 'Reaching the FastAPI backend.',
        kind: 'checking',
      }
    : apiReachable
      ? {
          id: 'api',
          label: 'API',
          value: 'Reachable',
          detail: backendHealth
            ? `FastAPI v${backendHealth.version} · ${backendHealth.environment}`
            : 'FastAPI backend responded.',
          kind: 'online',
        }
      : {
          id: 'api',
          label: 'API',
          value: 'Unreachable',
          detail: 'Backend is not connected. Check VITE_API_BASE_URL.',
          kind: 'danger',
        };

  let postgresItem: PulseItem;
  if (backendLoading) {
    postgresItem = {
      id: 'postgres',
      label: 'PostgreSQL',
      value: 'Checking…',
      detail: 'Waiting for backend health.',
      kind: 'checking',
    };
  } else if (!apiReachable) {
    postgresItem = {
      id: 'postgres',
      label: 'PostgreSQL',
      value: 'Unknown',
      detail: 'Database status requires API connectivity.',
      kind: 'neutral',
    };
  } else if (dbStatus === 'connected') {
    postgresItem = {
      id: 'postgres',
      label: 'PostgreSQL',
      value: 'Connected',
      detail: backendHealth?.database.message || 'Database connection healthy.',
      kind: 'online',
    };
  } else if (dbStatus === 'not_configured') {
    postgresItem = {
      id: 'postgres',
      label: 'PostgreSQL',
      value: 'Not configured',
      detail:
        backendHealth?.database.message ||
        'Set DATABASE_URL in backend/.env to connect.',
      kind: 'warning',
    };
  } else {
    postgresItem = {
      id: 'postgres',
      label: 'PostgreSQL',
      value: 'Unavailable',
      detail: backendHealth?.database.message || 'Database is unreachable.',
      kind: 'danger',
    };
  }

  const agentState = deriveAgentState(agentsStatus, agentsLoading, agentsError);
  const agentItem: PulseItem = {
    id: 'agent',
    label: 'Local Agent',
    value: agentState.label,
    detail: agentState.detail,
    kind:
      agentState.kind === 'online'
        ? 'online'
        : agentState.kind === 'not_configured'
          ? 'warning'
          : agentState.kind === 'checking'
            ? 'checking'
            : agentState.kind === 'offline'
              ? 'neutral'
              : 'danger',
  };

  let catalogItem: PulseItem;
  if (backendLoading || catalogLoading) {
    catalogItem = {
      id: 'catalog',
      label: 'MCP Catalog',
      value: 'Loading…',
      detail: 'Fetching catalog metadata from PostgreSQL.',
      kind: 'checking',
    };
  } else if (!rawDbReady) {
    catalogItem = {
      id: 'catalog',
      label: 'MCP Catalog',
      value: 'Offline',
      detail: 'Catalog requires the backend and database.',
      kind: 'neutral',
    };
  } else if (catalogCount === 0) {
    catalogItem = {
      id: 'catalog',
      label: 'MCP Catalog',
      value: 'Empty',
      detail: 'No MCP servers seeded in public.mcp_servers.',
      kind: 'warning',
    };
  } else {
    catalogItem = {
      id: 'catalog',
      label: 'MCP Catalog',
      value: 'Ready',
      detail: `${catalogCount} server${catalogCount === 1 ? '' : 's'} available in the catalog.`,
      kind: 'online',
    };
  }

  const items = [apiItem, postgresItem, agentItem, catalogItem];
  const needsRetry = !apiReachable || !rawDbReady || Boolean(agentsError);

  return (
    <Card className="dash-pulse-card" padding="md">
      <div className="dash-card-head">
        <div className="dash-card-title-group">
          <span className="dash-icon-box dash-icon-violet" aria-hidden="true">
            <ZapIcon size={16} />
          </span>
          <div>
            <h3 className="dash-card-title">System Pulse</h3>
            <p className="dash-card-subtitle">
              Live connectivity across the platform services.
            </p>
          </div>
        </div>
        <Badge tone={rawDbReady && !agentsError ? 'success' : 'neutral'}>
          {rawDbReady && !agentsError ? 'Live' : 'Needs Attention'}
        </Badge>
      </div>

      <ul className="dash-pulse-list">
        {items.map((item) => (
          <li key={item.id} className="dash-pulse-row">
            <span
              className={`dash-pulse-dot is-${item.kind}`}
              aria-hidden="true"
            />
            <div className="dash-pulse-copy">
              <div className="dash-pulse-label-row">
                <span className="dash-pulse-label">{item.label}</span>
                <span className={`dash-pulse-state is-${item.kind}`}>
                  {item.value}
                </span>
              </div>
              <span className="dash-pulse-detail" title={item.detail}>
                {item.detail}
              </span>
            </div>
            <span className="sr-only">{kindLabel(item.kind)}</span>
          </li>
        ))}
      </ul>

      <div className="dash-card-footer-row">
        <Button
          variant="ghost"
          size="sm"
          onClick={onOpenSettings}
        >
          System settings
        </Button>
        {needsRetry ? (
          <Button
            variant="secondary"
            size="sm"
            disabled={isRefreshing}
            onClick={onRetry}
          >
            <RefreshIcon size={14} />
            {isRefreshing ? 'Retrying…' : 'Retry'}
          </Button>
        ) : null}
      </div>
    </Card>
  );
}
