/// <reference types="vitest/globals" />
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { AppStateContextValue } from '../hooks';
import { AgentWorkspacePage } from '../pages/AgentWorkspacePage';
import { DEFAULT_APP_SETTINGS } from '../services';
import type {
  AiModelsResponse,
  AiProvidersResponse,
  CreateAgentTaskPayload,
  AgentTaskDecisionPayload,
  Project,
  TaskRun,
} from '../types';

const mockNavigate = vi.fn();
const mockGetAiProviders = vi.fn<(signal?: AbortSignal) => Promise<AiProvidersResponse>>();
const mockGetAiModels = vi.fn<(provider: string, signal?: AbortSignal) => Promise<AiModelsResponse>>();
const mockListProjectAgentTasks = vi.fn<(projectId: string, limit?: number, signal?: AbortSignal) => Promise<TaskRun[]>>();
const mockCreateAgentTask = vi.fn<(projectId: string, payload: CreateAgentTaskPayload) => Promise<TaskRun>>();
const mockApproveAgentTask = vi.fn<(runId: string, payload?: AgentTaskDecisionPayload) => Promise<TaskRun>>();
const mockRejectAgentTask = vi.fn<(runId: string, payload?: AgentTaskDecisionPayload) => Promise<TaskRun>>();
const mockExecuteAgentTask = vi.fn<(runId: string) => Promise<TaskRun>>();
const mockCancelAgentTask = vi.fn<(runId: string) => Promise<TaskRun>>();
const mockRetryAgentTask = vi.fn<(runId: string) => Promise<TaskRun>>();

const sampleProject: Project = {
  id: 'proj-1',
  name: 'Phase 9 Demo',
  description: 'AI orchestration project',
  projectType: 'web_app',
  naturalLanguagePrompt: 'Manage GitHub issues',
  developmentGoal: 'Automate issue triage',
  status: 'active',
  createdAt: '2026-01-01T00:00:00Z',
  updatedAt: '2026-01-01T00:00:00Z',
};

let mockAppState: AppStateContextValue;

