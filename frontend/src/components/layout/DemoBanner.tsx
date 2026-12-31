import { useAppState } from '../../hooks';
import { InfoIcon } from '../ui';

export function DemoBanner() {
  const {
    settings,
    updateSettings,
    isLoading,
    isRefreshing,
    apiReachable,
    backendHealth,
    error,
    refreshAll,
  } = useAppState();

  const dbStatus = backendHealth?.database.status;
  const isConnected = apiReachable && dbStatus === 'connected';
  const isNotConfigured = apiReachable && dbStatus === 'not_configured';
  const isUnavailable = apiReachable && dbStatus === 'unavailable';

  // Always show the banner if there's a connection/DB problem; allow hiding when healthy.
  if (isConnected && !settings.showDemoBanners) {
    return null;
  }

  let bannerStyle: Record<string, string> | undefined;
  let message: string;
  let showRetry = false;

  if (isLoading) {
    message = 'Checking FastAPI backend and PostgreSQL database connection…';
  } else if (!apiReachable) {
    message =
      error ||
      'Backend Unreachable — Start the FastAPI server to load persisted projects, catalog, and activity.';
    showRetry = true;
    bannerStyle = {
      backgroundColor: 'var(--status-danger-bg)',
      borderBottomColor: 'var(--status-danger-border)',
      color: 'var(--status-danger-text)',
    };
  } else if (isNotConfigured) {
    message = `Database Not Configured — ${
      backendHealth?.database.message ||
      'Set DATABASE_URL in backend/.env to connect to Supabase PostgreSQL.'
    }`;
    showRetry = true;
    bannerStyle = {
      backgroundColor: 'var(--status-warning-bg)',
      borderBottomColor: 'var(--status-warning-border)',
      color: 'var(--status-warning-text)',
    };
  } else if (isUnavailable) {
    message = `Database Unavailable — ${
      backendHealth?.database.message || 'Unable to reach PostgreSQL.'
    }`;
    showRetry = true;
    bannerStyle = {
      backgroundColor: 'var(--status-danger-bg)',
      borderBottomColor: 'var(--status-danger-border)',
      color: 'var(--status-danger-text)',
    };
  } else {
    message =
      'Connected to FastAPI & PostgreSQL — Projects, catalog, integrations, and activity logs persist in the backend. AI analysis and local agent execution remain reserved for later phases.';
    bannerStyle = {
      backgroundColor: 'var(--status-success-bg)',
      borderBottomColor: 'var(--status-success-border)',
      color: 'var(--status-success-text)',
    };
  }

  return (
    <div className="demo-banner" role="status" style={bannerStyle}>
      <div className="demo-banner-content">
        <InfoIcon size={16} style={{ flexShrink: 0 }} />
        <span>{message}</span>
      </div>
      <div className="action-row" style={{ flexShrink: 0 }}>
        {showRetry ? (
          <button
            type="button"
            className="demo-banner-hide-btn"
            style={{ borderColor: 'currentColor', color: 'inherit' }}
            disabled={isRefreshing}
            onClick={() => void refreshAll()}
          >
            {isRefreshing ? 'Retrying…' : 'Retry Connection'}
          </button>
        ) : (
          <button
            type="button"
            className="demo-banner-hide-btn"
            style={{ borderColor: 'currentColor', color: 'inherit' }}
            onClick={() => updateSettings({ showDemoBanners: false })}
          >
            Hide banner
          </button>
        )}
      </div>
    </div>
  );
}
