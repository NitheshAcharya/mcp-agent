import type { ComponentType } from 'react';
import { useAppState } from '../../hooks';
import type { AppRoute } from '../../types';
import {
  CloseIcon,
  DashboardIcon,
  DiscoverIcon,
  IntegrationsIcon,
  ServerIcon,
  SettingsIcon,
  WorkspaceIcon,
  type IconProps,
} from '../ui';
import { ROUTE_META, ROUTE_ORDER } from './routeMeta';

const ROUTE_ICONS: Record<AppRoute, ComponentType<IconProps>> = {
  dashboard: DashboardIcon,
  workspace: WorkspaceIcon,
  discover: DiscoverIcon,
  integrations: IntegrationsIcon,
  settings: SettingsIcon,
};

export interface SidebarProps {
  open: boolean;
  onClose: () => void;
}

export function Sidebar({ open, onClose }: SidebarProps) {
  const { activeRoute, activeProject, navigate } = useAppState();

  const handleNavigate = (route: AppRoute) => {
    navigate(route);
    onClose();
  };

  return (
    <aside
      id="app-sidebar"
      className={['app-sidebar', open ? 'is-open' : ''].filter(Boolean).join(' ')}
      aria-label="Primary navigation"
    >
      <div className="sidebar-header">
        <div className="sidebar-brand">
          <span className="sidebar-brand-mark" aria-hidden="true">
            <ServerIcon size={16} />
          </span>
          <div className="sidebar-brand-text">
            <span className="sidebar-brand-title">Universal MCP Agent</span>
            <span className="sidebar-brand-sub">Phase 3</span>
          </div>
        </div>
        <button
          type="button"
          className="sidebar-close-btn"
          aria-label="Close navigation menu"
          onClick={onClose}
        >
          <CloseIcon size={16} />
        </button>
      </div>

      <nav className="sidebar-nav">
        <span className="sidebar-nav-label">Navigation</span>
        {ROUTE_ORDER.map((routeId) => {
          const meta = ROUTE_META[routeId];
          const Icon = ROUTE_ICONS[routeId];
          const isActive = activeRoute === routeId;

          return (
            <button
              key={routeId}
              type="button"
              className={['sidebar-nav-item', isActive ? 'is-active' : '']
                .filter(Boolean)
                .join(' ')}
              aria-current={isActive ? 'page' : undefined}
              onClick={() => handleNavigate(routeId)}
            >
              <Icon size={16} />
              <span>{meta.label}</span>
            </button>
          );
        })}
      </nav>

      <div className="sidebar-footer">
        <button
          type="button"
          className="sidebar-project-pill"
          onClick={() => handleNavigate('workspace')}
          title={activeProject ? activeProject.name : 'No active project'}
        >
          <span className="sidebar-project-pill-label">Active Project</span>
          <span className="sidebar-project-pill-name">
            {activeProject ? activeProject.name : 'No project selected'}
          </span>
        </button>
      </div>
    </aside>
  );
}
