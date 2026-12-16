export type Ref = { id: string; code: string; name: string };
export type WardRef = { id: string; number: number; name: string; is_demo: boolean };
export type UserRef = { id: string; full_name: string; designation?: string | null };

export type RoleCode = "SUPER_ADMIN" | "MAYOR" | "COMMISSIONER" | "DEPARTMENT_HEAD" | "FIELD_OFFICER" | "CITIZEN" | "AUDITOR" | "COUNCILLOR";

export type Me = {
  id: string;
  email: string;
  full_name: string;
  phone: string | null;
  designation: string | null;
  preferred_language: "en" | "pa" | "hi";
  is_demo: boolean;
  role: { id: string; code: RoleCode; name: string };
  department: Ref | null;
  ward: WardRef | null;
  permissions: string[];
  duty_status: DutyStatus;
};

export type DutyStatus = "ON_DUTY" | "OFF_DUTY" | "ON_LEAVE";

export type Status = "SUBMITTED" | "ASSIGNED" | "IN_PROGRESS" | "PENDING_APPROVAL" | "RESOLVED" | "CLOSED" | "REJECTED" | "REOPENED";
export type Priority = "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";

export type ComplaintListItem = {
  id: string;
  reference_no: string;
  title: string;
  status: Status;
  priority: Priority;
  authority: string;
  category: Ref | null;
  department: Ref | null;
  ward: WardRef | null;
  current_assignee: UserRef | null;
  address_text?: string | null;
  landmark?: string | null;
  citizen_name?: string | null;
  latitude: number | null;
  longitude: number | null;
  sla_due_at: string | null;
  start_due_at?: string | null;
  confirm_requested_at?: string | null;
  is_overdue: boolean;
  escalation_level: number;
  triaged: boolean;
  ai_category_code: string | null;
  created_at: string;
  updated_at: string;
  is_demo: boolean;
};

export type AISuggestion = {
  category_code: string | null;
  department_code: string | null;
  priority: Priority;
  confidence: number;
  summary: string;
  reasons: string[];
  alternatives: { category_code: string; score: number }[];
  provider: string;
  model: string;
  fallback_reason: string | null;
  advisory: boolean;
  suggested_category_name?: string | null;
  possible_duplicates?: Duplicate[];
  category_id?: string | null;
  category_name?: string | null;
  authority?: string;
};

export type Duplicate = { complaint_id: string; reference_no: string; title: string; status: Status; text_similarity: number; distance_m: number | null };

export type ComplaintDetail = ComplaintListItem & {
  description: string;
  address_text: string | null;
  landmark: string | null;
  source: string;
  external_ref: string | null;
  ai_suggestion: AISuggestion | null;
  ai_reviewed_at: string | null;
  triaged_at: string | null;
  first_response_at: string | null;
  resolved_at: string | null;
  closed_at: string | null;
  duplicate_of_id: string | null;
  citizen: { full_name: string; phone: string | null; email: string | null } | null;
  history: { id: string; from_status: Status | null; to_status: Status; note: string | null; is_public: boolean; created_at: string; changed_by: UserRef | null }[];
  attachments: { id: string; kind: string; file_name: string; mime_type: string; size_bytes: number; created_at: string; url: string; ai_analysis: { quality?: { width?: number; height?: number; warnings: string[] }; vision?: Record<string, unknown> } | null }[];
  comments: { id: string; body: string; is_internal: boolean; created_at: string; author: UserRef }[];
  assignments: { id: string; assignee: UserRef; assigned_by: UserRef | null; method: "AUTO" | "MANUAL"; reason: string | null; note: string | null; due_at: string | null; is_active: boolean; created_at: string; ended_at: string | null }[];
  feedback: { rating: number; satisfied: boolean; comment: string | null; created_at: string } | null;
  allowed_actions: string[];
  workflow: Workflow;
};

export type Workflow = {
  routed_automatically: boolean;
  assigned_at: string | null;
  assigned_automatically: boolean;
  start_due_at: string | null;
  work_started_at: string | null;
  resolve_due_at: string | null;
  work_completed_at: string | null;
  confirmed_at: string | null;
  confirmed_by: string | null;
  confirmation_method: "CITIZEN" | "COUNCILLOR" | "COMMISSIONER" | null;
  rework_count: number;
  confirm_reminders: number;
  confirmers: { citizen: boolean; councillors: string[]; commissioner_fallback: boolean };
  waiting_for_officer: string | null;
};

export type OfficerBoardRow = {
  id: string; full_name: string; designation: string | null; duty_status: DutyStatus; duty_updated_at: string | null;
  open_jobs: number; capacity: number; ward: { id: string; number: number; name: string } | null; available: boolean;
  is_active?: boolean; email?: string | null;
};

export type DepartmentAdmin = {
  id: string; code: string; name: string; name_pa: string | null; name_hi: string | null; description: string | null; authority: string;
  is_active: boolean; is_demo: boolean; auto_assign: boolean; max_open_per_officer: number;
  officers: number; officers_on_duty: number; heads: number; categories: number; open_complaints: number;
};

