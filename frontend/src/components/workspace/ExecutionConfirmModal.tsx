import { useEffect, useRef, useState, type ReactElement } from 'react';
import {
  ApiError,
  createExecutionJob,
  getErrorMessage,
} from '../../services';
import type {
  ExecutionJob,
  LocalAgent,
  SetupPlan,
  TargetMcpClient,
} from '../../types';
import { Badge, Button, CheckIcon, InfoIcon, Modal, Select } from '../ui';
import { INSTALL_METHOD_META, RISK_META } from './SetupPlanDetailModal';

export interface ExecutionConfirmModalProps {
  open: boolean;
  projectId: string;
  plan: SetupPlan | null;
  connectedAgents: LocalAgent[];
  onClose: () => void;
  onJobCreated: (job: ExecutionJob) => void;
}

const TARGET_CLIENT_OPTIONS: ReadonlyArray<{
  value: TargetMcpClient;
  label: string;
}> = [
  { value: 'vscode', label: 'VS Code' },
  { value: 'claude_desktop', label: 'Claude Desktop' },
  { value: 'cursor', label: 'Cursor' },
];

const EXPECTED_LOCAL_CHANGES: ReadonlyArray<string> = [
  'Install the approved server into an isolated Universal MCP Agent directory.',
  'Create a timestamped backup of the target MCP client config before making edits.',
  'Atomically write the updated JSON configuration entry (zero silent overwrites).',
];

function isAbortedError(err: unknown): boolean {
  return err instanceof ApiError && err.code === 'aborted';
}

