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
  AlertTriangleIcon,
  ArrowRightIcon,
  Badge,
  BoltIcon,
  Button,
  Card,
  CheckIcon,
  EmptyState,
  Input,
  KeyIcon,
  RefreshIcon,
  ShieldIcon,
  SparklesIcon,
  Textarea,
} from '../components/ui';
import { useAppState } from '../hooks';
import {
  ApiError,
  getErrorMessage,
  getGuidedInstallStatus,
  getGuidedReadiness,
  installGuidedSetup,
  prepareGuidedSetup,
  startGuidedSetup,
} from '../services';
import type {
  GuidedEnvironmentReadiness,
  GuidedPrepareResponse,
  GuidedRecommendationItem,
  GuidedStartResponse,
  GuidedStatusResponse,
} from '../types';
import './guidedSetup.css';

const GUIDED_EXAMPLES: ReadonlyArray<{ label: string; goal: string }> = [
  {
    label: 'Connect GitHub',
    goal: 'I want to connect GitHub and analyse repositories using AI.',
  },
  {
    label: 'Inspect a Database',
    goal: 'Connect PostgreSQL so the AI can inspect tables and answer questions safely.',
  },
  {
    label: 'Work with Local Files',
    goal: 'Let the AI read and organize files in my local project folder.',
  },
  {
    label: 'Check Figma Designs',
    goal: 'Connect Figma so the AI can inspect design files and tokens.',
  },
];

const STEPS = [
  { num: 1, label: 'What do you want to connect?' },
  { num: 2, label: 'AI recommends integrations' },
  { num: 3, label: 'Review integration' },
  { num: 4, label: 'Permissions & setup' },
  { num: 5, label: 'Approve & install' },
] as const;

export const GUIDED_INITIAL_GOAL_KEY = 'uma:guided_initial_goal';

