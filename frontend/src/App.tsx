import type { ReactElement } from 'react';
import { AuthScreen } from './components/auth/AuthScreen';
import { AppShell } from './components/layout';
import { AppStateProvider, AuthProvider, useAppState, useAuth } from './hooks';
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

function AuthenticatedApp(): ReactElement {
  const { isLoading, session } = useAuth();

  if (isLoading) {
    return (
      <div className="auth-page">
        <div className="auth-card" style={{ textAlign: 'center' }}>
          <p className="auth-subtitle" style={{ margin: 0 }}>
            Checking authentication session…
          </p>
        </div>
      </div>
    );
  }

  if (!session) {
    return <AuthScreen />;
  }

  return (
    <AppStateProvider>
      <AppShell>
        <ActivePageView />
      </AppShell>
    </AppStateProvider>
  );
}

export default function App(): ReactElement {
  return (
    <AuthProvider>
      <AuthenticatedApp />
    </AuthProvider>
  );
}
