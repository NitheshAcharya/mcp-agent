import { useCallback, useEffect, useRef, useState } from 'react';
import { useAppState } from './AppStateContext';
import {
  ApiError,
  getAgentsStatus,
  getErrorMessage,
  getProjectRecommendations,
  listProjectExecutionJobs,
  listProjectSetupPlans,
} from '../services';
import type {
  AgentsStatusResponse,
  ExecutionJob,
  ProjectRecommendationsResponse,
  SetupPlan,
} from '../types';

export interface ProjectInsights {
  agentsStatus: AgentsStatusResponse | null;
  jobs: ExecutionJob[];
  plans: SetupPlan[];
  recommendations: ProjectRecommendationsResponse | null;
  agentsLoading: boolean;
  jobsLoading: boolean;
  plansLoading: boolean;
  recommendationsLoading: boolean;
  agentsError: string | null;
  jobsError: string | null;
  plansError: string | null;
  recommendationsError: string | null;
  isAnyLoading: boolean;
  refresh: () => Promise<void>;
}

interface InsightsSnapshot {
  agentsStatus: AgentsStatusResponse | null;
  jobs: ExecutionJob[];
  plans: SetupPlan[];
  recommendations: ProjectRecommendationsResponse | null;
  agentsLoading: boolean;
  jobsLoading: boolean;
  plansLoading: boolean;
  recommendationsLoading: boolean;
  agentsError: string | null;
  jobsError: string | null;
  plansError: string | null;
  recommendationsError: string | null;
}

function createSnapshot(
  loading: boolean,
  projectScopedLoading: boolean,
): InsightsSnapshot {
  return {
    agentsStatus: null,
    jobs: [],
    plans: [],
    recommendations: null,
    agentsLoading: loading,
    jobsLoading: projectScopedLoading,
    plansLoading: projectScopedLoading,
    recommendationsLoading: projectScopedLoading,
    agentsError: null,
    jobsError: null,
    plansError: null,
    recommendationsError: null,
  };
}

function isAborted(err: unknown): boolean {
  return err instanceof ApiError && err.code === 'aborted';
}

const AGENTS_STATUS_CACHE_TTL_MS = 1500;
let inFlightAgentsStatus: Promise<AgentsStatusResponse> | null = null;
let cachedAgentsStatus: {
  value: AgentsStatusResponse;
  fetchedAt: number;
} | null = null;

function fetchAgentsStatusShared(force = false): Promise<AgentsStatusResponse> {
  const now = Date.now();
  if (
    !force &&
    cachedAgentsStatus &&
    now - cachedAgentsStatus.fetchedAt < AGENTS_STATUS_CACHE_TTL_MS
  ) {
    return Promise.resolve(cachedAgentsStatus.value);
  }
  if (!force && inFlightAgentsStatus) {
    return inFlightAgentsStatus;
  }

  const request = getAgentsStatus()
    .then((value) => {
      cachedAgentsStatus = { value, fetchedAt: Date.now() };
      return value;
    })
    .finally(() => {
      if (inFlightAgentsStatus === request) {
        inFlightAgentsStatus = null;
      }
    });

  inFlightAgentsStatus = request;
  return request;
}

/**
 * Read-only aggregation of existing backend endpoints used by Dashboard and
 * Visual Orchestration. Every field is loaded independently so one failing
 * endpoint does not hide the others, and nothing is fabricated when empty.
 */
