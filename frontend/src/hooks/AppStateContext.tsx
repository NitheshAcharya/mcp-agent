import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from 'react';
import {
  ApiError,
  createProject as apiCreateProject,
  deleteProject as apiDeleteProject,
  getErrorMessage,
  getHealth,
  listActivityLogs,
  listMcpServers,
  listProjectIntegrations,
  listProjects,
  loadActiveProjectId,
  loadSettings,
  mapActivityLogApi,
  mapMcpServerApi,
  mapProjectApi,
  resetSettings,
  saveActiveProjectId,
  saveSettings,
  updateProject as apiUpdateProject,
  updateProjectIntegration,
  upsertProjectIntegration,
} from '../services';
import type {
  ActivityItem,
  AppRoute,
  AppSettings,
  BackendHealth,
  McpServer,
  McpServerApi,
  Project,
  ProjectIntegrationApi,
  ProjectStatus,
  ProjectType,
} from '../types';

export interface CreateProjectInput {
  name: string;
  description?: string;
  projectType?: ProjectType;
  naturalLanguagePrompt?: string;
  developmentGoal?: string;
  openWorkspace?: boolean;
}

export interface UpdateProjectInput {
  name?: string;
  description?: string;
  projectType?: ProjectType;
  naturalLanguagePrompt?: string;
  developmentGoal?: string;
  status?: ProjectStatus;
}

export interface AppStateContextValue {
  // Route & local UI preferences
  activeRoute: AppRoute;
  settings: AppSettings;
  navigate: (route: AppRoute) => void;
  updateSettings: (patch: Partial<AppSettings>) => void;
  resetLocalPreferences: () => void;

  // Backend data & connection status
  backendHealth: BackendHealth | null;
  apiReachable: boolean;
  isLoading: boolean;
  isRefreshing: boolean;
  isMutating: boolean;
  isIntegrationsLoading: boolean;
  error: string | null;
  mutationError: string | null;
  clearError: () => void;
  clearMutationError: () => void;
  refreshAll: () => Promise<void>;
  refreshActivity: () => Promise<void>;

  // Domain state (from FastAPI / PostgreSQL)
  projects: Project[];
  activeProjectId: string | null;
  activeProject: Project | null;
  catalogServers: McpServerApi[];
  projectIntegrations: ProjectIntegrationApi[];
  mcpServers: McpServer[];
  activityLog: ActivityItem[];

  // Actions
  selectProject: (projectId: string | null) => void;
  createProject: (input: CreateProjectInput) => Promise<Project>;
  updateProject: (projectId: string, patch: UpdateProjectInput) => Promise<Project>;
  deleteProject: (projectId: string) => Promise<void>;
  toggleMcpServerEnabled: (
    serverId: string,
    enabled?: boolean,
  ) => Promise<ProjectIntegrationApi>;
}

const VALID_ROUTES: ReadonlySet<AppRoute> = new Set([
  'dashboard',
  'guided',
  'workspace',
  'setup-plans',
  'execution',
  'agent',
  'discover',
  'integrations',
  'activity',
  'settings',
]);

