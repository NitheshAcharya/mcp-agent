import { useCallback, useEffect, useState } from 'react';
import type { SelectedServerSummary } from '../types';

/**
 * Frontend-only in-memory draft of MCP servers selected for setup planning.
 * Cleared automatically on browser refresh (no sessionStorage/localStorage).
 */
type DraftState = Record<string, SelectedServerSummary[]>;

const listeners = new Set<() => void>();
let memoryState: DraftState | null = null;

function readState(): DraftState {
  if (memoryState) return memoryState;
  memoryState = {};
  return memoryState;
}

function writeState(next: DraftState): void {
  memoryState = next;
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
