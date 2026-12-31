import { useAppState } from '../../hooks';
import { AlertTriangleIcon, InfoIcon } from '../ui';

type BannerTone = 'info' | 'success' | 'warning' | 'danger';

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

  let tone: BannerTone = 'info';
  let message: string;
  let showRetry = false;

  if (isLoading) {
    message = 'Checking FastAPI backend and PostgreSQL database connection…';
  } else if (!apiReachable) {
    const detail = error?.trim();
    message = detail
      ? /backend unreachable/i.test(detail)
        ? detail
        : `Backend Unreachable — ${detail}`
      : 'Backend Unreachable — Start the FastAPI server to load persisted projects, catalog, and activity.';
    showRetry = true;
    tone = 'danger';
  } else if (isNotConfigured) {
    message = `Database Not Configured — ${
      backendHealth?.database.message ||
      'Set DATABASE_URL in backend/.env to connect to Supabase PostgreSQL.'
    }`;
    showRetry = true;
    tone = 'warning';
  } else if (isUnavailable) {
    message = `Database Unavailable — ${
      backendHealth?.database.message || 'Unable to reach PostgreSQL.'
    }`;
    showRetry = true;
    tone = 'danger';
  } else {
    message =
      'Connected to FastAPI & PostgreSQL — Persistence, AI requirement analysis, MCP Registry discovery, setup planning & approval, and outbound Local Agent execution are active.';
    tone = 'success';
  }

  const BannerIcon = tone === 'warning' || tone === 'danger' ? AlertTriangleIcon : InfoIcon;

  return (
    <div className={`demo-banner is-${tone}`} role="status" data-tone={tone}>
      <div className="demo-banner-content">
        <BannerIcon size={16} />
        <span>{message}</span>
      </div>
      <div className="action-row demo-banner-actions">
        {showRetry ? (
          <button
            type="button"
            className="demo-banner-hide-btn"
            disabled={isRefreshing}
            onClick={() => void refreshAll()}
          >
            {isRefreshing ? 'Retrying…' : 'Retry Connection'}
          </button>
        ) : (
          <button
            type="button"
            className="demo-banner-hide-btn"
            onClick={() => updateSettings({ showDemoBanners: false })}
          >
            Hide banner
          </button>
        )}
      </div>
    </div>
  );
}
