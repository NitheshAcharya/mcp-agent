import { useEffect, useState, type ReactElement } from 'react';
import './settings.css';
import {
  ActivityIcon,
  ArrowRightIcon,
  Badge,
  Button,
  Card,
  CheckIcon,
  CpuIcon,
  DashboardIcon,
  InfoIcon,
  IntegrationsIcon,
  KeyIcon,
  LayersIcon,
  LinkIcon,
  Modal,
  SectionHeader,
  Select,
  ServerIcon,
  SettingsIcon,
  ShieldIcon,
  SparklesIcon,
  Toggle,
  TrashIcon,
  type BadgeTone,
} from '../components/ui';
import { useAppState } from '../hooks';
import {
  getAiHealth,
  getAiModels,
  getAiProviders,
  getErrorMessage,
} from '../services';
import type {
  AiProviderMode,
  AppearanceMode,
  ProviderInfo,
  ProviderModel,
} from '../types';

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
    navigate,
  } = useAppState();
  const [confirmResetOpen, setConfirmResetOpen] = useState(false);
  const [resetSuccessMessage, setResetSuccessMessage] = useState<string | null>(
    null,
  );
  const [liveProviders, setLiveProviders] = useState<ProviderInfo[]>([]);
  const [liveLocalModels, setLiveLocalModels] = useState<ProviderModel[]>([]);
  const [liveCloudModels, setLiveCloudModels] = useState<ProviderModel[]>([]);
  const [aiStatusLoading, setAiStatusLoading] = useState(false);
  const [aiTesting, setAiTesting] = useState(false);
  const [aiTestResult, setAiTestResult] = useState<{
    ok: boolean;
    provider: string;
    model: string;
    message: string;
  } | null>(null);

  useEffect(() => {
    if (!apiReachable) return undefined;
    const controller = new AbortController();
    setAiStatusLoading(true);

    void (async () => {
      try {
        const providersRes = await getAiProviders(controller.signal);
        if (controller.signal.aborted) return;
        setLiveProviders(providersRes.providers);

        const ollamaAvailable = providersRes.providers.some(
          (provider) => provider.provider === 'ollama' && provider.available,
        );

        const [ollamaRes, openaiRes, groqRes, geminiRes] =
          await Promise.allSettled([
            ollamaAvailable
              ? getAiModels('ollama', controller.signal)
              : Promise.resolve({ provider: 'ollama', models: [] }),
            getAiModels('openai', controller.signal),
            getAiModels('groq', controller.signal),
            getAiModels('gemini', controller.signal),
          ]);

        if (controller.signal.aborted) return;
        if (ollamaRes.status === 'fulfilled') {
          setLiveLocalModels(ollamaRes.value.models);
        }
        const mergedCloud: ProviderModel[] = [
          ...(openaiRes.status === 'fulfilled' ? openaiRes.value.models : []),
          ...(groqRes.status === 'fulfilled' ? groqRes.value.models : []),
          ...(geminiRes.status === 'fulfilled' ? geminiRes.value.models : []),
        ];
        setLiveCloudModels(mergedCloud);
      } catch {
        // Provider status fetch failed or aborted; keep fallback UI state
      } finally {
        if (!controller.signal.aborted) {
          setAiStatusLoading(false);
        }
      }
    })();

    return () => controller.abort();
  }, [apiReachable]);

  const ollamaProvider = liveProviders.find((p) => p.provider === 'ollama');
  const cloudProviders = (['groq', 'gemini', 'openai'] as const)
    .map((providerId) =>
      liveProviders.find((provider) => provider.provider === providerId),
    )
    .filter((provider): provider is ProviderInfo => Boolean(provider));
  const activeCloudProvider =
    cloudProviders.find((provider) => provider.configured) ?? cloudProviders[0];

  const localModelOptions =
    liveLocalModels.length > 0
      ? liveLocalModels.map((m) => ({ value: m.id, label: m.name }))
      : [{ value: settings.localModel, label: settings.localModel }];

  const cloudProviderLabel = (provider: string): string => {
    if (provider === 'groq') return 'Groq';
    if (provider === 'gemini') return 'Gemini';
    if (provider === 'openai') return 'OpenAI';
    return provider;
  };

  const cloudModelOptions =
    liveCloudModels.length > 0
      ? liveCloudModels.map((m) => ({
          value: m.id,
          label: `${m.name} (${cloudProviderLabel(m.provider)})`,
        }))
      : [{ value: settings.cloudModel, label: settings.cloudModel }];

  const selectedLocalModelNote = aiStatusLoading
    ? 'Checking local Ollama models…'
    : ollamaProvider
      ? `${ollamaProvider.message}`
      : 'Connect backend to inspect local Ollama models.';

  const selectedCloudModelNote = aiStatusLoading
    ? 'Checking Groq, Gemini, and OpenAI cloud models…'
    : activeCloudProvider
      ? `${activeCloudProvider.display_name}: ${activeCloudProvider.message}`
      : 'Connect backend to inspect Groq, Gemini, or OpenAI models.';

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

  let apiSnapshotLabel = 'Checking…';
  let apiSnapshotTone: BadgeTone = 'neutral';
  if (!isLoading) {
    if (apiReachable) {
      apiSnapshotLabel = 'Reachable';
      apiSnapshotTone = 'success';
    } else {
      apiSnapshotLabel = 'Unreachable';
      apiSnapshotTone = 'danger';
    }
  }

  let databaseSnapshotLabel = 'Checking…';
  let databaseSnapshotTone: BadgeTone = 'neutral';
  if (!isLoading) {
    if (!apiReachable) {
      databaseSnapshotLabel = 'Unknown';
      databaseSnapshotTone = 'neutral';
    } else if (backendHealth?.database.status === 'connected') {
      databaseSnapshotLabel = 'Connected';
      databaseSnapshotTone = 'success';
    } else if (backendHealth?.database.status === 'not_configured') {
      databaseSnapshotLabel = 'Not configured';
      databaseSnapshotTone = 'warning';
    } else {
      databaseSnapshotLabel = 'Unavailable';
      databaseSnapshotTone = 'danger';
    }
  }

  const handleConfirmReset = () => {
    resetLocalPreferences();
    setConfirmResetOpen(false);
    setResetSuccessMessage(
      'Local UI preferences were restored to default values. Backend projects and database records were not modified.',
    );
  };

  const handleTestAiConnection = async () => {
    setAiTesting(true);
    setAiTestResult(null);
    const targetProvider =
      settings.aiProvider === 'local'
        ? 'ollama'
        : activeCloudProvider?.provider ?? 'gemini';
    const targetModel =
      settings.aiProvider === 'local'
        ? settings.localModel
        : settings.cloudModel;

    try {
      const health = await getAiHealth({
        probe: true,
        provider: targetProvider,
      });
      const matched =
        health.providers.find((p) => p.provider === targetProvider) ??
        health.providers.find((p) => p.provider === health.default_provider) ??
        health.providers[0];
      const ok = matched ? matched.status === 'ready' : health.status === 'ok';
      setAiTestResult({
        ok,
        provider: matched?.display_name ?? health.default_provider,
        model: matched?.default_model ?? targetModel,
        message:
          matched?.message ||
          (ok
            ? 'AI provider is connected and ready.'
            : 'AI provider is not configured.'),
      });
    } catch (err) {
      setAiTestResult({
        ok: false,
        provider: targetProvider,
        model: targetModel,
        message: getErrorMessage(
          err,
          'Backend is not connected. Check VITE_API_BASE_URL.',
        ),
      });
    } finally {
      setAiTesting(false);
    }
  };

  return (
    <div className="page-stack settings-page">
      <header className="settings-hero">
        <div className="settings-hero-copy">
          <div className="settings-hero-eyebrow">
            <Badge tone="neutral">Local Preferences</Badge>
            <span className="settings-hero-kicker">Workspace Configuration</span>
          </div>
          <h2 className="settings-title">Settings</h2>
          <p className="settings-subtitle">
            Inspect live backend connectivity and configure local browser UI
            preferences.
          </p>
        </div>
        <div className="settings-hero-meta" aria-label="Preference storage">
          <span className="settings-hero-meta-dot" aria-hidden="true" />
          <span>Stored in this browser only</span>
        </div>
      </header>

      <div className="settings-layout">
        <div className="settings-main">
          {/* Live Backend & Database Status (read-only) */}
          <Card
            className="section-card settings-card settings-card--health"
            padding="lg"
          >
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

            <div className="settings-meta-grid">
              <div className="settings-meta-cell">
                <span className="settings-meta-icon" aria-hidden="true">
                  <LinkIcon size={15} />
                </span>
                <div className="settings-meta-text">
                  <span className="settings-meta-label">Backend Connection</span>
                  <span className="settings-meta-value">
                    {apiReachable ? 'Connected' : 'Unreachable'}
                  </span>
                </div>
              </div>
              <div className="settings-meta-cell">
                <span className="settings-meta-icon" aria-hidden="true">
                  <ServerIcon size={15} />
                </span>
                <div className="settings-meta-text">
                  <span className="settings-meta-label">Service / Version</span>
                  <span className="settings-meta-value">
                    {backendHealth
                      ? `${backendHealth.service} v${backendHealth.version} (${backendHealth.environment})`
                      : apiReachable
                        ? 'Reachable'
                        : 'Unreachable'}
                  </span>
                </div>
              </div>
              <div className="settings-meta-cell">
                <span className="settings-meta-icon" aria-hidden="true">
                  <ShieldIcon size={15} />
                </span>
                <div className="settings-meta-text">
                  <span className="settings-meta-label">Database Status</span>
                  <span className="settings-meta-value">
                    {backendHealth
                      ? backendHealth.database.status
                      : isLoading
                        ? 'checking'
                        : 'unknown'}
                  </span>
                </div>
              </div>
              <div className="settings-meta-cell">
                <span className="settings-meta-icon" aria-hidden="true">
                  <InfoIcon size={15} />
                </span>
                <div className="settings-meta-text">
                  <span className="settings-meta-label">Database Details</span>
                  <span className="settings-meta-value settings-meta-value--muted">
                    {backendHealth?.database.message ||
                      error ||
                      'Checking connectivity…'}
                  </span>
                </div>
              </div>
            </div>

            {error ? (
              <div className="settings-error-callout" role="alert">
                <InfoIcon size={15} />
                <span>{error}</span>
              </div>
            ) : null}
          </Card>

          <Card
            className="section-card settings-card settings-card--provider"
            padding="lg"
          >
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
                    <span className="settings-provider-top">
                      <span
                        className="settings-provider-icon"
                        aria-hidden="true"
                      >
                        {option.value === 'local' ? (
                          <CpuIcon size={17} />
                        ) : option.value === 'cloud' ? (
                          <SparklesIcon size={17} />
                        ) : (
                          <LayersIcon size={17} />
                        )}
                      </span>
                      <span
                        className="settings-provider-radio"
                        aria-hidden="true"
                      >
                        <span className="settings-provider-radio-dot" />
                      </span>
                    </span>
                    <span className="settings-provider-title-row">
                      <span className="settings-provider-title">
                        {option.title}
                      </span>
                      {isSelected ? <Badge tone="info">Selected</Badge> : null}
                    </span>
                    <span className="settings-provider-desc">
                      {option.description}
                    </span>
                  </button>
                );
              })}
            </div>

            <div className="settings-model-grid">
              <Select
                label={
                  ollamaProvider && !ollamaProvider.available
                    ? 'Local Model (Ollama — Desktop Only)'
                    : 'Local Model (Ollama)'
                }
                value={settings.localModel}
                hint={selectedLocalModelNote}
                options={localModelOptions}
                onChange={(event) =>
                  updateSettings({ localModel: event.target.value })
                }
              />

              <Select
                label="Cloud Model"
                value={settings.cloudModel}
                hint={selectedCloudModelNote}
                options={cloudModelOptions}
                onChange={(event) =>
                  updateSettings({ cloudModel: event.target.value })
                }
              />
            </div>

            <div
              style={{
                display: 'flex',
                flexWrap: 'wrap',
                alignItems: 'center',
                gap: '0.75rem',
                marginTop: '0.9rem',
              }}
            >
              <Button
                variant="secondary"
                size="sm"
                disabled={!apiReachable || aiTesting}
                onClick={() => void handleTestAiConnection()}
              >
                <SparklesIcon size={14} />
                {aiTesting ? 'Testing AI connection…' : 'Test AI connection'}
              </Button>
              {aiTestResult ? (
                <div role="status" style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap' }}>
                  <Badge tone={aiTestResult.ok ? 'success' : 'danger'}>
                    {aiTestResult.ok ? 'Connected' : 'Attention Needed'}
                  </Badge>
                  <span style={{ fontSize: '0.86rem' }}>
                    <strong>{aiTestResult.provider}</strong> ({aiTestResult.model}):{' '}
                    {aiTestResult.message}
                  </span>
                </div>
              ) : null}
            </div>

            <div className="settings-callout" role="note">
              <span className="settings-callout-icon" aria-hidden="true">
                <InfoIcon size={16} />
              </span>
              <span className="settings-callout-copy">
                <strong className="settings-callout-title">
                  No API Keys Stored in Browser:
                </strong>{' '}
                No real API keys, tokens, or database credentials are requested,
                rendered, or stored in this frontend. All secrets remain strictly
                on the backend environment.
              </span>
            </div>
          </Card>

          <Card
            className="section-card settings-card settings-card--general"
            padding="lg"
          >
            <SectionHeader
              title="General Application Preferences"
              description="Customize theme appearance, interface density, confirmation prompts, and status banner visibility."
            />

            <div className="settings-appearance-row">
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

              <div className="settings-theme-previews" aria-hidden="true">
                {APPEARANCE_OPTIONS.map((option) => {
                  const isActive = settings.appearance === option.value;
                  return (
                    <div
                      key={option.value}
                      className={`settings-theme-preview ${isActive ? 'is-active' : ''}`}
                    >
                      <div
                        className={`settings-theme-preview-window settings-theme-preview-window--${option.value}`}
                      >
                        <div className="settings-theme-preview-bar">
                          <span />
                          <span />
                          <span />
                        </div>
                        <div className="settings-theme-preview-line settings-theme-preview-line--wide" />
                        <div className="settings-theme-preview-line settings-theme-preview-line--mid" />
                      </div>
                      <span className="settings-theme-preview-label">
                        {option.label}
                        {isActive ? (
                          <span className="settings-theme-preview-check">
                            <CheckIcon size={12} />
                          </span>
                        ) : null}
                      </span>
                    </div>
                  );
                })}
              </div>
            </div>

            <div className="settings-toggle-stack">
              <div className="settings-toggle-item">
                <Toggle
                  checked={settings.compactDensity}
                  onChange={(checked) =>
                    updateSettings({ compactDensity: checked })
                  }
                  label="Compact Interface Density"
                  description="Reduces card, control, and stack spacing for higher information density."
                />
              </div>

              <div className="settings-toggle-item">
                <Toggle
                  checked={settings.confirmBeforeDisableIntegration}
                  onChange={(checked) =>
                    updateSettings({
                      confirmBeforeDisableIntegration: checked,
                    })
                  }
                  label="Confirm Before Disabling Integration"
                  description="Shows an in-app confirmation modal before disabling an active integration on the Integrations page."
                />
              </div>

              <div className="settings-toggle-item">
                <Toggle
                  checked={settings.showDemoBanners}
                  onChange={(checked) =>
                    updateSettings({ showDemoBanners: checked })
                  }
                  label="Show Status Banner When Connected"
                  description="Displays the top green connection banner while connected to PostgreSQL. Error and setup banners are always shown."
                />
              </div>
            </div>
          </Card>

          <Card
            className="section-card settings-card settings-card--danger"
            padding="lg"
          >
            <SectionHeader
              title="Reset Local UI Preferences"
              description="Restore default theme, density, banner, and model preset selections stored in localStorage. Does not delete backend PostgreSQL records."
            />

            <div className="settings-reset-layout">
              <div className="settings-reset-actions">
                <Button
                  variant="danger"
                  onClick={() => {
                    setResetSuccessMessage(null);
                    setConfirmResetOpen(true);
                  }}
                >
                  <TrashIcon size={15} />
                  Reset Local UI Preferences
                </Button>

                {resetSuccessMessage ? (
                  <span className="settings-feedback-banner" role="status">
                    <CheckIcon size={14} />
                    {resetSuccessMessage}
                  </span>
                ) : null}
              </div>

              <span className="settings-records-caption">
                Backend records: {projects.length} projects ·{' '}
                {activityLog.length} activity events
              </span>
            </div>
          </Card>
        </div>

        <aside className="settings-aside" aria-label="Settings context">
          <section className="settings-aside-card">
            <div>
              <h3 className="settings-aside-title">Connection snapshot</h3>
              <p className="settings-aside-subtitle">
                Live state reported by the FastAPI backend and local browser
                storage.
              </p>
            </div>

            <div className="settings-snapshot-list">
              <div className="settings-snapshot-row">
                <span className="settings-snapshot-label">
                  <span className="settings-snapshot-icon" aria-hidden="true">
                    <ActivityIcon size={14} />
                  </span>
                  API connectivity
                </span>
                <span className="settings-snapshot-value">
                  <span
                    className={`settings-status-dot settings-status-dot--${apiSnapshotTone}`}
                    aria-hidden="true"
                  />
                  {apiSnapshotLabel}
                </span>
              </div>
              <div className="settings-snapshot-row">
                <span className="settings-snapshot-label">
                  <span className="settings-snapshot-icon" aria-hidden="true">
                    <CheckIcon size={14} />
                  </span>
                  Database
                </span>
                <span className="settings-snapshot-value">
                  <span
                    className={`settings-status-dot settings-status-dot--${databaseSnapshotTone}`}
                    aria-hidden="true"
                  />
                  {databaseSnapshotLabel}
                </span>
              </div>
              <div className="settings-snapshot-row">
                <span className="settings-snapshot-label">
                  <span className="settings-snapshot-icon" aria-hidden="true">
                    <SettingsIcon size={14} />
                  </span>
                  Local preferences
                </span>
                <span className="settings-snapshot-value">
                  <span
                    className="settings-status-dot settings-status-dot--success"
                    aria-hidden="true"
                  />
                  Saved locally
                </span>
              </div>
            </div>

            <div className="settings-snapshot-counts">
              <div className="settings-snapshot-count">
                <span className="settings-snapshot-count-value">
                  {projects.length}
                </span>
                <span className="settings-snapshot-count-label">Projects</span>
              </div>
              <div className="settings-snapshot-count">
                <span className="settings-snapshot-count-value">
                  {activityLog.length}
                </span>
                <span className="settings-snapshot-count-label">
                  Activity events
                </span>
              </div>
            </div>

            <div className="settings-link-actions">
              <button
                type="button"
                className="settings-link-btn"
                onClick={() => navigate('dashboard')}
              >
                <span className="settings-link-btn-label">
                  <DashboardIcon size={15} />
                  Open Dashboard
                </span>
                <ArrowRightIcon size={15} aria-hidden="true" />
              </button>
              <button
                type="button"
                className="settings-link-btn"
                onClick={() => navigate('integrations')}
              >
                <span className="settings-link-btn-label">
                  <IntegrationsIcon size={15} />
                  Open Integrations
                </span>
                <ArrowRightIcon size={15} aria-hidden="true" />
              </button>
            </div>
          </section>

          <section className="settings-aside-card settings-aside-card--info">
            <div>
              <h3 className="settings-aside-title">How preferences work</h3>
              <p className="settings-aside-subtitle">
                Local-only configuration with no backend side effects.
              </p>
            </div>

            <ul className="settings-info-list">
              <li className="settings-info-item">
                <span className="settings-info-icon" aria-hidden="true">
                  <SettingsIcon size={13} />
                </span>
                <span className="settings-info-copy">
                  <span className="settings-info-title">
                    Local-only browser storage
                  </span>
                  <span className="settings-info-desc">
                    Theme, density, confirmation prompts, banner visibility, and
                    model presets are stored in localStorage for this browser.
                  </span>
                </span>
              </li>
              <li className="settings-info-item">
                <span className="settings-info-icon" aria-hidden="true">
                  <KeyIcon size={13} />
                </span>
                <span className="settings-info-copy">
                  <span className="settings-info-title">No API keys here</span>
                  <span className="settings-info-desc">
                    No API keys, tokens, or database credentials are requested,
                    rendered, or stored in the frontend.
                  </span>
                </span>
              </li>
              <li className="settings-info-item">
                <span className="settings-info-icon" aria-hidden="true">
                  <ShieldIcon size={13} />
                </span>
                <span className="settings-info-copy">
                  <span className="settings-info-title">No database writes</span>
                  <span className="settings-info-desc">
                    Changing or resetting preferences never modifies PostgreSQL
                    projects, integrations, or activity records.
                  </span>
                </span>
              </li>
            </ul>
          </section>
        </aside>
      </div>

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
        <p className="settings-modal-copy">
          This resets appearance, density, confirmation prompts, banner
          visibility, and model preset selections stored in your browser. Your
          projects and integrations in PostgreSQL will remain intact.
        </p>
      </Modal>
    </div>
  );
}
