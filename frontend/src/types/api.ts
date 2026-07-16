export type Role =
  | "REQUESTER"
  | "DATA_OWNER"
  | "DATA_STEWARD"
  | "IT_PROVISIONER"
  | "SECURITY_REVIEWER"
  | "ADMIN"
  | "AUDITOR";

export interface AuthUser {
  id: string;
  email: string;
  display_name: string;
  department: string;
  role: Role;
  roles: Role[];
  role_scopes: Array<{
    role: Role;
    scope_type: "GLOBAL" | "DEPARTMENT" | "DOMAIN" | "ASSET";
    scope_value: string;
  }>;
  permissions: string[];
  auth_mode: "mock" | "oidc" | "local";
}

export interface AuthConfig {
  mock_enabled: boolean;
  oidc_enabled: boolean;
  local_enabled: boolean;
  login_path: string;
}

export interface AdminConfigResponse {
  authentication: {
    mock_enabled: boolean;
    local_enabled: boolean;
    oidc_enabled: boolean;
    allowed_email_domains: string[];
    session_hours: number;
    verification_hours: number;
    password_reset_minutes: number;
    secure_cookie: boolean;
  };
  email: {
    configured: boolean;
    host: string | null;
    port: number;
    transport: "ssl" | "starttls" | "plaintext";
    username_configured: boolean;
    password_configured: boolean;
    sender_domain: string | null;
  };
  integrations: {
    openmetadata_configured: boolean;
    openmetadata_mode: "external" | "mock";
    openmetadata_ssl_verified: boolean;
    openmetadata_token_configured: boolean;
    malware_scanner_mode: string;
    malware_scanner_configured: boolean;
  };
  application: {
    environment: string;
    api_docs_enabled: boolean;
    allowed_hosts: string[];
    cors_origins: string[];
    attachment_max_bytes: number;
    attachment_url_ttl_seconds: number;
  };
}

export interface AdminUser {
  id: string;
  email: string;
  display_name: string;
  department: string;
  active: boolean;
  email_verified: boolean;
  auth_mode: "mock" | "oidc" | "local";
  roles: Array<{ role: Role; source: string }>;
  created_at: string;
  updated_at: string;
}

export interface AdminUserListResponse {
  items: AdminUser[];
  total: number;
  page: number;
  page_size: number;
}

export type PolicyStatus = "DRAFT" | "PUBLISHED" | "RETIRED";
export type PolicyField =
  | "always"
  | "contains_personal_data"
  | "external_sharing"
  | "restricted_data"
  | "confidential_data"
  | "sensitive_tag"
  | "missing_owner"
  | "missing_description"
  | "quality_warning"
  | "cross_domain"
  | "large_volume"
  | "direct_production_access"
  | "long_retention"
  | "identifier_columns"
  | "wildcard_columns"
  | "usage_type"
  | "access_type"
  | "retention_period_days"
  | "urgency"
  | "estimated_volume"
  | "department"
  | "risk_level"
  | "risk_score";
export type PolicyOperator = "eq" | "neq" | "gt" | "gte" | "lt" | "lte" | "in" | "contains";
export type PolicyValue = string | number | boolean | Array<string | number | boolean>;
export type ApprovalType = "DATA_OWNER" | "DATA_STEWARD" | "SECURITY_REVIEWER";

export interface PolicyPredicate {
  field: PolicyField;
  operator: PolicyOperator;
  value: PolicyValue;
}

export interface PolicyCondition {
  match: "ALL" | "ANY";
  predicates: PolicyPredicate[];
}

export interface RiskPolicyRule {
  code: string;
  name: string;
  description: string;
  priority: number;
  condition: PolicyCondition;
  score: number;
  severity: "LOW" | "MEDIUM" | "HIGH";
  enabled: boolean;
}

export interface ApprovalPolicyStep {
  approval_type: ApprovalType;
  label: string;
  reason: string;
}

export interface WorkflowPolicyRule {
  code: string;
  name: string;
  description: string;
  priority: number;
  condition: PolicyCondition;
  steps: ApprovalPolicyStep[];
  enabled: boolean;
}

export interface PolicyVersionSummary {
  id: string;
  version: number;
  status: PolicyStatus;
  title: string;
  description: string;
  based_on_id: string | null;
  lock_version: number;
  risk_rule_count: number;
  workflow_rule_count: number;
  created_by_id: string | null;
  published_by_id: string | null;
  created_at: string;
  updated_at: string;
  published_at: string | null;
  retired_at: string | null;
}

