import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type FormEvent,
  type ReactElement,
} from 'react';
import {
  analyzeProject,
  ApiError,
  formatTimestamp,
  getAiModels,
  getAiProviders,
  getErrorMessage,
  listProjectAnalyses,
} from '../../services';
import type {
  AiProviderId,
  AnalysisComplexity,
  AnalysisStatus,
  AnalyzeProjectPayload,
  ProjectAnalysisRecord,
  ProviderInfo,
  ProviderModel,
  ProviderStatus,
} from '../../types';
import {
  Badge,
  Button,
  Card,
  EmptyState,
  InfoIcon,
  SectionHeader,
  Select,
  SparklesIcon,
  Textarea,
  type BadgeTone,
} from '../ui';

export interface RequirementAnalysisPanelProps {
  projectId: string;
  defaultPrompt: string;
  onAnalysisSaved?: () => void;
}

interface FailedAnalysisRequest {
  projectId: string;
  payload: AnalyzeProjectPayload;
}

const PROVIDER_STATUS_META: Record<
  ProviderStatus,
  { label: string; tone: BadgeTone }
> = {
  ready: { label: 'Ready', tone: 'success' },
  not_configured: { label: 'Not Configured', tone: 'neutral' },
  unavailable: { label: 'Unavailable', tone: 'warning' },
  error: { label: 'Error', tone: 'danger' },
};

const COMPLEXITY_META: Record<
  AnalysisComplexity,
  { label: string; tone: BadgeTone }
> = {
  low: { label: 'Low Complexity', tone: 'success' },
  medium: { label: 'Medium Complexity', tone: 'warning' },
  high: { label: 'High Complexity', tone: 'danger' },
};

const ANALYSIS_STATUS_META: Record<
  AnalysisStatus,
  { label: string; tone: BadgeTone }
> = {
  completed: { label: 'Completed', tone: 'success' },
  partial: { label: 'Partial', tone: 'warning' },
};

const ERROR_CODE_LABELS: Record<string, string> = {
  provider_unavailable: 'Provider Unavailable',
  provider_auth_error: 'Provider Authentication Error',
  provider_timeout: 'Provider Request Timed Out',
  model_not_found: 'Model Not Found',
  malformed_model_response: 'Invalid AI Response Format',
  validation_error: 'Invalid Analysis Request',
  database_not_configured: 'Database Not Configured',
  database_unavailable: 'Database Unavailable',
  timeout: 'Request Timed Out',
  network_error: 'Backend Unreachable',
};

function isAbortedError(err: unknown): boolean {
  return err instanceof ApiError && err.code === 'aborted';
}

function formatCapabilityLabel(value: string): string {
  const cleaned = value.trim().replace(/[_-]+/g, ' ').replace(/\s+/g, ' ');
  if (!cleaned) return value;
  return cleaned.replace(/\b\w/g, (char) => char.toUpperCase());
}

function formatProviderName(provider: string): string {
  if (provider === 'ollama') return 'Ollama (Local)';
  if (provider === 'openai') return 'OpenAI (Cloud)';
  if (provider === 'groq') return 'Groq (Cloud)';
  if (provider === 'gemini') return 'Google Gemini (Cloud)';
  return formatCapabilityLabel(provider);
}

function chooseDefaultProvider(
  providers: ReadonlyArray<ProviderInfo>,
  defaultProvider: string,
  preferredCurrent: AiProviderId | '',
): AiProviderId | '' {
  if (providers.length === 0) return '';

  if (preferredCurrent) {
    const existing = providers.find((item) => item.provider === preferredCurrent);
    if (existing && existing.status === 'ready') {
      return existing.provider;
    }
  }

  const backendDefault = providers.find(
    (item) => item.provider === defaultProvider,
  );
  if (backendDefault && backendDefault.status === 'ready') {
    return backendDefault.provider;
  }

  const firstReady = providers.find((item) => item.status === 'ready');
  if (firstReady) {
    return firstReady.provider;
  }

  if (preferredCurrent) {
    const existing = providers.find((item) => item.provider === preferredCurrent);
    if (existing) {
      return existing.provider;
    }
  }

  return backendDefault?.provider ?? providers[0].provider;
}

