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
  const normalized = status.toLowerCase();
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

export function getCategoryTone(category: string): BadgeTone {
  switch (category) {
    case 'Development':
      return 'info';
    case 'Database':
      return 'success';
    case 'Design':
      return 'warning';
    case 'Productivity':
      return 'neutral';
    default:
      return 'neutral';
  }
}
