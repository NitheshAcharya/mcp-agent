import { useAppState } from '../../hooks';
import { Badge, MenuIcon, WorkspaceIcon, type BadgeTone } from '../ui';
import { ROUTE_META } from './routeMeta';

export interface TopBarProps {
  mobileNavOpen: boolean;
  onToggleMobileNav: () => void;
}

export function TopBar({ mobileNavOpen, onToggleMobileNav }: TopBarProps) {
  const {
    activeRoute,
    activeProject,
    navigate,
    isLoading,
    apiReachable,
    backendHealth,
  } = useAppState();
  const meta = ROUTE_META[activeRoute];

  let statusLabel = 'Connecting…';
  let statusTone: BadgeTone = 'neutral';
  if (!isLoading) {
    if (!apiReachable) {
      statusLabel = 'Backend Offline';
      statusTone = 'danger';
    } else if (backendHealth?.database.status === 'connected') {
      statusLabel = 'PostgreSQL Connected';
      statusTone = 'success';
    } else if (backendHealth?.database.status === 'not_configured') {
      statusLabel = 'DB Not Configured';
      statusTone = 'warning';
    } else {
      statusLabel = 'DB Unavailable';
      statusTone = 'danger';
    }
  }

  return (
    <header className="app-topbar">
      <div className="topbar-left">
        <button
          type="button"
          className="topbar-menu-btn"
          aria-label="Toggle navigation menu"
          aria-expanded={mobileNavOpen}
          aria-controls="app-sidebar"
          onClick={onToggleMobileNav}
        >
          <MenuIcon size={18} />
        </button>
        <div className="topbar-heading">
          <h1 className="topbar-title">{meta.title}</h1>
          <p className="topbar-subtitle">{meta.subtitle}</p>
        </div>
      </div>

      <div className="topbar-right">
        <button
          type="button"
          className="topbar-project-switch"
          onClick={() => navigate('workspace')}
          title="Open active project workspace"
        >
          <WorkspaceIcon size={14} />
          <span className="topbar-project-switch-text">
            {activeProject ? activeProject.name : 'No Active Project'}
          </span>
        </button>
        <Badge tone={statusTone} className="topbar-status-badge">
          {statusLabel}
        </Badge>
      </div>
    </header>
  );
}