export interface PolicyVersionListResponse {
  items: PolicyVersionSummary[];
  active_version_id: string | null;
}

export interface PolicyVersion extends PolicyVersionSummary {
  risk_rules: RiskPolicyRule[];
  workflow_rules: WorkflowPolicyRule[];
}

export interface PolicySimulation {
  policy_version_id: string;
  policy_version_number: number;
  request_id: string;
  score: number;
  level: "LOW" | "MEDIUM" | "HIGH";
  reasons: Array<{ code: string; name: string; description: string; score: number; severity: string }>;
  approval_route: Array<{ sequence: number; approval_type: ApprovalType; label: string; reason: string }>;
  estimated_review_hours: number;
}

export interface OpenMetadataHealth {
  status: "ok" | "mock" | "not_configured" | "unavailable" | "unauthorized" | "limited";
  available: boolean;
  mode: "external" | "mock";
  ssl: "verified" | "disabled" | "not_applicable" | "not_checked";
  authentication: "verified" | "anonymous" | "missing" | "invalid" | "limited" | "mock" | "not_checked";
  version: string | null;
  capabilities: Record<string, boolean>;
  message: string;
}

export type CatalogEntityType =
  | "table"
  | "dashboard"
  | "databaseSchema"
  | "pipeline"
  | "topic"
  | "mlmodel"
  | "apiCollection"
  | "apiEndpoint";

export interface CatalogReference {
  id: string | null;
  name: string;
  display_name: string;
}

export interface CatalogTag {
  fully_qualified_name: string;
  name: string;
  source: string | null;
}

export interface CatalogAsset {
  id: string;
  entity_type: CatalogEntityType;
  name: string;
  display_name: string;
  fully_qualified_name: string;
  description: string | null;
  service_name: string | null;
  service_type: string | null;
  database_name: string | null;
  schema_name: string | null;
  owners: CatalogReference[];
  domains: CatalogReference[];
  data_products: CatalogReference[];
  glossary_terms: CatalogTag[];
  tags: CatalogTag[];
  tier: string | null;
  certification: string | null;
  updated_at: number | null;
  sensitivity: "PUBLIC" | "INTERNAL" | "CONFIDENTIAL" | "RESTRICTED" | "UNKNOWN";
  column_count: number;
  metadata_source: "openmetadata" | "mock";
}

export interface CatalogColumn {
  name: string;
  data_type: string | null;
  description: string | null;
  tags: CatalogTag[];
}

export interface CatalogAssetDetail extends CatalogAsset {
  columns: CatalogColumn[];
  warnings: string[];
  quality: CatalogQuality;
  lineage_status: "available" | "not_verified" | "unavailable";
}

export interface CatalogQuality {
  status: "available" | "not_verified" | "unavailable";
  message: string;
  total: number;
  passed: number;
  failed: number;
  aborted: number;
  recent_results: Array<{
    name: string;
    status: "Success" | "Failed" | "Aborted" | "Unknown";
    timestamp: number | null;
    result: string | null;
  }>;
}

export interface CatalogLineageNode {
  id: string;
  entity_type: string;
  name: string;
  display_name: string;
  fully_qualified_name: string;
}

export interface CatalogLineage {
  status: "available" | "unavailable";
  message: string;
  entity: CatalogLineageNode | null;
  nodes: CatalogLineageNode[];
  upstream_edges: Array<{ from_entity: string; to_entity: string; column_mapping_count: number }>;
  downstream_edges: Array<{ from_entity: string; to_entity: string; column_mapping_count: number }>;
}

export interface CatalogLookupResponse {
  lookup_type: string;
  items: CatalogReference[];
  total: number;
  mode: "openmetadata" | "mock";
}

export interface CatalogSearchResponse {
  items: CatalogAsset[];
  total: number;
  page: number;
  page_size: number;
  has_more: boolean;
  mode: "openmetadata" | "mock";
}

