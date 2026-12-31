import type {
  AiProviderMode,
  AppearanceMode,
  AppSettings,
} from '../types/app';
import {
  CLOUD_MODEL_OPTIONS,
  DEFAULT_APP_SETTINGS,
  LOCAL_MODEL_OPTIONS,
} from './demoSeed';

export const SETTINGS_STORAGE_KEY = 'uma_ui_settings_v1';
export const ACTIVE_PROJECT_STORAGE_KEY = 'uma_active_project_id_v1';

const VALID_AI_PROVIDERS: ReadonlySet<AiProviderMode> = new Set([
  'local',
  'cloud',
  'hybrid',
]);

const VALID_APPEARANCES: ReadonlySet<AppearanceMode> = new Set([
  'light',
  'dark',
  'system',
]);

const VALID_LOCAL_MODELS: ReadonlySet<string> = new Set(
  LOCAL_MODEL_OPTIONS.map((option) => option.value),
);

const VALID_CLOUD_MODELS: ReadonlySet<string> = new Set(
  CLOUD_MODEL_OPTIONS.map((option) => option.value),
);

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function normalizeSettings(value: unknown): AppSettings {
  if (!isRecord(value)) {
    return { ...DEFAULT_APP_SETTINGS };
  }

  const aiProvider =
    typeof value.aiProvider === 'string' &&
    VALID_AI_PROVIDERS.has(value.aiProvider as AiProviderMode)
      ? (value.aiProvider as AiProviderMode)
      : DEFAULT_APP_SETTINGS.aiProvider;

  const appearance =
    typeof value.appearance === 'string' &&
    VALID_APPEARANCES.has(value.appearance as AppearanceMode)
      ? (value.appearance as AppearanceMode)
      : DEFAULT_APP_SETTINGS.appearance;

  const localModel =
    typeof value.localModel === 'string' && VALID_LOCAL_MODELS.has(value.localModel)
      ? value.localModel
      : DEFAULT_APP_SETTINGS.localModel;

  const cloudModel =
    typeof value.cloudModel === 'string' && VALID_CLOUD_MODELS.has(value.cloudModel)
      ? value.cloudModel
      : DEFAULT_APP_SETTINGS.cloudModel;

  const compactDensity =
    typeof value.compactDensity === 'boolean'
      ? value.compactDensity
      : DEFAULT_APP_SETTINGS.compactDensity;

  const confirmBeforeDisableIntegration =
    typeof value.confirmBeforeDisableIntegration === 'boolean'
      ? value.confirmBeforeDisableIntegration
      : DEFAULT_APP_SETTINGS.confirmBeforeDisableIntegration;

  const showDemoBanners =
    typeof value.showDemoBanners === 'boolean'
      ? value.showDemoBanners
      : DEFAULT_APP_SETTINGS.showDemoBanners;

  return {
    aiProvider,
    localModel,
    cloudModel,
    appearance,
    compactDensity,
    confirmBeforeDisableIntegration,
    showDemoBanners,
  };
}

export function loadSettings(): AppSettings {
  try {
    if (typeof window === 'undefined' || !window.localStorage) {
      return { ...DEFAULT_APP_SETTINGS };
    }
    const raw = window.localStorage.getItem(SETTINGS_STORAGE_KEY);
    if (!raw) {
      return { ...DEFAULT_APP_SETTINGS };
    }
    return normalizeSettings(JSON.parse(raw));
  } catch {
    return { ...DEFAULT_APP_SETTINGS };
  }
}

export function saveSettings(settings: AppSettings): void {
  try {
    if (typeof window === 'undefined' || !window.localStorage) {
      return;
    }
    window.localStorage.setItem(SETTINGS_STORAGE_KEY, JSON.stringify(settings));
  } catch {
    // Ignore storage quota or private browsing errors gracefully
  }
}

export function resetSettings(): AppSettings {
  const fresh = { ...DEFAULT_APP_SETTINGS };
  saveSettings(fresh);
  return fresh;
}

export function loadActiveProjectId(): string | null {
  try {
    if (typeof window === 'undefined' || !window.localStorage) {
      return null;
    }
    const raw = window.localStorage.getItem(ACTIVE_PROJECT_STORAGE_KEY);
    return raw && raw.trim() ? raw.trim() : null;
  } catch {
    return null;
  }
}

export function saveActiveProjectId(projectId: string | null): void {
  try {
    if (typeof window === 'undefined' || !window.localStorage) {
      return;
    }
    if (projectId) {
      window.localStorage.setItem(ACTIVE_PROJECT_STORAGE_KEY, projectId);
    } else {
      window.localStorage.removeItem(ACTIVE_PROJECT_STORAGE_KEY);
    }
  } catch {
    // Ignore storage quota or private browsing errors gracefully
  }
}

export function createId(prefix: string): string {
  const randomPart =
    typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function'
      ? crypto.randomUUID().slice(0, 8)
      : Math.random().toString(36).slice(2, 10);
  return `${prefix}-${Date.now().toString(36)}-${randomPart}`;
}

export function formatTimestamp(iso: string): string {
  const parsed = Date.parse(iso);
  if (Number.isNaN(parsed)) {
    return 'Unknown time';
  }
  return new Intl.DateTimeFormat('en-US', {
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  }).format(new Date(parsed));
}
