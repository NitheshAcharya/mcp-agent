/// <reference types="vitest/globals" />
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { DemoBanner } from '../components/layout/DemoBanner';
import { deriveAgentState } from '../components/dashboard/dashboardMeta';
import type { AppStateContextValue } from '../hooks';
import { IntegrationsPage } from '../pages/IntegrationsPage';
import { McpDiscoverPage } from '../pages/McpDiscoverPage';
import { SettingsPage } from '../pages/SettingsPage';
import { DEFAULT_APP_SETTINGS, ApiError, getErrorMessage } from '../services';
import type { AgentsStatusResponse } from '../types';

const mockRefreshAll = vi.fn<() => Promise<void>>();
const mockNavigate = vi.fn();
const mockUpdateSettings = vi.fn();
const mockGetAgentsStatus = vi.fn<(signal?: AbortSignal) => Promise<AgentsStatusResponse>>();

let mockAppState: AppStateContextValue;

function createMockAppState(overrides: Partial<AppStateContextValue> = {}): AppStateContextValue {
  return {
    activeRoute: 'dashboard',
    settings: { ...DEFAULT_APP_SETTINGS, showDemoBanners: true },
    navigate: mockNavigate,
    updateSettings: mockUpdateSettings,
    resetLocalPreferences: vi.fn(),
    backendHealth: {
      status: 'ok',
      service: 'Universal MCP Agent API',
      version: '0.1.0',
      environment: 'development',
      database: {
        status: 'connected',
        configured: true,
        message: 'Connected to PostgreSQL.',
      },
    },
    apiReachable: true,
    isLoading: false,
    isRefreshing: false,
    isMutating: false,
    isIntegrationsLoading: false,
    error: null,
    mutationError: null,
    clearError: vi.fn(),
    clearMutationError: vi.fn(),
    refreshAll: mockRefreshAll,
    refreshActivity: vi.fn<() => Promise<void>>().mockResolvedValue(undefined),
    projects: [],
    activeProjectId: null,
    activeProject: null,
    catalogServers: [],
    projectIntegrations: [],
    mcpServers: [],
    activityLog: [],
    selectProject: vi.fn(),
    createProject: vi.fn(),
    updateProject: vi.fn(),
    deleteProject: vi.fn(),
    toggleMcpServerEnabled: vi.fn(),
    ...overrides,
  };
}

const mockDraftControls = {
  selectedServers: [],
  selectedServerIds: [],
  addServer: vi.fn(),
  removeServer: vi.fn(),
  toggleServer: vi.fn(),
  clearSelection: vi.fn(),
};

const mockProjectInsights = {
  agentsStatus: null,
  jobs: [],
  plans: [],
  recommendations: null,
  agentsLoading: false,
  jobsLoading: false,
  plansLoading: false,
  recommendationsLoading: false,
  agentsError: null,
  jobsError: null,
  plansError: null,
  recommendationsError: null,
  isAnyLoading: false,
  refresh: vi.fn<() => Promise<void>>().mockResolvedValue(undefined),
};

vi.mock('../hooks', () => ({
  useAppState: () => mockAppState,
  useProjectInsights: () => mockProjectInsights,
  useSetupPlanDraft: () => mockDraftControls,
}));

vi.mock('../services', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../services')>();
  return {
    ...actual,
    getAgentsStatus: (signal?: AbortSignal) => mockGetAgentsStatus(signal),
  };
});

beforeEach(() => {
  mockRefreshAll.mockReset().mockResolvedValue(undefined);
  mockNavigate.mockReset();
  mockUpdateSettings.mockReset();
  mockGetAgentsStatus.mockReset().mockResolvedValue({
    configured: true,
    connected_count: 0,
    agents: [],
  });
  mockAppState = createMockAppState();
});

afterEach(() => {
  cleanup();
});

