import {
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactElement,
} from 'react';
import {
  ApiError,
  approveSetupPlan,
  formatTimestamp,
  getErrorMessage,
  regenerateSetupPlan,
  rejectSetupPlan,
  updateSetupPlan,
} from '../../services';
import type {
  InstallationMethod,
  RiskLevel,
  SetupComplexity,
  SetupPlan,
  SetupPlanConfigurationField,
  SetupPlanStatus,
} from '../../types';
import {
  AlertTriangleIcon,
  Badge,
  Button,
  CheckIcon,
  ClockIcon,
  InfoIcon,
  Input,
  KeyIcon,
  LockIcon,
  Modal,
  PlayIcon,
  ShieldIcon,
  Textarea,
  Toggle,
  WrenchIcon,
  type BadgeTone,
} from '../ui';
import {
  formatDiscoveryLabel,
  getRegistrySourceLabel,
  getSafeExternalUrl,
  getVerificationMeta,
} from './RecommendationDetailModal';
import {
  derivePlanStages,
  type WorkflowState,
} from './PlanWorkflowParts';

export type SetupPlanTabId = 'overview' | 'config' | 'security' | 'history';
export type SetupPlanDecisionMode = 'approve' | 'reject';

export const STATUS_META: Record<
  SetupPlanStatus,
  { label: string; tone: BadgeTone }
> = {
  draft: { label: 'Draft', tone: 'neutral' },
  needs_information: { label: 'Needs Information', tone: 'warning' },
  under_review: { label: 'Under Review', tone: 'info' },
  approved: { label: 'Approved', tone: 'success' },
  rejected: { label: 'Rejected', tone: 'danger' },
};

export const COMPLEXITY_META: Record<
  SetupComplexity,
  { label: string; tone: BadgeTone }
> = {
  low: { label: 'Low Complexity', tone: 'success' },
  medium: { label: 'Medium Complexity', tone: 'warning' },
  high: { label: 'High Complexity', tone: 'danger' },
};

export const INSTALL_METHOD_META: Record<
  InstallationMethod,
  { label: string; tone: BadgeTone }
> = {
  npm: { label: 'npm', tone: 'info' },
  pypi: { label: 'PyPI', tone: 'info' },
  docker: { label: 'Docker', tone: 'info' },
  remote: { label: 'Remote', tone: 'neutral' },
  unknown: { label: 'Unknown', tone: 'warning' },
};

export const RISK_META: Record<RiskLevel, { label: string; tone: BadgeTone }> = {
  low: { label: 'Low Risk', tone: 'success' },
  medium: { label: 'Medium Risk', tone: 'warning' },
  high: { label: 'High Risk', tone: 'danger' },
};

export const APPROVAL_DISCLAIMER_TEXT =
  'Approving this plan authorizes it for Local Agent execution. It will NOT install packages or modify your local machine until you execute it in the Execution Monitor.';

const INSTALLATION_STAGES: ReadonlyArray<string> = [
  'Queued',
  'Agent connected',
  'Validating',
  'Installing',
  'Configuring',
  'Verifying',
  'Completed',
];

function workflowStateIcon(state: WorkflowState, size = 14): ReactElement {
  switch (state) {
    case 'complete':
      return <CheckIcon size={size} />;
    case 'attention':
      return <AlertTriangleIcon size={size} />;
    case 'blocked':
      return <LockIcon size={size} />;
    case 'ready':
      return <PlayIcon size={size} />;
    default:
      return <ClockIcon size={size} />;
  }
}

function getHistoryActionMeta(action: string): {
  label: string;
  tone: BadgeTone;
} {
  const normalized = action.trim().toLowerCase();
  switch (normalized) {
    case 'created':
      return { label: 'Created', tone: 'neutral' };
    case 'edited':
    case 'updated':
      return { label: 'Edited', tone: 'info' };
    case 'regenerated':
      return { label: 'Regenerated', tone: 'info' };
    case 'approved':
      return { label: 'Approved', tone: 'success' };
    case 'rejected':
      return { label: 'Rejected', tone: 'danger' };
    default:
      return { label: formatDiscoveryLabel(action), tone: 'neutral' };
  }
}

function getStatusBadgeMeta(status: string): {
  label: string;
  tone: BadgeTone;
} {
  if (status in STATUS_META) {
    return STATUS_META[status as SetupPlanStatus];
  }
  return { label: formatDiscoveryLabel(status), tone: 'neutral' };
}

function buildInitialDrafts(
  fields: ReadonlyArray<SetupPlanConfigurationField>,
  userConfig: Record<string, unknown>,
): Record<string, string | boolean> {
  const drafts: Record<string, string | boolean> = {};
  for (const field of fields) {
    const hasOverride = Object.prototype.hasOwnProperty.call(
      userConfig,
      field.key,
    );
    const raw = hasOverride ? userConfig[field.key] : field.default_value;

    if (field.field_type === 'boolean') {
      drafts[field.key] = Boolean(raw);
    } else if (field.field_type === 'path_list') {
      if (Array.isArray(raw)) {
        drafts[field.key] = raw.map(String).join('\n');
      } else if (typeof raw === 'string') {
        drafts[field.key] = raw;
      } else {
        drafts[field.key] = '';
      }
    } else if (field.field_type === 'number') {
      drafts[field.key] =
        raw === null || raw === undefined || raw === '' ? '' : String(raw);
    } else {
      drafts[field.key] = raw === null || raw === undefined ? '' : String(raw);
    }
  }
  return drafts;
}

