import type { ReactElement } from 'react';
import { formatTimestamp } from '../../services';
import type { SetupPlan, SetupPlanStatus } from '../../types';
import {
  AlertTriangleIcon,
  CheckIcon,
  ClockIcon,
  LockIcon,
  PlayIcon,
  type IconProps,
} from '../ui';

export type WorkflowState =
  | 'complete'
  | 'active'
  | 'attention'
  | 'blocked'
  | 'pending'
  | 'ready';

export interface PlanStage {
  id: string;
  label: string;
  state: WorkflowState;
  detail: string;
}

function stateIcon(state: WorkflowState, size = 12): ReactElement {
  switch (state) {
    case 'complete':
      return <CheckIcon size={size} />;
    case 'attention':
      return <AlertTriangleIcon size={size} />;
    case 'blocked':
      return <LockIcon size={size} />;
    case 'ready':
      return <PlayIcon size={size} />;
    case 'active':
      return <ClockIcon size={size} />;
    default:
      return <span className="ws-stage-dot" aria-hidden="true" />;
  }
}

/**
 * Honest setup-plan stages derived strictly from persisted plan status and
 * plan_data. Local Agent handoff is never marked complete here because
 * execution happens separately in the Execution Monitor.
 */
export function derivePlanStages(plan: SetupPlan): PlanStage[] {
  const data = plan.plan_data;
  const missing = data.missing_information.length;
  const highRisk = data.required_permissions.filter(
    (perm) => perm.risk_level === 'high',
  ).length;
  const editableFields = data.configuration_fields.filter(
    (field) => !field.is_secret,
  ).length;
  const secretEnvCount = data.required_env_vars.filter(
    (envVar) => envVar.is_secret,
  ).length;

  const needsAttention = plan.status === 'needs_information' || missing > 0;

  const prereqState: WorkflowState = needsAttention ? 'attention' : 'complete';
  const permissionsState: WorkflowState =
    plan.status === 'rejected'
      ? 'blocked'
      : plan.status === 'under_review' || plan.status === 'approved'
        ? 'complete'
        : 'active';
  const approvalState: WorkflowState =
    plan.status === 'approved'
      ? 'complete'
      : plan.status === 'rejected' || plan.status === 'needs_information'
        ? 'blocked'
        : 'active';
  const handoffState: WorkflowState =
    plan.status === 'approved' ? 'ready' : 'pending';

  return [
    {
      id: 'drafted',
      label: 'Plan Created',
      state: 'complete',
      detail: `Created or updated ${formatTimestamp(plan.updated_at)}`,
    },
    {
      id: 'prerequisites',
      label: 'Requirements Review',
      state: prereqState,
      detail:
        missing > 0
          ? `${missing} item${missing === 1 ? '' : 's'} of information required`
          : `${data.prerequisites.length} requirement${data.prerequisites.length === 1 ? '' : 's'} · ${editableFields} setting${editableFields === 1 ? '' : 's'}${secretEnvCount > 0 ? ` · ${secretEnvCount} local key` : ''}`,
    },
    {
      id: 'permissions',
      label: 'Permission Review',
      state: permissionsState,
      detail: `${data.required_permissions.length} permission${data.required_permissions.length === 1 ? '' : 's'}${highRisk > 0 ? ` · ${highRisk} sensitive` : ''}`,
    },
    {
      id: 'approval',
      label: 'Approval',
      state: approvalState,
      detail:
        plan.status === 'approved'
          ? 'Approved — ready for Local Agent'
          : plan.status === 'rejected'
            ? 'Rejected'
            : plan.status === 'needs_information'
              ? 'Waiting for required information'
              : plan.status === 'under_review'
                ? 'Awaiting your review'
                : 'Awaiting your review',
    },
    {
      id: 'handoff',
      label: 'Local Agent Execution',
      state: handoffState,
      detail:
        plan.status === 'approved'
          ? 'Ready to run in Execution Monitor'
          : plan.status === 'rejected'
            ? 'Unavailable'
            : 'Waiting for approval',
    },
  ];
}

export interface PlanStageRailProps {
  plan: SetupPlan;
  variant?: 'compact' | 'full';
}

export function PlanStageRail({
  plan,
  variant = 'compact',
}: PlanStageRailProps): ReactElement {
  const stages = derivePlanStages(plan);
  return (
    <ol
      className={`sp-stage-rail sp-stage-rail-${variant}`}
      aria-label="Setup plan workflow stages"
    >
      {stages.map((stage) => (
        <li
          key={stage.id}
          className={`sp-stage is-${stage.state}`}
          title={stage.detail}
        >
          <span className="sp-stage-dot" aria-hidden="true">
            {stateIcon(stage.state)}
          </span>
          <span className="sp-stage-label">{stage.label}</span>
          {variant === 'full' ? (
            <span className="sp-stage-detail">{stage.detail}</span>
          ) : null}
        </li>
      ))}
    </ol>
  );
}