export interface CatalogCapabilities {
  search: boolean;
  pagination: boolean;
  detail_entity_types: CatalogEntityType[];
  owners: boolean;
  domains: boolean;
  tags: boolean;
  columns: boolean;
  quality: boolean;
  lineage: boolean;
  mode: "openmetadata" | "mock";
  verified_version: string | null;
  searchable_entity_types: CatalogEntityType[];
  lookup_types: string[];
  exact_filter_fields: string[];
  quality_entity_types: CatalogEntityType[];
  degraded_capabilities: string[];
}

export type RequestStatus =
  | "DRAFT"
  | "SUBMITTED"
  | "UNDER_REVIEW"
  | "NEED_MORE_INFORMATION"
  | "RESUBMITTED"
  | "APPROVED"
  | "REJECTED"
  | "PROVISIONING"
  | "PROVISIONING_BLOCKED"
  | "READY_FOR_DELIVERY"
  | "DELIVERED"
  | "IN_USE"
  | "ISSUE_REPORTED"
  | "INVESTIGATING"
  | "RESOLVED"
  | "CLOSED"
  | "CANCELLED"
  | "EXPIRED";

export interface RequestAssetSelection {
  entity_id: string;
  entity_type: CatalogEntityType;
  requested_columns: string[];
  row_filter_description: string | null;
  requested_date_range: string | null;
  access_level: string | null;
  purpose_specific_notes: string | null;
}

export interface RequestedAsset extends RequestAssetSelection {
  id: string;
  fully_qualified_name: string;
  display_name: string;
  description: string | null;
  owners: Array<Record<string, unknown>>;
  domains: Array<Record<string, unknown>>;
  tags: Array<Record<string, unknown>>;
  quality: Record<string, unknown>;
}

export interface RequestSummary {
  id: string;
  request_number: string;
  title: string;
  department: string;
  status: RequestStatus;
  current_step: string | null;
  asset_count: number;
  updated_at: string;
  submitted_at: string | null;
  version: number;
}

export interface RequestListResponse {
  items: RequestSummary[];
  total: number;
  page: number;
  page_size: number;
}

export interface RequestDetail {
  id: string;
  request_number: string;
  requester_id: string;
  requester_name: string;
  title: string;
  business_purpose: string;
  expected_outcome: string | null;
  project_name: string | null;
  existing_reports_insufficient_reason: string | null;
  department: string;
  usage_type: string | null;
  access_type: string | null;
  requested_start_date: string | null;
  requested_end_date: string | null;
  retention_period_days: number | null;
  contains_personal_data: boolean;
  external_sharing: boolean;
  external_recipients: string | null;
  data_protection_measures: string | null;
  estimated_volume: string | null;
  urgency: string;
  declarations: Record<string, boolean>;
  risk_level: "LOW" | "MEDIUM" | "HIGH" | null;
  risk_score: number | null;
  risk_reasons: RiskReason[];
  approval_route: ApprovalRouteStep[];
  estimated_review_hours: number | null;
  status: RequestStatus;
  current_step: string | null;
  version: number;
  submitted_at: string | null;
  created_at: string;
  updated_at: string;
  assets: RequestedAsset[];
  approvals: ApprovalView[];
  timeline: AuditEventView[];
  can_edit: boolean;
  can_submit: boolean;
  can_resubmit: boolean;
  can_cancel: boolean;
  can_confirm_receipt: boolean;
  can_report_issue: boolean;
}

export interface RiskReason {
  code: string;
  name: string;
  description: string;
  score: number;
  severity: string;
}

export interface ApprovalRouteStep {
  sequence: number;
  approval_type: string;
  label: string;
  reason: string;
}

export interface ApprovalView {
  id: string;
  approver_id: string;
  approver_name: string;
  approval_type: string;
  round: number;
  sequence: number;
  status: string;
  decision: string | null;
  comments: string | null;
  conditions: Record<string, unknown>;
  decided_at: string | null;
  due_at: string | null;
}

export interface AuditEventView {
  id: string;
  actor_id: string | null;
  actor_name: string | null;
  action: string;
  entity_type: string;
  entity_id: string;
  previous: Record<string, unknown>;
  new: Record<string, unknown>;
  correlation_id: string;
  created_at: string;
}

export interface ApprovalSummary {
  id: string;
  request_id: string;
  request_number: string;
  request_title: string;
  requester_name: string;
  department: string;
  approval_type: string;
  sequence: number;
  status: string;
  request_status: RequestStatus;
  risk_level: string | null;
  risk_score: number | null;
  due_at: string | null;
  created_at: string;
}

