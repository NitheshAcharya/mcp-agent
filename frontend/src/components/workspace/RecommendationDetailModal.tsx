import type { ReactElement } from 'react';
import { formatTimestamp } from '../../services';
import type {
  RecommendationItem,
  RecommendationMatchType,
  ScoreBreakdown,
} from '../../types';
import {
  Badge,
  Button,
  InfoIcon,
  Modal,
  type BadgeTone,
} from '../ui';

export interface RecommendationDetailModalProps {
  recommendation: RecommendationItem | null;
  open: boolean;
  onClose: () => void;
}

interface ScoreDimensionDef {
  key: Exclude<keyof ScoreBreakdown, 'total_score' | 'weights'>;
  label: string;
  description: string;
}

const SCORE_DIMENSIONS: ReadonlyArray<ScoreDimensionDef> = [
  {
    key: 'capability_relevance',
    label: 'Capability Relevance',
    description: 'Overlap between required capabilities and server capabilities.',
  },
  {
    key: 'integration_category_relevance',
    label: 'Integration Category Relevance',
    description: 'Alignment with extracted integration categories.',
  },
  {
    key: 'description_relevance',
    label: 'Description Relevance',
    description: 'Keyword alignment with server title, name, and description.',
  },
  {
    key: 'technology_compatibility',
    label: 'Technology Compatibility',
    description: 'Compatibility with detected project technologies and runtimes.',
  },
  {
    key: 'metadata_completeness',
    label: 'Metadata Completeness',
    description: 'Presence of version, URLs, description, and structured metadata.',
  },
];

export function getSafeExternalUrl(raw?: string | null): string | null {
  if (!raw || typeof raw !== 'string') return null;
  const trimmed = raw.trim();
  if (!trimmed) return null;
  try {
    const parsed = new URL(trimmed);
    if (parsed.protocol === 'http:' || parsed.protocol === 'https:') {
      return parsed.toString();
    }
    return null;
  } catch {
    return null;
  }
}

export function formatDiscoveryLabel(value: string): string {
  const cleaned = value.trim().replace(/[_-]+/g, ' ').replace(/\s+/g, ' ');
  if (!cleaned) return value;
  return cleaned.replace(/\b\w/g, (char) => char.toUpperCase());
}

export function getVerificationMeta(status?: string | null): {
  label: string;
  tone: BadgeTone;
} {
  const normalized = (status ?? '').trim().toLowerCase();
  switch (normalized) {
    case 'verified':
      return { label: 'Verified', tone: 'success' };
    case 'community':
      return { label: 'Community', tone: 'info' };
    case 'deprecated':
      return { label: 'Deprecated', tone: 'danger' };
    case 'unverified':
      return { label: 'Unverified', tone: 'neutral' };
    default:
      return {
        label: normalized ? formatDiscoveryLabel(normalized) : 'Unverified',
        tone: 'neutral',
      };
  }
}

export function getMatchTypeMeta(matchType: RecommendationMatchType): {
  label: string;
  tone: BadgeTone;
} {
  if (matchType === 'full') {
    return { label: 'Full Match', tone: 'success' };
  }
  return { label: 'Partial Match', tone: 'warning' };
}

export function getRegistrySourceLabel(source?: string | null): string {
  const normalized = (source ?? '').trim().toLowerCase();
  if (!normalized) return 'Catalog';
  if (normalized === 'official_registry' || normalized === 'mcp_registry') {
    return 'Official MCP Registry';
  }
  if (normalized === 'local_catalog' || normalized === 'catalog' || normalized === 'seed') {
    return 'Local Catalog';
  }
  return formatDiscoveryLabel(normalized);
}

export function clampScore(value: number): number {
  if (!Number.isFinite(value)) return 0;
  return Math.max(0, Math.min(100, value));
}

export function formatScoreValue(value: number): string {
  const clamped = clampScore(value);
  return Number.isInteger(clamped) ? String(clamped) : clamped.toFixed(1);
}

function normalizeComponentScore(value: number, totalScore: number): number {
  if (!Number.isFinite(value)) return 0;
  if (value >= 0 && value <= 1 && totalScore > 1) {
    return clampScore(value * 100);
  }
  return clampScore(value);
}

function formatWeightLabel(weight: number | undefined): string | null {
  if (typeof weight !== 'number' || !Number.isFinite(weight)) return null;
  const pct = weight <= 1 ? weight * 100 : weight;
  return `${Math.round(pct)}% weight`;
}

function serializeInstallMetadata(
  metadata?: Record<string, unknown>,
): string | null {
  if (!metadata || typeof metadata !== 'object') return null;
  const keys = Object.keys(metadata);
  if (keys.length === 0) return null;
  try {
    return JSON.stringify(metadata, null, 2);
  } catch {
    return null;
  }
}

