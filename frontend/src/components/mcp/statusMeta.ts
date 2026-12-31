import type { RecommendationItem } from '../../types';
import type { BadgeTone } from '../ui';

export interface StatusMeta {
  value: string;
  label: string;
  tone: BadgeTone;
}

export const VERIFIED_STATUS_META: Record<string, StatusMeta> = {
  verified: {
    value: 'verified',
    label: 'Verified',
    tone: 'success',
  },
  community: {
    value: 'community',
    label: 'Community',
    tone: 'info',
  },
  unverified: {
    value: 'unverified',
    label: 'Unverified',
    tone: 'neutral',
  },
};

export const VERIFIED_STATUS_FILTER_OPTIONS: ReadonlyArray<StatusMeta> = [
  VERIFIED_STATUS_META.verified,
  VERIFIED_STATUS_META.community,
  VERIFIED_STATUS_META.unverified,
];

export function getVerifiedStatusMeta(status: string): StatusMeta {
  const normalized = (status ?? '').toLowerCase();
  return (
    VERIFIED_STATUS_META[normalized] ?? {
      value: normalized,
      label: status || 'Unknown',
      tone: 'neutral',
    }
  );
}

export function getConfigurationStatusMeta(status?: string): StatusMeta {
  switch ((status ?? '').toLowerCase()) {
    case 'configured':
      return { value: 'configured', label: 'Configured', tone: 'success' };
    case 'pending':
      return { value: 'pending', label: 'Pending Setup', tone: 'info' };
    case 'needs_attention':
      return { value: 'needs_attention', label: 'Needs Attention', tone: 'warning' };
    case 'disabled':
      return { value: 'disabled', label: 'Disabled', tone: 'neutral' };
    default:
      return { value: 'unattached', label: 'Not Configured', tone: 'neutral' };
  }
}

export function getInstallationStatusMeta(status?: string): StatusMeta {
  switch ((status ?? '').toLowerCase()) {
    case 'installed':
      return { value: 'installed', label: 'Installed', tone: 'success' };
    case 'installing':
      return { value: 'installing', label: 'Installing', tone: 'info' };
    case 'failed':
      return { value: 'failed', label: 'Failed', tone: 'danger' };
    case 'not_installed':
      return { value: 'not_installed', label: 'Not Installed', tone: 'neutral' };
    default:
      return {
        value: status || 'not_installed',
        label: status ? status.replace(/_/g, ' ') : 'Not Installed',
        tone: 'neutral',
      };
  }
}

export function getConnectionStatusMeta(status?: string): StatusMeta {
  switch ((status ?? '').toLowerCase()) {
    case 'connected':
      return { value: 'connected', label: 'Connected', tone: 'success' };
    case 'unhealthy':
      return { value: 'unhealthy', label: 'Unhealthy', tone: 'warning' };
    case 'disconnected':
    default:
      return { value: 'disconnected', label: 'Disconnected', tone: 'neutral' };
  }
}

export function getToolDiscoveryStatusMeta(status?: string): StatusMeta {
  switch ((status ?? '').toLowerCase()) {
    case 'discovered':
      return { value: 'discovered', label: 'Discovered', tone: 'success' };
    case 'stale':
      return { value: 'stale', label: 'Stale', tone: 'warning' };
    case 'unavailable':
      return { value: 'unavailable', label: 'Unavailable', tone: 'danger' };
    default:
      return {
        value: status || 'unknown',
        label: status || 'Unknown',
        tone: 'neutral',
      };
  }
}

export function getCategoryTone(category: string): BadgeTone {
  switch ((category ?? '').toLowerCase()) {
    case 'development':
      return 'info';
    case 'database':
      return 'success';
    case 'design':
      return 'warning';
    case 'productivity':
      return 'neutral';
    case 'ai':
    case 'cloud':
      return 'info';
    case 'security':
      return 'danger';
    default:
      return 'neutral';
  }
}

export function getRegistrySourceLabel(source?: string | null): string {
  const normalized = (source ?? '').trim().toLowerCase();
  if (!normalized) return 'Catalog';
  if (normalized === 'official_registry' || normalized === 'mcp_registry') {
    return 'Official Registry';
  }
  if (
    normalized === 'local_catalog' ||
    normalized === 'catalog' ||
    normalized === 'seed'
  ) {
    return 'Local Catalog';
  }
  return (source ?? '')
    .replace(/[_-]+/g, ' ')
    .replace(/\b\w/g, (char) => char.toUpperCase());
}

export interface RecommendationCompatibilityMeta {
  label: string;
  tone: BadgeTone;
  variant: 'full' | 'partial' | 'unscored';
}

export function getRecommendationCompatibilityMeta(
  recommendation?: RecommendationItem | null,
): RecommendationCompatibilityMeta {
  if (!recommendation) {
    return { label: 'Not scored', tone: 'neutral', variant: 'unscored' };
  }
  if (recommendation.match_type === 'full') {
    return { label: 'Strong match', tone: 'success', variant: 'full' };
  }
  return { label: 'Partial match', tone: 'warning', variant: 'partial' };
}

export function clampMatchScore(value: number | null | undefined): number {
  if (typeof value !== 'number' || !Number.isFinite(value)) return 0;
  return Math.max(0, Math.min(100, value));
}

export function formatMatchScore(value: number | null | undefined): string {
  const clamped = clampMatchScore(value);
  return Number.isInteger(clamped) ? String(clamped) : clamped.toFixed(1);
}
