import type { AppRoute } from '../../types';

export interface RouteMeta {
  id: AppRoute;
  label: string;
  title: string;
  subtitle: string;
  hash: string;
}

export interface NavGroup {
  id: string;
  label: string;
  routes: readonly AppRoute[];
}

export const ROUTE_META: Record<AppRoute, RouteMeta> = {
  dashboard: {
    id: 'dashboard',
    label: 'Dashboard',
    title: 'Dashboard',
    subtitle: 'Workspace overview, persisted projects, and backend activity log',
    hash: '#/dashboard',
  },
  workspace: {
    id: 'workspace',
    label: 'Project Workspace',
    title: 'Project Workspace',
    subtitle: 'Project brief, AI requirement analysis, and MCP recommendations',
    hash: '#/workspace',
  },
  'setup-plans': {
    id: 'setup-plans',
    label: 'Setup Plans',
    title: 'Setup Plans',
    subtitle: 'Review prerequisites, configuration, permissions, and approve plans',
    hash: '#/setup-plans',
  },
  execution: {
    id: 'execution',
    label: 'Execution Monitor',
    title: 'Execution Monitor',
    subtitle: 'Track live local-agent setup jobs, progress, logs, and errors',
    hash: '#/execution',
  },
  orchestration: {
    id: 'orchestration',
    label: 'Visual Orchestration',
    title: 'Visual Orchestration',
    subtitle: 'See how your project moves from requirement analysis to MCP tools',
    hash: '#/orchestration',
  },
  agent: {
    id: 'agent',
    label: 'AI Agent',
    title: 'AI Agent Workspace',
    subtitle: 'Plan, approve, and execute multi-step MCP tool workflows',
    hash: '#/agent',
  },
  discover: {
    id: 'discover',
    label: 'MCP Discover',
    title: 'MCP Discover',
    subtitle: 'Browse the backend MCP server catalog by category and status',
    hash: '#/discover',
  },
  integrations: {
    id: 'integrations',
    label: 'Integrations',
    title: 'Integrations',
    subtitle: 'Manage project-scoped MCP integrations persisted in PostgreSQL',
    hash: '#/integrations',
  },
  settings: {
    id: 'settings',
    label: 'Settings',
    title: 'Settings',
    subtitle: 'Local UI preferences and live backend connection status',
    hash: '#/settings',
  },
};

export const NAV_GROUPS: readonly NavGroup[] = [
  {
    id: 'overview',
    label: 'Overview',
    routes: ['dashboard'],
  },
  {
    id: 'build',
    label: 'Build',
    routes: ['workspace', 'discover', 'setup-plans'],
  },
  {
    id: 'operate',
    label: 'Operate',
    routes: ['agent', 'execution', 'orchestration', 'integrations'],
  },
  {
    id: 'system',
    label: 'System',
    routes: ['settings'],
  },
];

export const ROUTE_ORDER: readonly AppRoute[] = NAV_GROUPS.flatMap((group) => [
  ...group.routes,
]);
