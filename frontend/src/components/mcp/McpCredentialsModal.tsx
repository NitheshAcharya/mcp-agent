import { useCallback, useEffect, useState, type FormEvent } from 'react';
import {
  ApiError,
  getErrorMessage,
  getMcpCredentialsStatus,
  updateMcpCredential,
} from '../../services';
import type { McpCredentialsStatusResponse, McpServer } from '../../types';
import {
  AlertTriangleIcon,
  Badge,
  Button,
  CheckIcon,
  InfoIcon,
  Input,
  KeyIcon,
  LockIcon,
  Modal,
  RefreshIcon,
} from '../ui';

export interface McpCredentialsModalProps {
  server: McpServer | null;
  open: boolean;
  onClose: () => void;
  onSaved?: (status: McpCredentialsStatusResponse) => void;
}

const ENV_VAR_NAME_REGEX = /^[A-Z][A-Z0-9_]*$/;

export function McpCredentialsModal({
  server,
  open,
  onClose,
  onSaved,
}: McpCredentialsModalProps) {
  const [statusData, setStatusData] =
    useState<McpCredentialsStatusResponse | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);

  const [selectedEnvVar, setSelectedEnvVar] = useState('');
  const [customEnvVar, setCustomEnvVar] = useState('');
  const [secretValue, setSecretValue] = useState('');
  const [isSaving, setIsSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [saveSuccess, setSaveSuccess] = useState<string | null>(null);

  const fetchCredentials = useCallback(
    async (serverId: string, signal?: AbortSignal) => {
      setIsLoading(true);
      setLoadError(null);
      try {
        const res = await getMcpCredentialsStatus(serverId, signal);
        if (signal?.aborted) return;
        setStatusData(res);
        if (res.requirements.length > 0) {
          setSelectedEnvVar((prev) => {
            if (prev && res.requirements.some((req) => req.name === prev)) {
              return prev;
            }
            const firstMissing = res.requirements.find(
              (req) => req.required && !req.present,
            );
            return (firstMissing ?? res.requirements[0]).name;
          });
        } else {
          setSelectedEnvVar('__custom__');
        }
      } catch (err) {
        if (
          (err instanceof ApiError && err.code === 'aborted') ||
          signal?.aborted
        ) {
          return;
        }
        setLoadError(
          getErrorMessage(err, 'Failed to load credential requirements.'),
        );
      } finally {
        if (!signal?.aborted) {
          setIsLoading(false);
        }
      }
    },
    [],
  );

  useEffect(() => {
    if (!open || !server) {
      setSecretValue('');
      setSaveError(null);
      setSaveSuccess(null);
      return;
    }

    const controller = new AbortController();
    setStatusData(null);
    setSelectedEnvVar('');
    setCustomEnvVar('');
    setSecretValue('');
    setSaveError(null);
    setSaveSuccess(null);
    void fetchCredentials(server.id, controller.signal);

    return () => {
      controller.abort();
    };
  }, [open, server, fetchCredentials]);

  if (!server) {
    return null;
  }

  const requirements = statusData?.requirements ?? [];
  const isCustomMode =
    requirements.length === 0 || selectedEnvVar === '__custom__';
  const activeEnvVarName = isCustomMode
    ? customEnvVar.trim().toUpperCase()
    : selectedEnvVar;

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setSaveError(null);
    setSaveSuccess(null);

    if (!activeEnvVarName) {
      setSaveError('Select or enter an environment variable name.');
      return;
    }
    if (!ENV_VAR_NAME_REGEX.test(activeEnvVarName)) {
      setSaveError(
        'Environment variable name must use uppercase letters, digits, and underscores (e.g. GITHUB_TOKEN).',
      );
      return;
    }
    if (!secretValue.trim()) {
      setSaveError('Enter a secret value before saving.');
      return;
    }

    setIsSaving(true);
    const valueToSubmit = secretValue;
    try {
      const updated = await updateMcpCredential(server.id, {
        env_var_name: activeEnvVarName,
        value: valueToSubmit,
      });
      setSecretValue('');
      setStatusData(updated);
      setSaveSuccess(
        `Saved ${activeEnvVarName} to local OS credential storage.`,
      );
      onSaved?.(updated);
    } catch (err) {
      setSecretValue('');
      setSaveError(
        getErrorMessage(err, `Failed to save ${activeEnvVarName}.`),
      );
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={`Credentials · ${server.name}`}
      subtitle={`${server.packageName} · Local OS credential manager`}
      size="lg"
      footer={
        <>
          <Button
            variant="secondary"
            disabled={isLoading || isSaving}
            onClick={() => void fetchCredentials(server.id)}
          >
            <RefreshIcon size={14} aria-hidden="true" />
            Refresh Status
          </Button>
          <Button variant="secondary" onClick={onClose}>
            Close
          </Button>
        </>
      }
    >
      <div className="mcp-runtime-stack">
        <div className="callout callout-info" role="note">
          <LockIcon
            size={16}
            style={{ flexShrink: 0, marginTop: 2 }}
            aria-hidden="true"
          />
          <span>
            <strong>Local-only secret storage:</strong> Secrets are stored
            locally in your OS credential manager via the Local Agent and are{' '}
            <strong>never</strong> stored in backend memory or browser storage.
          </span>
        </div>

        {statusData && !statusData.agent_connected ? (
          <div className="mcp-runtime-banner mcp-runtime-banner--warning" role="alert">
            <AlertTriangleIcon size={15} aria-hidden="true" />
            <span>
              Local Agent is currently disconnected. Connect the Local Agent to
              verify or store credentials in your OS keychain.
            </span>
          </div>
        ) : null}

        {saveSuccess ? (
          <div className="mcp-runtime-banner mcp-runtime-banner--success" role="status">
            <CheckIcon size={15} aria-hidden="true" />
            <span>{saveSuccess}</span>
          </div>
        ) : null}

        {saveError ? (
          <div className="mcp-runtime-banner mcp-runtime-banner--danger" role="alert">
            <InfoIcon size={15} aria-hidden="true" />
            <span>{saveError}</span>
          </div>
        ) : null}

        {isLoading ? (
          <div className="mcp-runtime-loading">
            Loading credential requirements from Local Agent…
          </div>
        ) : loadError ? (
          <div className="mcp-runtime-banner mcp-runtime-banner--danger" role="alert">
            <InfoIcon size={15} aria-hidden="true" />
            <span>{loadError}</span>
          </div>
        ) : (
          <>
            <section className="mcp-detail-section">
              <div className="mcp-runtime-section-head">
                <h4 className="mcp-detail-heading">
                  <KeyIcon size={13} aria-hidden="true" />
                  Environment Variables
                </h4>
                {statusData ? (
                  <Badge
                    tone={
                      statusData.missing_credentials.length > 0
                        ? 'warning'
                        : 'success'
                    }
                  >
                    {statusData.missing_credentials.length > 0
                      ? `${statusData.missing_credentials.length} missing`
                      : 'All required present'}
                  </Badge>
                ) : null}
              </div>

              {requirements.length === 0 ? (
                <div className="mcp-runtime-empty">
                  No predefined environment variables are declared for this
                  server. You can still store a custom environment variable
                  below.
                </div>
              ) : (
                <ul className="mcp-cred-list">
                  {requirements.map((req) => {
                    const isSelected =
                      !isCustomMode && selectedEnvVar === req.name;
                    return (
                      <li
                        key={req.name}
                        className={`mcp-cred-row ${
                          isSelected ? 'is-selected' : ''
                        }`}
                      >
                        <div className="mcp-cred-row-main">
                          <code className="mcp-cred-name">{req.name}</code>
                          <div className="mcp-cred-badges">
                            <Badge tone={req.required ? 'info' : 'neutral'}>
                              {req.required ? 'Required' : 'Optional'}
                            </Badge>
                            <Badge tone={req.present ? 'success' : 'warning'}>
                              {req.present
                                ? `Present in ${req.backend || 'keychain'}`
                                : 'Missing'}
                            </Badge>
                          </div>
                        </div>
                        <Button
                          variant={isSelected ? 'primary' : 'secondary'}
                          size="sm"
                          type="button"
                          onClick={() => {
                            setSelectedEnvVar(req.name);
                            setSaveError(null);
                            setSaveSuccess(null);
                          }}
                        >
                          {req.present ? 'Update' : 'Set Secret'}
                        </Button>
                      </li>
                    );
                  })}
                </ul>
              )}
            </section>

            <form className="mcp-cred-form" onSubmit={(e) => void handleSubmit(e)}>
              <div className="mcp-runtime-section-head">
                <h4 className="mcp-detail-heading">
                  Store or Update Credential
                </h4>
                {requirements.length > 0 ? (
                  <button
                    type="button"
                    className="mcp-cred-custom-toggle"
                    onClick={() => {
                      setSelectedEnvVar(
                        isCustomMode ? requirements[0].name : '__custom__',
                      );
                      setSaveError(null);
                    }}
                  >
                    {isCustomMode
                      ? 'Choose from declared list'
                      : 'Use custom variable name'}
                  </button>
                ) : null}
              </div>

              {isCustomMode ? (
                <Input
                  label="Environment Variable Name"
                  placeholder="e.g. GITHUB_PERSONAL_ACCESS_TOKEN"
                  value={customEnvVar}
                  onChange={(e) => setCustomEnvVar(e.target.value.toUpperCase())}
                  disabled={isSaving}
                  autoComplete="off"
                />
              ) : (
                <div className="mcp-cred-selected-box">
                  <span className="mcp-meta-label">Target variable</span>
                  <code className="mcp-cred-name">{selectedEnvVar}</code>
                </div>
              )}

              <Input
                type="password"
                label="Secret Value"
                placeholder="Enter secret value (never saved in browser)"
                value={secretValue}
                onChange={(e) => setSecretValue(e.target.value)}
                disabled={isSaving}
                autoComplete="new-password"
              />

              <div className="mcp-cred-form-actions">
                <Button
                  type="submit"
                  variant="primary"
                  disabled={
                    isSaving ||
                    !activeEnvVarName ||
                    !secretValue.trim() ||
                    Boolean(statusData && !statusData.agent_connected)
                  }
                >
                  <LockIcon size={14} aria-hidden="true" />
                  {isSaving ? 'Saving to Keychain…' : 'Save Secret Locally'}
                </Button>
              </div>
            </form>
          </>
        )}
      </div>
    </Modal>
  );
}