export function ExecutionConfirmModal({
  open,
  projectId,
  plan,
  connectedAgents,
  onClose,
  onJobCreated,
}: ExecutionConfirmModalProps): ReactElement | null {
  const [targetClient, setTargetClient] = useState<TargetMcpClient>('vscode');
  const [selectedAgentId, setSelectedAgentId] = useState('');
  const [confirmed, setConfirmed] = useState(false);
  const [overwriteApproved, setOverwriteApproved] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    if (!open) return;
    setTargetClient('vscode');
    setSelectedAgentId(connectedAgents[0]?.id ?? '');
    setConfirmed(false);
    setOverwriteApproved(false);
    setSubmitting(false);
    setError(null);

    return () => {
      abortRef.current?.abort();
    };
  }, [open, plan?.id, connectedAgents]);

  if (!open || !plan) {
    return null;
  }

  const { plan_data: planData, server } = plan;
  const serverName = planData.server_name || server.title || server.name;
  const serverIdentifier =
    planData.server_identifier ||
    server.registry_identifier ||
    server.package_name ||
    server.name;
  const methodMeta =
    INSTALL_METHOD_META[plan.installation_method] ??
    INSTALL_METHOD_META.unknown;
  const highRiskPermissions = planData.required_permissions.filter(
    (perm) => perm.risk_level === 'high',
  );
  const secretEnvVars = planData.required_env_vars.filter(
    (envVar) => envVar.is_secret,
  );
  const hasConnectedAgent = connectedAgents.length > 0;

  const handleSubmit = async () => {
    if (!confirmed || submitting) return;

    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setSubmitting(true);
    setError(null);

    try {
      const payload = {
        setup_plan_id: plan.id,
        target_client: targetClient,
        overwrite_approved: overwriteApproved,
        ...(selectedAgentId ? { agent_id: selectedAgentId } : {}),
      };
      const job = await createExecutionJob(
        projectId,
        payload,
        controller.signal,
      );
      if (controller.signal.aborted) return;
      onJobCreated(job);
    } catch (err) {
      if (isAbortedError(err) || controller.signal.aborted) return;
      setError(
        getErrorMessage(err, 'Failed to create local execution job.'),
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
      onClose={submitting ? () => undefined : onClose}
      size="lg"
      title="Confirm Local MCP Setup"
      subtitle={`Review local changes before executing ${serverName}`}
      footer={
        <div className="sp-modal-footer">
          <span className="text-caption text-muted">
            {hasConnectedAgent
              ? `Ready to dispatch to ${connectedAgents.find((a) => a.id === selectedAgentId)?.name || 'connected Local Agent'}.`
              : 'No agent connected — job will queue until a Local Agent connects.'}
          </span>
          <div className="action-row">
            <Button variant="secondary" disabled={submitting} onClick={onClose}>
              Cancel
            </Button>
            <Button
              variant="primary"
              disabled={!confirmed || submitting}
              onClick={() => void handleSubmit()}
            >
              {submitting ? 'Starting…' : 'Execute Setup'}
            </Button>
          </div>
        </div>
      }
    >
      <div className="exec-confirm-body">
        {error ? (
          <div className="callout ai-callout-danger" role="alert">
            <InfoIcon size={16} style={{ flexShrink: 0, marginTop: 2 }} />
            <div className="ai-callout-content">
              <strong>Could Not Create Execution Job</strong>
              <span>{error}</span>
            </div>
          </div>
        ) : null}

        {!hasConnectedAgent ? (
          <div className="callout ai-callout-warning" role="status">
            <InfoIcon size={16} style={{ flexShrink: 0, marginTop: 2 }} />
            <span>
              <strong>No Local Agent Connected:</strong> This job will be saved
              in <code className="sp-inline-code">queued</code> status and wait
              until your Local Agent connects.
            </span>
          </div>
        ) : null}

        {/* Server Summary */}
        <section className="exec-confirm-section" aria-label="Server summary">
          <h3 className="rec-detail-heading">Approved MCP Server</h3>
          <div className="rec-meta-grid">
            <div className="rec-meta-cell">
              <span className="rec-meta-label">Server Name</span>
              <span className="rec-meta-value">
                <strong>{serverName}</strong>
              </span>
            </div>
            <div className="rec-meta-cell">
              <span className="rec-meta-label">Identifier</span>
              <span className="rec-meta-value text-mono">
                {serverIdentifier}
              </span>
            </div>
            <div className="rec-meta-cell">
              <span className="rec-meta-label">Installation Method</span>
              <div className="badge-row">
                <Badge tone={methodMeta.tone}>{methodMeta.label}</Badge>
                {planData.installation_method_verified ? (
                  <Badge tone="success">Verified Target</Badge>
                ) : (
                  <Badge tone="warning">Unverified Target</Badge>
                )}
              </div>
            </div>
            <div className="rec-meta-cell">
              <span className="rec-meta-label">Verified Target</span>
              <span className="rec-meta-value text-mono">
                {planData.installation_target || 'Unspecified'}
              </span>
            </div>
          </div>
        </section>

        {/* Target Client & Optional Agent Selector */}
        <section className="exec-confirm-section" aria-label="Target client">
          <div className="ai-controls-grid">
            <Select
              label="Target MCP Client"
              value={targetClient}
              disabled={submitting}
              options={TARGET_CLIENT_OPTIONS.map((opt) => ({
                value: opt.value,
                label: opt.label,
              }))}
              onChange={(event) =>
                setTargetClient(event.target.value as TargetMcpClient)
              }
            />
            {connectedAgents.length > 1 ? (
              <Select
                label="Target Local Agent"
                value={selectedAgentId}
                disabled={submitting}
                options={connectedAgents.map((agent) => ({
                  value: agent.id,
                  label: `${agent.name} (${agent.os_info || 'local'})`,
                }))}
                onChange={(event) => setSelectedAgentId(event.target.value)}
              />
            ) : null}
          </div>
        </section>

        {/* Permissions */}
        <section
          className="exec-confirm-section"
          aria-label="Required permissions"
        >
          <div className="split-row">
            <h3 className="rec-detail-heading">Required Permissions</h3>
            {highRiskPermissions.length > 0 ? (
              <Badge tone="danger">
                {highRiskPermissions.length} High-Risk Scope
                {highRiskPermissions.length === 1 ? '' : 's'}
              </Badge>
            ) : (
              <Badge tone="success">No High-Risk Scopes</Badge>
            )}
          </div>

          {planData.required_permissions.length === 0 ? (
            <div className="sp-empty-inline">
              <span className="text-caption text-muted">
                No elevated permission scopes declared in this setup plan.
              </span>
            </div>
          ) : (
            <div className="sp-item-list">
              {planData.required_permissions.map((perm) => {
                const riskMeta = RISK_META[perm.risk_level] ?? RISK_META.medium;
                const isHigh = perm.risk_level === 'high';
                return (
                  <div
                    key={perm.scope}
                    className={`sp-item-card ${isHigh ? 'exec-perm-high-risk' : ''}`}
                  >
                    <div className="split-row">
                      <span className="sp-perm-scope">{perm.scope}</span>
                      <div className="badge-row">
                        <Badge tone={riskMeta.tone}>{riskMeta.label}</Badge>
                        {perm.requires_explicit_review ? (
                          <Badge tone="warning">Explicit Review</Badge>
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
          )}
        </section>

        {/* Expected Local Changes */}
        <section
          className="exec-confirm-section"
          aria-label="Expected local changes"
        >
          <h3 className="rec-detail-heading">Expected Local Changes</h3>
          <ul className="exec-change-list">
            {EXPECTED_LOCAL_CHANGES.map((item) => (
              <li key={item} className="exec-change-item">
                <CheckIcon
                  size={14}
                  style={{
                    flexShrink: 0,
                    marginTop: 2,
                    color: 'var(--status-success-text)',
                  }}
                />
                <span>{item}</span>
              </li>
            ))}
          </ul>
        </section>

        {/* Required Secret Env Var Names (NO inputs ever!) */}
        {secretEnvVars.length > 0 ? (
          <section
            className="exec-confirm-section"
            aria-label="Required secret environment variables"
          >
            <div className="callout callout-info" role="note">
              <InfoIcon size={16} style={{ flexShrink: 0, marginTop: 2 }} />
              <div className="ai-callout-content">
                <strong>
                  Required Secret Environment Variable Names (Never Entered in
                  Browser)
                </strong>
                <span>
                  Provide these credentials directly in your OS keyring or local
                  environment before using the server. Do not paste API keys or
                  tokens into the browser.
                </span>
                <div className="exec-env-chip-row">
                  {secretEnvVars.map((envVar) => (
                    <span key={envVar.name} className="exec-env-chip">
                      <code className="sp-env-name">{envVar.name}</code>
                      {envVar.required ? (
                        <Badge tone="warning">Required</Badge>
                      ) : (
                        <Badge tone="neutral">Optional</Badge>
                      )}
                    </span>
                  ))}
                </div>
              </div>
            </div>
          </section>
        ) : null}

        {/* Explicit Confirmation Checkboxes */}
        <section className="exec-confirm-checks" aria-label="Confirmation">
          <label className="exec-checkbox-label">
            <input
              type="checkbox"
              className="rec-select-checkbox"
              checked={confirmed}
              disabled={submitting}
              onChange={(event) => setConfirmed(event.target.checked)}
            />
            <span>
              <strong>
                I confirm installing and configuring this approved MCP server on
                my local machine
              </strong>
            </span>
          </label>

          <label className="exec-checkbox-label exec-checkbox-optional">
            <input
              type="checkbox"
              className="rec-select-checkbox"
              checked={overwriteApproved}
              disabled={submitting}
              onChange={(event) => setOverwriteApproved(event.target.checked)}
            />
            <span>
              Allow overwriting an existing entry for this server (backup will
              be created first)
            </span>
          </label>
        </section>
      </div>
    </Modal>
  );
}
