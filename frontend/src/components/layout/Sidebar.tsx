import { useState, type ComponentType } from 'react';
import { useAppState } from '../../hooks';
import type { AppRoute } from '../../types';
import {
  ActivityIcon,
  BoltIcon,
  ChevronRightIcon,
  CloseIcon,
  DashboardIcon,
  DiscoverIcon,
  IntegrationsIcon,
  LayersIcon,
  SettingsIcon,
  SparklesIcon,
  WorkspaceIcon,
  type IconProps,
} from '../ui';
import { NAV_GROUPS, ROUTE_META } from './routeMeta';

const ROUTE_ICONS: Record<AppRoute, ComponentType<IconProps>> = {
  dashboard: DashboardIcon,
  guided: SparklesIcon,
  workspace: WorkspaceIcon,
  discover: DiscoverIcon,
  'setup-plans': LayersIcon,
  execution: ActivityIcon,
  agent: BoltIcon,
  integrations: IntegrationsIcon,
  activity: ActivityIcon,
  settings: SettingsIcon,
};

export interface SidebarProps {
  open: boolean;
  onClose: () => void;
}

export function Sidebar({ open, onClose }: SidebarProps) {
  const { activeRoute, activeProject, navigate } = useAppState();
  const advancedGroup = NAV_GROUPS.find((g) => g.id === 'advanced');
  const isAdvancedRoute = Boolean(advancedGroup?.routes.includes(activeRoute));
  const [advancedOpen, setAdvancedOpen] = useState(isAdvancedRoute);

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
            <SparklesIcon size={18} />
          </span>
          <div className="sidebar-brand-text">
            <span className="sidebar-brand-title">Universal MCP Agent</span>
            <span className="sidebar-brand-sub">AI Developer Platform</span>
          </div>
        </div>
        <button
          type="button"
          className="sidebar-close-btn"
          aria-label="Close navigation menu"
          onClick={onClose}
        >
          <CloseIcon size={18} />
        </button>
      </div>

      <nav className="sidebar-nav">
        {NAV_GROUPS.map((group) => {
          const labelId = `sidebar-nav-group-${group.id}`;
          const isAdvanced = group.id === 'advanced';
          const isExpanded = !isAdvanced || advancedOpen || isAdvancedRoute;

          return (
            <div
              key={group.id}
              className="sidebar-nav-group"
              role="group"
              aria-labelledby={labelId}
            >
              {isAdvanced ? (
                <button
                  type="button"
                  id={labelId}
                  className="sidebar-nav-label"
                  aria-expanded={isExpanded}
                  onClick={() => setAdvancedOpen((prev) => !prev)}
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    width: '100%',
                    background: 'transparent',
                    border: 'none',
                    cursor: 'pointer',
                  }}
                >
                  <span>{group.label}</span>
                  <ChevronRightIcon
                    size={13}
                    style={{
                      transform: isExpanded ? 'rotate(90deg)' : 'none',
                      transition: 'transform 150ms ease',
                    }}
                  />
                </button>
              ) : (
                <span id={labelId} className="sidebar-nav-label">
                  {group.label}
                </span>
              )}
              {isExpanded
                ? group.routes.map((routeId) => {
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
                        <Icon size={17} />
                        <span>{meta.label}</span>
                      </button>
                    );
                  })
                : null}
            </div>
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
          <span className="sidebar-project-pill-head">
            <span className="sidebar-project-pill-label">Active Project</span>
            <ChevronRightIcon size={14} />
          </span>
          <span className="sidebar-project-pill-name">
            {activeProject ? activeProject.name : 'No project selected'}
          </span>
        </button>
      </div>
    </aside>
  );
}