function buildUserConfigPayload(
  fields: ReadonlyArray<SetupPlanConfigurationField>,
  drafts: Record<string, string | boolean>,
): Record<string, unknown> {
  const payload: Record<string, unknown> = {};
  for (const field of fields) {
    const value = drafts[field.key];
    if (field.field_type === 'boolean') {
      payload[field.key] = Boolean(value);
      continue;
    }
    const text = typeof value === 'string' ? value.trim() : '';
    if (field.field_type === 'number') {
      if (text !== '') {
        const parsed = Number(text);
        if (Number.isFinite(parsed)) {
          payload[field.key] = parsed;
        }
      }
      continue;
    }
    if (field.field_type === 'path_list') {
      payload[field.key] = text
        ? text
            .split(/[\n,]+/)
            .map((entry) => entry.trim())
            .filter(Boolean)
        : [];
      continue;
    }
    payload[field.key] = text;
  }
  return payload;
}

function serializeBlueprint(data: Record<string, unknown>): string {
  try {
    return JSON.stringify(data ?? {}, null, 2);
  } catch {
    return '{}';
  }
}

function isAbortedError(err: unknown): boolean {
  return err instanceof ApiError && err.code === 'aborted';
}

export interface SetupPlanDecisionDialogProps {
  plan: SetupPlan | null;
  mode: SetupPlanDecisionMode | null;
  open: boolean;
  onCancel: () => void;
  onCompleted: (updated: SetupPlan) => void;
}

export function SetupPlanDecisionDialog({
  plan,
  mode,
  open,
  onCancel,
  onCompleted,
}: SetupPlanDecisionDialogProps): ReactElement | null {
  const [notes, setNotes] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    if (!open) return;
    setNotes('');
    setError(null);
    setSubmitting(false);
    return () => {
      abortRef.current?.abort();
    };
  }, [open, plan?.id, mode]);

  if (!plan || !mode || !open) {
    return null;
  }

  const isApprove = mode === 'approve';
  const serverName =
    plan.plan_data.server_name || plan.server.title || plan.server.name;
  const blockedApprove = isApprove && plan.status === 'needs_information';

  const handleConfirm = async () => {
    if (blockedApprove) return;
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setSubmitting(true);
    setError(null);

    try {
      const trimmedNotes = notes.trim();
      const payload = trimmedNotes ? { notes: trimmedNotes } : {};
      const updated = isApprove
        ? await approveSetupPlan(plan.id, payload, controller.signal)
        : await rejectSetupPlan(plan.id, payload, controller.signal);
      if (controller.signal.aborted) return;
      onCompleted(updated);
    } catch (err) {
      if (isAbortedError(err) || controller.signal.aborted) return;
      setError(
        getErrorMessage(
          err,
          isApprove
            ? 'Failed to approve setup plan.'
            : 'Failed to reject setup plan.',
        ),
      );
    } finally {
      if (abortRef.current === controller) {
        abortRef.current = null;
        setSubmitting(false);
      }
    }
  };

  return (
    <Modal
      open={open}
      onClose={submitting ? () => undefined : onCancel}
      title={isApprove ? 'Confirm Plan Approval' : 'Confirm Plan Rejection'}
      subtitle={serverName}
      size="md"
      footer={
        <div className="action-row">
          <Button variant="secondary" disabled={submitting} onClick={onCancel}>
            Cancel
          </Button>
          <Button
            variant={isApprove ? 'primary' : 'danger'}
            disabled={submitting || blockedApprove}
            onClick={() => void handleConfirm()}
          >
            {submitting
              ? isApprove
                ? 'Approving…'
                : 'Rejecting…'
              : isApprove
                ? 'Approve Setup Plan'
                : 'Reject Setup Plan'}
          </Button>
        </div>
      }
    >
      <div className="sp-decision-body">
        <div
          className={[
            'callout',
            isApprove ? 'callout-info' : 'ai-callout-warning',
          ].join(' ')}
          role="note"
        >
          <InfoIcon size={16} className="ws-callout-icon" />
          <span>
            {isApprove ? (
              <>
                <strong>Authorization Only — No Installation:</strong>{' '}
                {APPROVAL_DISCLAIMER_TEXT}
              </>
            ) : (
              <>
                <strong>Reject Setup Plan:</strong> This marks the plan for{' '}
                <strong>{serverName}</strong> as rejected. No packages or local
                configurations will be touched. You can edit or regenerate the
                plan later.
              </>
            )}
          </span>
        </div>

        {blockedApprove ? (
          <div className="callout ai-callout-warning" role="alert">
            <InfoIcon size={16} className="ws-callout-icon" />
            <span>
              This plan is missing required information and cannot be approved
              yet. Open the plan to provide missing non-secret configuration
              details first.
            </span>
          </div>
        ) : null}

        {error ? (
          <div className="callout ai-callout-danger" role="alert">
            <InfoIcon size={16} className="ws-callout-icon" />
            <span>{error}</span>
          </div>
        ) : null}

        <Textarea
          label="Decision Notes (Optional)"
          placeholder={
            isApprove
              ? 'e.g., Reviewed permissions and verified target package for Local Agent execution.'
              : 'e.g., Prefer an alternative server with narrower filesystem permissions.'
          }
          rows={3}
          value={notes}
          disabled={submitting}
          onChange={(event) => setNotes(event.target.value)}
        />
      </div>
    </Modal>
  );
}

export interface SetupPlanDetailModalProps {
  plan: SetupPlan | null;
  open: boolean;
  onClose: () => void;
  onPlanUpdated?: (updated: SetupPlan) => void;
}