export function useProjectInsights(
  projectId: string | null,
  enabled = true,
): ProjectInsights {
  const { apiReachable, backendHealth } = useAppState();
  const backendReady =
    enabled &&
    apiReachable &&
    backendHealth?.database.status === 'connected';

  const [snapshot, setSnapshot] = useState<InsightsSnapshot>(() =>
    createSnapshot(backendReady, backendReady && Boolean(projectId)),
  );
  const seqRef = useRef(0);
  const abortRef = useRef<AbortController | null>(null);

  const load = useCallback(
    async (showLoading: boolean): Promise<void> => {
      abortRef.current?.abort();
      const seq = ++seqRef.current;

      if (!backendReady) {
        setSnapshot(createSnapshot(false, false));
        return;
      }

      const controller = new AbortController();
      abortRef.current = controller;

      if (showLoading) {
        setSnapshot(createSnapshot(true, Boolean(projectId)));
      }

      const jobsPromise = projectId
        ? listProjectExecutionJobs(
            projectId,
            { limit: 20 },
            controller.signal,
          )
        : Promise.resolve<ExecutionJob[] | null>(null);
      const plansPromise = projectId
        ? listProjectSetupPlans(projectId, '', controller.signal)
        : Promise.resolve<SetupPlan[] | null>(null);
      const recommendationsPromise = projectId
        ? getProjectRecommendations(projectId, controller.signal)
        : Promise.resolve<ProjectRecommendationsResponse | null>(null);

      const [agentsResult, jobsResult, plansResult, recsResult] =
        await Promise.allSettled([
          fetchAgentsStatusShared(!showLoading),
          jobsPromise,
          plansPromise,
          recommendationsPromise,
        ]);

      if (seq !== seqRef.current || controller.signal.aborted) return;

      const agentsStatus =
        agentsResult.status === 'fulfilled' ? agentsResult.value : null;
      const jobs =
        jobsResult.status === 'fulfilled' && jobsResult.value
          ? jobsResult.value
          : [];
      const plans =
        plansResult.status === 'fulfilled' && plansResult.value
          ? plansResult.value
          : [];
      const recommendations =
        recsResult.status === 'fulfilled' && recsResult.value
          ? recsResult.value
          : null;

      const agentsError =
        agentsResult.status === 'rejected' && !isAborted(agentsResult.reason)
          ? getErrorMessage(
              agentsResult.reason,
              'Unable to check Local Agent status.',
            )
          : null;
      const jobsError =
        jobsResult.status === 'rejected' && !isAborted(jobsResult.reason)
          ? getErrorMessage(jobsResult.reason, 'Unable to load execution jobs.')
          : null;
      const plansError =
        plansResult.status === 'rejected' && !isAborted(plansResult.reason)
          ? getErrorMessage(plansResult.reason, 'Unable to load setup plans.')
          : null;
      const recommendationsError =
        recsResult.status === 'rejected' && !isAborted(recsResult.reason)
          ? getErrorMessage(
              recsResult.reason,
              'Unable to load MCP recommendations.',
            )
          : null;

      setSnapshot({
        agentsStatus,
        jobs,
        plans,
        recommendations,
        agentsLoading: false,
        jobsLoading: false,
        plansLoading: false,
        recommendationsLoading: false,
        agentsError,
        jobsError,
        plansError,
        recommendationsError,
      });
    },
    [backendReady, projectId],
  );

  useEffect(() => {
    void load(true);
    return () => {
      seqRef.current += 1;
      abortRef.current?.abort();
    };
  }, [load]);

  useEffect(() => {
    if (!backendReady) return;
    let active = true;
    const pollAgents = () => {
      void fetchAgentsStatusShared(true)
        .then((agentsStatus) => {
          if (!active) return;
          setSnapshot((previous) => ({
            ...previous,
            agentsStatus,
            agentsLoading: false,
            agentsError: null,
          }));
        })
        .catch((error: unknown) => {
          if (!active || isAborted(error)) return;
          setSnapshot((previous) => ({
            ...previous,
            agentsError: getErrorMessage(
              error,
              'Unable to check Local Agent status.',
            ),
          }));
        });
    };
    const intervalId = globalThis.setInterval(pollAgents, 10000);
    return () => {
      active = false;
      globalThis.clearInterval(intervalId);
    };
  }, [backendReady]);

  const refresh = useCallback(async () => {
    await load(false);
  }, [load]);

  return {
    ...snapshot,
    isAnyLoading:
      snapshot.agentsLoading ||
      snapshot.jobsLoading ||
      snapshot.plansLoading ||
      snapshot.recommendationsLoading,
    refresh,
  };
}
