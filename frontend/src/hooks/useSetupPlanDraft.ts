import { useCallback, useEffect, useState } from 'react';
import type { SelectedServerSummary } from '../types';

/**
 * Frontend-only draft of MCP servers selected for setup planning.
 * Persisted in sessionStorage so Discover, Recommendations and Setup Plans
 * can collaborate without touching backend persistence or database schemas.
 */
const STORAGE_KEY = 'umcp.setup-plan-draft.v1';

type DraftState = Record<string, SelectedServerSummary[]>;

const listeners = new Set<() => void>();
let memoryState: DraftState | null = null;

function sanitizeSummary(value: unknown): SelectedServerSummary | null {
  if (!value || typeof value !== 'object') return null;
  const candidate = value as Record<string, unknown>;
  if (typeof candidate.id !== 'string' || !candidate.id.trim()) return null;
  if (typeof candidate.name !== 'string' || !candidate.name.trim()) return null;
  return {
    id: candidate.id,
    name: candidate.name,
    ...(typeof candidate.packageName === 'string' && candidate.packageName.trim()
      ? { packageName: candidate.packageName }
      : {}),
  };
}

function sanitizeState(value: unknown): DraftState {
  if (!value || typeof value !== 'object') return {};
  const clean: DraftState = {};
  for (const [projectId, entries] of Object.entries(
    value as Record<string, unknown>,
  )) {
    if (!projectId || !Array.isArray(entries)) continue;
    const seen = new Set<string>();
    const servers: SelectedServerSummary[] = [];
    for (const entry of entries) {
      const summary = sanitizeSummary(entry);
      if (!summary || seen.has(summary.id)) continue;
      seen.add(summary.id);
      servers.push(summary);
    }
    if (servers.length > 0) {
      clean[projectId] = servers;
    }
  }
  return clean;
}

function readState(): DraftState {
  if (memoryState) return memoryState;
  if (typeof window === 'undefined') {
    memoryState = {};
    return memoryState;
  }
  try {
    const raw = window.sessionStorage.getItem(STORAGE_KEY);
    memoryState = raw ? sanitizeState(JSON.parse(raw)) : {};
  } catch {
    memoryState = {};
  }
  return memoryState;
}

function writeState(next: DraftState): void {
  memoryState = next;
  if (typeof window !== 'undefined') {
    try {
      window.sessionStorage.setItem(STORAGE_KEY, JSON.stringify(next));
    } catch {
      // Storage can be unavailable in privacy mode; in-memory state still works.
    }
  }
  for (const listener of listeners) {
    listener();
  }
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

function getSelected(projectId: string | null): SelectedServerSummary[] {
  if (!projectId) return [];
  return readState()[projectId] ?? [];
}

function updateProjectDraft(
  projectId: string | null,
  updater: (current: SelectedServerSummary[]) => SelectedServerSummary[],
): void {
  if (!projectId) return;
  const state = readState();
  const current = state[projectId] ?? [];
  const next = updater(current);
  if (next === current) return;
  const nextState: DraftState = { ...state };
  if (next.length === 0) {
    delete nextState[projectId];
  } else {
    nextState[projectId] = next;
  }
  writeState(nextState);
}

export interface SetupPlanDraftControls {
  selectedServers: SelectedServerSummary[];
  selectedServerIds: string[];
  addServer: (server: SelectedServerSummary) => void;
  removeServer: (serverId: string) => void;
  toggleServer: (server: SelectedServerSummary) => void;
  clearSelection: () => void;
}

export function useSetupPlanDraft(
  projectId: string | null,
): SetupPlanDraftControls {
  const [selectedServers, setSelectedServers] = useState<SelectedServerSummary[]>(
    () => getSelected(projectId),
  );

  useEffect(() => {
    setSelectedServers(getSelected(projectId));
    return subscribe(() => {
      setSelectedServers(getSelected(projectId));
    });
  }, [projectId]);

  const addServer = useCallback(
    (server: SelectedServerSummary) => {
      updateProjectDraft(projectId, (current) => {
        if (current.some((item) => item.id === server.id)) return current;
        return [...current, server];
      });
    },
    [projectId],
  );

  const removeServer = useCallback(
    (serverId: string) => {
      updateProjectDraft(projectId, (current) => {
        if (!current.some((item) => item.id === serverId)) return current;
        return current.filter((item) => item.id !== serverId);
      });
    },
    [projectId],
  );

  const toggleServer = useCallback(
    (server: SelectedServerSummary) => {
      updateProjectDraft(projectId, (current) =>
        current.some((item) => item.id === server.id)
          ? current.filter((item) => item.id !== server.id)
          : [...current, server],
      );
    },
    [projectId],
  );

  const clearSelection = useCallback(() => {
    updateProjectDraft(projectId, (current) =>
      current.length === 0 ? current : [],
    );
  }, [projectId]);

  return {
    selectedServers,
    selectedServerIds: selectedServers.map((server) => server.id),
    addServer,
    removeServer,
    toggleServer,
    clearSelection,
  };
}

/** Test helper: clears persisted draft state and notifies subscribers. */
export function resetSetupPlanDraft(): void {
  writeState({});
}
