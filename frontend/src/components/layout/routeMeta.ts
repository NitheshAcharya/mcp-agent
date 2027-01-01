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
  guided: {
    id: 'guided',
    label: 'Guided Setup',
    title: 'Guided Setup Assistant',
    subtitle: 'Connect apps and tools in plain English — no technical setup required',
    hash: '#/guided',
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
  activity: {
    id: 'activity',
    label: 'Activity',
    title: 'Activity History',
    subtitle: 'Review projects, setup jobs, execution results, and workspace events',
    hash: '#/activity',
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
    id: 'assistant',
    label: 'Assistant',
    routes: ['dashboard', 'guided', 'agent', 'integrations', 'activity', 'settings'],
  },
  {
    id: 'advanced',
    label: 'Advanced',
    routes: ['workspace', 'discover', 'setup-plans', 'execution'],
  },
];

export const ROUTE_ORDER: readonly AppRoute[] = NAV_GROUPS.flatMap((group) => [
  ...group.routes,
]);
