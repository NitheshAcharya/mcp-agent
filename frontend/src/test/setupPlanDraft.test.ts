/// <reference types="vitest/globals" />
import { act, renderHook } from '@testing-library/react';
import { beforeEach, describe, expect, it } from 'vitest';
import { resetSetupPlanDraft, useSetupPlanDraft } from '../hooks';
import type { SelectedServerSummary } from '../types';

const GITHUB: SelectedServerSummary = {
  id: 'server-github',
  name: 'GitHub MCP',
  packageName: '@modelcontextprotocol/server-github',
};

const POSTGRES: SelectedServerSummary = {
  id: 'server-postgres',
  name: 'PostgreSQL MCP',
};

beforeEach(() => {
  resetSetupPlanDraft();
  window.sessionStorage.clear();
});

describe('useSetupPlanDraft', () => {
  it('adds, deduplicates, toggles, and removes servers per project', () => {
    const { result } = renderHook(() => useSetupPlanDraft('project-1'));

    expect(result.current.selectedServers).toEqual([]);

    act(() => {
      result.current.addServer(GITHUB);
    });
    act(() => {
      result.current.addServer(GITHUB);
    });
    expect(result.current.selectedServerIds).toEqual([GITHUB.id]);

    act(() => {
      result.current.toggleServer(POSTGRES);
    });
    expect(result.current.selectedServerIds).toEqual([GITHUB.id, POSTGRES.id]);

    act(() => {
      result.current.toggleServer(POSTGRES);
    });
    expect(result.current.selectedServerIds).toEqual([GITHUB.id]);

    act(() => {
      result.current.clearSelection();
    });
    expect(result.current.selectedServers).toEqual([]);
  });

  it('shares draft changes across consumers for the same project', () => {
    const first = renderHook(() => useSetupPlanDraft('project-1'));
    const second = renderHook(() => useSetupPlanDraft('project-1'));

    act(() => {
      first.result.current.addServer(GITHUB);
    });

    expect(second.result.current.selectedServers).toEqual([GITHUB]);
  });

  it('isolates drafts between projects', () => {
    const projectOne = renderHook(() => useSetupPlanDraft('project-1'));
    const projectTwo = renderHook(() => useSetupPlanDraft('project-2'));

    act(() => {
      projectOne.result.current.addServer(GITHUB);
    });

    expect(projectTwo.result.current.selectedServers).toEqual([]);
  });

  it('persists the draft to sessionStorage', () => {
    const { result } = renderHook(() => useSetupPlanDraft('project-1'));

    act(() => {
      result.current.addServer(GITHUB);
    });

    const raw = window.sessionStorage.getItem('umcp.setup-plan-draft.v1');
    expect(raw).not.toBeNull();
    expect(JSON.parse(raw ?? '{}')).toEqual({ 'project-1': [GITHUB] });
  });
});
