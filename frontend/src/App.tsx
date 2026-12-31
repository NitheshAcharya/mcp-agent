import type { ReactElement } from 'react';
import { AppShell } from './components/layout';
import { AppStateProvider, useAppState } from './hooks';
import { DashboardPage } from './pages/DashboardPage';
import { IntegrationsPage } from './pages/IntegrationsPage';
import { McpDiscoverPage } from './pages/McpDiscoverPage';
import { ProjectWorkspacePage } from './pages/ProjectWorkspacePage';
import { SettingsPage } from './pages/SettingsPage';

function ActivePageView(): ReactElement {
  const { activeRoute } = useAppState();

  switch (activeRoute) {
    case 'dashboard':
      return <DashboardPage />;
    case 'workspace':
      return <ProjectWorkspacePage />;
    case 'discover':
      return <McpDiscoverPage />;
    case 'integrations':
      return <IntegrationsPage />;
    case 'settings':
      return <SettingsPage />;
  }
}

export default function App(): ReactElement {
  return (
    <AppStateProvider>
      <AppShell>
        <ActivePageView />
      </AppShell>
    </AppStateProvider>
  );
}