export function SetupPlanDetailModal({
  plan,
  open,
  onClose,
  onPlanUpdated,
}: SetupPlanDetailModalProps): ReactElement | null {
  const [activeTab, setActiveTab] = useState<SetupPlanTabId>('overview');
  const [draftValues, setDraftValues] = useState<
    Record<string, string | boolean>
  >({});
  const [editNotes, setEditNotes] = useState('');
  const [isSaving, setIsSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [saveSuccess, setSaveSuccess] = useState<string | null>(null);

  const [isRegenerating, setIsRegenerating] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  const [decisionMode, setDecisionMode] =
    useState<SetupPlanDecisionMode | null>(null);
  const [decisionNotes, setDecisionNotes] = useState('');
  const [isDeciding, setIsDeciding] = useState(false);
  const [decisionError, setDecisionError] = useState<string | null>(null);

  const abortRef = useRef<AbortController | null>(null);

  const editableFields = useMemo(() => {
    const fields = plan?.plan_data.configuration_fields ?? [];
    return fields.filter((field) => !field.is_secret);
  }, [plan?.plan_data.configuration_fields]);

  useEffect(() => {
    if (!open || !plan) return;
    setDraftValues(buildInitialDrafts(editableFields, plan.user_config ?? {}));
    setEditNotes('');
    setSaveError(null);
    setSaveSuccess(null);
    setActionError(null);
    setDecisionMode(null);
    setDecisionNotes('');
    setDecisionError(null);
  }, [open, plan?.id, plan?.updated_at, editableFields]);

  useEffect(() => {
    if (!open) {
      abortRef.current?.abort();
      setActiveTab('overview');
    }
  }, [open]);

  if (!plan || !open) {
    return null;
  }

  const { plan_data: planData, server } = plan;
  const serverName = planData.server_name || server.title || server.name;
  const serverIdentifier =
    planData.server_identifier ||
    server.registry_identifier ||
    server.package_name;
  const statusMeta = getStatusBadgeMeta(plan.status);
  const complexityMeta =
    COMPLEXITY_META[plan.setup_complexity] ?? COMPLEXITY_META.medium;
  const methodMeta =
    INSTALL_METHOD_META[plan.installation_method] ??
    INSTALL_METHOD_META.unknown;
  const verificationMeta = getVerificationMeta(
    planData.verified_status || server.verified_status,
  );
  const registryLabel = getRegistrySourceLabel(
    planData.registry_source || server.registry_source,
  );
  const highRiskCount = planData.required_permissions.filter(
    (perm) => perm.risk_level === 'high',
  ).length;
  const secretEnvCount = planData.required_env_vars.filter(
    (envVar) => envVar.is_secret,
  ).length;
  const missingCount = planData.missing_information.length;
  const cannotApprove = plan.status === 'needs_information';
  const requiredPrereqCount = planData.prerequisites.filter(
    (prereq) => prereq.required,
  ).length;
  const planStageStates = new Map(
    derivePlanStages(plan).map((stage) => [stage.id, stage.state]),
  );
  const workflowTiles: ReadonlyArray<{
    id: string;
    label: string;
    value: string;
    detail: string;
    state: WorkflowState;
    icon: ReactElement;
  }> = [
    {
      id: 'prerequisites',
      label: 'Prerequisites',
      value: `${planData.prerequisites.length} listed${requiredPrereqCount > 0 ? ` · ${requiredPrereqCount} required` : ''}`,
      detail:
        planData.runtime_dependencies.length > 0
          ? `${planData.runtime_dependencies.length} runtime dependenc${planData.runtime_dependencies.length === 1 ? 'y' : 'ies'}`
          : 'No runtime dependencies listed',
      state: missingCount > 0 ? 'attention' : 'complete',
      icon: <WrenchIcon size={14} />,
    },
    {
      id: 'config',
      label: 'Configuration readiness',
      value: `${editableFields.length} editable field${editableFields.length === 1 ? '' : 's'} · ${planData.required_env_vars.length} env var${planData.required_env_vars.length === 1 ? '' : 's'}`,
      detail:
        secretEnvCount > 0
          ? `${secretEnvCount} secret value${secretEnvCount === 1 ? '' : 's'} — never entered in the browser`
          : 'No secret values required',
      state: missingCount > 0 ? 'attention' : 'complete',
      icon: <KeyIcon size={14} />,
    },
    {
      id: 'permissions',
      label: 'Permission review',
      value: `${planData.required_permissions.length} scope${planData.required_permissions.length === 1 ? '' : 's'} · ${highRiskCount} high-risk`,
      detail:
        highRiskCount > 0
          ? 'Review high-risk scopes in Permissions & Security'
          : 'No high-risk permission scopes',
      state: planStageStates.get('permissions') ?? 'active',
      icon: <ShieldIcon size={14} />,
    },
    {
      id: 'approval',
      label: 'Approval state',
      value: statusMeta.label,
      detail:
        plan.status === 'approved' && plan.approved_at
          ? `Approved ${formatTimestamp(plan.approved_at)}`
          : plan.status === 'needs_information'
            ? 'Blocked until missing information is resolved'
            : plan.status === 'rejected'
              ? 'Rejected — edit or regenerate to resubmit'
              : 'Pending your decision',
      state: planStageStates.get('approval') ?? 'active',
      icon: <LockIcon size={14} />,
    },
    {
      id: 'handoff',
      label: 'Execution handoff',
      value:
        plan.status === 'approved'
          ? 'Ready — awaiting execution'
          : plan.status === 'rejected'
            ? 'Unavailable'
            : 'Awaiting approval',
      detail:
        plan.status === 'approved'
          ? 'Dispatch from Execution Monitor to a Local Agent'
          : 'Not yet dispatched to a Local Agent',
      state: planStageStates.get('handoff') ?? 'pending',
      icon: <PlayIcon size={14} />,
    },
  ];

  const safeDocLinks = planData.documentation_links
    .map((link) => ({
      label: link.label || 'Documentation',
      url: getSafeExternalUrl(link.url),
    }))
    .filter((link): link is { label: string; url: string } =>
      Boolean(link.url),
    );

  const handleSaveConfig = async () => {
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setIsSaving(true);
    setSaveError(null);
    setSaveSuccess(null);
    setActionError(null);

    try {
      const userConfig = buildUserConfigPayload(editableFields, draftValues);
      const trimmedNotes = editNotes.trim();
      const updated = await updateSetupPlan(
        plan.id,
        {
          user_config: userConfig,
          ...(trimmedNotes ? { notes: trimmedNotes } : {}),
        },
        controller.signal,
      );
      if (controller.signal.aborted) return;
      setEditNotes('');
      setSaveSuccess(
        plan.status === 'approved'
          ? 'Configuration saved. This plan moved back to Under Review for re-approval.'
          : 'Non-secret configuration saved to PostgreSQL.',
      );
      onPlanUpdated?.(updated);
    } catch (err) {
      if (isAbortedError(err) || controller.signal.aborted) return;
      if (err instanceof ApiError && err.code === 'secret_value_rejected') {
        setSaveError(
          `Secret value rejected: ${err.message} Remove any API keys, tokens, or credentials — secrets are supplied via your OS keyring or local environment during Local Agent execution.`,
        );
      } else {
        setSaveError(
          getErrorMessage(err, 'Failed to save configuration changes.'),
        );
      }
    } finally {
      if (abortRef.current === controller) {
        abortRef.current = null;
        setIsSaving(false);
      }
    }
  };

  const handleRegenerate = async () => {
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setIsRegenerating(true);
    setActionError(null);
    setSaveError(null);
    setSaveSuccess(null);

    try {
      const updated = await regenerateSetupPlan(plan.id, {}, controller.signal);
      if (controller.signal.aborted) return;
      setSaveSuccess('Setup plan regenerated from latest metadata.');
      onPlanUpdated?.(updated);
    } catch (err) {
      if (isAbortedError(err) || controller.signal.aborted) return;
      setActionError(getErrorMessage(err, 'Failed to regenerate setup plan.'));
    } finally {
      if (abortRef.current === controller) {
        abortRef.current = null;
        setIsRegenerating(false);
      }
    }
  };

  const handleDecisionConfirm = async () => {
    if (!decisionMode) return;
    if (decisionMode === 'approve' && cannotApprove) return;

    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setIsDeciding(true);
    setDecisionError(null);

    try {
      const trimmedNotes = decisionNotes.trim();
      const payload = trimmedNotes ? { notes: trimmedNotes } : {};
      const updated =
        decisionMode === 'approve'
          ? await approveSetupPlan(plan.id, payload, controller.signal)
          : await rejectSetupPlan(plan.id, payload, controller.signal);
      if (controller.signal.aborted) return;
      setDecisionMode(null);
      setDecisionNotes('');
      onPlanUpdated?.(updated);
    } catch (err) {
      if (isAbortedError(err) || controller.signal.aborted) return;
      setDecisionError(
        getErrorMessage(
          err,
          decisionMode === 'approve'
            ? 'Failed to approve setup plan.'
            : 'Failed to reject setup plan.',
        ),
      );
    } finally {
      if (abortRef.current === controller) {
        abortRef.current = null;
        setIsDeciding(false);
      }
    }
  };

  const isBusy = isSaving || isRegenerating || isDeciding;

  const historyItems = [...(plan.approval_history ?? [])].sort((a, b) =>
    a.timestamp.localeCompare(b.timestamp),
  );

  // Inline confirmation sub-view avoids stacking two global Escape listeners
  if (decisionMode) {
    const isApprove = decisionMode === 'approve';
    return (
      <Modal
        open={open}
        onClose={isDeciding ? () => undefined : () => setDecisionMode(null)}
        title={isApprove ? 'Confirm Plan Approval' : 'Confirm Plan Rejection'}
        subtitle={serverName}
        size="md"
        footer={
          <div className="action-row">
            <Button
              variant="secondary"
              disabled={isDeciding}
              onClick={() => {
                setDecisionMode(null);
                setDecisionError(null);
              }}
            >
              Back to Plan
            </Button>
            <Button
              variant={isApprove ? 'primary' : 'danger'}
              disabled={isDeciding || (isApprove && cannotApprove)}
              onClick={() => void handleDecisionConfirm()}
            >
              {isDeciding
                ? isApprove
                  ? 'Approving…'
                  : 'Rejecting…'
                : isApprove
                  ? 'Confirm Approval'
                  : 'Confirm Rejection'}
            </Button>
          </div>
        }
      >
        <div className="sp-decision-body">
          <div
            className={[
              'callout',
              isApprove ? 'callout-info' : 'ai-callout-warning',
            ].join(' ')}
            role="note"
          >
            <InfoIcon size={16} className="ws-callout-icon" />
            <span>
              {isApprove ? (
                <>
                  <strong>Authorization Only — No Installation:</strong>{' '}
                  {APPROVAL_DISCLAIMER_TEXT}
                </>
              ) : (
                <>
                  <strong>Reject Setup Plan:</strong> Rejecting marks this plan
                  as rejected. Nothing is installed or changed locally. You can
                  edit or regenerate the plan later.
                </>
              )}
            </span>
          </div>

          {decisionError ? (
            <div className="callout ai-callout-danger" role="alert">
              <InfoIcon size={16} className="ws-callout-icon" />
              <span>{decisionError}</span>
            </div>
          ) : null}

          <Textarea
            label="Decision Notes (Optional)"
            placeholder={
              isApprove
                ? 'e.g., Reviewed permissions and verified target package for Local Agent execution.'
                : 'e.g., Requires narrower access scope before approval.'
            }
            rows={3}
            value={decisionNotes}
            disabled={isDeciding}
            onChange={(event) => setDecisionNotes(event.target.value)}
          />
        </div>
      </Modal>
    );
  }

  return (
    <Modal
      open={open}
      onClose={isBusy ? () => undefined : onClose}
      title={serverName}
      subtitle={`${serverIdentifier} · Setup Plan Review`}
      size="lg"
      footer={
        <div className="sp-modal-footer">
          <div className="action-row">
            <Button
              variant="secondary"
              disabled={isBusy}
              onClick={() => void handleRegenerate()}
            >
              {isRegenerating ? 'Regenerating…' : 'Regenerate Plan'}
            </Button>
          </div>
          <div className="action-row">
            <Button variant="ghost" disabled={isBusy} onClick={onClose}>
              Close
            </Button>
            <Button
              variant="danger"
              disabled={isBusy || plan.status === 'rejected'}
              onClick={() => {
                setDecisionError(null);
                setDecisionNotes('');
                setDecisionMode('reject');
              }}
            >
              Reject Plan
            </Button>
            <Button
              variant="primary"
              disabled={isBusy || cannotApprove || plan.status === 'approved'}
              title={
                cannotApprove
                  ? 'Provide missing information before approving this plan.'
                  : plan.status === 'approved'
                    ? 'This plan is already approved.'
                    : APPROVAL_DISCLAIMER_TEXT
              }
              onClick={() => {
                setDecisionError(null);
                setDecisionNotes('');
                setDecisionMode('approve');
              }}
            >
              Approve Plan
            </Button>
          </div>
        </div>
      }
    >
      {/* Top Status Badges */}
      <div className="badge-row">
        <Badge tone={statusMeta.tone}>{statusMeta.label}</Badge>
        <Badge tone={complexityMeta.tone}>{complexityMeta.label}</Badge>
        <Badge tone={methodMeta.tone}>{methodMeta.label}</Badge>
        <Badge tone={verificationMeta.tone}>{verificationMeta.label}</Badge>
        {secretEnvCount > 0 ? (
          <Badge tone="neutral">
            {secretEnvCount} Secret Env Var{secretEnvCount === 1 ? '' : 's'} (Local
            Agent)
          </Badge>
        ) : null}
        {highRiskCount > 0 ? (
          <Badge tone="danger">
            {highRiskCount} High-Risk Permission{highRiskCount === 1 ? '' : 's'}
          </Badge>
        ) : null}
        {missingCount > 0 ? (
          <Badge tone="warning">
            {missingCount} Missing Item{missingCount === 1 ? '' : 's'}
          </Badge>
        ) : null}
      </div>

      {cannotApprove ? (
        <div className="callout ai-callout-warning" role="status">
          <InfoIcon size={16} className="ws-callout-icon" />
          <span>
            <strong>Approval Disabled:</strong> This plan currently has status{' '}
            <em>Needs Information</em>. Review the missing items in Configuration
            Review or Permissions &amp; Security before approving.
          </span>
        </div>
      ) : null}

      {actionError ? (
        <div className="callout ai-callout-danger" role="alert">
          <InfoIcon size={16} className="ws-callout-icon" />
          <span>{actionError}</span>
        </div>
      ) : null}

      {/* Tabs */}
      <div className="sp-tablist" role="tablist" aria-label="Setup plan sections">
        {(
          [
            { id: 'overview', label: 'Overview' },
            { id: 'config', label: 'Configuration Review' },
            {
              id: 'security',
              label:
                highRiskCount > 0 || missingCount > 0
                  ? `Permissions & Security (${planData.required_permissions.length})`
                  : 'Permissions & Security',
            },
            {
              id: 'history',
              label: `Approval History (${historyItems.length})`,
            },
          ] as ReadonlyArray<{ id: SetupPlanTabId; label: string }>
        ).map((tab) => (
          <button
            key={tab.id}
            type="button"
            role="tab"
            aria-selected={activeTab === tab.id}
            className={`sp-tab ${activeTab === tab.id ? 'is-active' : ''}`}
            onClick={() => setActiveTab(tab.id)}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {/* Tab Panels */}
      {activeTab === 'overview' ? (
        <div className="sp-tab-panel" role="tabpanel">
          <div className="callout callout-info" role="note">
            <InfoIcon size={16} className="ws-callout-icon" />
            <span>
              <strong>Review &amp; Approval Only:</strong>{' '}
              {APPROVAL_DISCLAIMER_TEXT}
            </span>
          </div>

          <div className="rec-detail-section">
            <h3 className="rec-detail-heading">Workflow Overview</h3>
            <div className="sp-flow-overview" role="list">
              {workflowTiles.map((tile) => (
                <div
                  key={tile.id}
                  role="listitem"
                  className={`sp-flow-tile is-${tile.state}`}
                >
                  <div className="sp-flow-tile-head">
                    <span className="sp-flow-tile-icon" aria-hidden="true">
                      {tile.icon}
                    </span>
                    <span className="sp-flow-tile-label">{tile.label}</span>
                    <span className="sp-flow-tile-state" aria-hidden="true">
                      {workflowStateIcon(tile.state)}
                    </span>
                  </div>
                  <span className="sp-flow-tile-value">{tile.value}</span>
                  <span className="sp-flow-tile-detail">{tile.detail}</span>
                </div>
              ))}
            </div>
          </div>

          <div className="rec-detail-section">
            <div className="split-row">
              <h3 className="rec-detail-heading">
                Installation stages (run by Local Agent after execution)
              </h3>
              <Badge tone="neutral">Planned — Awaiting Execution</Badge>
            </div>
            <p className="text-caption text-muted">
              These stages are not running yet. They execute in the Execution
              Monitor only after you approve this plan and dispatch it to a
              connected Local Agent.
            </p>
            <ol className="sp-install-stages" aria-label="Planned installation stages">
              {INSTALLATION_STAGES.map((stage, index) => (
                <li key={stage} className="sp-install-stage">
                  <span className="sp-install-stage-index">{index + 1}</span>
                  <span>{stage}</span>
                </li>
              ))}
            </ol>
          </div>

          <div className="rec-detail-section">
            <h3 className="rec-detail-heading">Installation &amp; Runtime</h3>
            <div className="rec-meta-grid">
              <div className="rec-meta-cell">
                <span className="rec-meta-label">Installation Method</span>
                <div className="badge-row">
                  <Badge tone={methodMeta.tone}>{methodMeta.label}</Badge>
                  <Badge
                    tone={
                      planData.installation_method_verified
                        ? 'success'
                        : 'warning'
                    }
                  >
                    {planData.installation_method_verified
                      ? 'Verified Target'
                      : 'Unverified'}
                  </Badge>
                </div>
              </div>
              <div className="rec-meta-cell">
                <span className="rec-meta-label">Installation Target</span>
                <span className="rec-meta-value text-mono">
                  {planData.installation_target || 'Not specified'}
                </span>
              </div>
              <div className="rec-meta-cell">
                <span className="rec-meta-label">Transport</span>
                <span className="rec-meta-value text-mono">
                  {planData.transport || server.transport || 'Unknown'}
                </span>
              </div>
              <div className="rec-meta-cell">
                <span className="rec-meta-label">Runtime</span>
                <span className="rec-meta-value">
                  {planData.runtime || server.runtime || 'Unknown'}
                </span>
              </div>
              <div className="rec-meta-cell">
                <span className="rec-meta-label">Package Name</span>
                <span className="rec-meta-value text-mono">
                  {planData.package_name || server.package_name || 'Unknown'}
                </span>
              </div>
              <div className="rec-meta-cell">
                <span className="rec-meta-label">Version</span>
                <span className="rec-meta-value text-mono">
                  {planData.version || server.version || 'Latest / Unspecified'}
                </span>
              </div>
              <div className="rec-meta-cell">
                <span className="rec-meta-label">Registry Source</span>
                <span className="rec-meta-value">{registryLabel}</span>
              </div>
              <div className="rec-meta-cell">
                <span className="rec-meta-label">Setup Complexity</span>
                <span className="rec-meta-value">{complexityMeta.label}</span>
              </div>
            </div>
          </div>

          <div className="rec-detail-section">
            <h3 className="rec-detail-heading">Plan Explanation</h3>
            <p className="rec-detail-explanation">
              {planData.explanation ||
                'No explanation provided for this setup plan.'}
            </p>
          </div>

          <div className="rec-detail-section">
            <div className="split-row">
              <h3 className="rec-detail-heading">Prerequisites</h3>
              <Badge tone="neutral">{planData.prerequisites.length}</Badge>
            </div>
            {planData.prerequisites.length > 0 ? (
              <div className="sp-item-list">
                {planData.prerequisites.map((prereq, idx) => (
                  <div key={`${idx}-${prereq.name}`} className="sp-item-card">
                    <div className="split-row">
                      <span className="sp-item-title">{prereq.name}</span>
                      <div className="badge-row">
                        <Badge tone="neutral">{prereq.type}</Badge>
                        <Badge tone={prereq.required ? 'warning' : 'neutral'}>
                          {prereq.required ? 'Required' : 'Optional'}
                        </Badge>
                      </div>
                    </div>
                    {prereq.description ? (
                      <p className="sp-item-desc">{prereq.description}</p>
                    ) : null}
                  </div>
                ))}
              </div>
            ) : (
              <span className="text-caption text-muted">
                No additional prerequisites identified.
              </span>
            )}
          </div>

          {planData.runtime_dependencies.length > 0 ? (
            <div className="rec-detail-section">
              <h3 className="rec-detail-heading">Runtime Dependencies</h3>
              <div className="badge-row">
                {planData.runtime_dependencies.map((dep) => (
                  <Badge key={dep} tone="neutral">
                    {dep}
                  </Badge>
                ))}
              </div>
            </div>
          ) : null}

          {planData.notes.length > 0 ? (
            <div className="rec-detail-section">
              <h3 className="rec-detail-heading">Planning Notes</h3>
              <ul className="ai-note-list">
                {planData.notes.map((note, idx) => (
                  <li key={`${idx}-${note}`}>{note}</li>
                ))}
              </ul>
            </div>
          ) : null}

          {safeDocLinks.length > 0 ? (
            <div className="rec-detail-section">
              <h3 className="rec-detail-heading">
                Official Documentation Links
              </h3>
              <div className="rec-links-row">
                {safeDocLinks.map((link) => (
                  <a
                    key={link.url}
                    className="rec-external-link"
                    href={link.url}
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    {link.label} ↗
                  </a>
                ))}
              </div>
            </div>
          ) : null}
        </div>
      ) : null}

      {activeTab === 'config' ? (
        <div className="sp-tab-panel" role="tabpanel">
          {plan.status === 'approved' ? (
            <div className="callout ai-callout-warning" role="note">
              <InfoIcon size={16} className="ws-callout-icon" />
              <span>
                <strong>Editing an Approved Plan:</strong> Saving configuration
                changes will automatically move this plan back to{' '}
                <em>Under Review</em> so it can be re-approved.
              </span>
            </div>
          ) : null}

          {saveError ? (
            <div className="callout ai-callout-danger" role="alert">
              <InfoIcon size={16} className="ws-callout-icon" />
              <span>{saveError}</span>
            </div>
          ) : null}

          {saveSuccess ? (
            <div className="callout rec-callout-success" role="status">
              <CheckIcon size={16} className="ws-callout-icon" />
              <span>{saveSuccess}</span>
            </div>
          ) : null}

          <div className="rec-detail-section">
            <div className="split-row">
              <h3 className="rec-detail-heading">
                Non-Secret Configuration Fields
              </h3>
              <Badge tone="neutral">
                {editableFields.length} Editable
              </Badge>
            </div>
            <p className="text-caption text-muted">
              Only non-secret parameters are editable here. Never enter API keys,
              tokens, or credentials in the browser.
            </p>

            {editableFields.length > 0 ? (
              <div className="sp-config-form">
                {editableFields.map((field) => {
                  const val = draftValues[field.key];
                  const labelText = field.required
                    ? `${field.label} *`
                    : field.label;

                  if (field.field_type === 'boolean') {
                    return (
                      <div key={field.key} className="sp-config-field-card">
                        <Toggle
                          checked={Boolean(val)}
                          disabled={isBusy}
                          label={labelText}
                          description={field.description}
                          onChange={(checked) => {
                            setSaveSuccess(null);
                            setSaveError(null);
                            setDraftValues((prev) => ({
                              ...prev,
                              [field.key]: checked,
                            }));
                          }}
                        />
                      </div>
                    );
                  }

                  if (field.field_type === 'path_list') {
                    return (
                      <div key={field.key} className="sp-config-field-card">
                        <Textarea
                          label={labelText}
                          hint={
                            field.description
                              ? `${field.description} (One path per line or comma-separated.)`
                              : 'Enter one path per line or separate with commas.'
                          }
                          rows={3}
                          value={typeof val === 'string' ? val : ''}
                          disabled={isBusy}
                          onChange={(event) => {
                            setSaveSuccess(null);
                            setSaveError(null);
                            setDraftValues((prev) => ({
                              ...prev,
                              [field.key]: event.target.value,
                            }));
                          }}
                        />
                      </div>
                    );
                  }

                  return (
                    <div key={field.key} className="sp-config-field-card">
                      <Input
                        type={
                          field.field_type === 'number'
                            ? 'number'
                            : field.field_type === 'url'
                              ? 'url'
                              : 'text'
                        }
                        label={labelText}
                        hint={field.description || undefined}
                        value={typeof val === 'string' ? val : ''}
                        disabled={isBusy}
                        onChange={(event) => {
                          setSaveSuccess(null);
                          setSaveError(null);
                          setDraftValues((prev) => ({
                            ...prev,
                            [field.key]: event.target.value,
                          }));
                        }}
                      />
                    </div>
                  );
                })}

                <Textarea
                  label="Change Notes (Optional)"
                  placeholder="Optional note recorded in approval history..."
                  rows={2}
                  value={editNotes}
                  disabled={isBusy}
                  onChange={(event) => setEditNotes(event.target.value)}
                />

                <div className="action-row">
                  <Button
                    variant="primary"
                    disabled={isBusy}
                    onClick={() => void handleSaveConfig()}
                  >
                    {isSaving ? 'Saving…' : 'Save Configuration Changes'}
                  </Button>
                </div>
              </div>
            ) : (
              <div className="sp-empty-inline">
                <span className="text-caption text-muted">
                  No editable non-secret configuration fields are defined for
                  this server.
                </span>
              </div>
            )}
          </div>

          <div className="rec-detail-section">
            <div className="split-row">
              <h3 className="rec-detail-heading">
                Required Environment Variables (Secrets Never Entered in Browser)
              </h3>
              <Badge tone="neutral">
                {planData.required_env_vars.length} Declared
              </Badge>
            </div>
            <p className="text-caption text-muted">
              Secret values are never entered or stored in the browser. Supply
              them via your OS keyring or local environment during Local Agent
              execution.
            </p>
            {planData.required_env_vars.length > 0 ? (
              <div className="sp-env-table-wrap">
                <table className="sp-env-table">
                  <thead>
                    <tr>
                      <th>Variable Name</th>
                      <th>Requirement</th>
                      <th>Description</th>
                      <th>Supplied During</th>
                    </tr>
                  </thead>
                  <tbody>
                    {planData.required_env_vars.map((envVar) => (
                      <tr key={envVar.name}>
                        <td>
                          <code className="sp-env-name">{envVar.name}</code>
                        </td>
                        <td>
                          <div className="badge-row">
                            <Badge
                              tone={envVar.required ? 'warning' : 'neutral'}
                            >
                              {envVar.required ? 'Required' : 'Optional'}
                            </Badge>
                            {envVar.is_secret ? (
                              <Badge tone="danger">Secret</Badge>
                            ) : null}
                          </div>
                        </td>
                        <td>{envVar.description || '—'}</td>
                        <td className="text-caption text-muted">
                          {envVar.supply_phase ||
                            'Local Agent execution (OS keyring / local env)'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <div className="sp-empty-inline">
                <span className="text-caption text-muted">
                  No required environment variables declared.
                </span>
              </div>
            )}
          </div>

          <div className="rec-detail-section">
            <div className="split-row">
              <h3 className="rec-detail-heading">
                Proposed Configuration Blueprint
              </h3>
              <Badge tone="neutral">Read-Only / Non-Executable</Badge>
            </div>
            <p className="text-caption text-muted">
              Blueprint uses <code>&lt;ENV_VAR_NAME&gt;</code> placeholders for
              secrets and does not execute any commands. Real secret values are
              supplied via your OS keyring or local environment during Local
              Agent execution.
            </p>
            <pre className="rec-json-preview">
              <code>{serializeBlueprint(planData.proposed_config)}</code>
            </pre>
          </div>
        </div>
      ) : null}

      {activeTab === 'security' ? (
        <div className="sp-tab-panel" role="tabpanel">
          {missingCount > 0 ? (
            <div className="callout ai-callout-warning" role="status">
              <InfoIcon size={16} className="ws-callout-icon" />
              <div className="ai-callout-content">
                <strong>Missing Information ({missingCount})</strong>
                <ul className="ai-note-list">
                  {planData.missing_information.map((item, idx) => (
                    <li key={`${idx}-${item}`}>{item}</li>
                  ))}
                </ul>
              </div>
            </div>
          ) : null}

          <div className="rec-detail-section">
            <div className="split-row">
              <h3 className="rec-detail-heading">Required Permissions</h3>
              <Badge tone={highRiskCount > 0 ? 'danger' : 'neutral'}>
                {planData.required_permissions.length} Scope
                {planData.required_permissions.length === 1 ? '' : 's'}
              </Badge>
            </div>
            {planData.required_permissions.length > 0 ? (
              <div className="sp-item-list">
                {planData.required_permissions.map((perm, idx) => {
                  const riskMeta = RISK_META[perm.risk_level] ?? RISK_META.medium;
                  return (
                    <div key={`${idx}-${perm.scope}`} className="sp-item-card">
                      <div className="split-row">
                        <code className="sp-perm-scope">{perm.scope}</code>
                        <div className="badge-row">
                          <Badge tone={riskMeta.tone}>{riskMeta.label}</Badge>
                          {perm.requires_explicit_review ? (
                            <Badge tone="warning">
                              Explicit Review Required
                            </Badge>
                          ) : null}
                        </div>
                      </div>
                      {perm.description ? (
                        <p className="sp-item-desc">{perm.description}</p>
                      ) : null}
                    </div>
                  );
                })}
              </div>
            ) : (
              <div className="sp-empty-inline">
                <span className="text-caption text-muted">
                  No special permission scopes declared.
                </span>
              </div>
            )}
          </div>

          <div className="rec-detail-section">
            <div className="split-row">
              <h3 className="rec-detail-heading">Security Considerations</h3>
              <Badge tone="neutral">
                {planData.security_considerations.length}
              </Badge>
            </div>
            {planData.security_considerations.length > 0 ? (
              <div className="sp-item-list">
                {planData.security_considerations.map((item, idx) => {
                  const sevMeta =
                    RISK_META[item.severity] ?? RISK_META.medium;
                  return (
                    <div key={`${idx}-${item.title}`} className="sp-item-card">
                      <div className="split-row">
                        <span className="sp-item-title">{item.title}</span>
                        <Badge tone={sevMeta.tone}>{sevMeta.label}</Badge>
                      </div>
                      {item.description ? (
                        <p className="sp-item-desc">{item.description}</p>
                      ) : null}
                      {item.mitigation ? (
                        <div className="sp-mitigation-box">
                          <strong>Mitigation:</strong> {item.mitigation}
                        </div>
                      ) : null}
                    </div>
                  );
                })}
              </div>
            ) : (
              <div className="sp-empty-inline">
                <span className="text-caption text-muted">
                  No specific security advisories listed.
                </span>
              </div>
            )}
          </div>
        </div>
      ) : null}

      {activeTab === 'history' ? (
        <div className="sp-tab-panel" role="tabpanel">
          {plan.approval_notes ? (
            <div className="callout callout-info" role="note">
              <InfoIcon size={16} className="ws-callout-icon" />
              <span>
                <strong>Latest Decision Notes:</strong> {plan.approval_notes}
              </span>
            </div>
          ) : null}

          {historyItems.length > 0 ? (
            <ol className="sp-timeline">
              {historyItems.map((entry, idx) => {
                const actionMeta = getHistoryActionMeta(entry.action);
                const entryStatusMeta = getStatusBadgeMeta(entry.status);
                return (
                  <li
                    key={`${idx}-${entry.timestamp}-${entry.action}`}
                    className="sp-timeline-item"
                  >
                    <span className="sp-timeline-dot" aria-hidden="true" />
                    <div className="sp-timeline-content">
                      <div className="split-row">
                        <div className="badge-row">
                          <Badge tone={actionMeta.tone}>
                            {actionMeta.label}
                          </Badge>
                          <Badge tone={entryStatusMeta.tone}>
                            {entryStatusMeta.label}
                          </Badge>
                        </div>
                        <span className="text-caption text-muted">
                          {formatTimestamp(entry.timestamp)}
                        </span>
                      </div>
                      {entry.notes ? (
                        <p className="sp-item-desc">{entry.notes}</p>
                      ) : null}
                    </div>
                  </li>
                );
              })}
            </ol>
          ) : (
            <div className="sp-empty-inline">
              <span className="text-caption text-muted">
                No approval history entries recorded yet.
              </span>
            </div>
          )}
        </div>
      ) : null}
    </Modal>
  );
}