export function RecommendationDetailModal({
  recommendation,
  open,
  onClose,
}: RecommendationDetailModalProps): ReactElement | null {
  if (!recommendation) {
    return null;
  }

  const { server, score_breakdown: breakdown } = recommendation;
  const displayName = server.title?.trim() || server.name;
  const identifier = server.registry_identifier?.trim() || server.package_name;
  const verificationMeta = getVerificationMeta(server.verified_status);
  const matchMeta = getMatchTypeMeta(recommendation.match_type);
  const registrySourceLabel = getRegistrySourceLabel(server.registry_source);

  const repositoryUrl = getSafeExternalUrl(server.repository_url);
  const documentationUrl = getSafeExternalUrl(server.documentation_url);
  const sourceUrl = getSafeExternalUrl(server.source_url);
  const showSourceUrl =
    Boolean(sourceUrl) &&
    sourceUrl !== repositoryUrl &&
    sourceUrl !== documentationUrl;

  const installMetadataJson = serializeInstallMetadata(server.install_metadata);
  const totalScore = clampScore(
    Number.isFinite(breakdown?.total_score)
      ? breakdown.total_score
      : recommendation.score,
  );
  const weights =
    breakdown?.weights && typeof breakdown.weights === 'object'
      ? breakdown.weights
      : {};

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={displayName}
      subtitle={`${identifier} · ${server.runtime || 'Unknown runtime'}`}
      size="lg"
      footer={
        <Button variant="secondary" onClick={onClose}>
          Close
        </Button>
      }
    >
      <div className="badge-row">
        <Badge tone="info">Rank #{recommendation.rank}</Badge>
        <Badge tone={matchMeta.tone}>{matchMeta.label}</Badge>
        <Badge tone={verificationMeta.tone}>{verificationMeta.label}</Badge>
        {server.category ? (
          <Badge tone="neutral">{server.category}</Badge>
        ) : null}
        {server.registry_source ? (
          <Badge tone="neutral">{registrySourceLabel}</Badge>
        ) : null}
      </div>

      <div className="callout callout-info">
        <InfoIcon size={16} style={{ flexShrink: 0, marginTop: 2 }} />
        <span>
          <strong>Read-Only Review:</strong> Phase 5 provides transparent MCP
          discovery and ranking only. No packages are installed, no credentials
          are collected, and no local MCP client configurations are modified.
        </span>
      </div>

      {/* Metadata Grid */}
      <div className="rec-detail-section">
        <h3 className="rec-detail-heading">Server Metadata</h3>
        <div className="rec-meta-grid">
          <div className="rec-meta-cell">
            <span className="rec-meta-label">Identifier / Package</span>
            <span className="rec-meta-value text-mono">{identifier}</span>
          </div>
          {server.registry_identifier &&
          server.package_name &&
          server.registry_identifier !== server.package_name ? (
            <div className="rec-meta-cell">
              <span className="rec-meta-label">Package Name</span>
              <span className="rec-meta-value text-mono">
                {server.package_name}
              </span>
            </div>
          ) : null}
          <div className="rec-meta-cell">
            <span className="rec-meta-label">Version</span>
            <span className="rec-meta-value text-mono">
              {server.version?.trim() || 'Not specified'}
            </span>
          </div>
          <div className="rec-meta-cell">
            <span className="rec-meta-label">Runtime</span>
            <span className="rec-meta-value">
              {server.runtime || 'Unknown'}
            </span>
          </div>
          <div className="rec-meta-cell">
            <span className="rec-meta-label">Transport</span>
            <span className="rec-meta-value text-mono">
              {server.transport || 'Unknown'}
            </span>
          </div>
          <div className="rec-meta-cell">
            <span className="rec-meta-label">Registry Source</span>
            <span className="rec-meta-value">{registrySourceLabel}</span>
          </div>
          <div className="rec-meta-cell">
            <span className="rec-meta-label">Verification Status</span>
            <span className="rec-meta-value">{verificationMeta.label}</span>
          </div>
          <div className="rec-meta-cell">
            <span className="rec-meta-label">Overall Match Score</span>
            <span className="rec-meta-value">
              {formatScoreValue(recommendation.score)} / 100
            </span>
          </div>
          {server.last_discovered_at ? (
            <div className="rec-meta-cell">
              <span className="rec-meta-label">Last Discovered</span>
              <span className="rec-meta-value">
                {formatTimestamp(server.last_discovered_at)}
              </span>
            </div>
          ) : null}
        </div>
      </div>

      {/* Full Explanation */}
      <div className="rec-detail-section">
        <h3 className="rec-detail-heading">Why This Server Was Recommended</h3>
        <p className="rec-detail-explanation">
          {recommendation.explanation ||
            'No explanation provided by the scoring engine.'}
        </p>
      </div>

      {/* Transparent Score Breakdown */}
      <div className="rec-detail-section">
        <div className="split-row">
          <h3 className="rec-detail-heading">Score Breakdown</h3>
          <Badge tone="info">
            Total: {formatScoreValue(totalScore)} / 100
          </Badge>
        </div>

        <div className="rec-breakdown-list">
          {SCORE_DIMENSIONS.map((dim) => {
            const rawValue = breakdown?.[dim.key] ?? 0;
            const normalizedValue = normalizeComponentScore(
              rawValue,
              totalScore,
            );
            const weightLabel = formatWeightLabel(weights[dim.key]);

            return (
              <div key={dim.key} className="rec-breakdown-row">
                <div className="rec-breakdown-top">
                  <div className="rec-breakdown-label-group">
                    <span className="rec-breakdown-label">{dim.label}</span>
                    {weightLabel ? (
                      <Badge tone="neutral">{weightLabel}</Badge>
                    ) : null}
                  </div>
                  <span className="rec-breakdown-value">
                    {formatScoreValue(normalizedValue)} / 100
                  </span>
                </div>
                <div
                  className="rec-score-track"
                  role="progressbar"
                  aria-label={dim.label}
                  aria-valuemin={0}
                  aria-valuemax={100}
                  aria-valuenow={Math.round(normalizedValue)}
                >
                  <div
                    className="rec-score-fill"
                    style={{ width: `${normalizedValue}%` }}
                  />
                </div>
                <span className="rec-breakdown-desc">{dim.description}</span>
              </div>
            );
          })}
        </div>
      </div>

      {/* Matched & Missing Capabilities */}
      <div className="rec-caps-grid">
        <div className="rec-caps-box">
          <div className="split-row">
            <span className="rec-detail-subheading">Matched Capabilities</span>
            <Badge tone="success">
              {recommendation.matched_capabilities.length}
            </Badge>
          </div>
          {recommendation.matched_capabilities.length > 0 ? (
            <div className="badge-row">
              {recommendation.matched_capabilities.map((cap) => (
                <Badge key={cap} tone="success">
                  {formatDiscoveryLabel(cap)}
                </Badge>
              ))}
            </div>
          ) : (
            <span className="text-caption text-muted">
              No direct capability matches recorded.
            </span>
          )}
        </div>

        <div className="rec-caps-box">
          <div className="split-row">
            <span className="rec-detail-subheading">Missing Capabilities</span>
            <Badge
              tone={
                recommendation.missing_capabilities.length > 0
                  ? 'warning'
                  : 'neutral'
              }
            >
              {recommendation.missing_capabilities.length}
            </Badge>
          </div>
          {recommendation.missing_capabilities.length > 0 ? (
            <div className="badge-row">
              {recommendation.missing_capabilities.map((cap) => (
                <Badge key={cap} tone="warning">
                  {formatDiscoveryLabel(cap)}
                </Badge>
              ))}
            </div>
          ) : (
            <span className="text-caption text-muted">
              All required capabilities are covered by this server.
            </span>
          )}
        </div>
      </div>

      {/* Safe Read-Only Install Metadata Preview */}
      <div className="rec-detail-section">
        <div className="split-row">
          <h3 className="rec-detail-heading">
            Install Metadata Preview (Read-Only)
          </h3>
          <Badge tone="neutral">Non-Executable</Badge>
        </div>
        {installMetadataJson ? (
          <>
            <p className="text-caption text-muted">
              Raw metadata reported by the registry or catalog. Displayed strictly
              for inspection—do not execute unreviewed commands.
            </p>
            <pre className="rec-json-preview">
              <code>{installMetadataJson}</code>
            </pre>
          </>
        ) : (
          <p className="text-caption text-muted">
            No structured install metadata was supplied for this server.
          </p>
        )}
      </div>

      {/* Validated External Links */}
      {repositoryUrl || documentationUrl || showSourceUrl ? (
        <div className="rec-detail-section">
          <h3 className="rec-detail-heading">External References</h3>
          <div className="rec-links-row">
            {repositoryUrl ? (
              <a
                className="rec-external-link"
                href={repositoryUrl}
                target="_blank"
                rel="noopener noreferrer"
              >
                Repository ↗
              </a>
            ) : null}
            {documentationUrl ? (
              <a
                className="rec-external-link"
                href={documentationUrl}
                target="_blank"
                rel="noopener noreferrer"
              >
                Documentation ↗
              </a>
            ) : null}
            {showSourceUrl && sourceUrl ? (
              <a
                className="rec-external-link"
                href={sourceUrl}
                target="_blank"
                rel="noopener noreferrer"
              >
                Catalog Source ↗
              </a>
            ) : null}
          </div>
        </div>
      ) : null}
    </Modal>
  );
}
