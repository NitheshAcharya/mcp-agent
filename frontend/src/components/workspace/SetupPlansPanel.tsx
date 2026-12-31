import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactElement,
} from 'react';
import {
  ApiError,
  formatTimestamp,
  generateSetupPlans,
  getErrorMessage,
  listProjectSetupPlans,
} from '../../services';
import type {
  SelectedServerSummary,
  SetupPlan,
  SetupPlanStatus,
} from '../../types';
import {
  Badge,
  Button,
  Card,
  CheckIcon,
  EmptyState,
  InfoIcon,
  SectionHeader,
  ServerIcon,
} from '../ui';
import {
  APPROVAL_DISCLAIMER_TEXT,
  COMPLEXITY_META,
  INSTALL_METHOD_META,
  SetupPlanDecisionDialog,
  SetupPlanDetailModal,
  STATUS_META,
  type SetupPlanDecisionMode,
} from './SetupPlanDetailModal';

export interface SetupPlansPanelProps {
  projectId: string;
  selectedServers: SelectedServerSummary[];
  onClearSelection?: () => void;
  onPlansChanged?: () => void;
}

const STATUS_FILTER_OPTIONS: ReadonlyArray<{
  value: SetupPlanStatus | 'all';
  label: string;
}> = [
  { value: 'all', label: 'All' },
  { value: 'draft', label: 'Draft' },
  { value: 'needs_information', label: 'Needs Information' },
  { value: 'under_review', label: 'Under Review' },
  { value: 'approved', label: 'Approved' },
  { value: 'rejected', label: 'Rejected' },
];

function isAbortedError(err: unknown): boolean {
  return err instanceof ApiError && err.code === 'aborted';
}

