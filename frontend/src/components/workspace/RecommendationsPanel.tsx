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
  discoverMcpServers,
  formatTimestamp,
  getErrorMessage,
  getProjectRecommendations,
} from '../../services';
import type {
  DiscoveryResultResponse,
  DiscoverySourceStatus,
  ProjectRecommendationsResponse,
  RecommendationItem,
  SelectedServerSummary,
} from '../../types';
import {
  Badge,
  Button,
  Card,
  DiscoverIcon,
  EmptyState,
  InfoIcon,
  SectionHeader,
  SparklesIcon,
  type BadgeTone,
} from '../ui';
import {
  clampScore,
  formatDiscoveryLabel,
  formatScoreValue,
  getMatchTypeMeta,
  getRegistrySourceLabel,
  getSafeExternalUrl,
  getVerificationMeta,
  RecommendationDetailModal,
} from './RecommendationDetailModal';

export interface RecommendationsPanelProps {
  projectId: string;
  analysisRevision?: number;
  onDiscoveryCompleted?: () => void;
  selectedServerIds?: string[];
  onToggleSelectServer?: (
    serverId: string,
    serverMeta?: SelectedServerSummary,
  ) => void;
  onOpenSetupPlanning?: () => void;
}

const SOURCE_STATUS_META: Record<
  DiscoverySourceStatus,
  { label: string; tone: BadgeTone; description: string }
> = {
  live_registry: {
    label: 'Live MCP Registry',
    tone: 'success',
    description:
      'Recommendations were generated using live results from the official MCP Registry.',
  },
  registry_partial: {
    label: 'Partial Registry Results',
    tone: 'warning',
    description:
      'Some official MCP Registry queries succeeded while others failed or timed out. Local catalog entries supplemented the ranking.',
  },
  catalog_fallback: {
    label: 'Catalog Fallback — Registry Unavailable',
    tone: 'warning',
    description:
      'The official MCP Registry could not be reached. Results were ranked from the local PostgreSQL catalog only.',
  },
};

function isAbortedError(err: unknown): boolean {
  return err instanceof ApiError && err.code === 'aborted';
}

