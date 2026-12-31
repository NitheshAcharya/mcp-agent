import type { McpServerApi } from './api';

export type DiscoverySourceStatus =
  | 'live_registry'
  | 'registry_partial'
  | 'catalog_fallback';

export type RecommendationMatchType = 'full' | 'partial';

export interface ScoreBreakdown {
  capability_relevance: number;
  integration_category_relevance: number;
  description_relevance: number;
  technology_compatibility: number;
  metadata_completeness: number;
  total_score: number;
  weights: Record<string, number>;
}

export interface RecommendationItem {
  id: string;
  project_id: string;
  analysis_id: string | null;
  server_id: string;
  rank: number;
  score: number;
  match_type: RecommendationMatchType;
  matched_capabilities: string[];
  missing_capabilities: string[];
  score_breakdown: ScoreBreakdown;
  explanation: string;
  created_at: string;
  server: McpServerApi;
}

export interface DiscoverMcpServersPayload {
  include_catalog?: boolean;
  max_results?: number;
  use_registry?: boolean;
}

export interface DiscoveryResultResponse {
  project_id: string;
  analysis_id: string;
  analysis_summary: string;
  source_status: DiscoverySourceStatus;
  registry_queries: string[];
  discovered_count: number;
  persisted_servers_count: number;
  evaluated_candidates_count: number;
  excluded_count: number;
  uncovered_capabilities: string[];
  warnings: string[];
  generated_at: string;
  recommendations: RecommendationItem[];
}

export interface ProjectRecommendationsResponse {
  project_id: string;
  analysis_id: string | null;
  analysis_summary: string | null;
  required_capabilities: string[];
  uncovered_capabilities: string[];
  generated_at: string | null;
  recommendations: RecommendationItem[];
}
