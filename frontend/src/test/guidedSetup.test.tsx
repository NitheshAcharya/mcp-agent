/// <reference types="vitest/globals" />
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { AppStateContextValue } from '../hooks';
import { GuidedSetupPage } from '../pages/GuidedSetupPage';
import { DEFAULT_APP_SETTINGS } from '../services';
import type {
  GuidedEnvironmentReadiness,
  GuidedInstallResponse,
  GuidedPrepareResponse,
  GuidedStartResponse,
  GuidedStatusResponse,
} from '../types';

const mockNavigate = vi.fn();
const mockSelectProject = vi.fn();
const mockRefreshAll = vi.fn(async () => {});
const mockGetReadiness = vi.fn<() => Promise<GuidedEnvironmentReadiness>>();
const mockStartGuided = vi.fn<(p: { goal: string }) => Promise<GuidedStartResponse>>();
const mockPrepareGuided = vi.fn<(p: { projectId: string; serverId: string }) => Promise<GuidedPrepareResponse>>();
const mockInstallGuided = vi.fn<() => Promise<GuidedInstallResponse>>();
const mockStatusGuided = vi.fn<(jobId: string) => Promise<GuidedStatusResponse>>();

vi.mock('../hooks', () => ({
  useAppState: (): AppStateContextValue => ({
    activeRoute: 'guided',
    settings: { ...DEFAULT_APP_SETTINGS },
    navigate: mockNavigate,
    updateSettings: vi.fn(),
    resetLocalPreferences: vi.fn(),
    backendHealth: {
      status: 'ok',
      service: 'Universal MCP Agent API',
      version: '0.1.0',
      environment: 'development',
      database: { status: 'connected', configured: true, message: 'Connected' },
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
    projects: [],
    activeProjectId: null,
    activeProject: null,
    catalogServers: [],
    projectIntegrations: [],
    mcpServers: [],
    activityLog: [],
    refreshAll: mockRefreshAll,
    refreshActivity: vi.fn(async () => {}),
    selectProject: mockSelectProject,
    createProject: vi.fn(),
    updateProject: vi.fn(),
    deleteProject: vi.fn(),
    toggleMcpServerEnabled: vi.fn(),
  }),
}));

vi.mock('../services', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../services')>();
  return {
    ...actual,
    getGuidedReadiness: () => mockGetReadiness(),
    startGuidedSetup: (p: { goal: string }) => mockStartGuided(p),
    prepareGuidedSetup: (p: { projectId: string; serverId: string }) =>
      mockPrepareGuided(p),
    installGuidedSetup: () => mockInstallGuided(),
    getGuidedInstallStatus: (jobId: string) => mockStatusGuided(jobId),
  };
});