describe('DemoBanner', () => {
  it('renders updated Phase 1-7 connected copy without legacy placeholder wording', () => {
    render(<DemoBanner />);

    const banner = screen.getByRole('status');
    expect(banner).toHaveTextContent(/Session-Only Workspace/i);
    expect(banner).toHaveTextContent(/fresh workspace/i);
    expect(banner).toHaveTextContent(/Local Agent authentication/i);
    expect(banner.textContent?.toLowerCase()).not.toContain('reserved for later phases');
    expect(screen.getByRole('button', { name: /Hide banner/i })).toBeInTheDocument();
  });

  it('renders unreachable banner with Retry Connection action when disconnected', () => {
    mockAppState = createMockAppState({
      apiReachable: false,
      backendHealth: null,
      error: null,
    });

    render(<DemoBanner />);

    expect(screen.getByRole('status')).toHaveTextContent(/Backend Unreachable/i);
    const retryButton = screen.getByRole('button', { name: /Retry Connection/i });
    fireEvent.click(retryButton);
    expect(mockRefreshAll).toHaveBeenCalledTimes(1);
  });

  it('renders not_configured warning banner with Retry Connection action', () => {
    mockAppState = createMockAppState({
      apiReachable: true,
      backendHealth: {
        status: 'degraded',
        service: 'Universal MCP Agent API',
        version: '0.1.0',
        environment: 'development',
        database: {
          status: 'not_configured',
          configured: false,
          message: 'Set DATABASE_URL in backend/.env to connect to Supabase PostgreSQL.',
        },
      },
    });

    render(<DemoBanner />);

    expect(screen.getByRole('status')).toHaveTextContent(/Database Not Configured/i);
    const retryButton = screen.getByRole('button', { name: /Retry Connection/i });
    fireEvent.click(retryButton);
    expect(mockRefreshAll).toHaveBeenCalledTimes(1);
  });
});

describe('Page heading hierarchy and key UI elements', () => {
  it('McpDiscoverPage renders an h2 (no h1) and search input with mcp-search-input class', () => {
    const { container } = render(<McpDiscoverPage />);

    expect(container.querySelectorAll('h1')).toHaveLength(0);
    expect(screen.getByRole('heading', { level: 2, name: /MCP Discover/i })).toBeInTheDocument();

    const searchInput = container.querySelector('input.mcp-search-input');
    expect(searchInput).not.toBeNull();
    expect(searchInput).toHaveAttribute('type', 'search');
  });

  it('IntegrationsPage renders an h2 (no h1) and the Local Agent Status section', async () => {
    const { container } = render(<IntegrationsPage />);

    expect(container.querySelectorAll('h1')).toHaveLength(0);
    expect(screen.getByRole('heading', { level: 2, name: /^Integrations$/i })).toBeInTheDocument();
    expect(
      screen.getByRole('heading', { level: 2, name: /Local Agent Status/i }),
    ).toBeInTheDocument();

    await waitFor(() => {
      expect(mockGetAgentsStatus).toHaveBeenCalledTimes(1);
      expect(screen.getByText(/Disconnected/i)).toBeInTheDocument();
    });
  });

  it('SettingsPage renders an h2 (no h1) and Backend & Database Status card', () => {
    const { container } = render(<SettingsPage />);

    expect(container.querySelectorAll('h1')).toHaveLength(0);
    expect(screen.getByRole('heading', { level: 2, name: /^Settings$/i })).toBeInTheDocument();
    expect(
      screen.getByRole('heading', { name: /Backend & Database Status/i }),
    ).toBeInTheDocument();
  });

  it('deriveAgentState distinguishes not_configured, configured offline, auth_failed, and connected', () => {
    expect(
      deriveAgentState(
        { configured: false, connected_count: 0, auth_status: 'not_configured', agents: [] },
        false,
        null,
      ).kind,
    ).toBe('not_configured');

    expect(
      deriveAgentState(
        { configured: true, connected_count: 0, auth_status: 'configured', agents: [] },
        false,
        null,
      ).kind,
    ).toBe('offline');

    expect(
      deriveAgentState(
        {
          configured: true,
          connected_count: 0,
          auth_status: 'auth_failed',
          auth_error: 'Token mismatch',
          agents: [],
        },
        false,
        null,
      ),
    ).toMatchObject({ kind: 'auth_failed', label: 'Auth failed', detail: 'Token mismatch' });

    expect(
      deriveAgentState(
        { configured: true, connected_count: 1, auth_status: 'connected', agents: [] },
        false,
        null,
      ).kind,
    ).toBe('online');
  });

  it('getErrorMessage formats backend 422 validation_error details cleanly', () => {
    const err = new ApiError(
      'Request validation failed.',
      422,
      'validation_error',
      [{ loc: ['body', 'prompt'], msg: 'String should have at least 1 character', type: 'string_too_short' }],
    );
    expect(getErrorMessage(err)).toBe(
      'Request validation failed. (prompt: String should have at least 1 character)',
    );
  });
});
