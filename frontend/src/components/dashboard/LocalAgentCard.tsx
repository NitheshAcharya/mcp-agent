import { useState, type ReactElement } from 'react';
import {
  API_BASE_URL,
  createAgentPairCode,
  formatTimestamp,
  getErrorMessage,
} from '../../services';
import type { AgentsStatusResponse } from '../../types';
import {
  AlertTriangleIcon,
  ArrowRightIcon,
  Badge,
  Button,
  Card,
  ClockIcon,
  CpuIcon,
  RefreshIcon,
} from '../ui';
import {
  deriveAgentState,
  getAgentCapabilityNames,
  getAgentDisplayStatus,
} from './dashboardMeta';

export interface LocalAgentCardProps {
  agentsStatus: AgentsStatusResponse | null;
  loading: boolean;
  error: string | null;
  isBackendReady: boolean;
  onRetry: () => void;
  onOpenExecution: () => void;
}

export function LocalAgentCard({
  agentsStatus,
  loading,
  error,
  isBackendReady,
  onRetry,
  onOpenExecution,
}: LocalAgentCardProps): ReactElement {
  const [copiedCmd, setCopiedCmd] = useState(false);
  const [pairingLoading, setPairingLoading] = useState(false);
  const [pairCode, setPairCode] = useState<string | null>(null);
  const [pairError, setPairError] = useState<string | null>(null);
  const state = deriveAgentState(agentsStatus, loading, error);
  const agents = agentsStatus?.agents ?? [];
  const connectedCount = agentsStatus?.connected_count ?? 0;
  const activeConnected =
    connectedCount || agents.filter((agent) => agent.is_connected).length;
  const quickStartCmd = pairCode
    ? `uvx --from "git+https://github.com/NitheshAcharya/mcp-agent.git#subdirectory=local-agent" universal-mcp-local-agent --pair ${pairCode} --url "${API_BASE_URL}"`
    : `uvx --from "git+https://github.com/NitheshAcharya/mcp-agent.git#subdirectory=local-agent" universal-mcp-local-agent --url "${API_BASE_URL}"`;

  const handleGeneratePairCommand = async () => {
    setPairingLoading(true);
    setPairError(null);
    setCopiedCmd(false);
    try {
      const res = await createAgentPairCode();
      setPairCode(res.code);
    } catch (err) {
      setPairError(
        getErrorMessage(err, 'Could not generate a pairing command.'),
      );
    } finally {
      setPairingLoading(false);
    }
  };

  const handleCopyCommand = async () => {
    try {
      await navigator.clipboard.writeText(quickStartCmd);
      setCopiedCmd(true);
      window.setTimeout(() => setCopiedCmd(false), 2000);
    } catch {
      // Clipboard API unavailable in non-secure contexts
    }
  };

  return (
    <Card className="dash-panel-card dash-agent-card" padding="md">
      <div className="dash-card-head">
        <div className="dash-card-title-group">
          <span className="dash-icon-box dash-icon-green" aria-hidden="true">
            <CpuIcon size={16} />
          </span>
          <div>
            <h3 className="dash-card-title">Local Agent</h3>
            <p className="dash-card-subtitle">
              Outbound execution runtime for approved setup plans.
            </p>
          </div>
        </div>
        <Badge tone={state.tone}>{state.label}</Badge>
      </div>

      {loading && !agentsStatus ? (
        <div className="dash-loading-panel" aria-busy="true">
          <span className="dash-skeleton-line is-title" aria-hidden="true" />
          <span className="dash-skeleton-line" aria-hidden="true" />
          <span className="dash-skeleton-block" aria-hidden="true" />
          <span className="sr-only">Checking Local Agent status…</span>
        </div>
      ) : !isBackendReady ? (
        <div className="dash-panel-state" role="status">
          <AlertTriangleIcon size={18} />
          <div>
            <span className="dash-panel-state-title">
              Local Agent status unavailable
            </span>
            <span className="dash-panel-state-copy">
              Connect to the FastAPI backend and PostgreSQL to check registered
              agents.
            </span>
          </div>
        </div>
      ) : state.kind === 'error' ? (
        <div className="dash-panel-state is-error" role="alert">
          <AlertTriangleIcon size={18} />
          <div>
            <span className="dash-panel-state-title">
              Local Agent unavailable
            </span>
            <span className="dash-panel-state-copy">{state.detail}</span>
          </div>
          <Button size="sm" variant="secondary" onClick={onRetry}>
            <RefreshIcon size={14} />
            Retry
          </Button>
        </div>
      ) : state.kind === 'not_configured' ? (
        <div className="dash-panel-state" role="status">
          <AlertTriangleIcon size={18} />
          <div>
            <span className="dash-panel-state-title">
              Local Agent not configured
            </span>
            <span className="dash-panel-state-copy">{state.detail}</span>
          </div>
        </div>
      ) : agents.length === 0 ? (
        <div className="dash-panel-state" role="status">
          <CpuIcon size={18} />
          <div>
            <span className="dash-panel-state-title">
              No Local Agent connected
            </span>
            <span className="dash-panel-state-copy">
              Start the Local Agent service to execute approved setup plans.
            </span>
          </div>
        </div>
      ) : (
        <>
          <div className="dash-agent-summary">
            <span className="dash-agent-summary-value">
              {connectedCount || agents.filter((agent) => agent.is_connected).length}
            </span>
            <span className="dash-agent-summary-label">
              connected · {agents.length} registered
            </span>
          </div>

          <ul className="dash-agent-list">
            {agents.map((agent) => {
              const display = getAgentDisplayStatus(agent);
              const capabilities = getAgentCapabilityNames(agent.capabilities);
              return (
                <li key={agent.id} className="dash-agent-item">
                  <div className="dash-agent-head">
                    <div className="dash-agent-identity">
                      <span
                        className="dash-icon-box dash-icon-violet dash-icon-sm"
                        aria-hidden="true"
                      >
                        <CpuIcon size={14} />
                      </span>
                      <span className="dash-agent-name">
                        {agent.name || 'Unnamed Agent'}
                      </span>
                    </div>
                    <Badge tone={display.tone}>{display.label}</Badge>
                  </div>
                  <div className="dash-agent-meta">
                    <span className="dash-agent-meta-item">
                      <span className="dash-agent-meta-key">Version</span>
                      <span className="dash-agent-meta-value">
                        {agent.agent_version
                          ? `v${agent.agent_version}`
                          : 'Unknown'}
                      </span>
                    </span>
                    <span className="dash-agent-meta-item">
                      <span className="dash-agent-meta-key">OS</span>
                      <span className="dash-agent-meta-value">
                        {agent.os_info || 'Unknown'}
                      </span>
                    </span>
                    <span className="dash-agent-meta-item">
                      <span className="dash-agent-meta-key">
                        <ClockIcon size={11} />
                        Heartbeat
                      </span>
                      <span className="dash-agent-meta-value">
                        {agent.last_heartbeat_at
                          ? formatTimestamp(agent.last_heartbeat_at)
                          : 'Never'}
                      </span>
                    </span>
                  </div>
                  {capabilities.length > 0 ? (
                    <div
                      className="mcp-tag-list"
                      aria-label={`Capabilities for ${agent.name || 'agent'}`}
                    >
                      {capabilities.map((capability) => (
                        <span
                          key={capability}
                          className="mcp-capability-tag"
                        >
                          {capability}
                        </span>
                      ))}
                    </div>
                  ) : (
                    <span className="text-caption text-muted">
                      No capabilities advertised.
                    </span>
                  )}
                </li>
              );
            })}
          </ul>
        </>
      )}

      {isBackendReady && !loading && activeConnected === 0 ? (
        <div
          style={{
            marginTop: '0.75rem',
            padding: '0.75rem',
            borderRadius: '8px',
            border: '1px solid var(--border-default)',
            background: 'var(--bg-subtle)',
            display: 'flex',
            flexDirection: 'column',
            gap: '0.5rem',
          }}
        >
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              gap: '0.5rem',
              flexWrap: 'wrap',
            }}
          >
            <strong style={{ fontSize: '0.84rem' }}>
              Connect Your Local Agent (Optional for Cloud Analysis)
            </strong>
            <Button
              size="sm"
              variant="primary"
              disabled={pairingLoading}
              onClick={() => void handleGeneratePairCommand()}
            >
              {pairingLoading
                ? 'Generating…'
                : pairCode
                  ? 'New Pairing Code'
                  : 'Generate Pairing Command'}
            </Button>
          </div>
          <span className="text-caption text-muted">
            {pairCode
              ? 'Run this one-time command anywhere with uv (no repo download needed, expires in 5 minutes):'
              : 'Click "Generate Pairing Command" for a one-time command that connects your computer automatically.'}
          </span>
          {pairError ? (
            <span style={{ color: '#f87171', fontSize: '0.82rem' }}>
              {pairError}
            </span>
          ) : null}
          {pairCode ? (
            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                gap: '0.5rem',
                flexWrap: 'wrap',
              }}
            >
              <code style={{ fontSize: '0.78rem', wordBreak: 'break-all' }}>
                {quickStartCmd}
              </code>
              <Button size="sm" variant="secondary" onClick={() => void handleCopyCommand()}>
                {copiedCmd ? 'Copied!' : 'Copy Command'}
              </Button>
            </div>
          ) : null}
        </div>
      ) : null}

      <div className="dash-card-footer-row">
        <Button size="sm" variant="secondary" onClick={onOpenExecution}>
          Open execution monitor
          <ArrowRightIcon size={13} />
        </Button>
        {isBackendReady && !loading && !error ? (
          <Button size="sm" variant="ghost" onClick={onRetry}>
            <RefreshIcon size={13} />
            Refresh status
          </Button>
        ) : null}
      </div>
    </Card>
  );
}
