/// <reference types="vitest/globals" />
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ROUTE_META, NAV_GROUPS } from '../components/layout/routeMeta';
import { NewProjectModal } from '../components/workspace/NewProjectModal';
import { RequirementAnalysisPanel } from '../components/workspace/RequirementAnalysisPanel';
import type { AppStateContextValue, ProjectInsights } from '../hooks';
import { ActivityPage } from '../pages/ActivityPage';
import { SettingsPage } from '../pages/SettingsPage';
import {
  ApiError,
  DEFAULT_APP_SETTINGS,
  getErrorMessage,
} from '../services';
import type {
  AiModelsResponse,
  AiProvidersResponse,
  AnalyzeProjectPayload,
  ExecutionJob,
  Project,
  ProjectAnalysisRecord,
  ProviderInfo,
  ProviderModel,
} from '../types';

const mockNavigate = vi.fn();
const mockRefreshAll = vi.fn<() => Promise<void>>();
const mockSelectProject = vi.fn();
const mockCreateProject = vi.fn<AppStateContextValue['createProject']>();
const mockInsightsRefresh = vi.fn<() => Promise<void>>();
const mockAnalyzeProject =
  vi.fn<(projectId: string, payload: AnalyzeProjectPayload) => Promise<ProjectAnalysisRecord>>();
const mockDiscoverMcpServers =
  vi.fn<(projectId: string) => Promise<unknown>>();
const mockGetAiProviders =
  vi.fn<(signal?: AbortSignal) => Promise<AiProvidersResponse>>();
const mockGetAiModels =
  vi.fn<(provider: string, signal?: AbortSignal) => Promise<AiModelsResponse>>();
const mockListProjectAnalyses =
  vi.fn<(...args: unknown[]) => Promise<ProjectAnalysisRecord[]>>();
const mockGetAiHealth = vi.fn();

vi.mock('../services', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../services')>();
  return {
    ...actual,
    analyzeProject: (projectId: string, payload: AnalyzeProjectPayload) =>
      mockAnalyzeProject(projectId, payload),
    discoverMcpServers: (projectId: string) => mockDiscoverMcpServers(projectId),
    getAiProviders: (signal?: AbortSignal) => mockGetAiProviders(signal),
    getAiModels: (provider: string, signal?: AbortSignal) =>
      mockGetAiModels(provider, signal),
    getAiHealth: (options?: unknown) => mockGetAiHealth(options),
    listProjectAnalyses: (...args: unknown[]) => mockListProjectAnalyses(...args),
  };
});

let mockAppState: AppStateContextValue;
let mockInsights: ProjectInsights;

vi.mock('../hooks', () => ({
  useAppState: () => mockAppState,
  useProjectInsights: () => mockInsights,
}));

const projectOne: Project = {
  id: '11111111-1111-4111-8111-111111111111',
  name: 'Alpha Project',
  description: 'First project',
  projectType: 'automation',
  naturalLanguagePrompt: 'Build alpha',
  developmentGoal: 'Build alpha',
  status: 'active',
  createdAt: '2026-01-01T00:00:00Z',
  updatedAt: '2026-01-02T00:00:00Z',
};

const projectTwo: Project = {
  ...projectOne,
  id: '22222222-2222-4222-8222-222222222222',
  name: 'Beta Project',
  description: 'Second project',
};

const sampleJob: ExecutionJob = {
  id: 'job-1',
  project_id: projectOne.id,
  setup_plan_id: null,
  server_id: null,
  agent_id: null,
  job_type: 'mcp_setup',
  status: 'completed',
  approval_status: 'approved',
  current_step: 'Verify GitHub installation',
  progress_pct: 100,
  logs: [],
  result: {},
  error_message: '',
  started_at: '2026-01-03T10:00:00Z',
  completed_at: '2026-01-03T10:01:00Z',
  created_at: '2026-01-03T09:59:00Z',
  updated_at: '2026-01-03T10:01:00Z',
};