function chooseDefaultModel(
  models: ReadonlyArray<ProviderModel>,
  defaultModel: string,
): string {
  if (models.length === 0) return '';
  const exactDefault = models.find((model) => model.id === defaultModel);
  if (exactDefault) return exactDefault.id;
  const firstInstalled = models.find((model) => model.installed);
  if (firstInstalled) return firstInstalled.id;
  return models[0].id;
}

function getErrorHeading(err: unknown): string {
  if (err instanceof ApiError && ERROR_CODE_LABELS[err.code]) {
    return ERROR_CODE_LABELS[err.code];
  }
  return 'Analysis Request Failed';
}

export function RequirementAnalysisPanel({
  projectId,
  defaultPrompt,
  onAnalysisSaved,
}: RequirementAnalysisPanelProps): ReactElement {
  const [providers, setProviders] = useState<ProviderInfo[]>([]);
  const [providersLoading, setProvidersLoading] = useState(true);
  const [providersError, setProvidersError] = useState<string | null>(null);
  const [selectedProvider, setSelectedProvider] = useState<AiProviderId | ''>('');

  const [models, setModels] = useState<ProviderModel[]>([]);
  const [modelsLoading, setModelsLoading] = useState(false);
  const [modelsError, setModelsError] = useState<string | null>(null);
  const [selectedModel, setSelectedModel] = useState('');

  const [promptDraft, setPromptDraft] = useState(defaultPrompt);
  const promptTouchedRef = useRef(false);
  const prevProjectIdRef = useRef(projectId);
  const selectedProviderRef = useRef<AiProviderId | ''>('');

  const [analyses, setAnalyses] = useState<ProjectAnalysisRecord[]>([]);
  const [analysesLoading, setAnalysesLoading] = useState(true);
  const [analysesError, setAnalysesError] = useState<string | null>(null);
  const [selectedAnalysisId, setSelectedAnalysisId] = useState<string>('');

  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [analysisError, setAnalysisError] = useState<{
    heading: string;
    message: string;
    code: string;
  } | null>(null);
  const [lastFailedRequest, setLastFailedRequest] =
    useState<FailedAnalysisRequest | null>(null);

  const providersAbortRef = useRef<AbortController | null>(null);
  const modelsAbortRef = useRef<AbortController | null>(null);
  const analysesAbortRef = useRef<AbortController | null>(null);
  const analyzeAbortRef = useRef<AbortController | null>(null);
  const onAnalysisSavedRef = useRef(onAnalysisSaved);

  useEffect(() => {
    onAnalysisSavedRef.current = onAnalysisSaved;
  }, [onAnalysisSaved]);

  useEffect(() => {
    selectedProviderRef.current = selectedProvider;
  }, [selectedProvider]);

  // Sync prompt cleanly when switching projects or before the user edits it
  useEffect(() => {
    if (prevProjectIdRef.current !== projectId) {
      prevProjectIdRef.current = projectId;
      promptTouchedRef.current = false;
      setPromptDraft(defaultPrompt);
      setAnalysisError(null);
      setLastFailedRequest(null);
      setIsAnalyzing(false);
      analyzeAbortRef.current?.abort();
      analyzeAbortRef.current = null;
      return;
    }

    if (!promptTouchedRef.current) {
      setPromptDraft(defaultPrompt);
    }
  }, [projectId, defaultPrompt]);

  const loadProviders = useCallback(async () => {
    providersAbortRef.current?.abort();
    const controller = new AbortController();
    providersAbortRef.current = controller;

    setProvidersLoading(true);
    setProvidersError(null);

    try {
      const response = await getAiProviders(controller.signal);
      if (controller.signal.aborted) return;

      const list = Array.isArray(response.providers) ? response.providers : [];
      setProviders(list);

      const nextProvider = chooseDefaultProvider(
        list,
        response.default_provider,
        selectedProviderRef.current,
      );
      setSelectedProvider(nextProvider);
    } catch (err) {
      if (isAbortedError(err) || controller.signal.aborted) return;
      setProviders([]);
      setSelectedProvider('');
      setProvidersError(
        getErrorMessage(err, 'Unable to load AI providers from the backend.'),
      );
    } finally {
      if (providersAbortRef.current === controller) {
        providersAbortRef.current = null;
        setProvidersLoading(false);
      }
    }
  }, []);

  const loadModelsForProvider = useCallback(
    async (providerId: AiProviderId, providerDefaultModel: string) => {
      modelsAbortRef.current?.abort();
      const controller = new AbortController();
      modelsAbortRef.current = controller;

      setModelsLoading(true);
      setModelsError(null);

      try {
        const response = await getAiModels(providerId, controller.signal);
        if (controller.signal.aborted) return;

        const list = Array.isArray(response.models) ? response.models : [];
        setModels(list);
        setSelectedModel((current) => {
          if (current && list.some((m) => m.id === current)) {
            return current;
          }
          return chooseDefaultModel(list, providerDefaultModel);
        });
      } catch (err) {
        if (isAbortedError(err) || controller.signal.aborted) return;
        setModels([]);
        setSelectedModel('');
        setModelsError(
          getErrorMessage(
            err,
            `Unable to retrieve models for ${formatProviderName(providerId)}.`,
          ),
        );
      } finally {
        if (modelsAbortRef.current === controller) {
          modelsAbortRef.current = null;
          setModelsLoading(false);
        }
      }
    },
    [],
  );

  const loadProjectAnalyses = useCallback(async (targetProjectId: string) => {
    analysesAbortRef.current?.abort();
    const controller = new AbortController();
    analysesAbortRef.current = controller;

    setAnalysesLoading(true);
    setAnalysesError(null);

    try {
      const records = await listProjectAnalyses(
        targetProjectId,
        20,
        0,
        controller.signal,
      );
      if (controller.signal.aborted) return;

      const list = Array.isArray(records) ? records : [];
      setAnalyses(list);
      setSelectedAnalysisId(list[0]?.id ?? '');
    } catch (err) {
      if (isAbortedError(err) || controller.signal.aborted) return;
      setAnalyses([]);
      setSelectedAnalysisId('');
      setAnalysesError(
        getErrorMessage(err, 'Unable to load saved requirement analyses.'),
      );
    } finally {
      if (analysesAbortRef.current === controller) {
        analysesAbortRef.current = null;
        setAnalysesLoading(false);
      }
    }
  }, []);

  // Load providers and project analysis history on mount / project switch
  useEffect(() => {
    void loadProviders();
    void loadProjectAnalyses(projectId);

    return () => {
      providersAbortRef.current?.abort();
      modelsAbortRef.current?.abort();
      analysesAbortRef.current?.abort();
      analyzeAbortRef.current?.abort();
    };
  }, [projectId, loadProviders, loadProjectAnalyses]);

  const activeProviderInfo = useMemo(
    () => providers.find((item) => item.provider === selectedProvider) ?? null,
    [providers, selectedProvider],
  );

  // Fetch models whenever the selected provider changes or refreshes
  useEffect(() => {
    if (!selectedProvider || !activeProviderInfo) {
      modelsAbortRef.current?.abort();
      setModels([]);
      setSelectedModel('');
      setModelsError(null);
      setModelsLoading(false);
      return;
    }

    if (
      activeProviderInfo.status === 'not_configured' ||
      activeProviderInfo.status === 'unavailable'
    ) {
      modelsAbortRef.current?.abort();
      setModels([]);
      setSelectedModel('');
      setModelsError(activeProviderInfo.message || null);
      setModelsLoading(false);
      return;
    }

    void loadModelsForProvider(
      selectedProvider,
      activeProviderInfo.default_model,
    );
  }, [
    selectedProvider,
    activeProviderInfo?.status,
    activeProviderInfo?.default_model,
    activeProviderInfo?.message,
    loadModelsForProvider,
  ]);

  const anyProviderReady = useMemo(
    () => providers.some((item) => item.status === 'ready'),
    [providers],
  );

  const selectedProviderReady = activeProviderInfo?.status === 'ready';

  const displayedAnalysis = useMemo(() => {
    if (analyses.length === 0) return null;
    if (selectedAnalysisId) {
      const match = analyses.find((record) => record.id === selectedAnalysisId);
      if (match) return match;
    }
    return analyses[0];
  }, [analyses, selectedAnalysisId]);

  const displayedAnalysisIndex = useMemo(() => {
    if (!displayedAnalysis) return -1;
    return analyses.findIndex((record) => record.id === displayedAnalysis.id);
  }, [analyses, displayedAnalysis]);

  const runAnalysisRequest = useCallback(
    async (targetProjectId: string, payload: AnalyzeProjectPayload) => {
      analyzeAbortRef.current?.abort();
      const controller = new AbortController();
      analyzeAbortRef.current = controller;

      setIsAnalyzing(true);
      setAnalysisError(null);

      try {
        const record = await analyzeProject(
          targetProjectId,
          payload,
          controller.signal,
        );
        if (controller.signal.aborted) return;

        setLastFailedRequest(null);
        setAnalyses((prev) => [
          record,
          ...prev.filter((item) => item.id !== record.id),
        ]);
        setSelectedAnalysisId(record.id);
        onAnalysisSavedRef.current?.();
      } catch (err) {
        if (isAbortedError(err) || controller.signal.aborted) return;
        setLastFailedRequest({ projectId: targetProjectId, payload });
        setAnalysisError({
          heading: getErrorHeading(err),
          message: getErrorMessage(
            err,
            'Requirement analysis failed. Please verify your AI provider and try again.',
          ),
          code: err instanceof ApiError ? err.code : 'analysis_error',
        });
      } finally {
        if (analyzeAbortRef.current === controller) {
          analyzeAbortRef.current = null;
          setIsAnalyzing(false);
        }
      }
    },
    [],
  );

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (isAnalyzing) {
      return;
    }
    const trimmedPrompt = promptDraft.trim();
    if (!trimmedPrompt) {
      setAnalysisError({
        heading: 'Invalid Analysis Request',
        message: 'Please enter a development goal or requirement before running analysis.',
        code: 'validation_error',
      });
      return;
    }
    if (trimmedPrompt.length > 4000) {
      setAnalysisError({
        heading: 'Invalid Analysis Request',
        message: `Requirement prompt is too long (${trimmedPrompt.length} characters). Maximum allowed is 4000 characters.`,
        code: 'validation_error',
      });
      return;
    }
    if (
      !projectId ||
      !/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(projectId)
    ) {
      setAnalysisError({
        heading: 'Project Session Not Ready',
        message: 'Select or create a valid project workspace before running analysis.',
        code: 'validation_error',
      });
      return;
    }
    if (!selectedProviderReady || !selectedProvider) {
      return;
    }

    const payload: AnalyzeProjectPayload = {
      prompt: trimmedPrompt,
      provider: selectedProvider,
    };
    if (selectedModel.trim()) {
      payload.model = selectedModel.trim();
    }

    void runAnalysisRequest(projectId, payload);
  };

  const handleRetry = () => {
    if (!lastFailedRequest || isAnalyzing) return;
    void runAnalysisRequest(
      lastFailedRequest.projectId,
      lastFailedRequest.payload,
    );
  };

  const handleProviderChange = (nextId: AiProviderId) => {
    setSelectedProvider(nextId);
    setSelectedModel('');
    setModels([]);
    setModelsError(null);
    setAnalysisError(null);
  };

  const providerOptions = useMemo(() => {
    if (providers.length === 0) {
      return [
        {
          value: '',
          label: providersLoading
            ? 'Checking providers…'
            : 'No providers available',
        },
      ];
    }
    return providers.map((provider) => ({
      value: provider.provider,
      label: `${provider.display_name} (${provider.provider_type === 'local' ? 'Local' : 'Cloud'}) — ${PROVIDER_STATUS_META[provider.status].label}`,
    }));
  }, [providers, providersLoading]);

  const modelOptions = useMemo(() => {
    if (modelsLoading) {
      return [{ value: '', label: 'Loading models…' }];
    }
    if (models.length === 0) {
      return [
        {
          value: '',
          label: selectedProviderReady
            ? 'No models reported'
            : 'Provider unavailable',
        },
      ];
    }
    return models.map((model) => ({
      value: model.id,
      label: `${model.name}${model.installed ? '' : ' (Not installed)'}`,
    }));
  }, [models, modelsLoading, selectedProviderReady]);

  const historyOptions = useMemo(
    () =>
      analyses.map((record, index) => ({
        value: record.id,
        label: `${index === 0 ? 'Latest · ' : ''}${formatProviderName(record.provider)} / ${record.model_name} · ${formatTimestamp(record.created_at)}`,
      })),
    [analyses],
  );

  const canAnalyze =
    Boolean(promptDraft.trim()) &&
    selectedProviderReady &&
    !isAnalyzing &&
    !providersLoading;

  const complexityMeta = displayedAnalysis
    ? COMPLEXITY_META[displayedAnalysis.analysis.complexity] ?? {
        label: displayedAnalysis.analysis.complexity,
        tone: 'neutral' as BadgeTone,
      }
    : null;

  const statusMeta = displayedAnalysis
    ? ANALYSIS_STATUS_META[displayedAnalysis.analysis.analysis_status] ?? {
        label: displayedAnalysis.analysis.analysis_status,
        tone: 'neutral' as BadgeTone,
      }
    : null;

  return (
    <Card className="section-card ai-analysis-card ws-premium-card">
      <SectionHeader
        title="AI Requirement Analysis"
        description="Run live requirement extraction through a configured local Ollama or cloud Groq, Google Gemini, or OpenAI backend provider and inspect persisted results."
        badge={
          <Badge tone={anyProviderReady ? 'success' : 'warning'}>
            {providersLoading
              ? 'Checking Providers…'
              : anyProviderReady
                ? 'Live AI Ready'
                : 'Provider Setup Needed'}
          </Badge>
        }
        actions={
          <Button
            size="sm"
            variant="secondary"
            disabled={providersLoading || isAnalyzing}
            onClick={() => void loadProviders()}
          >
            {providersLoading ? 'Refreshing…' : 'Refresh Providers'}
          </Button>
        }
      />

      {/* Provider Status Strip */}
      {providers.length > 0 ? (
        <div
          className="ai-provider-strip"
          role="group"
          aria-label="Available AI providers"
        >
          {providers.map((provider) => {
            const meta = PROVIDER_STATUS_META[provider.status];
            const isSelected = provider.provider === selectedProvider;
            return (
              <button
                key={provider.provider}
                type="button"
                className={[
                  'ai-provider-chip',
                  isSelected ? 'is-selected' : '',
                ]
                  .filter(Boolean)
                  .join(' ')}
                onClick={() => handleProviderChange(provider.provider)}
                aria-pressed={isSelected}
              >
                <span className="ai-provider-chip-name">
                  {provider.display_name}
                </span>
                <span className="ai-provider-chip-type">
                  {provider.provider_type}
                </span>
                <Badge tone={meta.tone}>{meta.label}</Badge>
              </button>
            );
          })}
        </div>
      ) : null}

      {/* Providers Fetch Error */}
      {providersError ? (
        <div className="callout ai-callout-danger" role="alert">
          <InfoIcon size={16} />
          <div className="ai-callout-content">
            <strong>Unable to Check AI Providers</strong>
            <span>{providersError}</span>
          </div>
        </div>
      ) : null}

      {/* No Provider Ready Setup Guidance */}
      {!providersLoading && !providersError && !anyProviderReady ? (
        <div className="callout ai-callout-warning" role="status">
          <InfoIcon size={16} />
          <div className="ai-callout-content">
            <strong>No AI Provider Is Currently Ready</strong>
            <span>
              Configure a provider on the backend server before running analysis:
            </span>
            <ul className="ai-guidance-list">
              <li>
                <strong>Local (Ollama):</strong> Start the Ollama service at the
                configured <code>OLLAMA_BASE_URL</code> in{' '}
                <code>backend/.env</code> and pull a model (for example{' '}
                <code>ollama pull llama3.2</code>).
              </li>
              <li>
                <strong>Cloud (Groq / Google Gemini / OpenAI):</strong> Configure
                the matching <code>GROQ_API_KEY</code>,{' '}
                <code>GEMINI_API_KEY</code>, or <code>OPENAI_API_KEY</code> in{' '}
                <code>backend/.env</code> and restart the FastAPI backend.
              </li>
            </ul>
            <span className="text-caption">
              API credentials are managed strictly on the backend and are never
              entered or stored in the browser.
            </span>
          </div>
        </div>
      ) : null}

      {/* Analysis Form */}
      <form
        className="workspace-form-stack"
        onSubmit={handleSubmit}
        noValidate
      >
        <div className="ai-controls-grid">
          <div className="ai-control-field">
            <Select
              label="AI Provider"
              options={providerOptions}
              value={selectedProvider}
              disabled={providersLoading || providers.length === 0 || isAnalyzing}
              onChange={(event) => {
                const value = event.target.value as AiProviderId | '';
                if (value) {
                  handleProviderChange(value);
                }
              }}
              hint={
                activeProviderInfo?.message ||
                'Selected provider executes server-side via FastAPI.'
              }
            />
          </div>

          <div className="ai-control-field">
            <Select
              label="Model"
              options={modelOptions}
              value={selectedModel}
              disabled={
                modelsLoading ||
                !selectedProviderReady ||
                models.length === 0 ||
                isAnalyzing
              }
              onChange={(event) => setSelectedModel(event.target.value)}
              hint={
                selectedProviderReady &&
                models.find((item) => item.id === selectedModel)?.description
                  ? models.find((item) => item.id === selectedModel)?.description
                  : selectedProviderReady
                    ? 'Models loaded live from the selected backend provider.'
                    : 'Model selection unlocks once the provider is ready.'
              }
            />
          </div>
        </div>

        {/* Models Warning (when selected provider isn't ready or /ai/models fails) */}
        {modelsError && anyProviderReady ? (
          <div className="callout ai-callout-warning" role="status">
            <InfoIcon size={16} />
            <div className="ai-callout-content">
              <strong>
                {activeProviderInfo
                  ? `${activeProviderInfo.display_name} Models Unavailable`
                  : 'Models Unavailable'}
              </strong>
              <span>{modelsError}</span>
            </div>
          </div>
        ) : null}

        <Textarea
          label="Requirement Prompt"
          placeholder="Describe your application, target workflows, external tools, databases, and constraints to extract structured MCP requirements..."
          rows={5}
          value={promptDraft}
          disabled={isAnalyzing}
          onChange={(event) => {
            promptTouchedRef.current = true;
            setPromptDraft(event.target.value);
            if (analysisError) {
              setAnalysisError(null);
            }
          }}
          hint="Pre-populated from your development goal. Edits here apply to this analysis run only."
        />

        {/* Analysis Request Error with Retry */}
        {analysisError ? (
          <div className="callout ai-callout-danger" role="alert">
            <InfoIcon size={16} />
            <div className="ai-callout-content">
              <strong>{analysisError.heading}</strong>
              <span>{analysisError.message}</span>
              {lastFailedRequest ? (
                <div className="ai-error-actions">
                  <Button
                    size="sm"
                    variant="secondary"
                    disabled={isAnalyzing}
                    onClick={handleRetry}
                  >
                    Retry Analysis
                  </Button>
                </div>
              ) : null}
            </div>
          </div>
        ) : null}

        <div className="workspace-save-row">
          <div className="action-row">
            <Button type="submit" variant="primary" disabled={!canAnalyze}>
              <SparklesIcon size={16} />
              {isAnalyzing ? 'Analyzing Requirements…' : 'Analyze Requirements'}
            </Button>
            {promptTouchedRef.current && promptDraft !== defaultPrompt ? (
              <Button
                size="sm"
                variant="ghost"
                disabled={isAnalyzing}
                onClick={() => {
                  promptTouchedRef.current = false;
                  setPromptDraft(defaultPrompt);
                }}
              >
                Reset to Saved Goal
              </Button>
            ) : null}
          </div>

          {activeProviderInfo ? (
            <div className="ai-selected-meta">
              <span className="text-caption text-muted">Selected:</span>
              <Badge tone={PROVIDER_STATUS_META[activeProviderInfo.status].tone}>
                {activeProviderInfo.display_name} ·{' '}
                {PROVIDER_STATUS_META[activeProviderInfo.status].label}
              </Badge>
            </div>
          ) : null}
        </div>
      </form>

      <hr className="divider" />

      {/* Saved Analysis History & Results */}
      <div className="ai-results-section">
        <div className="split-row">
          <div className="ai-results-heading-group">
            <h3 className="card-title">Analysis Results</h3>
            {displayedAnalysis ? (
              <Badge tone={displayedAnalysisIndex === 0 ? 'info' : 'neutral'}>
                {displayedAnalysisIndex === 0
                  ? 'Latest Run'
                  : `Run ${analyses.length - displayedAnalysisIndex} of ${analyses.length}`}
              </Badge>
            ) : null}
          </div>

          {analyses.length > 1 ? (
            <div className="ai-history-switcher">
              <Select
                aria-label="Select saved analysis run"
                options={historyOptions}
                value={displayedAnalysis?.id ?? ''}
                onChange={(event) => setSelectedAnalysisId(event.target.value)}
              />
            </div>
          ) : null}
        </div>

        {analysesError ? (
          <div className="callout ai-callout-danger" role="alert">
            <InfoIcon size={16} />
            <div className="ai-callout-content">
              <strong>Failed to Load Analysis History</strong>
              <span>{analysesError}</span>
            </div>
          </div>
        ) : null}

        {analysesLoading ? (
          <EmptyState
            icon={<SparklesIcon size={18} />}
            title="Loading saved analyses…"
            description="Checking PostgreSQL for prior requirement-analysis runs on this project."
          />
        ) : isAnalyzing && !displayedAnalysis ? (
          <EmptyState
            icon={<SparklesIcon size={18} />}
            title="Running requirement analysis…"
            description={`Waiting for a structured response from ${activeProviderInfo?.display_name ?? 'the selected AI provider'}. Local models may take up to a minute.`}
          />
        ) : !displayedAnalysis ? (
          <EmptyState
            icon={<SparklesIcon size={18} />}
            title="No analysis saved yet"
            description={
              anyProviderReady
                ? 'Review the requirement prompt above and click Analyze Requirements to generate and persist a structured breakdown.'
                : 'Configure Ollama, Groq, Google Gemini, or OpenAI on the backend server, then click Refresh Providers to run your first analysis.'
            }
          />
        ) : (
          <div className="ai-result-container" aria-busy={isAnalyzing}>
            {/* Summary + Classification Badges */}
            <div className="ai-summary-card">
              <div className="ai-summary-header">
                <span className="ai-subsection-label">Project Summary</span>
                <div className="badge-row">
                  <Badge tone="info">
                    {formatCapabilityLabel(
                      displayedAnalysis.analysis.project_type || 'general',
                    )}
                  </Badge>
                  {complexityMeta ? (
                    <Badge tone={complexityMeta.tone}>
                      {complexityMeta.label}
                    </Badge>
                  ) : null}
                  {statusMeta ? (
                    <Badge tone={statusMeta.tone}>{statusMeta.label}</Badge>
                  ) : null}
                </div>
              </div>
              <p className="ai-summary-text">
                {displayedAnalysis.analysis.project_summary ||
                  'No summary returned by the model.'}
              </p>
            </div>

            {/* Extracted Tags Grid */}
            <div className="ai-details-grid">
              <div className="ai-detail-block">
                <span className="ai-subsection-label">
                  Detected Technologies
                </span>
                {displayedAnalysis.analysis.technologies.length > 0 ? (
                  <div className="badge-row">
                    {displayedAnalysis.analysis.technologies.map((tech) => (
                      <Badge key={tech} tone="neutral">
                        {tech}
                      </Badge>
                    ))}
                  </div>
                ) : (
                  <span className="text-caption text-muted">
                    None explicitly specified
                  </span>
                )}
              </div>

              <div className="ai-detail-block">
                <span className="ai-subsection-label">
                  Required Capabilities
                </span>
                {displayedAnalysis.analysis.required_capabilities.length > 0 ? (
                  <div className="badge-row">
                    {displayedAnalysis.analysis.required_capabilities.map(
                      (capability) => (
                        <Badge key={capability} tone="info">
                          {formatCapabilityLabel(capability)}
                        </Badge>
                      ),
                    )}
                  </div>
                ) : (
                  <span className="text-caption text-muted">
                    None explicitly identified
                  </span>
                )}
              </div>

              <div className="ai-detail-block">
                <span className="ai-subsection-label">
                  Integration Categories
                </span>
                {displayedAnalysis.analysis.integration_categories.length >
                0 ? (
                  <div className="badge-row">
                    {displayedAnalysis.analysis.integration_categories.map(
                      (category) => (
                        <Badge key={category} tone="neutral">
                          {formatCapabilityLabel(category)}
                        </Badge>
                      ),
                    )}
                  </div>
                ) : (
                  <span className="text-caption text-muted">
                    None explicitly identified
                  </span>
                )}
              </div>
            </div>

            {/* Missing Information vs AI Assumptions */}
            <div className="ai-notes-grid">
              <div className="ai-note-panel">
                <div className="ai-note-header">
                  <span className="ai-subsection-label">
                    Missing Information
                  </span>
                  <Badge tone="neutral">
                    {displayedAnalysis.analysis.missing_information.length}
                  </Badge>
                </div>
                {displayedAnalysis.analysis.missing_information.length > 0 ? (
                  <ul className="ai-note-list">
                    {displayedAnalysis.analysis.missing_information.map(
                      (item, idx) => (
                        <li key={`${idx}-${item}`}>{item}</li>
                      ),
                    )}
                  </ul>
                ) : (
                  <span className="text-caption text-muted">
                    No missing details flagged
                  </span>
                )}
              </div>

              <div className="ai-note-panel ai-assumptions-panel">
                <div className="ai-note-header">
                  <span className="ai-subsection-label">AI Assumptions</span>
                  <Badge tone="warning">Inferred by AI</Badge>
                </div>
                <p className="ai-assumptions-disclaimer">
                  These items were inferred by the model and were not explicitly
                  required in your prompt.
                </p>
                {displayedAnalysis.analysis.assumptions.length > 0 ? (
                  <ul className="ai-note-list">
                    {displayedAnalysis.analysis.assumptions.map((item, idx) => (
                      <li key={`${idx}-${item}`}>{item}</li>
                    ))}
                  </ul>
                ) : (
                  <span className="text-caption text-muted">
                    No AI assumptions recorded
                  </span>
                )}
              </div>
            </div>

            {/* Provenance Footer */}
            <div className="ai-provenance-footer">
              <span className="ai-provenance-item">
                <strong>Provider:</strong>{' '}
                {formatProviderName(displayedAnalysis.provider)}
              </span>
              <span className="ai-provenance-item">
                <strong>Model:</strong>{' '}
                <code>{displayedAnalysis.model_name}</code>
              </span>
              <span className="ai-provenance-item">
                <strong>Saved:</strong>{' '}
                {formatTimestamp(displayedAnalysis.created_at)}
              </span>
            </div>
          </div>
        )}
      </div>
    </Card>
  );
}
