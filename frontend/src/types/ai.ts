export type AiProviderId = 'ollama' | 'openai' | 'groq' | 'gemini';

export type ProviderType = 'local' | 'cloud';

export type ProviderStatus =
  | 'ready'
  | 'not_configured'
  | 'unavailable'
  | 'error';

export interface ProviderInfo {
  provider: AiProviderId;
  display_name: string;
  provider_type: ProviderType;
  configured: boolean;
  available: boolean;
  status: ProviderStatus;
  default_model: string;
  message: string;
  models_count: number | null;
}

export interface AiProvidersResponse {
  default_provider: string;
  providers: ProviderInfo[];
}

export interface ProviderModel {
  id: string;
  name: string;
  provider: string;
  installed: boolean;
  description: string;
}

export interface AiModelsResponse {
  provider: string;
  models: ProviderModel[];
}

export interface AiHealthResponse {
  status: 'ok' | 'degraded';
  default_provider: string;
  providers: ProviderInfo[];
}

export type AnalysisComplexity = 'low' | 'medium' | 'high';

export type AnalysisStatus = 'completed' | 'partial';

export interface RequirementAnalysis {
  project_summary: string;
  project_type: string;
  technologies: string[];
  required_capabilities: string[];
  integration_categories: string[];
  complexity: AnalysisComplexity;
  missing_information: string[];
  assumptions: string[];
  analysis_status: AnalysisStatus;
}

export interface ProjectAnalysisRecord {
  id: string;
  project_id: string;
  provider: string;
  model_name: string;
  analysis: RequirementAnalysis;
  created_at: string;
}

export interface AnalyzeProjectPayload {
  prompt: string;
  provider?: AiProviderId;
  model?: string;
}