export interface ApprovalListResponse {
  items: ApprovalSummary[];
  total: number;
  page: number;
  page_size: number;
}

export interface ApprovalDetail {
  approval: ApprovalView;
  request: {
    id: string;
    request_number: string;
    title: string;
    requester_name: string;
    department: string;
    business_purpose: string;
    expected_outcome: string | null;
    requested_start_date: string | null;
    requested_end_date: string | null;
    retention_period_days: number | null;
    contains_personal_data: boolean;
    external_sharing: boolean;
    estimated_volume: string | null;
    status: RequestStatus;
    version: number;
    assets: RequestedAsset[];
  };
  risk: {
    score: number;
    level: "LOW" | "MEDIUM" | "HIGH";
    reasons: RiskReason[];
    approval_route: ApprovalRouteStep[];
    estimated_review_hours: number;
  } | null;
  prior_approvals: ApprovalView[];
  can_decide: boolean;
  can_reassign: boolean;
}

export interface NotificationView {
  id: string;
  request_id: string | null;
  type: string;
  title: string;
  message: string;
  read_at: string | null;
  created_at: string;
}

export interface NotificationListResponse {
  items: NotificationView[];
  total: number;
  unread: number;
  page: number;
  page_size: number;
}

export type ProvisioningStatus = "TODO" | "IN_PROGRESS" | "BLOCKED" | "READY" | "DELIVERED" | "FAILED" | "CANCELLED";

export interface ProvisioningTask {
  id: string;
  request_id: string;
  request_number: string;
  request_title: string;
  requester_name: string;
  assignee_id: string | null;
  assignee_name: string | null;
  task_type: string;
  status: ProvisioningStatus;
  request_status: RequestStatus;
  delivery_method: string | null;
  delivery_location: string | null;
  access_start_at: string | null;
  access_expires_at: string | null;
  technical_conditions: string | null;
  delivery_config: Record<string, unknown>;
  validation_result: string | null;
  completion_evidence: string | null;
  blocked_reason: string | null;
  completion_notes: string | null;
  completed_at: string | null;
  delivered_at: string | null;
  version: number;
  created_at: string;
  updated_at: string;
}

export interface ProvisioningListResponse {
  items: ProvisioningTask[];
  total: number;
  page: number;
  page_size: number;
}

export interface DataIssue {
  id: string;
  request_id: string;
  request_number: string;
  request_title: string;
  request_status: RequestStatus;
  requested_asset_id: string | null;
  asset_name: string | null;
  reporter_id: string;
  reporter_name: string;
  assigned_steward_id: string | null;
  assigned_steward_name: string | null;
  category: string;
  severity: string;
  priority: string;
  title: string;
  description: string;
  expected_result: string | null;
  actual_result: string | null;
  observed_at: string | null;
  work_blocked: boolean;
  status: "OPEN" | "INVESTIGATING" | "RESOLVED" | "CANCELLED";
  investigation_notes: string | null;
  root_cause: string | null;
  resolution: string | null;
  metadata_update_required: boolean;
  resolved_at: string | null;
  version: number;
  created_at: string;
  updated_at: string;
}

export interface IssueListResponse {
  items: DataIssue[];
  total: number;
  page: number;
  page_size: number;
}

export interface IssueAssignee {
  id: string;
  display_name: string;
  department: string;
}

export interface IssueAttachment {
  id: string;
  filename: string;
  mime_type: string;
  size: number;
  scan_status: string;
  download_url: string;
  created_at: string;
}

export interface MetadataProposal {
  id: string;
  issue_id: string;
  request_id: string;
  requested_asset_id: string | null;
  proposed_by_id: string;
  proposed_by_name: string;
  change_type: string;
  target_fqn: string;
  current_value: Record<string, unknown>;
  proposed_value: Record<string, unknown>;
  justification: string;
  status: string;
  review_comments: string | null;
  version: number;
  created_at: string;
  updated_at: string;
}

export interface MetadataProposalListResponse {
  items: MetadataProposal[];
  total: number;
  page: number;
  page_size: number;
}

export interface GovernanceMetrics {
  metrics: Array<{ key: string; label: string; value: number; definition: string }>;
  requests_by_status: Array<{ key: string; count: number }>;
  issues_by_category: Array<{ key: string; count: number }>;
  requests_by_department: Array<{ key: string; count: number }>;
}
