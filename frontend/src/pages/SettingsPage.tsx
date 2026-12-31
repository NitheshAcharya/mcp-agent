import { useMemo, useState, type ReactElement } from 'react';
import '../components/mcp/mcp.css';
import {
  Badge,
  Button,
  Card,
  CheckIcon,
  InfoIcon,
  Modal,
  SectionHeader,
  Select,
  Toggle,
  type BadgeTone,
} from '../components/ui';
import { useAppState } from '../hooks';
import {
  API_BASE_URL,
  CLOUD_MODEL_OPTIONS,
  LOCAL_MODEL_OPTIONS,
} from '../services';
import type { AiProviderMode, AppearanceMode } from '../types';

const AI_PROVIDER_OPTIONS: ReadonlyArray<{
  value: AiProviderMode;
  title: string;
  description: string;
}> = [
  {
    value: 'local',
    title: 'Local Only',
    description:
      'Prefer locally hosted models for offline privacy and zero external calls.',
  },
  {
    value: 'cloud',
    title: 'Cloud Only',
    description:
      'Route future requirement analysis through hosted cloud reasoning models.',
  },
  {
    value: 'hybrid',
    title: 'Hybrid (Recommended)',
    description:
      'Combine local models for fast workspace tasks with cloud models for complex planning.',
  },
];

const APPEARANCE_OPTIONS: ReadonlyArray<{
  value: AppearanceMode;
  label: string;
}> = [
  { value: 'light', label: 'Light' },
  { value: 'dark', label: 'Dark' },
  { value: 'system', label: 'System' },
];

