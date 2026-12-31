import type { AppSettings } from '../types/app';
import { DEFAULT_APP_SETTINGS } from './demoSeed';

export const SETTINGS_STORAGE_KEY = 'uma_ui_settings_v1';
export const ACTIVE_PROJECT_STORAGE_KEY = 'uma_active_project_id_v1';

// Strictly in-memory only — cleared automatically on browser reload.
let inMemorySettings: AppSettings = { ...DEFAULT_APP_SETTINGS };
let inMemoryActiveProjectId: string | null = null;

export function loadSettings(): AppSettings {
  return { ...inMemorySettings };
}

export function saveSettings(settings: AppSettings): void {
  inMemorySettings = { ...settings };
}

export function resetSettings(): AppSettings {
  inMemorySettings = { ...DEFAULT_APP_SETTINGS };
  return { ...inMemorySettings };
}

export function loadActiveProjectId(): string | null {
  return inMemoryActiveProjectId;
}

export function saveActiveProjectId(projectId: string | null): void {
  inMemoryActiveProjectId = projectId;
}

export function createId(prefix = 'id'): string {
  if (
    typeof globalThis !== 'undefined' &&
    globalThis.crypto &&
    typeof globalThis.crypto.randomUUID === 'function'
  ) {
    return `${prefix}_${globalThis.crypto.randomUUID()}`;
  }
  return `${prefix}_${Date.now()}_${Math.random().toString(36).slice(2, 10)}`;
}

export function formatTimestamp(value: string | null | undefined): string {
  if (!value) return 'Never';
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) {
    return value;
  }
  return parsed.toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  });
}