export function SetupPlansPanel({
  projectId,
  selectedServers,
  onClearSelection,
  onPlansChanged,
}: SetupPlansPanelProps): ReactElement {
  const [plans, setPlans] = useState<SetupPlan[]>([]);
  const [statusFilter, setStatusFilter] = useState<SetupPlanStatus | 'all'>(
    'all',
  );
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  const [isGenerating, setIsGenerating] = useState(false);
  const [generateError, setGenerateError] = useState<string | null>(null);
  const [generateSuccess, setGenerateSuccess] = useState<string | null>(null);

  const [detailPlanId, setDetailPlanId] = useState<string | null>(null);
  const [quickDecision, setQuickDecision] = useState<{
    plan: SetupPlan;
    mode: SetupPlanDecisionMode;
  } | null>(null);

  const loadAbortRef = useRef<AbortController | null>(null);
  const generateAbortRef = useRef<AbortController | null>(null);
  const prevProjectIdRef = useRef(projectId);
  const onPlansChangedRef = useRef(onPlansChanged);

  useEffect(() => {
    onPlansChangedRef.current = onPlansChanged;
  }, [onPlansChanged]);

  const loadPlans = useCallback(async (targetProjectId: string) => {
    loadAbortRef.current?.abort();
    const controller = new AbortController();
    loadAbortRef.current = controller;

    setIsLoading(true);
    setLoadError(null);

    try {
      const response = await listProjectSetupPlans(
        targetProjectId,
        '',
        controller.signal,
      );
      if (controller.signal.aborted) return;
      setPlans(response);
    } catch (err) {
      if (isAbortedError(err) || controller.signal.aborted) return;
      setLoadError(
        getErrorMessage(err, 'Unable to load setup plans for this project.'),
      );
    } finally {
      if (loadAbortRef.current === controller) {
        loadAbortRef.current = null;
        setIsLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    if (prevProjectIdRef.current !== projectId) {
      prevProjectIdRef.current = projectId;
      generateAbortRef.current?.abort();
      generateAbortRef.current = null;
      setIsGenerating(false);
      setGenerateError(null);
      setGenerateSuccess(null);
      setDetailPlanId(null);
      setQuickDecision(null);
      setStatusFilter('all');
      setPlans([]);
    }

    void loadPlans(projectId);

    return () => {
      loadAbortRef.current?.abort();
      generateAbortRef.current?.abort();
    };
  }, [projectId, loadPlans]);

  const handlePlanUpdated = useCallback((updated: SetupPlan) => {
    setPlans((prev) => {
      const idx = prev.findIndex((item) => item.id === updated.id);
      if (idx === -1) return [updated, ...prev];
      const next = [...prev];
      next[idx] = updated;
      return next;
    });
    onPlansChangedRef.current?.();
  }, []);

  const handleGeneratePlans = async () => {
    if (selectedServers.length === 0) return;

    generateAbortRef.current?.abort();
    const controller = new AbortController();
    generateAbortRef.current = controller;

    setIsGenerating(true);
    setGenerateError(null);
    setGenerateSuccess(null);

    try {
      const created = await generateSetupPlans(
        projectId,
        {
          server_ids: selectedServers.map((server) => server.id),
        },
        controller.signal,
      );
      if (controller.signal.aborted) return;

      setPlans((prev) => {
        const byId = new Map<string, SetupPlan>();
        for (const existing of prev) {
          byId.set(existing.id, existing);
        }
        for (const item of created) {
          byId.set(item.id, item);
        }
        return Array.from(byId.values()).sort((a, b) =>
          b.updated_at.localeCompare(a.updated_at),
        );
      });
      setGenerateSuccess(
        `Generated ${created.length} setup plan${created.length === 1 ? '' : 's'} for review. No packages were installed.`,
      );
      onClearSelection?.();
      onPlansChangedRef.current?.();
    } catch (err) {
      if (isAbortedError(err) || controller.signal.aborted) return;
      setGenerateError(
        getErrorMessage(err, 'Failed to generate setup plans.'),
      );
    } finally {
      if (generateAbortRef.current === controller) {
        generateAbortRef.current = null;
        setIsGenerating(false);
      }
    }
  };

  const statusCounts = useMemo(() => {
    const counts: Record<string, number> = { all: plans.length };
    for (const plan of plans) {
      counts[plan.status] = (counts[plan.status] ?? 0) + 1;
    }
    return counts;
  }, [plans]);

  const filteredPlans = useMemo(() => {
    if (statusFilter === 'all') return plans;
    return plans.filter((plan) => plan.status === statusFilter);
  }, [plans, statusFilter]);

  const activeDetailPlan = useMemo(
    () => plans.find((plan) => plan.id === detailPlanId) ?? null,
    [plans, detailPlanId],
  );

  const approvedCount = statusCounts.approved ?? 0;

  return (
    <section id="setup-plans-section" aria-label="Setup Plans and Approval">
      <Card className="section-card sp-panel-card">
        <SectionHeader
          title="Setup Plans & Approval"
          description="Generate deterministic, reviewable setup plans for selected MCP servers. Configure non-secret options, inspect permissions and security advisories, and approve plans for Phase 7 without installing anything."
          badge={
            <Badge tone={approvedCount > 0 ? 'success' : 'neutral'}>
              {plans.length} Plan{plans.length === 1 ? '' : 's'}
              {approvedCount > 0 ? ` · ${approvedCount} Approved` : ''}
            </Badge>
          }
          actions={
            <Button
              variant="secondary"
              size="sm"
              disabled={isLoading || isGenerating}
              onClick={() => void loadPlans(projectId)}
            >
              Refresh
            </Button>
          }
        />

        {/* Phase 6 Safety Notice */}
        <div className="callout callout-info" role="note">
          <InfoIcon size={16} style={{ flexShrink: 0, marginTop: 2 }} />
          <span>
            <strong>Review &amp; Approval Only:</strong>{' '}
            {APPROVAL_DISCLAIMER_TEXT} Secret API keys and credentials are not
            collected during Phase 6.
          </span>
        </div>

        {/* Selected Servers Chip Bar & Generator */}
        <div className="sp-selection-bar">
          <div className="sp-selection-info">
            <span className="ai-subsection-label">
              Selected MCP Servers ({selectedServers.length})
            </span>
            {selectedServers.length > 0 ? (
              <div className="sp-chip-row">
                {selectedServers.map((server) => (
                  <span key={server.id} className="sp-selected-chip">
                    <span className="sp-selected-chip-name">
                      {server.name}
                    </span>
                    {server.packageName ? (
                      <code className="sp-selected-chip-pkg">
                        {server.packageName}
                      </code>
                    ) : null}
                  </span>
                ))}
              </div>
            ) : (
              <span className="text-caption text-muted">
                Select one or more servers in MCP Server Recommendations above
                to generate setup plans.
              </span>
            )}
          </div>

          <div className="action-row">
            {selectedServers.length > 0 && onClearSelection ? (
              <Button
                variant="ghost"
                size="sm"
                disabled={isGenerating}
                onClick={onClearSelection}
              >
                Clear Selection
              </Button>
            ) : null}
            <Button
              variant="primary"
              disabled={selectedServers.length === 0 || isGenerating}
              title={
                selectedServers.length === 0
                  ? 'Select at least one recommended MCP server above'
                  : 'Generate reviewable setup plans without installing anything'
              }
              onClick={() => void handleGeneratePlans()}
            >
              {isGenerating
                ? 'Generating…'
                : `Generate Setup Plan${selectedServers.length === 1 ? '' : 's'}`}
            </Button>
          </div>
        </div>

        {/* Errors / Success Feedback */}
        {loadError ? (
          <div className="callout ai-callout-danger" role="alert">
            <InfoIcon size={16} style={{ flexShrink: 0, marginTop: 2 }} />
            <div className="ai-callout-content">
              <strong>Failed to Load Setup Plans</strong>
              <span>{loadError}</span>
              <div className="ai-error-actions">
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={isLoading}
                  onClick={() => void loadPlans(projectId)}
                >
                  Retry Loading
                </Button>
              </div>
            </div>
          </div>
        ) : null}

        {generateError ? (
          <div className="callout ai-callout-danger" role="alert">
            <InfoIcon size={16} style={{ flexShrink: 0, marginTop: 2 }} />
            <div className="ai-callout-content">
              <strong>Setup Plan Generation Failed</strong>
              <span>{generateError}</span>
            </div>
          </div>
        ) : null}

        {generateSuccess ? (
          <div className="callout rec-callout-success" role="status">
            <CheckIcon size={16} style={{ flexShrink: 0, marginTop: 2 }} />
            <span>{generateSuccess}</span>
          </div>
        ) : null}

        {/* Status Filter Pills */}
        {plans.length > 0 ? (
          <div
            className="sp-filter-row"
            role="group"
            aria-label="Filter setup plans by status"
          >
            <span className="sp-filter-label">Status</span>
            <div className="sp-filter-pills">
              {STATUS_FILTER_OPTIONS.map((option) => {
                const count = statusCounts[option.value] ?? 0;
                const isActive = statusFilter === option.value;
                return (
                  <button
                    key={option.value}
                    type="button"
                    aria-pressed={isActive}
                    className={`sp-filter-pill ${isActive ? 'is-active' : ''}`}
                    onClick={() => setStatusFilter(option.value)}
                  >
                    {option.label} ({count})
                  </button>
                );
              })}
            </div>
          </div>
        ) : null}

        {/* Main Content */}
        {isLoading ? (
          <EmptyState
            icon={<ServerIcon size={18} />}
            title="Loading setup plans…"
            description="Fetching persisted setup plans and approval history from PostgreSQL."
          />
        ) : plans.length === 0 ? (
          <EmptyState
            icon={<ServerIcon size={18} />}
            title="No setup plans yet"
            description="Select one or more servers from MCP Server Recommendations above and click Generate Setup Plan(s) to create a reviewable Phase 6 blueprint."
          />
        ) : filteredPlans.length === 0 ? (
          <EmptyState
            icon={<ServerIcon size={18} />}
            title="No setup plans match this filter"
            description="Switch to All or another status pill to inspect existing setup plans."
            action={
              <Button
                variant="secondary"
                size="sm"
                onClick={() => setStatusFilter('all')}
              >
                Show All Plans
              </Button>
            }
          />
        ) : (
          <div className="sp-card-list" aria-label="Project setup plans">
            {filteredPlans.map((plan) => {
              const { plan_data: planData, server } = plan;
              const serverName =
                planData.server_name || server.title || server.name;
              const serverIdentifier =
                planData.server_identifier ||
                server.registry_identifier ||
                server.package_name;
              const statusMeta = STATUS_META[plan.status] ?? STATUS_META.draft;
              const complexityMeta =
                COMPLEXITY_META[plan.setup_complexity] ??
                COMPLEXITY_META.medium;
              const methodMeta =
                INSTALL_METHOD_META[plan.installation_method] ??
                INSTALL_METHOD_META.unknown;
              const missingCount = planData.missing_information.length;
              const highRiskCount = planData.required_permissions.filter(
                (perm) => perm.risk_level === 'high',
              ).length;
              const secretEnvCount = planData.required_env_vars.filter(
                (envVar) => envVar.is_secret,
              ).length;
              const cannotApprove = plan.status === 'needs_information';

              return (
                <article key={plan.id} className="sp-card">
                  <div className="sp-card-header">
                    <div className="rec-card-heading">
                      <h3 className="rec-card-name">{serverName}</h3>
                      <span className="rec-card-identifier text-mono">
                        {serverIdentifier}
                      </span>
                    </div>
                    <span className="text-caption text-muted">
                      Updated {formatTimestamp(plan.updated_at)}
                    </span>
                  </div>

                  <div className="badge-row">
                    <Badge tone={statusMeta.tone}>{statusMeta.label}</Badge>
                    <Badge tone={complexityMeta.tone}>
                      {complexityMeta.label}
                    </Badge>
                    <Badge tone={methodMeta.tone}>{methodMeta.label}</Badge>
                    {planData.installation_method_verified ? (
                      <Badge tone="success">Verified Target</Badge>
                    ) : null}
                    {missingCount > 0 ? (
                      <Badge tone="warning">
                        {missingCount} Missing Info
                      </Badge>
                    ) : null}
                    {highRiskCount > 0 ? (
                      <Badge tone="danger">
                        {highRiskCount} High-Risk Permission
                        {highRiskCount === 1 ? '' : 's'}
                      </Badge>
                    ) : null}
                    {secretEnvCount > 0 ? (
                      <Badge tone="neutral">
                        {secretEnvCount} Secret Env Var
                        {secretEnvCount === 1 ? '' : 's'}
                      </Badge>
                    ) : null}
                  </div>

                  {planData.explanation ? (
                    <p className="rec-card-explanation">
                      {planData.explanation}
                    </p>
                  ) : null}

                  <div className="sp-card-footer">
                    <span className="text-caption text-muted">
                      Target:{' '}
                      <code className="sp-inline-code">
                        {planData.installation_target || 'Unspecified'}
                      </code>
                    </span>

                    <div className="action-row">
                      <Button
                        size="sm"
                        variant="secondary"
                        onClick={() => setDetailPlanId(plan.id)}
                      >
                        View / Edit Plan
                      </Button>
                      <Button
                        size="sm"
                        variant="ghost"
                        disabled={plan.status === 'rejected'}
                        onClick={() =>
                          setQuickDecision({ plan, mode: 'reject' })
                        }
                      >
                        Reject
                      </Button>
                      <Button
                        size="sm"
                        variant="primary"
                        disabled={cannotApprove || plan.status === 'approved'}
                        title={
                          cannotApprove
                            ? 'Resolve missing information before approving this plan.'
                            : plan.status === 'approved'
                              ? 'Already approved for Phase 7.'
                              : APPROVAL_DISCLAIMER_TEXT
                        }
                        onClick={() =>
                          setQuickDecision({ plan, mode: 'approve' })
                        }
                      >
                        Approve
                      </Button>
                    </div>
                  </div>
                </article>
              );
            })}
          </div>
        )}

        <SetupPlanDetailModal
          plan={activeDetailPlan}
          open={activeDetailPlan !== null}
          onClose={() => setDetailPlanId(null)}
          onPlanUpdated={handlePlanUpdated}
        />

        <SetupPlanDecisionDialog
          plan={quickDecision?.plan ?? null}
          mode={quickDecision?.mode ?? null}
          open={quickDecision !== null && activeDetailPlan === null}
          onCancel={() => setQuickDecision(null)}
          onCompleted={(updated) => {
            handlePlanUpdated(updated);
            setQuickDecision(null);
          }}
        />
      </Card>
    </section>
  );
}