export function SettingsPage(): ReactElement {
  const {
    settings,
    updateSettings,
    resetLocalPreferences,
    backendHealth,
    apiReachable,
    isLoading,
    isRefreshing,
    error,
    refreshAll,
    projects,
    activityLog,
  } = useAppState();
  const [confirmResetOpen, setConfirmResetOpen] = useState(false);
  const [resetSuccessMessage, setResetSuccessMessage] = useState<string | null>(
    null,
  );

  const selectedLocalModelNote = useMemo(
    () =>
      LOCAL_MODEL_OPTIONS.find((option) => option.value === settings.localModel)
        ?.note ?? 'Selected local model preset (local UI preference).',
    [settings.localModel],
  );

  const selectedCloudModelNote = useMemo(
    () =>
      CLOUD_MODEL_OPTIONS.find((option) => option.value === settings.cloudModel)
        ?.note ?? 'Selected cloud model preset (local UI preference).',
    [settings.cloudModel],
  );

  let healthLabel = 'Checking…';
  let healthTone: BadgeTone = 'neutral';
  if (!isLoading) {
    if (!apiReachable) {
      healthLabel = 'Backend Unreachable';
      healthTone = 'danger';
    } else if (backendHealth?.database.status === 'connected') {
      healthLabel = 'Connected';
      healthTone = 'success';
    } else if (backendHealth?.database.status === 'not_configured') {
      healthLabel = 'DB Not Configured';
      healthTone = 'warning';
    } else {
      healthLabel = 'DB Unavailable';
      healthTone = 'danger';
    }
  }

  const handleConfirmReset = () => {
    resetLocalPreferences();
    setConfirmResetOpen(false);
    setResetSuccessMessage(
      'Local UI preferences were restored to default values. Backend projects and database records were not modified.',
    );
  };

  return (
    <div className="page-stack">
      <div className="page-header">
        <div className="page-header-copy">
          <div className="badge-row">
            <h1 className="page-title">Settings</h1>
            <Badge tone="neutral">Local Preferences</Badge>
          </div>
          <p className="page-subtitle">
            Inspect live backend connectivity and configure local browser UI
            preferences.
          </p>
        </div>
      </div>

      {/* Live Backend & Database Status (read-only) */}
      <Card className="section-card">
        <SectionHeader
          title="Backend & Database Status"
          description="Read-only connectivity summary reported by GET /api/v1/health."
          badge={<Badge tone={healthTone}>{healthLabel}</Badge>}
          actions={
            <Button
              size="sm"
              variant="secondary"
              disabled={isRefreshing || isLoading}
              onClick={() => void refreshAll()}
            >
              {isRefreshing ? 'Checking…' : 'Refresh Status'}
            </Button>
          }
        />

        <div className="mcp-meta-grid">
          <div className="mcp-meta-cell">
            <span className="mcp-meta-label">API Base URL</span>
            <span className="mcp-meta-value text-mono">{API_BASE_URL}</span>
          </div>
          <div className="mcp-meta-cell">
            <span className="mcp-meta-label">Service / Version</span>
            <span className="mcp-meta-value">
              {backendHealth
                ? `${backendHealth.service} v${backendHealth.version} (${backendHealth.environment})`
                : apiReachable
                  ? 'Reachable'
                  : 'Unreachable'}
            </span>
          </div>
          <div className="mcp-meta-cell">
            <span className="mcp-meta-label">Database Status</span>
            <span className="mcp-meta-value">
              {backendHealth
                ? backendHealth.database.status
                : isLoading
                  ? 'checking'
                  : 'unknown'}
            </span>
          </div>
          <div className="mcp-meta-cell">
            <span className="mcp-meta-label">Database Details</span>
            <span className="mcp-meta-value">
              {backendHealth?.database.message || error || 'Checking connectivity…'}
            </span>
          </div>
        </div>
      </Card>

      <Card className="section-card">
        <SectionHeader
          title="AI Provider & Model Selection"
          description="Select your preferred routing mode and default local/cloud model presets. Stored locally in your browser."
          badge={<Badge tone="info">Local UI Preferences</Badge>}
        />

        <div
          className="settings-provider-grid"
          role="radiogroup"
          aria-label="AI provider mode"
        >
          {AI_PROVIDER_OPTIONS.map((option) => {
            const isSelected = settings.aiProvider === option.value;
            return (
              <button
                key={option.value}
                type="button"
                role="radio"
                aria-checked={isSelected}
                className={`settings-provider-card ${isSelected ? 'is-selected' : ''}`}
                onClick={() => updateSettings({ aiProvider: option.value })}
              >
                <div className="settings-provider-title-row">
                  <span className="settings-provider-title">{option.title}</span>
                  {isSelected ? <Badge tone="info">Selected</Badge> : null}
                </div>
                <span className="settings-provider-desc">
                  {option.description}
                </span>
              </button>
            );
          })}
        </div>

        <div className="page-grid-2">
          <Select
            label="Local Model"
            value={settings.localModel}
            hint={selectedLocalModelNote}
            options={LOCAL_MODEL_OPTIONS.map((option) => ({
              value: option.value,
              label: option.label,
            }))}
            onChange={(event) =>
              updateSettings({ localModel: event.target.value })
            }
          />

          <Select
            label="Cloud Model"
            value={settings.cloudModel}
            hint={selectedCloudModelNote}
            options={CLOUD_MODEL_OPTIONS.map((option) => ({
              value: option.value,
              label: option.label,
            }))}
            onChange={(event) =>
              updateSettings({ cloudModel: event.target.value })
            }
          />
        </div>

        <div className="callout callout-info" role="note">
          <InfoIcon size={16} style={{ flexShrink: 0, marginTop: 2 }} />
          <span>
            <strong>No API Keys Stored in Browser:</strong> No real API keys,
            tokens, or database credentials are requested, rendered, or stored in
            this frontend. All secrets remain strictly on the backend environment.
          </span>
        </div>
      </Card>

      <Card className="section-card">
        <SectionHeader
          title="General Application Preferences"
          description="Customize theme appearance, interface density, confirmation prompts, and status banner visibility."
        />

        <div className="page-grid-2">
          <Select
            label="Appearance"
            value={settings.appearance}
            hint="Applies Light, Dark, or System color theme immediately."
            options={APPEARANCE_OPTIONS}
            onChange={(event) =>
              updateSettings({
                appearance: event.target.value as AppearanceMode,
              })
            }
          />
        </div>

        <div className="settings-toggle-stack settings-divider-row">
          <Toggle
            checked={settings.compactDensity}
            onChange={(checked) => updateSettings({ compactDensity: checked })}
            label="Compact Interface Density"
            description="Reduces card, control, and stack spacing for higher information density."
          />

          <Toggle
            checked={settings.confirmBeforeDisableIntegration}
            onChange={(checked) =>
              updateSettings({ confirmBeforeDisableIntegration: checked })
            }
            label="Confirm Before Disabling Integration"
            description="Shows an in-app confirmation modal before disabling an active integration on the Integrations page."
          />

          <Toggle
            checked={settings.showDemoBanners}
            onChange={(checked) => updateSettings({ showDemoBanners: checked })}
            label="Show Status Banner When Connected"
            description="Displays the top green connection banner while connected to PostgreSQL. Error and setup banners are always shown."
          />
        </div>
      </Card>

      <Card className="section-card">
        <SectionHeader
          title="Reset Local UI Preferences"
          description="Restore default theme, density, banner, and model preset selections stored in localStorage. Does not delete backend PostgreSQL records."
        />

        <div className="split-row">
          <div className="action-row">
            <Button
              variant="danger"
              onClick={() => {
                setResetSuccessMessage(null);
                setConfirmResetOpen(true);
              }}
            >
              Reset Local UI Preferences
            </Button>

            {resetSuccessMessage ? (
              <span className="settings-feedback-banner" role="status">
                <CheckIcon size={14} />
                {resetSuccessMessage}
              </span>
            ) : null}
          </div>

          <span className="text-caption text-muted">
            Backend records: {projects.length} projects · {activityLog.length}{' '}
            activity events
          </span>
        </div>
      </Card>

      <Modal
        open={confirmResetOpen}
        onClose={() => setConfirmResetOpen(false)}
        title="Reset Local UI Preferences?"
        subtitle="Restores default browser UI settings only"
        footer={
          <>
            <Button
              variant="secondary"
              onClick={() => setConfirmResetOpen(false)}
            >
              Cancel
            </Button>
            <Button variant="danger" onClick={handleConfirmReset}>
              Confirm Reset
            </Button>
          </>
        }
      >
        <p className="mcp-server-desc">
          This resets appearance, density, confirmation prompts, banner visibility,
          and model preset selections stored in your browser. Your projects and
          integrations in PostgreSQL will remain intact.
        </p>
      </Modal>
    </div>
  );
}