function parseRouteFromHash(hash: string): AppRoute {
  const cleaned = hash.replace(/^#\/?/, '').split('?')[0]?.trim().toLowerCase() ?? '';
  if (VALID_ROUTES.has(cleaned as AppRoute)) {
    return cleaned as AppRoute;
  }
  return 'dashboard';
}

function resolveTheme(appearance: AppSettings['appearance']): 'light' | 'dark' {
  if (appearance === 'dark') return 'dark';
  if (appearance === 'light') return 'light';
  if (
    typeof window !== 'undefined' &&
    typeof window.matchMedia === 'function' &&
    window.matchMedia('(prefers-color-scheme: dark)').matches
  ) {
    return 'dark';
  }
  return 'light';
}

const AppStateContext = createContext<AppStateContextValue | null>(null);

export function AppStateProvider({ children }: { children: ReactNode }) {
  const [settings, setSettings] = useState<AppSettings>(() => loadSettings());
  const [activeRoute, setActiveRoute] = useState<AppRoute>(() =>
    typeof window !== 'undefined' ? parseRouteFromHash(window.location.hash) : 'dashboard',
  );

  const [backendHealth, setBackendHealth] = useState<BackendHealth | null>(null);
  const [apiReachable, setApiReachable] = useState<boolean>(false);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [isRefreshing, setIsRefreshing] = useState<boolean>(false);
  const [isMutating, setIsMutating] = useState<boolean>(false);
  const [isIntegrationsLoading, setIsIntegrationsLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [mutationError, setMutationError] = useState<string | null>(null);

  const [projects, setProjects] = useState<Project[]>([]);
  const [activeProjectId, setActiveProjectId] = useState<string | null>(() =>
    loadActiveProjectId(),
  );
  const activeProjectIdRef = useRef<string | null>(activeProjectId);
  activeProjectIdRef.current = activeProjectId;

  const [catalogServers, setCatalogServers] = useState<McpServerApi[]>([]);
  const [projectIntegrations, setProjectIntegrations] = useState<ProjectIntegrationApi[]>([]);
  const [activityLog, setActivityLog] = useState<ActivityItem[]>([]);

  const loadSeqRef = useRef(0);
  const integrationSeqRef = useRef(0);
  const dbConnectedRef = useRef(false);
  const hasLoadedOnceRef = useRef(false);

  const clearError = useCallback(() => setError(null), []);
  const clearMutationError = useCallback(() => setMutationError(null), []);

  const navigate = useCallback((route: AppRoute) => {
    setActiveRoute(route);
    if (typeof window !== 'undefined') {
      const targetHash = `#/${route}`;
      if (window.location.hash !== targetHash) {
        window.location.hash = targetHash;
      }
    }
  }, []);

  useEffect(() => {
    if (typeof window === 'undefined') return;

    const currentParsed = parseRouteFromHash(window.location.hash);
    const expectedHash = `#/${currentParsed}`;
    if (!window.location.hash || window.location.hash !== expectedHash) {
      window.history.replaceState(null, '', expectedHash);
    }

    const handleHashChange = () => {
      const nextRoute = parseRouteFromHash(window.location.hash);
      setActiveRoute(nextRoute);
      const normalized = `#/${nextRoute}`;
      if (window.location.hash !== normalized) {
        window.history.replaceState(null, '', normalized);
      }
    };

    window.addEventListener('hashchange', handleHashChange);
    return () => {
      window.removeEventListener('hashchange', handleHashChange);
    };
  }, []);

  useEffect(() => {
    if (typeof document === 'undefined') return;

    const applyDocumentAttributes = () => {
      const resolved = resolveTheme(settings.appearance);
      document.documentElement.dataset.theme = resolved;
      document.documentElement.dataset.density = settings.compactDensity
        ? 'compact'
        : 'comfortable';
    };

    applyDocumentAttributes();

    if (
      settings.appearance === 'system' &&
      typeof window !== 'undefined' &&
      typeof window.matchMedia === 'function'
    ) {
      const media = window.matchMedia('(prefers-color-scheme: dark)');
      const onChange = () => applyDocumentAttributes();
      media.addEventListener('change', onChange);
      return () => media.removeEventListener('change', onChange);
    }
    return undefined;
  }, [settings.appearance, settings.compactDensity]);

  const refreshActivity = useCallback(async () => {
    if (!dbConnectedRef.current) return;
    try {
      const entries = await listActivityLogs(50);
      setActivityLog(entries.map(mapActivityLogApi));
    } catch {
      // Non-fatal background refresh; keep existing list
    }
  }, []);

  const fetchIntegrationsForProject = useCallback(async (projectId: string | null) => {
    const seq = ++integrationSeqRef.current;
    if (!projectId || !dbConnectedRef.current) {
      setProjectIntegrations([]);
      setIsIntegrationsLoading(false);
      return;
    }

    setIsIntegrationsLoading(true);
    try {
      const items = await listProjectIntegrations(projectId);
      if (seq === integrationSeqRef.current) {
        setProjectIntegrations(items);
      }
    } catch (err) {
      if (seq === integrationSeqRef.current) {
        setProjectIntegrations([]);
        setMutationError(
          getErrorMessage(err, 'Failed to load project integrations.'),
        );
      }
    } finally {
      if (seq === integrationSeqRef.current) {
        setIsIntegrationsLoading(false);
      }
    }
  }, []);

  const refreshAll = useCallback(async () => {
    const seq = ++loadSeqRef.current;
    if (hasLoadedOnceRef.current) {
      setIsRefreshing(true);
    } else {
      setIsLoading(true);
    }
    setError(null);

    try {
      const health = await getHealth();
      if (seq !== loadSeqRef.current) return;

      setBackendHealth(health);
      setApiReachable(true);

      const isDbConnected = health.database.status === 'connected';
      dbConnectedRef.current = isDbConnected;

      if (!isDbConnected) {
        setProjects([]);
        setCatalogServers([]);
        setProjectIntegrations([]);
        setActivityLog([]);
        setError(health.database.message || 'Database is not connected.');
        return;
      }

      const [projectDtos, serverDtos, activityDtos] = await Promise.all([
        listProjects(),
        listMcpServers(),
        listActivityLogs(50),
      ]);
      if (seq !== loadSeqRef.current) return;

      const mappedProjects = projectDtos.map(mapProjectApi);
      setProjects(mappedProjects);
      setCatalogServers(serverDtos);
      setActivityLog(activityDtos.map(mapActivityLogApi));

      const currentSelected = activeProjectIdRef.current;
      const validSelected =
        currentSelected && mappedProjects.some((p) => p.id === currentSelected)
          ? currentSelected
          : (mappedProjects[0]?.id ?? null);

      setActiveProjectId(validSelected);
      activeProjectIdRef.current = validSelected;
      saveActiveProjectId(validSelected);

      if (validSelected) {
        await fetchIntegrationsForProject(validSelected);
      } else {
        setProjectIntegrations([]);
      }
    } catch (err) {
      if (seq !== loadSeqRef.current) return;
      dbConnectedRef.current = false;

      if (err instanceof ApiError && err.isNetworkError) {
        setApiReachable(false);
        setBackendHealth(null);
      } else if (err instanceof ApiError && err.isDatabaseUnavailable) {
        setApiReachable(true);
      }

      setProjects([]);
      setCatalogServers([]);
      setProjectIntegrations([]);
      setActivityLog([]);
      setError(
        getErrorMessage(
          err,
          'Unable to connect to the FastAPI backend. Please retry.',
        ),
      );
    } finally {
      if (seq === loadSeqRef.current) {
        hasLoadedOnceRef.current = true;
        setIsLoading(false);
        setIsRefreshing(false);
      }
    }
  }, [fetchIntegrationsForProject]);

  useEffect(() => {
    void refreshAll();
  }, [refreshAll]);

  const selectProject = useCallback(
    (projectId: string | null) => {
      const validTarget =
        projectId !== null && projects.some((project) => project.id === projectId)
          ? projectId
          : null;
      if (activeProjectIdRef.current === validTarget) {
        return;
      }
      setActiveProjectId(validTarget);
      activeProjectIdRef.current = validTarget;
      saveActiveProjectId(validTarget);
      setMutationError(null);
      void fetchIntegrationsForProject(validTarget);
    },
    [projects, fetchIntegrationsForProject],
  );

  const createProject = useCallback(
    async (input: CreateProjectInput): Promise<Project> => {
      setIsMutating(true);
      setMutationError(null);
      try {
        const dto = await apiCreateProject({
          name: input.name.trim(),
          description: input.description?.trim() ?? '',
          project_type: input.projectType ?? 'general',
          status: 'active',
          natural_language_prompt: input.naturalLanguagePrompt?.trim() ?? '',
          development_goal: input.developmentGoal?.trim() ?? '',
        });
        const created = mapProjectApi(dto);

        setProjects((prev) => [created, ...prev]);
        setActiveProjectId(created.id);
        activeProjectIdRef.current = created.id;
        saveActiveProjectId(created.id);
        setProjectIntegrations([]);

        void refreshActivity();

        if (input.openWorkspace ?? true) {
          navigate('workspace');
        }
        return created;
      } catch (err) {
        const message = getErrorMessage(err, 'Failed to create project.');
        setMutationError(message);
        throw err;
      } finally {
        setIsMutating(false);
      }
    },
    [navigate, refreshActivity],
  );

  const updateProject = useCallback(
    async (projectId: string, patch: UpdateProjectInput): Promise<Project> => {
      setIsMutating(true);
      setMutationError(null);
      try {
        const payload: {
          name?: string;
          description?: string;
          project_type?: ProjectType;
          status?: ProjectStatus;
          natural_language_prompt?: string;
          development_goal?: string;
        } = {};
        if (patch.name !== undefined) payload.name = patch.name.trim();
        if (patch.description !== undefined) payload.description = patch.description;
        if (patch.projectType !== undefined) payload.project_type = patch.projectType;
        if (patch.status !== undefined) payload.status = patch.status;
        if (patch.naturalLanguagePrompt !== undefined) {
          payload.natural_language_prompt = patch.naturalLanguagePrompt;
        }
        if (patch.developmentGoal !== undefined) {
          payload.development_goal = patch.developmentGoal;
        }

        const dto = await apiUpdateProject(projectId, payload);
        const updated = mapProjectApi(dto);

        setProjects((prev) =>
          prev.map((project) => (project.id === projectId ? updated : project)),
        );
        void refreshActivity();
        return updated;
      } catch (err) {
        const message = getErrorMessage(err, 'Failed to save project changes.');
        setMutationError(message);
        throw err;
      } finally {
        setIsMutating(false);
      }
    },
    [refreshActivity],
  );

  const deleteProject = useCallback(
    async (projectId: string): Promise<void> => {
      setIsMutating(true);
      setMutationError(null);
      try {
        await apiDeleteProject(projectId);

        let nextActiveId: string | null = activeProjectIdRef.current;
        setProjects((prev) => {
          const remaining = prev.filter((project) => project.id !== projectId);
          if (activeProjectIdRef.current === projectId) {
            nextActiveId = remaining[0]?.id ?? null;
          }
          return remaining;
        });

        if (activeProjectIdRef.current === projectId) {
          setActiveProjectId(nextActiveId);
          activeProjectIdRef.current = nextActiveId;
          saveActiveProjectId(nextActiveId);
          void fetchIntegrationsForProject(nextActiveId);
        }

        void refreshActivity();
      } catch (err) {
        const message = getErrorMessage(err, 'Failed to delete project.');
        setMutationError(message);
        throw err;
      } finally {
        setIsMutating(false);
      }
    },
    [fetchIntegrationsForProject, refreshActivity],
  );

  const toggleMcpServerEnabled = useCallback(
    async (
      serverId: string,
      enabled?: boolean,
    ): Promise<ProjectIntegrationApi> => {
      const targetProjectId = activeProjectIdRef.current;
      if (!targetProjectId) {
        const msg = 'Select or create an active project before enabling integrations.';
        setMutationError(msg);
        throw new Error(msg);
      }

      const existing = projectIntegrations.find(
        (item) =>
          item.installation.server_id === serverId ||
          item.installation.server.id === serverId,
      );
      const nextEnabled =
        typeof enabled === 'boolean' ? enabled : !Boolean(existing?.enabled);

      setIsMutating(true);
      setMutationError(null);
      try {
        const result = existing
          ? await updateProjectIntegration(targetProjectId, existing.id, {
              enabled: nextEnabled,
            })
          : await upsertProjectIntegration(targetProjectId, serverId, {
              enabled: nextEnabled,
              permissions: {},
              configuration_status: nextEnabled ? 'pending' : 'disabled',
            });

        setProjectIntegrations((prev) => {
          const index = prev.findIndex((item) => item.id === result.id);
          if (index >= 0) {
            return prev.map((item) => (item.id === result.id ? result : item));
          }
          return [result, ...prev];
        });

        void refreshActivity();
        return result;
      } catch (err) {
        const message = getErrorMessage(err, 'Failed to update integration.');
        setMutationError(message);
        throw err;
      } finally {
        setIsMutating(false);
      }
    },
    [projectIntegrations, refreshActivity],
  );

  const updateSettings = useCallback((patch: Partial<AppSettings>) => {
    setSettings((prev) => {
      const next: AppSettings = { ...prev, ...patch };
      saveSettings(next);
      return next;
    });
  }, []);

  const resetLocalPreferences = useCallback(() => {
    const fresh = resetSettings();
    setSettings(fresh);
  }, []);

  const activeProject = useMemo(
    () => projects.find((project) => project.id === activeProjectId) ?? null,
    [projects, activeProjectId],
  );

  const mcpServers = useMemo<McpServer[]>(() => {
    const byServerId = new Map<string, ProjectIntegrationApi>();
    for (const item of projectIntegrations) {
      const key = item.installation.server_id || item.installation.server.id;
      byServerId.set(key, item);
    }
    return catalogServers.map((server) =>
      mapMcpServerApi(server, byServerId.get(server.id)),
    );
  }, [catalogServers, projectIntegrations]);

  const value = useMemo<AppStateContextValue>(
    () => ({
      activeRoute,
      settings,
      navigate,
      updateSettings,
      resetLocalPreferences,
      backendHealth,
      apiReachable,
      isLoading,
      isRefreshing,
      isMutating,
      isIntegrationsLoading,
      error,
      mutationError,
      clearError,
      clearMutationError,
      refreshAll,
      refreshActivity,
      projects,
      activeProjectId,
      activeProject,
      catalogServers,
      projectIntegrations,
      mcpServers,
      activityLog,
      selectProject,
      createProject,
      updateProject,
      deleteProject,
      toggleMcpServerEnabled,
    }),
    [
      activeRoute,
      settings,
      navigate,
      updateSettings,
      resetLocalPreferences,
      backendHealth,
      apiReachable,
      isLoading,
      isRefreshing,
      isMutating,
      isIntegrationsLoading,
      error,
      mutationError,
      clearError,
      clearMutationError,
      refreshAll,
      refreshActivity,
      projects,
      activeProjectId,
      activeProject,
      catalogServers,
      projectIntegrations,
      mcpServers,
      activityLog,
      selectProject,
      createProject,
      updateProject,
      deleteProject,
      toggleMcpServerEnabled,
    ],
  );

  return (
    <AppStateContext.Provider value={value}>{children}</AppStateContext.Provider>
  );
}

export function useAppState(): AppStateContextValue {
  const ctx = useContext(AppStateContext);
  if (!ctx) {
    throw new Error('useAppState must be used inside <AppStateProvider>');
  }
  return ctx;
}
