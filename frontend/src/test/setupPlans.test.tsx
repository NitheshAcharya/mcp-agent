import { describe, expect, it, vi, beforeEach } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { SetupPlansPanel } from '../components/workspace/SetupPlansPanel';
import type { SetupPlan } from '../types';

const mockListProjectSetupPlans = vi.fn();
const mockApproveSetupPlan = vi.fn();

vi.mock('../services', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../services')>();
  return {
    ...actual,
    listProjectSetupPlans: (...args: unknown[]) =>
      mockListProjectSetupPlans(...args),
    approveSetupPlan: (...args: unknown[]) => mockApproveSetupPlan(...args),
  };
});

function makePlan(overrides: Partial<SetupPlan> = {}): SetupPlan {
  return {
    id: 'plan-1',
    project_id: 'proj-1',
    server_id: 'srv-1',
    analysis_id: null,
    status: 'under_review',
    setup_complexity: 'high',
    installation_method: 'npm',
    created_at: '2026-01-01T00:00:00Z',
    updated_at: '2026-01-01T00:00:00Z',
    approved_at: null,
    rejected_at: null,
    server: {
      id: 'srv-1',
      name: 'filesystem-mcp',
      title: 'Filesystem',
      description: 'Allows the AI agent to access approved files and folders on your computer.',
      category: 'development',
      registry_source: 'official',
      registry_identifier: 'io.github.domdomegg/filesystem-mcp',
      package_name: 'filesystem-mcp',
      verified_status: 'verified',
      runtime: 'node',
      transport: 'stdio',
      source_url: 'https://github.com/domdomegg/filesystem-mcp',
      capabilities: ['filesystem'],
      created_at: '2026-01-01T00:00:00Z',
    },
    plan_data: {
      server_name: 'Filesystem',
      server_identifier: 'io.github.domdomegg/filesystem-mcp',
      package_name: 'filesystem-mcp',
      version: '1.0.0',
      installation_method: 'npm',
      installation_target: 'filesystem-mcp',
      installation_method_verified: true,
      verified_status: 'verified',
      registry_source: 'official',
      transport: 'stdio',
      runtime: 'node',
      runtime_dependencies: ['node', 'npm'],
      prerequisites: [
        {
          type: 'runtime',
          name: 'Node.js',
          description: 'Node.js runtime',
          required: true,
        },
      ],
      configuration_fields: [],
      required_env_vars: [],
      required_permissions: [
        {
          scope: 'filesystem:read_write',
          risk_level: 'high',
          description: 'Read and write approved local folders.',
          requires_explicit_review: true,
        },
      ],
      security_considerations: [],
      proposed_config: {},
      missing_information: [],
      setup_complexity: 'high',
      explanation: 'Internal Phase 6 setup plan explanation.',
      notes: [],
      documentation_links: [],
    },
    user_config: {},
    approval_history: [],
    approval_notes: '',
    ...overrides,
  };
}

describe('SetupPlansPanel beginner-friendly redesign', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('renders simplified beginner-friendly cards and hides technical paragraph until expanded', async () => {
    mockListProjectSetupPlans.mockResolvedValue([makePlan()]);

    render(<SetupPlansPanel projectId="proj-1" selectedServers={[]} />);

    expect(await screen.findByText('Filesystem')).toBeInTheDocument();
    expect(
      screen.getByText(/Allows the AI agent to access approved files and folders/i),
    ).toBeInTheDocument();
    expect(screen.getByText('Advanced Setup')).toBeInTheDocument();
    expect(screen.getByText(/1 sensitive permission need attention/i)).toBeInTheDocument();
    expect(screen.getByText('Review setup details')).toBeInTheDocument();
    expect(
      screen.queryByText(/Internal Phase 6 setup plan explanation\./i),
    ).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /View Details/i }));

    expect(screen.getByText('A. What does this integration do?')).toBeInTheDocument();
    expect(screen.getByText('B. What will happen?')).toBeInTheDocument();
    expect(screen.getByText('C. What information is required?')).toBeInTheDocument();
    expect(screen.getByText('D. What permissions are requested?')).toBeInTheDocument();
    expect(screen.getByText('E. Where will it be installed?')).toBeInTheDocument();
    expect(screen.getByText('F. What happens after approval?')).toBeInTheDocument();
    expect(screen.getByText('Technical Details')).toBeInTheDocument();
  });

  it('blocks approval when required information is missing and supports Local Agent handoff when approved', async () => {
    const missingPlan = makePlan({
      id: 'plan-missing',
      status: 'needs_information',
      plan_data: {
        ...makePlan().plan_data,
        missing_information: ['Provide a GitHub Personal Access Token.'],
      },
    });
    const approvedPlan = makePlan({
      id: 'plan-approved',
      status: 'approved',
      approved_at: '2026-01-01T01:00:00Z',
    });
    const onOpenExecution = vi.fn();

    mockListProjectSetupPlans.mockResolvedValue([missingPlan, approvedPlan]);

    render(
      <SetupPlansPanel
        projectId="proj-1"
        selectedServers={[]}
        onOpenExecution={onOpenExecution}
      />,
    );

    const viewButtons = await screen.findAllByRole('button', {
      name: /View Details/i,
    });
    fireEvent.click(viewButtons[0]);

    const approveBtn = screen.getByRole('button', { name: /Approve Setup/i });
    expect(approveBtn).toBeDisabled();

    const execButtons = screen.getAllByRole('button', {
      name: /Execution Monitor/i,
    });
    fireEvent.click(execButtons[execButtons.length - 1]);
    await waitFor(() => {
      expect(onOpenExecution).toHaveBeenCalledTimes(1);
    });
  });
});