function createMockAppState(overrides: Partial<AppStateContextValue> = {}): AppStateContextValue {
  return {
    activeRoute: 'agent',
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
    refreshAll: vi.fn<() => Promise<void>>().mockResolvedValue(undefined),
    refreshActivity: vi.fn<() => Promise<void>>().mockResolvedValue(undefined),
    projects: [sampleProject],
    activeProjectId: sampleProject.id,
    activeProject: sampleProject,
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

vi.mock('../hooks', () => ({
  useAppState: () => mockAppState,
}));

vi.mock('../services', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../services')>();
  return {
    ...actual,
    getAiProviders: (signal?: AbortSignal) => mockGetAiProviders(signal),
    getAiModels: (provider: string, signal?: AbortSignal) => mockGetAiModels(provider, signal),
    listProjectAgentTasks: (projectId: string, limit?: number, signal?: AbortSignal) =>
      mockListProjectAgentTasks(projectId, limit, signal),
    createAgentTask: (projectId: string, payload: CreateAgentTaskPayload) =>
      mockCreateAgentTask(projectId, payload),
    approveAgentTask: (runId: string, payload?: AgentTaskDecisionPayload) =>
      mockApproveAgentTask(runId, payload),
    rejectAgentTask: (runId: string, payload?: AgentTaskDecisionPayload) =>
      mockRejectAgentTask(runId, payload),
    executeAgentTask: (runId: string) => mockExecuteAgentTask(runId),
    cancelAgentTask: (runId: string) => mockCancelAgentTask(runId),
    retryAgentTask: (runId: string) => mockRetryAgentTask(runId),
  };
});

function makeTaskRun(overrides: Partial<TaskRun> = {}): TaskRun {
  return {
    id: 'run-1',
    project_id: 'proj-1',
    user_task: 'Create a GitHub issue for login bug',
    status: 'awaiting_approval',
    provider: 'openai',
    model_name: 'gpt-4o',
    plan_summary: 'Create a new issue in octocat/hello-world.',
    execution_plan: {
      plan_summary: 'Create a new issue in octocat/hello-world.',
      required_capabilities: ['issue_tracking'],
      missing_capabilities: [],
    },
    approval_status: 'pending',
    approval_notes: '',
    approved_at: null,
    rejected_at: null,
    current_step_index: 0,
    final_summary: '',
    error_message: '',
    started_at: null,
    completed_at: null,
    created_at: '2026-01-01T00:00:00Z',
    updated_at: '2026-01-01T00:00:00Z',
    steps: [
      {
        id: 'step-1',
        run_id: 'run-1',
        step_index: 1,
        title: 'Create GitHub issue',
        step_type: 'tool_call',
        server_id: 'srv-1',
        tool_name: 'create_issue',
        arguments: { repo: 'octocat/hello-world', title: 'Login bug' },
        depends_on: [],
        operation_category: 'data_modification',
        requires_approval: true,
        approval_status: 'pending',
        selection_reason: 'Matches issue creation request',
        expected_effect: 'Opens a new issue',
        status: 'awaiting_approval',
        output_data: null,
        raw_text_output: null,
        error_message: null,
        started_at: null,
        completed_at: null,
      },
    ],
    ...overrides,
  };
}

beforeEach(() => {
  mockAppState = createMockAppState();
  mockNavigate.mockReset();
  mockGetAiProviders.mockReset().mockResolvedValue({
    default_provider: 'openai',
    providers: [
      {
        provider: 'openai',
        display_name: 'OpenAI',
        provider_type: 'cloud',
        configured: true,
        available: true,
        status: 'ready',
        default_model: 'gpt-4o',
        message: 'Ready',
        models_count: 1,
      },
    ],
  });
  mockGetAiModels.mockReset().mockResolvedValue({
    provider: 'openai',
    models: [{ id: 'gpt-4o', name: 'GPT-4o', provider: 'openai', installed: true, description: '' }],
  });
  mockListProjectAgentTasks.mockReset().mockResolvedValue([]);
  mockCreateAgentTask.mockReset();
  mockApproveAgentTask.mockReset();
  mockRejectAgentTask.mockReset();
  mockExecuteAgentTask.mockReset();
  mockCancelAgentTask.mockReset();
  mockRetryAgentTask.mockReset();
});

afterEach(() => {
  cleanup();
});

describe('AgentWorkspacePage', () => {
  it('submits a task and displays planned steps, tool names, category badges, and arguments', async () => {
    const plannedRun = makeTaskRun();
    mockCreateAgentTask.mockResolvedValue(plannedRun);

    render(<AgentWorkspacePage />);

    const textarea = await screen.findByLabelText('Natural-language task');
    fireEvent.change(textarea, { target: { value: 'Create a GitHub issue for login bug' } });
    fireEvent.click(screen.getByRole('button', { name: /Plan Task/i }));

    await waitFor(() => {
      expect(mockCreateAgentTask).toHaveBeenCalledWith(
        'proj-1',
        expect.objectContaining({ user_task: 'Create a GitHub issue for login bug' }),
      );
    });

    expect(await screen.findByText('Execution Plan & Monitor')).toBeInTheDocument();
    expect(screen.getAllByText('create_issue').length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText('Data Modification').length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText(/Login bug/).length).toBeGreaterThanOrEqual(1);
  });

  it('supports approving and rejecting a plan requiring human approval', async () => {
    const pendingRun = makeTaskRun();
    const approvedRun = makeTaskRun({
      status: 'pending',
      approval_status: 'approved',
      steps: [{ ...pendingRun.steps[0], status: 'pending', approval_status: 'approved' }],
    });
    const rejectedRun = makeTaskRun({
      status: 'cancelled',
      approval_status: 'rejected',
      steps: [{ ...pendingRun.steps[0], status: 'cancelled', approval_status: 'rejected' }],
    });

    mockListProjectAgentTasks.mockResolvedValue([pendingRun]);
    mockApproveAgentTask.mockResolvedValue(approvedRun);
    mockRejectAgentTask.mockResolvedValue(rejectedRun);

    render(<AgentWorkspacePage />);

    expect(await screen.findByText(/Security Review & Approval Required/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Approve Plan & Arguments/i }));
    expect(await screen.findByText('Approve Execution Plan & Arguments')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Confirm Approval/i }));

    await waitFor(() => {
      expect(mockApproveAgentTask).toHaveBeenCalledWith('run-1', { notes: undefined });
    });

    // Re-render with pending run to test rejection
    cleanup();
    mockListProjectAgentTasks.mockResolvedValue([pendingRun]);
    render(<AgentWorkspacePage />);

    expect(await screen.findByText(/Security Review & Approval Required/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Reject Plan/i }));
    fireEvent.click(await screen.findByRole('button', { name: /Confirm Rejection/i }));

    await waitFor(() => {
      expect(mockRejectAgentTask).toHaveBeenCalledWith('run-1', { notes: undefined });
    });
  });

  it('displays execution monitor outputs, final summary, cancel/retry controls, and history', async () => {
    const completedRun = makeTaskRun({
      status: 'completed',
      approval_status: 'not_required',
      final_summary: 'Successfully created issue #99.',
      current_step_index: 1,
      steps: [
        {
          ...makeTaskRun().steps[0],
          status: 'completed',
          approval_status: 'not_required',
          requires_approval: false,
          raw_text_output: 'Created issue #99',
          output_data: { issue_number: 99 },
          started_at: '2026-01-01T00:00:00Z',
          completed_at: '2026-01-01T00:00:02Z',
        },
      ],
    });
    const failedRun = makeTaskRun({
      id: 'run-2',
      user_task: 'Failed task run',
      status: 'failed',
      approval_status: 'not_required',
      error_message: 'Tool timed out',
      steps: [
        {
          ...makeTaskRun().steps[0],
          id: 'step-2',
          run_id: 'run-2',
          status: 'failed',
          error_message: 'Tool timed out',
        },
      ],
    });

    mockListProjectAgentTasks.mockResolvedValue([completedRun, failedRun]);
    mockRetryAgentTask.mockResolvedValue(completedRun);

    render(<AgentWorkspacePage />);

    expect(await screen.findByText('Successfully created issue #99.')).toBeInTheDocument();
    expect(screen.getByText('Execution History')).toBeInTheDocument();

    // Expand step output
    fireEvent.click(screen.getByRole('button', { name: /View Output/i }));
    expect(await screen.findByText('Created issue #99')).toBeInTheDocument();

    // Select failed run from history and verify Retry button works
    fireEvent.click(screen.getByRole('button', { name: /Failed task run/i }));
    const retryBtn = await screen.findByRole('button', { name: /Retry/i });
    fireEvent.click(retryBtn);

    await waitFor(() => {
      expect(mockRetryAgentTask).toHaveBeenCalledWith('run-2');
    });
  });

  it('shows quick navigation actions when connected MCP tools are missing', async () => {
    const missingToolsRun = makeTaskRun({
      id: 'run-missing-tools',
      status: 'failed',
      approval_status: 'not_required',
      error_message: 'No eligible MCP tools are connected and enabled for this project.',
      steps: [],
      execution_plan: {
        plan_summary: 'Cannot plan without connected tools.',
        required_capabilities: ['connected_mcp_tools'],
        missing_capabilities: ['connected_mcp_tools'],
      },
    });

    mockListProjectAgentTasks.mockResolvedValue([missingToolsRun]);

    render(<AgentWorkspacePage />);

    expect(
      await screen.findByText(/No eligible MCP tools are connected and enabled for this project\./i),
    ).toBeInTheDocument();
    expect(
      screen.getByRole('button', { name: /Go to Integrations/i }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole('button', { name: /Open Setup Plans/i }),
    ).toBeInTheDocument();
  });
});
