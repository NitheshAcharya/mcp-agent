import { useCallback, useEffect, useState } from 'react';
import {
  ApiError,
  discoverMcpServerTools,
  formatTimestamp,
  getErrorMessage,
  listMcpServerTools,
} from '../../services';
import type { McpServer, McpToolsListResponse } from '../../types';
import {
  Badge,
  Button,
  CheckIcon,
  EmptyState,
  InfoIcon,
  Modal,
  RefreshIcon,
  WrenchIcon,
} from '../ui';
import { getToolDiscoveryStatusMeta } from './statusMeta';

export interface McpToolsModalProps {
  server: McpServer | null;
  projectId?: string;
  open: boolean;
  onClose: () => void;
  onToolsDiscovered?: (result: McpToolsListResponse) => void;
}

export function McpToolsModal({
  server,
  projectId,
  open,
  onClose,
  onToolsDiscovered,
}: McpToolsModalProps) {
  const [toolsData, setToolsData] = useState<McpToolsListResponse | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);
  const [expandedToolIds, setExpandedToolIds] = useState<
    Record<string, boolean>
  >({});

  const loadTools = useCallback(
    async (serverId: string, signal?: AbortSignal) => {
      setIsLoading(true);
      setError(null);
      try {
        const res = await listMcpServerTools(serverId, signal);
        if (signal?.aborted) return;
        setToolsData(res);
      } catch (err) {
        if (
          (err instanceof ApiError && err.code === 'aborted') ||
          signal?.aborted
        ) {
          return;
        }
        setError(getErrorMessage(err, 'Failed to load discovered tools.'));
      } finally {
        if (!signal?.aborted) {
          setIsLoading(false);
        }
      }
    },
    [],
  );

  useEffect(() => {
    if (!open || !server) {
      setSuccessMsg(null);
      setError(null);
      setExpandedToolIds({});
      return;
    }

    const controller = new AbortController();
    setToolsData(null);
    setSuccessMsg(null);
    setError(null);
    setExpandedToolIds({});
    void loadTools(server.id, controller.signal);

    return () => {
      controller.abort();
    };
  }, [open, server, loadTools]);

  if (!server) {
    return null;
  }

  const handleRefreshTools = async () => {
    setIsRefreshing(true);
    setError(null);
    setSuccessMsg(null);
    try {
      const res = await discoverMcpServerTools(server.id, {
        project_id: projectId ?? null,
        refresh: true,
      });
      setToolsData(res);
      setSuccessMsg(
        `Discovered ${res.tools_count} tool${res.tools_count === 1 ? '' : 's'} from ${res.server_name}.`,
      );
      onToolsDiscovered?.(res);
    } catch (err) {
      setError(
        getErrorMessage(
          err,
          'Tool discovery failed. Ensure the server and Local Agent are healthy.',
        ),
      );
    } finally {
      setIsRefreshing(false);
    }
  };

  const toggleSchema = (toolId: string) => {
    setExpandedToolIds((prev) => ({
      ...prev,
      [toolId]: !prev[toolId],
    }));
  };

  const tools = toolsData?.tools ?? [];
  const toolsCount = toolsData?.tools_count ?? server.toolsCount ?? 0;
  const lastSynced =
    toolsData?.tools_last_synced_at ?? server.toolsLastSyncedAt ?? null;

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={`Discovered Tools · ${server.name}`}
      subtitle={`${toolsCount} tool${toolsCount === 1 ? '' : 's'} · Last synced: ${
        lastSynced ? formatTimestamp(lastSynced) : 'Never synced'
      }`}
      size="lg"
      footer={
        <>
          <Button
            variant="primary"
            disabled={isLoading || isRefreshing}
            onClick={() => void handleRefreshTools()}
          >
            <RefreshIcon size={14} aria-hidden="true" />
            {isRefreshing ? 'Refreshing Tools…' : 'Refresh Tools'}
          </Button>
          <Button variant="secondary" onClick={onClose}>
            Close
          </Button>
        </>
      }
    >
      <div className="mcp-runtime-stack">
        {successMsg ? (
          <div className="mcp-runtime-banner mcp-runtime-banner--success" role="status">
            <CheckIcon size={15} aria-hidden="true" />
            <span>{successMsg}</span>
          </div>
        ) : null}

        {error ? (
          <div className="mcp-runtime-banner mcp-runtime-banner--danger" role="alert">
            <InfoIcon size={15} aria-hidden="true" />
            <span>{error}</span>
          </div>
        ) : null}

        {isLoading ? (
          <div className="mcp-runtime-loading">
            Loading discovered MCP tools…
          </div>
        ) : tools.length === 0 ? (
          <EmptyState
            icon={<WrenchIcon size={20} />}
            title="No tools discovered yet"
            description="No tools discovered yet — click Refresh Tools while the server is healthy."
            action={
              <Button
                variant="primary"
                disabled={isRefreshing}
                onClick={() => void handleRefreshTools()}
              >
                <RefreshIcon size={14} aria-hidden="true" />
                {isRefreshing ? 'Discovering…' : 'Refresh Tools'}
              </Button>
            }
          />
        ) : (
          <ul className="mcp-discovered-tool-list">
            {tools.map((tool) => {
              const statusMeta = getToolDiscoveryStatusMeta(
                tool.discovery_status,
              );
              const isExpanded = Boolean(expandedToolIds[tool.id]);
              const hasSchema =
                tool.input_schema !== null &&
                typeof tool.input_schema === 'object' &&
                Object.keys(tool.input_schema).length > 0;

              return (
                <li key={tool.id} className="mcp-discovered-tool-card">
                  <div className="mcp-discovered-tool-head">
                    <div className="mcp-discovered-tool-title-row">
                      <code className="mcp-tool-name">{tool.tool_name}</code>
                      <Badge tone={statusMeta.tone}>{statusMeta.label}</Badge>
                    </div>
                    {hasSchema ? (
                      <Button
                        variant="secondary"
                        size="sm"
                        type="button"
                        onClick={() => toggleSchema(tool.id)}
                      >
                        {isExpanded ? 'Hide Schema' : 'Input Schema'}
                      </Button>
                    ) : null}
                  </div>

                  <p className="mcp-discovered-tool-desc">
                    {tool.description?.trim() || 'No description provided.'}
                  </p>

                  {isExpanded && hasSchema ? (
                    <pre className="mcp-tool-schema-pre">
                      {JSON.stringify(tool.input_schema, null, 2)}
                    </pre>
                  ) : null}
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </Modal>
  );
}
