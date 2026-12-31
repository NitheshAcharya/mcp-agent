import type { AppSettings, McpCategory, ProjectType } from '../types/app';

export const MCP_CATEGORIES: readonly McpCategory[] = [
  'Development',
  'Database',
  'Design',
  'Productivity',
] as const;

export const PROJECT_TYPE_OPTIONS: ReadonlyArray<{
  value: ProjectType;
  label: string;
}> = [
  { value: 'general', label: 'General' },
  { value: 'web_app', label: 'Web App' },
  { value: 'backend_api', label: 'Backend API' },
  { value: 'data_pipeline', label: 'Data Pipeline' },
  { value: 'design_system', label: 'Design System' },
  { value: 'automation', label: 'Automation' },
  { value: 'cli_tool', label: 'CLI Tool' },
];

export const LOCAL_MODEL_OPTIONS: ReadonlyArray<{
  value: string;
  label: string;
  note: string;
}> = [
  {
    value: 'qwen2.5-coder-7b',
    label: 'Qwen 2.5 Coder 7B (Local)',
    note: 'Fast code & schema structuring on local GPU/CPU',
  },
  {
    value: 'llama-3.1-8b-instruct',
    label: 'Llama 3.1 8B Instruct (Local)',
    note: 'Balanced general reasoning for offline workflows',
  },
  {
    value: 'deepseek-r1-distill-14b',
    label: 'DeepSeek R1 Distill 14B (Local)',
    note: 'Higher-capacity planning model for local workstations',
  },
];

export const CLOUD_MODEL_OPTIONS: ReadonlyArray<{
  value: string;
  label: string;
  note: string;
}> = [
  {
    value: 'claude-3.7-sonnet',
    label: 'Claude 3.7 Sonnet (Cloud)',
    note: 'Recommended for tool planning & complex specifications',
  },
  {
    value: 'gpt-4o',
    label: 'GPT-4o (Cloud)',
    note: 'General-purpose multimodal & API integration reasoning',
  },
  {
    value: 'gemini-2.5-pro',
    label: 'Gemini 2.5 Pro (Cloud)',
    note: 'Long-context repository and architecture synthesis',
  },
];

export const DEFAULT_APP_SETTINGS: AppSettings = {
  aiProvider: 'hybrid',
  localModel: 'qwen2.5-coder-7b',
  cloudModel: 'claude-3.7-sonnet',
  appearance: 'light',
  compactDensity: false,
  confirmBeforeDisableIntegration: false,
  showDemoBanners: true,
};