describe('GuidedSetupPage 5-step beginner workflow', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    window.sessionStorage.clear();
    mockGetReadiness.mockResolvedValue({
      aiReady: true,
      aiProvider: 'openai',
      aiModel: 'gpt-4o-mini',
      aiMessage: 'Ready',
      localAgentConnected: true,
      localAgentId: 'agent-1',
      localAgentName: 'My PC',
      defaultTargetClient: 'claude_desktop',
      availableRuntimes: { node: true, npm: true },
      keyringAvailable: true,
      recoveryHints: [],
    });
  });

  afterEach(() => {
    cleanup();
  });

  it('walks a user from natural-language goal through recommendation, review, approval, and ready state', async () => {
    mockStartGuided.mockResolvedValue({
      project: {
        id: 'proj-1',
        name: 'Connect GitHub',
        description: 'Guided',
        projectType: 'general',
        status: 'active',
        naturalLanguagePrompt: 'Connect GitHub',
        developmentGoal: 'Connect GitHub',
        createdAt: '2026-01-01T00:00:00Z',
        updatedAt: '2026-01-01T00:00:00Z',
      },
      plainEnglishUnderstanding: 'You want to connect GitHub and analyze repositories.',
      detectedCapabilities: ['Source code & repositories'],
      analysis: {
        id: 'ana-1',
        project_id: 'proj-1',
        provider: 'openai',
        model_name: 'gpt-4o-mini',
        analysis: {
          project_summary: 'Connect GitHub',
          project_type: 'web_application',
          technologies: ['GitHub'],
          required_capabilities: ['source_code_management'],
          integration_categories: ['development'],
          complexity: 'low',
          missing_information: [],
          assumptions: [],
          analysis_status: 'completed',
        },
        created_at: '2026-01-01T00:00:00Z',
      },
      recommendations: [
        {
          serverId: 'srv-1',
          name: 'github-mcp',
          title: 'GitHub',
          description: 'GitHub integration',
          category: 'Development',
          verified: true,
          score: 95,
          matchLevel: 'strong',
          whyRecommended: 'Matches repository analysis.',
          matchedCapabilities: ['Source code & repositories'],
          missingCapabilities: [],
          installationMethod: 'npm',
          isRecommendedPick: true,
          alreadyInstalled: false,
          alreadyConnected: false,
        },
      ],
      environment: {
        aiReady: true,
        aiProvider: 'openai',
        aiModel: 'gpt-4o-mini',
        aiMessage: 'Ready',
        localAgentConnected: true,
        localAgentId: 'agent-1',
        localAgentName: 'My PC',
        defaultTargetClient: 'claude_desktop',
        availableRuntimes: { node: true, npm: true },
        keyringAvailable: true,
        recoveryHints: [],
      },
      warnings: [],
    });

    mockPrepareGuided.mockResolvedValue({
      projectId: 'proj-1',
      serverId: 'srv-1',
      serverName: 'github-mcp',
      serverTitle: 'GitHub',
      category: 'Development',
      verified: true,
      plan: { id: 'plan-1' } as GuidedPrepareResponse['plan'],
      installationMethod: 'npm',
      targetClient: 'claude_desktop',
      prerequisitesOk: true,
      prerequisites: [
        {
          name: 'Local Companion Agent',
          satisfied: true,
          required: true,
          detail: 'Connected',
        },
      ],
      requiredInputs: [],
      alreadySatisfiedCount: 1,
      permissions: [
        {
          plainSummary: 'Read your repositories safely.',
          riskLevel: 'low',
          technicalName: 'repo_read',
        },
      ],
      securitySummary: 'Keys stay on your computer.',
      readyForApproval: true,
      recoveryHints: [],
    });

    mockInstallGuided.mockResolvedValue({
      job: { id: 'job-1' } as GuidedInstallResponse['job'],
      plan: { id: 'plan-1' } as GuidedInstallResponse['plan'],
      credentialsSaved: [],
      stage: 'installing',
      message: 'Installing...',
    });

    mockStatusGuided.mockResolvedValue({
      job: { id: 'job-1' } as GuidedStatusResponse['job'],
      stage: 'ready',
      progressPercent: 100,
      plainMessage: 'All set! Your integration is connected with 4 available tools.',
      healthStatus: 'connected',
      toolsDiscoveredCount: 4,
      tools: [],
      recoveryHints: [],
      error: null,
    });

    render(<GuidedSetupPage />);

    // Step 1
    const input = screen.getByLabelText('What do you want to connect?');
    fireEvent.change(input, {
      target: { value: 'I want to connect GitHub and analyse repositories using AI.' },
    });
    fireEvent.click(screen.getByRole('button', { name: /Find Integrations/i }));

    // Step 2
    await waitFor(() => {
      expect(screen.getByText(/Step 2: AI recommends suitable integrations/i)).toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole('button', { name: /Select & Continue/i }));

    // Step 3
    await waitFor(() => {
      expect(screen.getByText(/Step 3: Review GitHub/i)).toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole('button', { name: /Continue to Permissions & Setup/i }));

    // Step 4
    await waitFor(() => {
      expect(
        screen.getByText(/Step 4: Review required permissions and configuration/i),
      ).toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole('button', { name: /Review & Approve Installation/i }));

    // Step 5 -> Ready
    await waitFor(() => {
      expect(screen.getByText(/4 Tools Ready/i)).toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole('button', { name: /Use in AI Assistant/i }));
    expect(mockNavigate).toHaveBeenCalledWith('agent');
  });
});