function createMockAppState(
  overrides: Partial<AppStateContextValue> = {},
): AppStateContextValue {
  return {
    activeRoute: 'activity',
    settings: { ...DEFAULT_APP_SETTINGS },
    navigate: mockNavigate,
    updateSettings: vi.fn(),
    resetLocalPreferences: vi.fn(),
    backendHealth: {
      status: 'ok',
      service: 'Universal MCP Agent API',
      version: '0.1.0',
      environment: 'development',
      database: { status: 'connected', configured: true, message: 'Connected.' },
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
    projects: [projectOne, projectTwo],
    activeProjectId: projectOne.id,
    activeProject: projectOne,
    catalogServers: [],
    projectIntegrations: [],
    mcpServers: [],
    activityLog: [
      {
        id: 'event-1',
        projectId: projectOne.id,
        type: 'project_created',
        title: 'Created project Alpha Project',
        detail: 'Project persisted to PostgreSQL.',
        metadata: {},
        timestamp: '2026-01-02T10:00:00Z',
      },
    ],
    selectProject: mockSelectProject,
    createProject: mockCreateProject,
    updateProject: vi.fn(),
    deleteProject: vi.fn(),
    toggleMcpServerEnabled: vi.fn(),
    ...overrides,
  };
}

function createMockInsights(
  overrides: Partial<ProjectInsights> = {},
): ProjectInsights {
  return {
    agentsStatus: null,
    jobs: [sampleJob],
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
    refresh: mockInsightsRefresh,
    ...overrides,
  };
}

beforeEach(() => {
  mockNavigate.mockReset();
  mockRefreshAll.mockReset().mockResolvedValue(undefined);
  mockSelectProject.mockReset();
  mockCreateProject.mockReset();
  mockInsightsRefresh.mockReset().mockResolvedValue(undefined);
  mockAnalyzeProject.mockReset();
  mockDiscoverMcpServers.mockReset();
  mockGetAiProviders.mockReset();
  mockGetAiModels.mockReset();
  mockListProjectAnalyses.mockReset();

  mockAppState = createMockAppState();
  mockInsights = createMockInsights();
});

afterEach(() => {
  cleanup();
});

describe('ActivityPage', () => {
  it('renders filters, project selector, jobs, and workspace events', () => {
    render(<ActivityPage />);

    expect(
      screen.getByRole('heading', { level: 2, name: /Activity History/i }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole('button', { name: /All \(2\)/i }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole('button', { name: /Setup & Execution Jobs \(1\)/i }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole('button', { name: /Workspace Events \(1\)/i }),
    ).toBeInTheDocument();
    expect(screen.getByText('Verify GitHub installation')).toBeInTheDocument();
    expect(screen.getByText('Created project Alpha Project')).toBeInTheDocument();

    const projectSelect = screen.getByLabelText(
      /Select project to filter activity/i,
    );
    fireEvent.change(projectSelect, { target: { value: projectTwo.id } });
    expect(mockSelectProject).toHaveBeenCalledWith(projectTwo.id);
  });

  it('filters between setup jobs and workspace events', () => {
    render(<ActivityPage />);

    fireEvent.click(
      screen.getByRole('button', { name: /Setup & Execution Jobs/i }),
    );
    expect(screen.getByText('Verify GitHub installation')).toBeInTheDocument();
    expect(
      screen.queryByText('Created project Alpha Project'),
    ).not.toBeInTheDocument();

    fireEvent.click(
      screen.getByRole('button', { name: /Workspace Events/i }),
    );
    expect(screen.getByText('Created project Alpha Project')).toBeInTheDocument();
    expect(
      screen.queryByText('Verify GitHub installation'),
    ).not.toBeInTheDocument();
  });

  it('refreshes workspace activity and project insights', () => {
    render(<ActivityPage />);
    fireEvent.click(screen.getByRole('button', { name: /^Refresh$/i }));

    expect(mockRefreshAll).toHaveBeenCalledTimes(1);
    expect(mockInsightsRefresh).toHaveBeenCalledTimes(1);
  });

  it('shows loading state while initial data loads', () => {
    mockAppState = createMockAppState({ isLoading: true });
    render(<ActivityPage />);

    expect(screen.getByText(/Loading activity/i)).toBeInTheDocument();
  });

  it('shows backend error state with retry action', () => {
    mockAppState = createMockAppState({
      apiReachable: false,
      backendHealth: null,
      error: 'Unable to reach backend API.',
    });
    render(<ActivityPage />);

    expect(screen.getByText(/Backend API unreachable/i)).toBeInTheDocument();
    expect(screen.getByText('Unable to reach backend API.')).toBeInTheDocument();
    fireEvent.click(
      screen.getByRole('button', { name: /Retry Connection/i }),
    );
    expect(mockRefreshAll).toHaveBeenCalledTimes(1);
  });

  it('shows empty job and event states and job errors', () => {
    mockAppState = createMockAppState({ activityLog: [] });
    mockInsights = createMockInsights({
      jobs: [],
      jobsError: 'Unable to load execution jobs.',
    });
    render(<ActivityPage />);

    expect(
      screen.getByText('Unable to Load Setup & Execution Jobs'),
    ).toBeInTheDocument();
    expect(screen.getByText('Unable to load execution jobs.')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Workspace Events \(0\)/i }));
    expect(screen.getByText(/No activity recorded yet/i)).toBeInTheDocument();
  });
});

describe('Activity route registration', () => {
  it('registers the activity route in route metadata and navigation', () => {
    expect(ROUTE_META.activity.hash).toBe('#/activity');
    expect(ROUTE_META.activity.label).toBe('Activity');
    expect(
      NAV_GROUPS.some((group) => group.routes.includes('activity')),
    ).toBe(true);
  });
});

const readyOllamaProvider: ProviderInfo = {
  provider: 'ollama',
  display_name: 'Ollama (Local)',
  provider_type: 'local',
  configured: true,
  available: true,
  status: 'ready',
  default_model: 'qwen2.5-coder:7b',
  message: 'Ollama is ready.',
  models_count: 1,
};

describe('RequirementAnalysisPanel validation', () => {
  beforeEach(() => {
    mockGetAiProviders.mockResolvedValue({
      default_provider: 'ollama',
      providers: [readyOllamaProvider],
    });
    mockGetAiModels.mockResolvedValue({
      provider: 'ollama',
      models: [
        {
          id: 'qwen2.5-coder:7b',
          name: 'qwen2.5-coder:7b',
          provider: 'ollama',
          installed: true,
          description: 'Local model',
        },
      ],
    });
    mockListProjectAnalyses.mockResolvedValue([]);
    mockAnalyzeProject.mockResolvedValue({
      id: 'analysis-1',
      project_id: projectOne.id,
      provider: 'ollama',
      model_name: 'qwen2.5-coder:7b',
      analysis: {
        project_summary: 'Summary',
        project_type: 'automation',
        technologies: [],
        required_capabilities: [],
        integration_categories: [],
        complexity: 'low',
        missing_information: [],
        assumptions: [],
        analysis_status: 'completed',
      },
      created_at: '2026-01-03T10:00:00Z',
    });
  });

  async function waitForAnalyzeButton(): Promise<HTMLButtonElement> {
    const button = screen.getByRole('button', {
      name: /Analyze Requirements/i,
    }) as HTMLButtonElement;
    await waitFor(() => expect(button).not.toBeDisabled());
    return button;
  }

  it('rejects prompts over 4000 characters without calling the API', async () => {
    render(
      <RequirementAnalysisPanel
        projectId={projectOne.id}
        defaultPrompt={'a'.repeat(4001)}
      />,
    );
    const button = await waitForAnalyzeButton();
    fireEvent.click(button);

    expect(await screen.findByText(/Maximum allowed is 4000 characters/i)).toBeInTheDocument();
    expect(mockAnalyzeProject).not.toHaveBeenCalled();
  });

  it('rejects invalid project ids before calling the API', async () => {
    render(
      <RequirementAnalysisPanel projectId="not-a-uuid" defaultPrompt="Build a tool" />,
    );
    const button = await waitForAnalyzeButton();
    fireEvent.click(button);

    expect(
      await screen.findByText(/Select or create a valid project workspace/i),
    ).toBeInTheDocument();
    expect(mockAnalyzeProject).not.toHaveBeenCalled();
  });

  it('rejects empty prompt submissions', async () => {
    const { container } = render(
      <RequirementAnalysisPanel projectId={projectOne.id} defaultPrompt="" />,
    );
    await waitFor(() => expect(mockGetAiProviders).toHaveBeenCalled());
    await waitFor(() => expect(mockGetAiModels).toHaveBeenCalled());

    const form = container.querySelector('form');
    expect(form).not.toBeNull();
    fireEvent.submit(form!);

    expect(
      await screen.findByText(/Please enter a development goal or requirement/i),
    ).toBeInTheDocument();
    expect(mockAnalyzeProject).not.toHaveBeenCalled();
  });

  it('surfaces backend validation details through getErrorMessage', async () => {
    mockAnalyzeProject.mockRejectedValueOnce(
      new ApiError('Request validation failed.', 422, 'validation_error', [
        {
          loc: ['body', 'prompt'],
          msg: 'String should have at most 4000 characters',
          type: 'string_too_long',
        },
      ]),
    );
    render(
      <RequirementAnalysisPanel
        projectId={projectOne.id}
        defaultPrompt="Build a GitHub automation"
      />,
    );
    const button = await waitForAnalyzeButton();
    fireEvent.click(button);

    expect(
      await screen.findByText(
        /Request validation failed\. \(prompt: String should have at most 4000 characters\)/i,
      ),
    ).toBeInTheDocument();
  });
});

describe('SettingsPage cloud provider model loading', () => {
  it('loads models for Groq and Gemini and shows provider status', async () => {
    const groqModels: ProviderModel[] = [
      {
        id: 'llama-3.3-70b-versatile',
        name: 'llama-3.3-70b-versatile',
        provider: 'groq',
        installed: true,
        description: 'Groq model',
      },
    ];
    const geminiModels: ProviderModel[] = [
      {
        id: 'gemini-2.5-flash',
        name: 'gemini-2.5-flash',
        provider: 'gemini',
        installed: true,
        description: 'Gemini model',
      },
    ];
    mockGetAiProviders.mockResolvedValue({
      default_provider: 'ollama',
      providers: [
        readyOllamaProvider,
        {
          provider: 'groq',
          display_name: 'Groq',
          provider_type: 'cloud',
          configured: true,
          available: true,
          status: 'ready',
          default_model: 'llama-3.3-70b-versatile',
          message: 'Groq API key configured.',
          models_count: 1,
        },
        {
          provider: 'gemini',
          display_name: 'Google Gemini',
          provider_type: 'cloud',
          configured: false,
          available: false,
          status: 'not_configured',
          default_model: 'gemini-2.5-flash',
          message: 'Gemini API key is not configured.',
          models_count: 1,
        },
        {
          provider: 'openai',
          display_name: 'OpenAI',
          provider_type: 'cloud',
          configured: false,
          available: false,
          status: 'not_configured',
          default_model: 'gpt-4o-mini',
          message: 'OpenAI API key is not configured.',
          models_count: 4,
        },
      ],
    });
    mockGetAiModels.mockImplementation(async (provider: string) => {
      if (provider === 'groq') {
        return { provider, models: groqModels };
      }
      if (provider === 'gemini') {
        return { provider, models: geminiModels };
      }
      if (provider === 'openai') {
        return { provider, models: [] };
      }
      return { provider, models: [] };
    });

    render(<SettingsPage />);

    await waitFor(() => {
      expect(mockGetAiModels).toHaveBeenCalledWith('groq', expect.anything());
      expect(mockGetAiModels).toHaveBeenCalledWith('gemini', expect.anything());
    });

    const cloudSelect = await screen.findByLabelText('Cloud Model');
    await waitFor(() => {
      expect(
        within(cloudSelect).getByRole('option', {
          name: 'llama-3.3-70b-versatile (Groq)',
        }),
      ).toBeInTheDocument();
      expect(
        within(cloudSelect).getByRole('option', {
          name: 'gemini-2.5-flash (Gemini)',
        }),
      ).toBeInTheDocument();
    });
    expect(
      screen.getByText(/Groq: Groq API key configured\./i),
    ).toBeInTheDocument();
  });

  it('skips fetching Ollama models when Ollama provider is unavailable', async () => {
    mockGetAiProviders.mockResolvedValue({
      default_provider: 'groq',
      providers: [
        {
          ...readyOllamaProvider,
          available: false,
          status: 'unavailable',
          message: 'Local Ollama runtime is not reachable.',
        },
        {
          provider: 'groq',
          display_name: 'Groq',
          provider_type: 'cloud',
          configured: true,
          available: true,
          status: 'ready',
          default_model: 'llama-3.3-70b-versatile',
          message: 'Groq API key configured.',
          models_count: 1,
        },
      ],
    });
    mockGetAiModels.mockResolvedValue({ provider: 'groq', models: [] });

    render(<SettingsPage />);

    await waitFor(() => {
      expect(mockGetAiModels).toHaveBeenCalledWith('groq', expect.anything());
    });
    expect(mockGetAiModels).not.toHaveBeenCalledWith('ollama', expect.anything());
  });

  it('tests AI connection from SettingsPage and shows actionable fix when not configured', async () => {
    mockGetAiProviders.mockResolvedValue({
      default_provider: 'gemini',
      providers: [
        {
          provider: 'gemini',
          display_name: 'Google Gemini',
          provider_type: 'cloud',
          configured: false,
          available: false,
          status: 'not_configured',
          default_model: 'gemini-2.5-flash',
          message: 'Gemini is not configured. Add GEMINI_API_KEY to the backend environment.',
          models_count: 3,
        },
      ],
    });
    mockGetAiModels.mockResolvedValue({ provider: 'gemini', models: [] });
    mockGetAiHealth.mockResolvedValue({
      status: 'degraded',
      default_provider: 'gemini',
      providers: [
        {
          provider: 'gemini',
          display_name: 'Google Gemini',
          provider_type: 'cloud',
          configured: false,
          available: false,
          status: 'not_configured',
          default_model: 'gemini-2.5-flash',
          message: 'Gemini is not configured. Add GEMINI_API_KEY to the backend environment.',
          models_count: 3,
        },
      ],
    });

    render(<SettingsPage />);

    const testButton = await screen.findByRole('button', {
      name: /Test AI connection/i,
    });
    fireEvent.click(testButton);

    await waitFor(() => {
      expect(mockGetAiHealth).toHaveBeenCalledWith({
        probe: true,
        provider: 'gemini',
      });
    });
    const statusEl = await screen.findByRole('status');
    expect(
      within(statusEl).getByText(/Add GEMINI_API_KEY to the backend environment/i),
    ).toBeInTheDocument();
  });
});

describe('getErrorMessage', () => {
  it('formats backend 422 validation_error details cleanly', () => {
    const err = new ApiError('Request validation failed.', 422, 'validation_error', [
      {
        loc: ['body', 'prompt'],
        msg: 'String should have at least 1 character',
        type: 'string_too_short',
      },
    ]);
    expect(getErrorMessage(err)).toBe(
      'Request validation failed. (prompt: String should have at least 1 character)',
    );
  });
});

function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason?: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

describe('NewProjectModal creation flow', () => {
  const createdProject: Project = {
    id: projectOne.id,
    name: 'Release Auditor',
    description: 'Audit release notes',
    projectType: 'automation',
    naturalLanguagePrompt: 'Audit release notes',
    developmentGoal: 'Audit release notes',
    status: 'active',
    createdAt: '2026-01-03T10:00:00Z',
    updatedAt: '2026-01-03T10:00:00Z',
  };

  it('creates a project, shows loading phases, analyzes, discovers, and opens workspace', async () => {
    const createDeferred = deferred<Project>();
    const analyzeDeferred = deferred<ProjectAnalysisRecord>();
    const discoverDeferred = deferred<unknown>();
    mockCreateProject.mockReturnValue(createDeferred.promise);
    mockAnalyzeProject.mockReturnValue(analyzeDeferred.promise);
    mockDiscoverMcpServers.mockReturnValue(discoverDeferred.promise);
    const onClose = vi.fn();

    render(<NewProjectModal open onClose={onClose} />);
    fireEvent.change(screen.getByLabelText(/Project Name/i), {
      target: { value: 'Release Auditor' },
    });
    fireEvent.change(screen.getByLabelText(/Description/i), {
      target: { value: 'Audit release notes' },
    });

    const form = screen.getByLabelText(/Project Name/i).closest('form')!;
    fireEvent.submit(form);
    fireEvent.submit(form); // duplicate submit should be ignored

    expect(mockCreateProject).toHaveBeenCalledTimes(1);
    expect(mockCreateProject).toHaveBeenCalledWith({
      name: 'Release Auditor',
      projectType: 'general',
      description: 'Audit release notes',
      naturalLanguagePrompt: 'Audit release notes',
      developmentGoal: 'Audit release notes',
      openWorkspace: false,
    });
    expect(screen.getByText(/Creating project in PostgreSQL/i)).toBeInTheDocument();
    expect(
      screen.getByRole('button', { name: /Creating & Analyzing/i }),
    ).toBeDisabled();

    createDeferred.resolve(createdProject);
    await waitFor(() =>
      expect(screen.getByText(/Running AI requirement analysis/i)).toBeInTheDocument(),
    );
    expect(mockAnalyzeProject).toHaveBeenCalledWith(createdProject.id, {
      prompt: 'Audit release notes',
    });

    analyzeDeferred.resolve({
      id: 'analysis-1',
      project_id: createdProject.id,
      provider: 'ollama',
      model_name: 'qwen2.5-coder:7b',
      analysis: {
        project_summary: 'Summary',
        project_type: 'automation',
        technologies: [],
        required_capabilities: [],
        integration_categories: [],
        complexity: 'low',
        missing_information: [],
        assumptions: [],
        analysis_status: 'completed',
      },
      created_at: '2026-01-03T10:00:00Z',
    });
    await waitFor(() =>
      expect(screen.getByText(/Discovering compatible MCP servers/i)).toBeInTheDocument(),
    );
    expect(mockDiscoverMcpServers).toHaveBeenCalledWith(createdProject.id);

    discoverDeferred.resolve({});
    await waitFor(() => expect(onClose).toHaveBeenCalledTimes(1));
    expect(mockNavigate).toHaveBeenCalledWith('workspace');
    expect(mockRefreshAll).toHaveBeenCalled();
  });

  it('uses a generated prompt when initial prompt and description are empty', async () => {
    mockCreateProject.mockResolvedValue({
      ...createdProject,
      id: projectTwo.id,
      name: 'Quick Tool',
    });
    mockAnalyzeProject.mockResolvedValue({} as ProjectAnalysisRecord);
    mockDiscoverMcpServers.mockResolvedValue({});
    const onClose = vi.fn();

    render(<NewProjectModal open onClose={onClose} />);
    fireEvent.change(screen.getByLabelText(/Project Name/i), {
      target: { value: 'Quick Tool' },
    });
    fireEvent.change(screen.getByLabelText(/Project Type/i), {
      target: { value: 'automation' },
    });
    fireEvent.click(
      screen.getByRole('button', { name: /Create & Analyze MCP/i }),
    );

    await waitFor(() => expect(mockCreateProject).toHaveBeenCalledTimes(1));
    expect(mockCreateProject).toHaveBeenCalledWith(
      expect.objectContaining({
        naturalLanguagePrompt: 'Build a project named Quick Tool (Automation).',
        developmentGoal: 'Build a project named Quick Tool (Automation).',
      }),
    );
    await waitFor(() => expect(mockAnalyzeProject).toHaveBeenCalledWith(
      projectTwo.id,
      { prompt: 'Build a project named Quick Tool (Automation).' },
    ));
  });

  it('keeps the created project when analysis fails and shows a clear error', async () => {
    mockCreateProject.mockResolvedValue(createdProject);
    mockAnalyzeProject.mockRejectedValue(new Error('AI provider unavailable'));
    const onClose = vi.fn();

    render(<NewProjectModal open onClose={onClose} />);
    fireEvent.change(screen.getByLabelText(/Project Name/i), {
      target: { value: 'Release Auditor' },
    });
    fireEvent.change(screen.getByLabelText(/Initial Prompt/i), {
      target: { value: 'Audit release notes' },
    });
    fireEvent.click(
      screen.getByRole('button', { name: /Create & Analyze MCP/i }),
    );

    await waitFor(() =>
      expect(
        screen.getByText(/Project “Release Auditor” was created and saved/i),
      ).toBeInTheDocument(),
    );
    expect(screen.getByText(/AI provider unavailable/i)).toBeInTheDocument();
    expect(
      screen.getByText(/MCP discovery was skipped because requirement analysis/i),
    ).toBeInTheDocument();
    expect(mockDiscoverMcpServers).not.toHaveBeenCalled();
    expect(mockCreateProject).toHaveBeenCalledTimes(1);
    expect(onClose).not.toHaveBeenCalled();
    expect(
      screen.getByRole('button', { name: /Open Workspace/i }),
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Open Workspace/i }));
    expect(onClose).toHaveBeenCalledTimes(1);
    expect(mockNavigate).toHaveBeenCalledWith('workspace');
  });

  it('keeps the created project when discovery fails and shows a clear error', async () => {
    mockCreateProject.mockResolvedValue(createdProject);
    mockAnalyzeProject.mockResolvedValue({} as ProjectAnalysisRecord);
    mockDiscoverMcpServers.mockRejectedValue(new Error('MCP registry timed out'));
    const onClose = vi.fn();

    render(<NewProjectModal open onClose={onClose} />);
    fireEvent.change(screen.getByLabelText(/Project Name/i), {
      target: { value: 'Release Auditor' },
    });
    fireEvent.change(screen.getByLabelText(/Initial Prompt/i), {
      target: { value: 'Audit release notes' },
    });
    fireEvent.click(
      screen.getByRole('button', { name: /Create & Analyze MCP/i }),
    );

    await waitFor(() =>
      expect(screen.getByText(/MCP registry timed out/i)).toBeInTheDocument(),
    );
    expect(
      screen.getByText(/Project “Release Auditor” was created and saved/i),
    ).toBeInTheDocument();
    expect(mockDiscoverMcpServers).toHaveBeenCalledTimes(1);
    expect(onClose).not.toHaveBeenCalled();
  });

  it('shows creation errors and allows retry when project creation fails', async () => {
    mockCreateProject.mockRejectedValueOnce(new Error('Name already exists'));
    render(<NewProjectModal open onClose={vi.fn()} />);
    fireEvent.change(screen.getByLabelText(/Project Name/i), {
      target: { value: 'Release Auditor' },
    });
    fireEvent.click(
      screen.getByRole('button', { name: /Create & Analyze MCP/i }),
    );

    expect(await screen.findByText('Name already exists')).toBeInTheDocument();
    expect(
      screen.getByRole('button', { name: /Create & Analyze MCP/i }),
    ).not.toBeDisabled();
    expect(mockAnalyzeProject).not.toHaveBeenCalled();
    expect(mockDiscoverMcpServers).not.toHaveBeenCalled();
  });
});