export function GuidedSetupPage(): ReactElement {
  const { activeProject, navigate, selectProject, refreshAll } = useAppState();

  const [step, setStep] = useState<1 | 2 | 3 | 4 | 5>(1);
  const [goalInput, setGoalInput] = useState('');
  const [readiness, setReadiness] = useState<GuidedEnvironmentReadiness | null>(
    null,
  );
  const [loadingReadiness, setLoadingReadiness] = useState(true);

  const [starting, setStarting] = useState(false);
  const startingRef = useRef(false);
  const [startResult, setStartResult] = useState<GuidedStartResponse | null>(
    null,
  );
  const [selectedRec, setSelectedRec] =
    useState<GuidedRecommendationItem | null>(null);

  const [preparing, setPreparing] = useState(false);
  const [prepared, setPrepared] = useState<GuidedPrepareResponse | null>(null);

  const [nonSecretValues, setNonSecretValues] = useState<
    Record<string, string>
  >({});
  const [secretValues, setSecretValues] = useState<Record<string, string>>({});

  const [installing, setInstalling] = useState(false);
  const [jobId, setJobId] = useState<string | null>(null);
  const [installStatus, setInstallStatus] =
    useState<GuidedStatusResponse | null>(null);

  const [copiedAgentCmd, setCopiedAgentCmd] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadReadiness = useCallback(async () => {
    setLoadingReadiness(true);
    try {
      const next = await getGuidedReadiness();
      setReadiness(next);
    } catch {
      // Backend might be offline; handled gracefully in UI
    } finally {
      setLoadingReadiness(false);
    }
  }, []);

  useEffect(() => {
    void loadReadiness();
  }, [loadReadiness]);

  const runStart = useCallback(
    async (goalText: string) => {
      const trimmed = goalText.trim();
      if (!trimmed || startingRef.current) return;
      startingRef.current = true;
      setError(null);
      setStarting(true);
      try {
        const res = await startGuidedSetup({
          goal: trimmed,
          projectId: activeProject?.id,
        });
        setStartResult(res);
        await refreshAll();
        selectProject(res.project.id);
        setStep(2);
      } catch (err) {
        if (err instanceof ApiError && err.code === 'timeout') {
          setError(
            'Analyzing your request and discovering integrations took longer than expected. The backend may still be warming up—please try again.',
          );
        } else {
          setError(
            getErrorMessage(
              err,
              'Could not analyze your request yet. Check that your AI provider is ready.',
            ),
          );
        }
      } finally {
        startingRef.current = false;
        setStarting(false);
      }
    },
    [activeProject?.id, refreshAll, selectProject],
  );

  // Pick up goal forwarded from DashboardPage
  useEffect(() => {
    const queued = window.sessionStorage.getItem(GUIDED_INITIAL_GOAL_KEY);
    if (queued && queued.trim()) {
      window.sessionStorage.removeItem(GUIDED_INITIAL_GOAL_KEY);
      setGoalInput(queued);
      void runStart(queued);
    }
  }, [runStart]);

  const handleStep1Submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    await runStart(goalInput);
  };

  const handleSelectRecommendation = async (rec: GuidedRecommendationItem) => {
    if (!startResult) return;
    setError(null);
    setSelectedRec(rec);
    setPreparing(true);
    try {
      const prep = await prepareGuidedSetup({
        projectId: startResult.project.id,
        serverId: rec.serverId,
      });
      setPrepared(prep);
      const initialNonSecret: Record<string, string> = {};
      for (const field of prep.requiredInputs) {
        if (!field.isSecret && field.defaultValue != null) {
          if (Array.isArray(field.defaultValue)) {
            initialNonSecret[field.key] = field.defaultValue.join(', ');
          } else {
            initialNonSecret[field.key] = String(field.defaultValue);
          }
        }
      }
      setNonSecretValues(initialNonSecret);
      setSecretValues({});
      setStep(3);
    } catch (err) {
      setError(
        getErrorMessage(err, 'Failed to prepare setup details for this integration.'),
      );
    } finally {
      setPreparing(false);
    }
  };

  const missingRequiredInput = useMemo(() => {
    if (!prepared) return false;
    return prepared.requiredInputs.some((field) => {
      if (!field.required || field.alreadyConfigured) return false;
      const val = field.isSecret
        ? secretValues[field.key]
        : nonSecretValues[field.key];
      return !val || !val.trim();
    });
  }, [nonSecretValues, prepared, secretValues]);

  const handleApproveAndInstall = async () => {
    if (!prepared) return;
    setError(null);
    setInstalling(true);
    setInstallStatus(null);
    setStep(5);

    const parsedNonSecret: Record<string, unknown> = {};
    for (const field of prepared.requiredInputs) {
      if (field.isSecret) continue;
      const rawVal = nonSecretValues[field.key];
      if (rawVal == null || !rawVal.trim()) continue;
      if (field.fieldType === 'path_list') {
        parsedNonSecret[field.key] = rawVal
          .split(',')
          .map((s) => s.trim())
          .filter(Boolean);
      } else {
        parsedNonSecret[field.key] = rawVal.trim();
      }
    }

    const credentialsToSend: Record<string, string> = {};
    for (const [key, val] of Object.entries(secretValues)) {
      if (val && val.trim()) {
        credentialsToSend[key] = val.trim();
      }
    }

    try {
      const res = await installGuidedSetup({
        projectId: prepared.projectId,
        planId: prepared.plan.id,
        nonSecretConfig: parsedNonSecret,
        credentials: credentialsToSend,
        targetClient: prepared.targetClient,
        approved: true,
      });
      setJobId(res.job.id);
      const initialStatus = await getGuidedInstallStatus(res.job.id, true);
      setInstallStatus(initialStatus);
    } catch (err) {
      setError(getErrorMessage(err, 'Failed to start installation.'));
    } finally {
      setInstalling(false);
    }
  };

  // Poll installation progress until ready / failed / cancelled
  useEffect(() => {
    if (
      !jobId ||
      !installStatus ||
      installStatus.stage === 'ready' ||
      installStatus.stage === 'failed' ||
      installStatus.stage === 'cancelled'
    ) {
      return;
    }

    const timer = window.setTimeout(() => {
      void (async () => {
        try {
          const next = await getGuidedInstallStatus(jobId, true);
          setInstallStatus(next);
          if (next.stage === 'ready') {
            await refreshAll();
          }
        } catch (err) {
          setError(getErrorMessage(err, 'Lost connection while checking progress.'));
        }
      })();
    }, 1800);

    return () => window.clearTimeout(timer);
  }, [installStatus, jobId, refreshAll]);

  return (
    <div className="page-stack guided-setup-page">
      <div className="page-header">
        <div className="page-header-copy">
          <h2 className="page-title">Guided Setup Assistant</h2>
          <p className="page-subtitle">
            Describe what you want to connect in plain English. We handle discovery,
            defaults, safety checks, and tool setup automatically.
          </p>
        </div>
        <div className="page-header-actions">
          <Button
            variant="secondary"
            disabled={loadingReadiness}
            onClick={() => void loadReadiness()}
          >
            <RefreshIcon size={15} />
            Check System
          </Button>
          {step > 1 ? (
            <Button
              variant="secondary"
              onClick={() => {
                setStep(1);
                setError(null);
              }}
            >
              Start Over
            </Button>
          ) : null}
        </div>
      </div>

      {/* 5-step progress indicator */}
      <div className="guided-stepper" aria-label="Guided setup steps">
        {STEPS.map((item) => {
          const isDone = step > item.num || (item.num === 5 && installStatus?.stage === 'ready');
          const isActive = step === item.num && !isDone;
          return (
            <div
              key={item.num}
              className={[
                'guided-step-pill',
                isActive ? 'is-active' : '',
                isDone ? 'is-done' : '',
              ]
                .filter(Boolean)
                .join(' ')}
            >
              <span className="guided-step-num">
                {isDone ? <CheckIcon size={13} /> : item.num}
              </span>
              <span>{item.label}</span>
            </div>
          );
        })}
      </div>

      {/* Automatic environment readiness bar */}
      {readiness ? (
        <div className="guided-readiness-bar">
          <div className="guided-readiness-items">
            <Badge tone={readiness.aiReady ? 'success' : 'warning'}>
              {readiness.aiReady
                ? `AI Ready (${readiness.aiProvider})`
                : 'AI Needs Setup'}
            </Badge>
            <Badge tone={readiness.localAgentConnected ? 'success' : 'warning'}>
              {readiness.localAgentConnected
                ? `Local Companion Connected`
                : 'Local Companion Offline'}
            </Badge>
            {readiness.keyringAvailable ? (
              <Badge tone="info">Secure Key Vault Active</Badge>
            ) : null}
          </div>
          {!readiness.aiReady || !readiness.localAgentConnected ? (
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem', flexWrap: 'wrap' }}>
              <span className="text-muted" style={{ fontSize: '0.84rem' }}>
                {readiness.recoveryHints[0]?.description ||
                  (!readiness.localAgentConnected
                    ? 'Start the Local Companion on your computer to install and test tools locally.'
                    : '')}
              </span>
              {!readiness.localAgentConnected ? (
                <Button
                  size="sm"
                  variant="secondary"
                  onClick={() => {
                    void navigator.clipboard
                      ?.writeText('cd local-agent && python -m local_agent.main')
                      .then(() => {
                        setCopiedAgentCmd(true);
                        window.setTimeout(() => setCopiedAgentCmd(false), 2000);
                      })
                      .catch(() => {});
                  }}
                >
                  {copiedAgentCmd ? 'Command Copied!' : 'Copy Start Command'}
                </Button>
              ) : null}
            </div>
          ) : null}
        </div>
      ) : null}

      {error ? (
        <Card className="section-card">
          <div className="guided-recovery-item">
            <div>
              <strong>Something needs attention</strong>
              <p className="text-muted" style={{ marginTop: '0.25rem' }}>
                {error}
              </p>
            </div>
            <AlertTriangleIcon size={20} />
          </div>
        </Card>
      ) : null}

      {/* STEP 1: What do you want to connect? */}
      {step === 1 ? (
        <Card className="section-card">
          <form onSubmit={handleStep1Submit}>
            <h3 style={{ marginBottom: '0.5rem' }}>
              Step 1: What do you want to connect?
            </h3>
            <p className="text-muted" style={{ marginBottom: '1rem' }}>
              Tell us your goal in everyday language — no technical terms required.
            </p>
            <Textarea
              aria-label="What do you want to connect?"
              placeholder="Example: I want to connect GitHub and analyse repositories using AI."
              value={goalInput}
              onChange={(e) => setGoalInput(e.target.value)}
              rows={4}
            />
            <div className="guided-examples">
              {GUIDED_EXAMPLES.map((ex) => (
                <button
                  key={ex.label}
                  type="button"
                  className="guided-example-chip"
                  onClick={() => setGoalInput(ex.goal)}
                >
                  {ex.label}
                </button>
              ))}
            </div>
            <div className="guided-actions-row">
              <span className="text-muted" style={{ fontSize: '0.85rem' }}>
                {starting
                  ? 'Analyzing your goal and matching safe MCP integrations (this may take up to a minute)…'
                  : 'We’ll automatically analyze your goal and find safe integrations.'}
              </span>
              <Button
                type="submit"
                variant="primary"
                disabled={starting || !goalInput.trim()}
              >
                <SparklesIcon size={16} />
                {starting ? 'Finding Integrations…' : 'Find Integrations'}
              </Button>
            </div>
          </form>
        </Card>
      ) : null}

      {/* STEP 2: AI recommends suitable integrations */}
      {step === 2 && startResult ? (
        <div className="page-stack">
          <Card className="section-card">
            <h3 style={{ marginBottom: '0.4rem' }}>
              Step 2: AI recommends suitable integrations
            </h3>
            <p style={{ marginBottom: '0.75rem' }}>
              {startResult.plainEnglishUnderstanding}
            </p>
            <div className="guided-rec-badges">
              {startResult.detectedCapabilities.map((cap) => (
                <Badge key={cap} tone="info">
                  {cap}
                </Badge>
              ))}
            </div>
          </Card>

          {startResult.recommendations.length === 0 ? (
            <Card className="section-card">
              <EmptyState
                icon={<SparklesIcon size={20} />}
                title="No matching integrations found"
                description="Try describing the tool or service you want to connect (for example, GitHub, PostgreSQL, Figma, or local files)."
                action={
                  <Button variant="primary" onClick={() => setStep(1)}>
                    Refine Your Goal
                  </Button>
                }
              />
            </Card>
          ) : (
            <div className="guided-rec-grid">
              {startResult.recommendations.map((rec) => (
                <div
                  key={rec.serverId}
                  className={[
                    'guided-rec-card',
                    rec.isRecommendedPick ? 'is-pick' : '',
                  ]
                    .filter(Boolean)
                    .join(' ')}
                >
                  <div>
                    <div className="guided-rec-head">
                      <div>
                        <h4 style={{ margin: 0 }}>{rec.title}</h4>
                        <span
                          className="text-muted"
                          style={{ fontSize: '0.82rem' }}
                        >
                          {rec.category}
                        </span>
                      </div>
                      <div className="guided-rec-badges">
                        {rec.isRecommendedPick ? (
                          <Badge tone="info">Recommended</Badge>
                        ) : null}
                        {rec.verified ? (
                          <Badge tone="success">Verified</Badge>
                        ) : null}
                      </div>
                    </div>
                    <p
                      className="text-muted"
                      style={{ marginTop: '0.625rem', fontSize: '0.9rem' }}
                    >
                      {rec.whyRecommended || rec.description}
                    </p>
                    {rec.matchedCapabilities.length > 0 ? (
                      <div
                        className="guided-rec-badges"
                        style={{ marginTop: '0.75rem' }}
                      >
                        {rec.matchedCapabilities.slice(0, 4).map((cap) => (
                          <Badge key={cap} tone="neutral">
                            {cap}
                          </Badge>
                        ))}
                      </div>
                    ) : null}
                  </div>

                  <div className="guided-actions-row">
                    <span className="text-muted" style={{ fontSize: '0.82rem' }}>
                      {rec.alreadyConnected
                        ? 'Already connected'
                        : `${rec.score}% match`}
                    </span>
                    <Button
                      variant={rec.isRecommendedPick ? 'primary' : 'secondary'}
                      disabled={preparing}
                      onClick={() => void handleSelectRecommendation(rec)}
                    >
                      {preparing && selectedRec?.serverId === rec.serverId
                        ? 'Preparing…'
                        : 'Select & Continue'}
                      <ArrowRightIcon size={15} />
                    </Button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      ) : null}

      {/* STEP 3: Review the recommended integration */}
      {step === 3 && prepared ? (
        <Card className="section-card">
          <div className="guided-rec-head">
            <div>
              <h3 style={{ marginBottom: '0.25rem' }}>
                Step 3: Review {prepared.serverTitle}
              </h3>
              <p className="text-muted">
                We automatically checked your computer and prepared safe defaults.
              </p>
            </div>
            <div className="guided-rec-badges">
              <Badge tone={prepared.verified ? 'success' : 'neutral'}>
                {prepared.verified ? 'Verified Source' : prepared.category}
              </Badge>
              <Badge tone="info">Install via {prepared.installationMethod}</Badge>
            </div>
          </div>

          <h4 style={{ marginTop: '1.25rem', marginBottom: '0.5rem' }}>
            System Readiness Checks
          </h4>
          <div className="guided-prereq-list">
            {prepared.prerequisites.map((item) => (
              <div key={item.name} className="guided-prereq-item">
                <div>
                  <strong>{item.name}</strong>
                  <p className="text-muted" style={{ fontSize: '0.86rem' }}>
                    {item.detail}
                  </p>
                  {!item.satisfied && item.recoveryHint ? (
                    <p
                      style={{
                        fontSize: '0.84rem',
                        color: '#fbbf24',
                        marginTop: '0.25rem',
                      }}
                    >
                      Fix: {item.recoveryHint}
                    </p>
                  ) : null}
                </div>
                <Badge tone={item.satisfied ? 'success' : 'warning'}>
                  {item.satisfied ? 'Ready' : 'Action Needed'}
                </Badge>
              </div>
            ))}
          </div>

          <div className="guided-actions-row">
            <Button variant="secondary" onClick={() => setStep(2)}>
              Back to Recommendations
            </Button>
            <Button variant="primary" onClick={() => setStep(4)}>
              Continue to Permissions & Setup
              <ArrowRightIcon size={15} />
            </Button>
          </div>
        </Card>
      ) : null}

      {/* STEP 4: Review required permissions and configuration */}
      {step === 4 && prepared ? (
        <div className="page-stack">
          <Card className="section-card">
            <h3 style={{ marginBottom: '0.35rem' }}>
              Step 4: Review required permissions and configuration
            </h3>
            <p className="text-muted" style={{ marginBottom: '1rem' }}>
              {prepared.securitySummary}
            </p>

            <h4 style={{ marginBottom: '0.5rem' }}>
              <ShieldIcon size={15} /> What this integration can access
            </h4>
            <div className="guided-perm-list">
              {prepared.permissions.map((perm, index) => (
                <div key={`${perm.technicalName}-${index}`} className="guided-perm-item">
                  <span>{perm.plainSummary}</span>
                  <Badge
                    tone={
                      perm.riskLevel === 'high'
                        ? 'danger'
                        : perm.riskLevel === 'medium'
                          ? 'warning'
                          : 'info'
                    }
                  >
                    {perm.riskLevel === 'high'
                      ? 'Sensitive'
                      : perm.riskLevel === 'medium'
                        ? 'Moderate'
                        : 'Standard'}
                  </Badge>
                </div>
              ))}
            </div>
          </Card>

          <Card className="section-card">
            <h4 style={{ marginBottom: '0.5rem' }}>
              <KeyIcon size={15} /> Only the details needed from you
            </h4>
            {prepared.requiredInputs.length === 0 ? (
              <p className="text-muted">
                No extra configuration or keys are needed! Everything is ready with smart defaults.
              </p>
            ) : (
              <div className="guided-prereq-list">
                {prepared.requiredInputs.map((field) => (
                  <div key={field.key} className="guided-field-group">
                    <div className="guided-rec-head">
                      <label htmlFor={`guided-input-${field.key}`}>
                        <strong>{field.label}</strong>
                        {field.required ? ' *' : ''}
                      </label>
                      {field.alreadyConfigured ? (
                        <Badge tone="success">Already saved securely</Badge>
                      ) : !field.required ? (
                        <Badge tone="neutral">Optional</Badge>
                      ) : null}
                    </div>
                    <span className="text-muted" style={{ fontSize: '0.85rem' }}>
                      {field.description}
                    </span>
                    <Input
                      id={`guided-input-${field.key}`}
                      type={field.isSecret ? 'password' : 'text'}
                      placeholder={
                        field.alreadyConfigured
                          ? 'Already saved (leave blank to keep existing)'
                          : field.placeholder
                      }
                      value={
                        field.isSecret
                          ? (secretValues[field.key] ?? '')
                          : (nonSecretValues[field.key] ?? '')
                      }
                      onChange={(e) => {
                        const val = e.target.value;
                        if (field.isSecret) {
                          setSecretValues((prev) => ({
                            ...prev,
                            [field.key]: val,
                          }));
                        } else {
                          setNonSecretValues((prev) => ({
                            ...prev,
                            [field.key]: val,
                          }));
                        }
                      }}
                    />
                    {field.helpText ? (
                      <span
                        className="text-muted"
                        style={{ fontSize: '0.8rem' }}
                      >
                        {field.helpText}
                      </span>
                    ) : null}
                  </div>
                ))}
              </div>
            )}

            <div className="guided-actions-row">
              <Button variant="secondary" onClick={() => setStep(3)}>
                Back
              </Button>
              <Button
                variant="primary"
                disabled={missingRequiredInput || !prepared.prerequisitesOk}
                onClick={() => void handleApproveAndInstall()}
              >
                Review & Approve Installation
                <ArrowRightIcon size={15} />
              </Button>
            </div>
          </Card>
        </div>
      ) : null}

      {/* STEP 5: Approve installation & automated verification */}
      {step === 5 && prepared ? (
        <Card className="section-card">
          <h3 style={{ marginBottom: '0.4rem' }}>
            Step 5: Approve & Install {prepared.serverTitle}
          </h3>
          <p className="text-muted" style={{ marginBottom: '1rem' }}>
            {installStatus?.plainMessage ??
              (installing
                ? 'Starting installation on your computer...'
                : 'Installing, verifying connection, and discovering tools...')}
          </p>

          <div className="guided-progress-track" aria-label="Setup progress">
            <div
              className={[
                'guided-progress-fill',
                installStatus?.stage === 'ready' ? 'is-ready' : '',
                installStatus?.stage === 'failed' ? 'is-failed' : '',
              ]
                .filter(Boolean)
                .join(' ')}
              style={{ width: `${installStatus?.progressPercent ?? 25}%` }}
            />
          </div>

          {installStatus?.stage === 'ready' ? (
            <div style={{ marginTop: '1.25rem' }}>
              <div className="guided-rec-badges" style={{ marginBottom: '1rem' }}>
                <Badge tone="success">Connected & Verified</Badge>
                <Badge tone="info">
                  {installStatus.toolsDiscoveredCount} Tools Ready
                </Badge>
              </div>
              <div className="guided-actions-row">
                <Button
                  variant="secondary"
                  onClick={() => navigate('integrations')}
                >
                  View Integrations
                </Button>
                <Button variant="primary" onClick={() => navigate('agent')}>
                  <BoltIcon size={15} />
                  Use in AI Assistant
                </Button>
              </div>
            </div>
          ) : null}

          {installStatus?.stage === 'failed' ? (
            <div style={{ marginTop: '1.25rem' }}>
              {installStatus.error ? (
                <p style={{ color: '#f87171', marginBottom: '0.75rem' }}>
                  {installStatus.error}
                </p>
              ) : null}
              <div className="guided-recovery-list">
                {installStatus.recoveryHints.map((hint, idx) => (
                  <div key={idx} className="guided-recovery-item">
                    <div>
                      <strong>{hint.title}</strong>
                      <p className="text-muted" style={{ fontSize: '0.86rem' }}>
                        {hint.description}
                      </p>
                      {hint.commandHint ? (
                        <code className="guided-code-hint">
                          {hint.commandHint}
                        </code>
                      ) : null}
                    </div>
                  </div>
                ))}
              </div>
              <div className="guided-actions-row">
                <Button variant="secondary" onClick={() => setStep(4)}>
                  Update Settings / Keys
                </Button>
                <Button
                  variant="primary"
                  onClick={() => void handleApproveAndInstall()}
                >
                  <RefreshIcon size={15} />
                  Retry Installation
                </Button>
              </div>
            </div>
          ) : null}
        </Card>
      ) : null}
    </div>
  );
}
