import type { ReactElement } from 'react';
import { AppShell } from './components/layout';
import { AppStateProvider, useAppState } from './hooks';
import { ActivityPage } from './pages/ActivityPage';
import { AgentWorkspacePage } from './pages/AgentWorkspacePage';
import { DashboardPage } from './pages/DashboardPage';
import { GuidedSetupPage } from './pages/GuidedSetupPage';
import { IntegrationsPage } from './pages/IntegrationsPage';
import { McpDiscoverPage } from './pages/McpDiscoverPage';
import { ProjectWorkspacePage } from './pages/ProjectWorkspacePage';
import { SettingsPage } from './pages/SettingsPage';

function ActivePageView(): ReactElement {
  const { activeRoute } = useAppState();

  switch (activeRoute) {
    case 'dashboard':
      return <DashboardPage />;
    case 'guided':
      return <GuidedSetupPage />;
    case 'workspace':
      return <ProjectWorkspacePage view="workspace" />;
    case 'setup-plans':
      return <ProjectWorkspacePage view="setup-plans" />;
    case 'execution':
      return <ProjectWorkspacePage view="execution" />;
    case 'agent':
      return <AgentWorkspacePage />;
    case 'discover':
      return <McpDiscoverPage />;
    case 'integrations':
      return <IntegrationsPage />;
    case 'activity':
      return <ActivityPage />;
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