export type CategoryAdmin = {
  id: string; code: string; name: string; name_pa: string | null; name_hi: string | null; department_id: string | null; department_name: string | null;
  default_priority: Priority; sla_hours: number; keywords: string[]; authority: string; is_active: boolean; is_demo: boolean; open_complaints: number;
};

export type Category = {
  id: string;
  code: string;
  name: string;
  name_pa: string | null;
  name_hi: string | null;
  default_priority: Priority;
  sla_hours: number;
  authority: string;
  department: Ref | null;
  is_demo: boolean;
};

export type Department = { id: string; code: string; name: string; name_pa: string | null; name_hi: string | null; authority: string; is_demo: boolean };
export type Ward = WardRef & { zone: string | null; boundary_source: string; boundary_note: string | null };

export type Page<T> = { items: T[]; total: number; page: number; page_size: number };

export type Provenance = {
  period_start: string | null;
  period_end: string | null;
  generated_at: string;
  latest_record_at: string | null;
  includes_demo_data: boolean;
  record_counts?: { demo: number; non_demo: number };
  source: string;
  notes: string[];
};

export type Kpis = {
  received: number;
  resolved: number;
  open_now: number;
  overdue_now: number;
  critical_open: number;
  pending_review: number;
  pending_approval: number;
  reopened: number;
  avg_resolution_hours: number | null;
  sla_compliance_pct: number | null;
  avg_rating: number | null;
  feedback_count: number;
};

export type WardStat = { ward_id: string; ward_number: number; ward_name: string; is_demo: boolean; received: number; open: number; overdue: number; resolved: number; avg_resolution_hours: number | null };
export type DeptStat = { department_id: string; department_code: string; department_name: string; received: number; open: number; overdue: number; resolved: number; avg_resolution_hours: number | null };

export type WardMatrixRow = {
  ward_id: string; ward_number: number; ward_name: string; zone: string | null; is_demo: boolean; councillor: string | null;
  received: number; resolved: number; open_now: number; overdue_now: number; critical_open: number;
  sla_compliance_pct: number | null; avg_resolution_hours: number | null; reopened: number;
  avg_rating: number | null; feedback_count: number; top_category: string | null;
  previous: { received: number | null; resolved: number | null; sla_compliance_pct: number | null; avg_resolution_hours: number | null; avg_rating: number | null };
};
export type WardMatrix = { period: string; rows: WardMatrixRow[]; city: Kpis; provenance: Provenance };
export type Rank = { rank: number | null; of: number };
export type WardScorecard = Omit<Overview, "by_ward"> & {
  ward: { id: string; number: number; name: string; zone: string | null; is_demo: boolean; boundary_source: string; councillor: string | null };
  city_kpis: Kpis;
  ward_count: number;
  ranks: { sla_compliance_pct: Rank; overdue_now: Rank; avg_resolution_hours: Rank; received: Rank };
};

export type Overview = {
  period: string;
  kpis: Kpis;
  previous_kpis: Kpis;
  trend: { bucket: string; received: number; resolved: number }[];
  by_ward: WardStat[];
  by_department: DeptStat[];
  by_category: { category_code: string; category_name: string; received: number; open: number; overdue: number; resolved: number }[];
  overdue: { complaint_id: string; reference_no: string; title: string; status: Status; priority: Priority; category: string | null; department: string | null; ward: string | null; hours_overdue: number; escalation_level: number; assignee?: string | null; is_demo: boolean }[];
  activity: { at: string; complaint_id: string; reference_no: string; title: string; from_status: Status | null; to_status: Status; actor_role: string; is_demo: boolean }[];
  provenance: Provenance;
};

export type Notification = { id: string; channel: string; status: string; title: string; body: string; link: string | null; entity_type: string | null; delivery_detail: string | null; created_at: string; read_at: string | null };
export type NotificationPage = { items: Notification[]; total: number; unread: number; unread_updates: number; page: number; page_size: number; channels: Record<string, string> };

export type UpdateSeverity = "INFO" | "ADVISORY" | "URGENT";
export type CityUpdate = {
  id: string; title: string; body: string; category: string; category_label: string; severity: UpdateSeverity; issuer: string;
  ward: { id: string; number: number; name: string } | null; published_at: string; valid_until: string | null; link_url: string | null;
  status: "PUBLISHED" | "WITHDRAWN"; active: boolean; is_demo: boolean; withdrawn_at?: string | null;
  recipients_count?: number; author_role?: string; can_withdraw?: boolean;
};
export type CityUpdatePage = { items: CityUpdate[]; total: number; page: number; page_size: number; urgent_citywide: CityUpdate[]; categories: { code: string; label: string }[] };
export type UpdatePreferences = {
  city_updates: { enabled: boolean; topics: string[] }; categories: { code: string; label: string }[];
  ward: { id: string; number: number; name: string } | null; channels: Record<string, boolean>; note: string;
};
