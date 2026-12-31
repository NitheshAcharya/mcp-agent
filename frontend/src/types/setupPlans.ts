import type { McpServerApi } from './api';

export type SetupPlanStatus =
  | 'draft'
  | 'needs_information'
  | 'under_review'
  | 'approved'
  | 'rejected';

export type SetupComplexity = 'low' | 'medium' | 'high';

export type InstallationMethod =
  | 'npm'
  | 'pypi'
  | 'docker'
  | 'remote'
  | 'unknown';

export type SetupPlanFieldType =
  | 'string'
  | 'boolean'
  | 'number'
  | 'path_list'
  | 'url';

export type RiskLevel = 'low' | 'medium' | 'high';

export interface SetupPlanPrerequisite {
  name: string;
  type: string;
  required: boolean;
  description: string;
}

export interface SetupPlanConfigurationField {
  key: string;
  label: string;
  field_type: SetupPlanFieldType;
  required: boolean;
  default_value: unknown;
  description: string;
  is_secret: boolean;
}

export interface SetupPlanEnvVar {
  name: string;
  description: string;
  required: boolean;
  is_secret: boolean;
  supply_phase: string;
}

export interface SetupPlanPermission {
  scope: string;
  risk_level: RiskLevel;
  description: string;
  requires_explicit_review: boolean;
}

export interface SetupPlanSecurityConsideration {
  severity: RiskLevel;
  title: string;
  description: string;
  mitigation: string;
}

export interface SetupPlanDocumentationLink {
  label: string;
  url: string;
}

export interface SetupPlanData {
  server_name: string;
  server_identifier: string;
  package_name: string;
  version: string;
  registry_source: string;
  verified_status: string;
  installation_method: InstallationMethod;
  installation_target: string;
  installation_method_verified: boolean;
  transport: string;
  runtime: string;
  prerequisites: SetupPlanPrerequisite[];
  runtime_dependencies: string[];
  configuration_fields: SetupPlanConfigurationField[];
  required_env_vars: SetupPlanEnvVar[];
  required_permissions: SetupPlanPermission[];
  security_considerations: SetupPlanSecurityConsideration[];
  proposed_config: Record<string, unknown>;
  documentation_links: SetupPlanDocumentationLink[];
  missing_information: string[];
  setup_complexity: SetupComplexity;
  explanation: string;
  notes: string[];
}

export interface SetupPlanApprovalHistoryEntry {
  action: string;
  timestamp: string;
  status: string;
  notes: string;
}

export interface SetupPlan {
  id: string;
  project_id: string;
  server_id: string;
  analysis_id: string | null;
  status: SetupPlanStatus;
  setup_complexity: SetupComplexity;
  installation_method: InstallationMethod;
  plan_data: SetupPlanData;
  user_config: Record<string, unknown>;
  approval_history: SetupPlanApprovalHistoryEntry[];
  approval_notes: string;
  approved_at: string | null;
  rejected_at: string | null;
  created_at: string;
  updated_at: string;
  server: McpServerApi;
}

export interface GenerateSetupPlansPayload {
  server_ids: string[];
  user_configs?: Record<string, Record<string, unknown>>;
}

export interface UpdateSetupPlanPayload {
  user_config: Record<string, unknown>;
  notes?: string;
}

export interface RegenerateSetupPlanPayload {
  user_config?: Record<string, unknown>;
}

export interface SetupPlanDecisionPayload {
  notes?: string;
}

export interface SelectedServerSummary {
  id: string;
  name: string;
  packageName?: string;
}
