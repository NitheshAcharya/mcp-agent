import type { AppRoute } from '../../types';

export interface RouteMeta {
  id: AppRoute;
  label: string;
  title: string;
  subtitle: string;
  hash: string;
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
    subtitle: 'Project metadata, development goals, and future analysis slots',
    hash: '#/workspace',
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

export const ROUTE_ORDER: readonly AppRoute[] = [
  'dashboard',
  'workspace',
  'discover',
  'integrations',
  'settings',
];