export interface SetupWorkflowStep {
  id: string;
  label: string;
  state: WorkflowState;
  detail: string;
  icon: (props: IconProps) => ReactElement;
}

export function SetupWorkflowRail({
  selectedCount,
  plans,
  icons,
}: {
  selectedCount: number;
  plans: ReadonlyArray<SetupPlan>;
  icons: {
    select: (props: IconProps) => ReactElement;
    generate: (props: IconProps) => ReactElement;
    configure: (props: IconProps) => ReactElement;
    approve: (props: IconProps) => ReactElement;
    execute: (props: IconProps) => ReactElement;
  };
}): ReactElement {
  const counts: Record<SetupPlanStatus, number> = {
    draft: 0,
    needs_information: 0,
    under_review: 0,
    approved: 0,
    rejected: 0,
  };
  for (const plan of plans) {
    counts[plan.status] = (counts[plan.status] ?? 0) + 1;
  }

  const total = plans.length;
  const approvedCount = counts.approved;
  const inReviewCount = counts.draft + counts.under_review;
  const decidedCount = approvedCount + counts.rejected;
  const allDecided = total > 0 && decidedCount === total;

  let selectState: WorkflowState = 'pending';
  if (selectedCount > 0) {
    selectState = total > 0 ? 'complete' : 'active';
  } else if (total > 0) {
    selectState = 'complete';
  }

  let generateState: WorkflowState = 'pending';
  if (total > 0) generateState = 'complete';
  else if (selectedCount > 0) generateState = 'active';

  let configureState: WorkflowState = 'pending';
  if (total > 0) {
    if (counts.needs_information > 0) configureState = 'attention';
    else if (allDecided) configureState = 'complete';
    else configureState = 'active';
  }

  let approveState: WorkflowState = 'pending';
  if (total > 0) {
    if (approvedCount > 0) approveState = 'complete';
    else if (counts.needs_information > 0 || inReviewCount > 0)
      approveState = 'active';
    else if (allDecided) approveState = 'blocked';
  }

  const executeState: WorkflowState =
    approvedCount > 0 ? 'ready' : 'pending';

  const steps: SetupWorkflowStep[] = [
    {
      id: 'select',
      label: 'Select servers',
      state: selectState,
      detail:
        selectedCount > 0
          ? `${selectedCount} selected`
          : total > 0
            ? 'Selection used for generated plans'
            : 'Pick servers in Workspace → Recommendations',
      icon: icons.select,
    },
    {
      id: 'generate',
      label: 'Generate plans',
      state: generateState,
      detail:
        total > 0
          ? `${total} plan${total === 1 ? '' : 's'} persisted`
          : 'No setup plans yet',
      icon: icons.generate,
    },
    {
      id: 'configure',
      label: 'Configure & review',
      state: configureState,
      detail:
        total === 0
          ? 'Awaiting plans'
          : `${inReviewCount} in review${counts.needs_information > 0 ? ` · ${counts.needs_information} need info` : ''}`,
      icon: icons.configure,
    },
    {
      id: 'approve',
      label: 'Approve',
      state: approveState,
      detail:
        total === 0
          ? 'Awaiting plans'
          : `${approvedCount} approved${counts.rejected > 0 ? ` · ${counts.rejected} rejected` : ''}`,
      icon: icons.approve,
    },
    {
      id: 'execute',
      label: 'Execute in Execution Monitor',
      state: executeState,
      detail:
        approvedCount > 0
          ? 'Awaiting execution'
          : total === 0
            ? 'Awaiting plans'
            : counts.rejected === total
              ? 'No approved plans'
              : 'Awaiting approval',
      icon: icons.execute,
    },
  ];

  return (
    <ol className="sp-workflow-rail" aria-label="Setup workflow">
      {steps.map((step, index) => {
        const Icon = step.icon;
        return (
          <li
            key={step.id}
            className={`sp-workflow-step is-${step.state}`}
            aria-current={step.state === 'active' ? 'step' : undefined}
          >
            <div className="sp-workflow-step-head">
              <span className="sp-workflow-step-icon" aria-hidden="true">
                {step.state === 'complete' ? (
                  <CheckIcon size={13} />
                ) : (
                  <Icon size={13} />
                )}
              </span>
              <span className="sp-workflow-step-index">
                0{index + 1}
              </span>
            </div>
            <span className="sp-workflow-step-label">{step.label}</span>
            <span className="sp-workflow-step-detail">{step.detail}</span>
          </li>
        );
      })}
    </ol>
  );
}