export function RecommendationsPanel({
  projectId,
  analysisRevision = 0,
  onDiscoveryCompleted,
  selectedServerIds = [],
  onToggleSelectServer,
  onOpenSetupPlanning,
}: RecommendationsPanelProps): ReactElement {
  const [data, setData] = useState<ProjectRecommendationsResponse | null>(null);
  const [lastDiscovery, setLastDiscovery] =
    useState<DiscoveryResultResponse | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  const [isDiscovering, setIsDiscovering] = useState(false);
  const [discoverError, setDiscoverError] = useState<string | null>(null);

  const [selectedRecommendation, setSelectedRecommendation] =
    useState<RecommendationItem | null>(null);

  const loadAbortRef = useRef<AbortController | null>(null);
  const discoverAbortRef = useRef<AbortController | null>(null);
  const prevProjectIdRef = useRef(projectId);
  const onDiscoveryCompletedRef = useRef(onDiscoveryCompleted);

  useEffect(() => {
    onDiscoveryCompletedRef.current = onDiscoveryCompleted;
  }, [onDiscoveryCompleted]);

  const loadRecommendations = useCallback(async (targetProjectId: string) => {
    loadAbortRef.current?.abort();
    const controller = new AbortController();
    loadAbortRef.current = controller;

    setIsLoading(true);
    setLoadError(null);

    try {
      const response = await getProjectRecommendations(
        targetProjectId,
        controller.signal,
      );
      if (controller.signal.aborted) return;
      setData(response);
    } catch (err) {
      if (isAbortedError(err) || controller.signal.aborted) return;
      setLoadError(
        getErrorMessage(
          err,
          'Unable to load MCP server recommendations for this project.',
        ),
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
      discoverAbortRef.current?.abort();
      discoverAbortRef.current = null;
      setIsDiscovering(false);
      setDiscoverError(null);
      setLastDiscovery(null);
      setSelectedRecommendation(null);
      setData(null);
    }

    void loadRecommendations(projectId);

    return () => {
      loadAbortRef.current?.abort();
      discoverAbortRef.current?.abort();
    };
  }, [projectId, analysisRevision, loadRecommendations]);

  const runDiscovery = useCallback(async () => {
    discoverAbortRef.current?.abort();
    const controller = new AbortController();
    discoverAbortRef.current = controller;

    setIsDiscovering(true);
    setDiscoverError(null);

    try {
      const result = await discoverMcpServers(
        projectId,
        {
          include_catalog: true,
          use_registry: true,
        },
        controller.signal,
      );
      if (controller.signal.aborted) return;

      setLastDiscovery(result);
      setData((prev) => ({
        project_id: result.project_id,
        analysis_id: result.analysis_id,
        analysis_summary: result.analysis_summary,
        required_capabilities: prev?.required_capabilities ?? [],
        uncovered_capabilities: result.uncovered_capabilities,
        generated_at: result.generated_at,
        recommendations: result.recommendations,
      }));
      onDiscoveryCompletedRef.current?.();
    } catch (err) {
      if (isAbortedError(err) || controller.signal.aborted) return;
      setDiscoverError(
        getErrorMessage(
          err,
          'MCP server discovery failed. Verify the backend API and try again.',
        ),
      );
    } finally {
      if (discoverAbortRef.current === controller) {
        discoverAbortRef.current = null;
        setIsDiscovering(false);
      }
    }
  }, [projectId]);

  const sortedRecommendations = useMemo(() => {
    const items = data?.recommendations ?? [];
    return [...items].sort((a, b) => a.rank - b.rank);
  }, [data?.recommendations]);

  const hasAnalysis = Boolean(data?.analysis_id);
  const requiredCapabilities = data?.required_capabilities ?? [];
  const uncoveredCapabilities = data?.uncovered_capabilities ?? [];
  const sourceStatusMeta = lastDiscovery
    ? SOURCE_STATUS_META[lastDiscovery.source_status]
    : null;

  const headerBadge = useMemo<{ label: string; tone: BadgeTone }>(() => {
    if (sourceStatusMeta) {
      return { label: sourceStatusMeta.label, tone: sourceStatusMeta.tone };
    }
    if (isLoading) {
      return { label: 'Loading…', tone: 'neutral' };
    }
    if (!hasAnalysis) {
      return { label: 'Analysis Required', tone: 'neutral' };
    }
    if (sortedRecommendations.length > 0) {
      return {
        label: `${sortedRecommendations.length} Recommendation${sortedRecommendations.length === 1 ? '' : 's'}`,
        tone: 'info',
      };
    }
    return { label: 'Ready to Discover', tone: 'neutral' };
  }, [sourceStatusMeta, isLoading, hasAnalysis, sortedRecommendations.length]);

  const hasRunDiscovery = Boolean(data?.generated_at || lastDiscovery);
  const selectedIdSet = useMemo(
    () => new Set(selectedServerIds),
    [selectedServerIds],
  );

  const handleOpenSetupPlanning = useCallback(() => {
    if (onOpenSetupPlanning) {
      onOpenSetupPlanning();
      return;
    }
    const target = document.getElementById('setup-plans-section');
    target?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }, [onOpenSetupPlanning]);

  return (
    <Card className="section-card rec-panel-card">
      <SectionHeader
        title="MCP Server Recommendations"
        description="Discover candidate MCP servers from the official MCP Registry and local catalog, scored transparently against your saved requirement analysis."
        badge={<Badge tone={headerBadge.tone}>{headerBadge.label}</Badge>}
        actions={
          <div className="action-row">
            <Button
              variant="secondary"
              size="sm"
              disabled={isLoading || isDiscovering}
              onClick={() => void loadRecommendations(projectId)}
            >
              Refresh
            </Button>
            <Button
              variant="primary"
              disabled={isLoading || isDiscovering || !hasAnalysis}
              title={
                hasAnalysis
                  ? 'Query the official MCP Registry and rank matching servers'
                  : 'Run AI Requirement Analysis first to unlock MCP discovery'
              }
              onClick={() => void runDiscovery()}
            >
              <DiscoverIcon size={16} />
              {isDiscovering
                ? 'Discovering…'
                : hasRunDiscovery
                  ? 'Re-run Discovery'
                  : 'Discover MCP Servers'}
            </Button>
          </div>
        }
      />

      {/* Load Error */}
      {loadError ? (
        <div className="callout ai-callout-danger" role="alert">
          <InfoIcon size={16} />
          <div className="ai-callout-content">
            <strong>Failed to Load Recommendations</strong>
            <span>{loadError}</span>
            <div className="ai-error-actions">
              <Button
                size="sm"
                variant="secondary"
                disabled={isLoading}
                onClick={() => void loadRecommendations(projectId)}
              >
                Retry Loading
              </Button>
            </div>
          </div>
        </div>
      ) : null}

      {/* Discover Error */}
      {discoverError ? (
        <div className="callout ai-callout-danger" role="alert">
          <InfoIcon size={16} />
          <div className="ai-callout-content">
            <strong>Discovery Request Failed</strong>
            <span>{discoverError}</span>
            {hasAnalysis ? (
              <div className="ai-error-actions">
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={isDiscovering}
                  onClick={() => void runDiscovery()}
                >
                  Retry Discovery
                </Button>
              </div>
            ) : null}
          </div>
        </div>
      ) : null}

      {/* Discovering Progress Banner */}
      {isDiscovering ? (
        <div className="rec-progress-banner" role="status" aria-live="polite">
          <div className="split-row">
            <span className="rec-progress-title">
              Discovering MCP servers from the official MCP Registry…
            </span>
            <Badge tone="info">In Progress</Badge>
          </div>
          <div className="rec-progress-track" aria-hidden="true">
            <div className="rec-progress-indeterminate" />
          </div>
          <span className="text-caption text-secondary">
            Querying registry entries, deduplicating against your PostgreSQL
            catalog, and calculating explainable relevance scores.
          </span>
        </div>
      ) : null}

      {/* Honest Source Status & Warnings Banner */}
      {lastDiscovery && sourceStatusMeta ? (
        <div
          className={[
            'callout',
            lastDiscovery.source_status === 'live_registry'
              ? 'rec-callout-success'
              : 'ai-callout-warning',
          ].join(' ')}
          role="status"
        >
          <InfoIcon size={16} style={{ flexShrink: 0, marginTop: 2 }} />
          <div className="ai-callout-content">
            <div className="badge-row">
              <strong>Discovery Source:</strong>
              <Badge tone={sourceStatusMeta.tone}>
                {sourceStatusMeta.label}
              </Badge>
            </div>
            <span>{sourceStatusMeta.description}</span>
            <div className="rec-discovery-metrics">
              <span>
                <strong>{lastDiscovery.discovered_count}</strong> discovered
              </span>
              <span>
                <strong>{lastDiscovery.persisted_servers_count}</strong>{' '}
                persisted
              </span>
              <span>
                <strong>{lastDiscovery.evaluated_candidates_count}</strong>{' '}
                evaluated
              </span>
              <span>
                <strong>{lastDiscovery.excluded_count}</strong> excluded
              </span>
            </div>
            {lastDiscovery.registry_queries.length > 0 ? (
              <div className="rec-query-row">
                <span className="text-caption">Queries:</span>
                {lastDiscovery.registry_queries.map((query) => (
                  <code key={query} className="rec-query-chip">
                    {query}
                  </code>
                ))}
              </div>
            ) : null}
            {lastDiscovery.warnings.length > 0 ? (
              <ul className="ai-note-list">
                {lastDiscovery.warnings.map((warning, idx) => (
                  <li key={`${idx}-${warning}`}>{warning}</li>
                ))}
              </ul>
            ) : null}
          </div>
        </div>
      ) : null}

      {/* Main Content */}
      {isLoading ? (
        <EmptyState
          icon={<DiscoverIcon size={18} />}
          title="Loading recommendations…"
          description="Checking PostgreSQL for saved MCP server recommendations on this project."
        />
      ) : !hasAnalysis ? (
        <EmptyState
          icon={<SparklesIcon size={18} />}
          title="Run AI Requirement Analysis first"
          description="MCP server discovery uses your latest saved requirement analysis (summary, technologies, and required capabilities) to query the official MCP Registry and rank matches."
        />
      ) : (
        <>
          {/* Project Requirements Summary */}
          <div className="rec-requirements-summary">
            <div className="split-row">
              <span className="ai-subsection-label">
                Project Requirements Summary
              </span>
              {data?.generated_at ? (
                <span className="text-caption text-muted">
                  Recommendations generated {formatTimestamp(data.generated_at)}
                </span>
              ) : (
                <Badge tone="neutral">Not discovered yet</Badge>
              )}
            </div>

            <p className="ai-summary-text">
              {data?.analysis_summary ||
                'No summary text available for the latest analysis.'}
            </p>

            {requiredCapabilities.length > 0 ? (
              <div className="rec-summary-caps">
                <span className="text-caption text-muted">
                  Required capabilities:
                </span>
                <div className="badge-row">
                  {requiredCapabilities.map((cap) => (
                    <Badge key={cap} tone="info">
                      {formatDiscoveryLabel(cap)}
                    </Badge>
                  ))}
                </div>
              </div>
            ) : null}
          </div>

          {/* Uncovered Capabilities Notice */}
          {uncoveredCapabilities.length > 0 ? (
            <div className="callout ai-callout-warning" role="status">
              <InfoIcon size={16} style={{ flexShrink: 0, marginTop: 2 }} />
              <div className="ai-callout-content">
                <strong>Uncovered Capabilities</strong>
                <span>
                  No matching MCP server currently covers the following required
                  capabilities:
                </span>
                <div className="badge-row" style={{ marginTop: 4 }}>
                  {uncoveredCapabilities.map((cap) => (
                    <Badge key={cap} tone="warning">
                      {formatDiscoveryLabel(cap)}
                    </Badge>
                  ))}
                </div>
              </div>
            </div>
          ) : null}

          {/* Selected for Setup Planning Summary Bar */}
          {selectedServerIds.length > 0 ? (
            <div
              className="rec-selection-bar"
              role="status"
              aria-live="polite"
            >
              <div className="rec-selection-summary">
                <Badge tone="info">{selectedServerIds.length}</Badge>
                <span className="rec-selection-text">
                  <strong>Selected for Setup Planning:</strong>{' '}
                  {selectedServerIds.length} MCP server
                  {selectedServerIds.length === 1 ? '' : 's'} ready to generate
                  reviewable Phase 6 setup plan
                  {selectedServerIds.length === 1 ? '' : 's'}.
                </span>
              </div>
              <Button
                size="sm"
                variant="primary"
                onClick={handleOpenSetupPlanning}
              >
                Review in Setup Plans
              </Button>
            </div>
          ) : null}

          {/* Recommendations List or Empty State */}
          {sortedRecommendations.length === 0 ? (
            <EmptyState
              icon={<DiscoverIcon size={18} />}
              title={
                hasRunDiscovery
                  ? 'No matching MCP servers found'
                  : 'Ready to discover MCP servers'
              }
              description={
                hasRunDiscovery
                  ? 'Discovery completed, but no candidate servers met the relevance criteria for your current project requirements. Try refining your development goal, re-running AI Requirement Analysis, or browsing the full MCP Catalog manually.'
                  : 'Click Discover MCP Servers to search the official MCP Registry and score candidate servers against your saved requirements.'
              }
              action={
                <Button
                  variant="primary"
                  disabled={isDiscovering}
                  onClick={() => void runDiscovery()}
                >
                  <DiscoverIcon size={16} />
                  {hasRunDiscovery
                    ? 'Re-run Discovery'
                    : 'Discover MCP Servers'}
                </Button>
              }
            />
          ) : (
            <div className="rec-card-list" aria-label="Recommended MCP servers">
              {sortedRecommendations.map((rec) => {
                const { server } = rec;
                const displayName = server.title?.trim() || server.name;
                const identifier =
                  server.registry_identifier?.trim() || server.package_name;
                const score = clampScore(rec.score);
                const matchMeta = getMatchTypeMeta(rec.match_type);
                const verificationMeta = getVerificationMeta(
                  server.verified_status,
                );
                const registryLabel = server.registry_source
                  ? getRegistrySourceLabel(server.registry_source)
                  : null;
                const repoUrl = getSafeExternalUrl(server.repository_url);
                const docsUrl = getSafeExternalUrl(server.documentation_url);

                const isSelectedForSetup = selectedIdSet.has(rec.server_id);

                return (
                  <article
                    key={rec.id}
                    className={`rec-card ${isSelectedForSetup ? 'is-selected-for-setup' : ''}`}
                  >
                    <div className="rec-card-header">
                      <div className="rec-card-title-group">
                        <span
                          className="rec-rank-badge"
                          aria-label={`Rank ${rec.rank}`}
                        >
                          #{rec.rank}
                        </span>
                        <div className="rec-card-heading">
                          <h3 className="rec-card-name">{displayName}</h3>
                          <span className="rec-card-identifier text-mono">
                            {identifier}
                          </span>
                        </div>
                      </div>

                      <div className="rec-card-score-box">
                        <div className="rec-card-score-label-row">
                          <span className="text-caption text-muted">
                            Match Score
                          </span>
                          <span className="rec-card-score-value">
                            {formatScoreValue(score)} / 100
                          </span>
                        </div>
                        <div
                          className="rec-score-track"
                          role="progressbar"
                          aria-label={`Match score for ${displayName}`}
                          aria-valuemin={0}
                          aria-valuemax={100}
                          aria-valuenow={Math.round(score)}
                        >
                          <div
                            className="rec-score-fill"
                            style={{ width: `${score}%` }}
                          />
                        </div>
                      </div>
                    </div>

                    <div className="badge-row">
                      <Badge tone={matchMeta.tone}>{matchMeta.label}</Badge>
                      <Badge tone={verificationMeta.tone}>
                        {verificationMeta.label}
                      </Badge>
                      {server.category ? (
                        <Badge tone="neutral">{server.category}</Badge>
                      ) : null}
                      {server.runtime ? (
                        <Badge tone="neutral">{server.runtime}</Badge>
                      ) : null}
                      {server.transport ? (
                        <Badge tone="neutral">{server.transport}</Badge>
                      ) : null}
                      {server.version ? (
                        <Badge tone="neutral">v{server.version}</Badge>
                      ) : null}
                      {registryLabel ? (
                        <Badge tone="neutral">{registryLabel}</Badge>
                      ) : null}
                    </div>

                    <p className="rec-card-explanation">
                      {rec.explanation ||
                        'Ranked based on extracted requirement similarity and server metadata.'}
                    </p>

                    {rec.matched_capabilities.length > 0 ||
                    rec.missing_capabilities.length > 0 ? (
                      <div className="rec-card-caps">
                        {rec.matched_capabilities.length > 0 ? (
                          <div className="rec-card-cap-group">
                            <span className="text-caption text-muted">
                              Matched:
                            </span>
                            <div className="badge-row">
                              {rec.matched_capabilities.map((cap) => (
                                <Badge key={cap} tone="success">
                                  {formatDiscoveryLabel(cap)}
                                </Badge>
                              ))}
                            </div>
                          </div>
                        ) : null}

                        {rec.missing_capabilities.length > 0 ? (
                          <div className="rec-card-cap-group">
                            <span className="text-caption text-muted">
                              Missing:
                            </span>
                            <div className="badge-row">
                              {rec.missing_capabilities.map((cap) => (
                                <Badge key={cap} tone="warning">
                                  {formatDiscoveryLabel(cap)}
                                </Badge>
                              ))}
                            </div>
                          </div>
                        ) : null}
                      </div>
                    ) : null}

                    <div className="rec-card-footer">
                      <div className="rec-links-row">
                        {repoUrl ? (
                          <a
                            className="rec-external-link"
                            href={repoUrl}
                            target="_blank"
                            rel="noopener noreferrer"
                          >
                            Repository ↗
                          </a>
                        ) : null}
                        {docsUrl ? (
                          <a
                            className="rec-external-link"
                            href={docsUrl}
                            target="_blank"
                            rel="noopener noreferrer"
                          >
                            Documentation ↗
                          </a>
                        ) : null}
                      </div>

                      <div className="rec-card-actions">
                        {onToggleSelectServer ? (
                          <label className="rec-select-toggle">
                            <input
                              type="checkbox"
                              className="rec-select-checkbox"
                              checked={isSelectedForSetup}
                              onChange={() =>
                                onToggleSelectServer(rec.server_id, {
                                  id: rec.server_id,
                                  name: displayName,
                                  packageName: identifier,
                                })
                              }
                            />
                            <span>
                              {isSelectedForSetup
                                ? 'Selected for Setup Plan'
                                : 'Select for Setup Plan'}
                            </span>
                          </label>
                        ) : null}
                        <Button
                          size="sm"
                          variant="secondary"
                          onClick={() => setSelectedRecommendation(rec)}
                        >
                          Inspect Details
                        </Button>
                      </div>
                    </div>
                  </article>
                );
              })}
            </div>
          )}
        </>
      )}

      <RecommendationDetailModal
        recommendation={selectedRecommendation}
        open={selectedRecommendation !== null}
        onClose={() => setSelectedRecommendation(null)}
      />
    </Card>
  );
}
