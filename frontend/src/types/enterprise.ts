export type Role = "REQUESTER" | "CHECKER" | "APPROVER";
export type Lane = "GREEN" | "AMBER" | "RED";
export type RequestStatus =
  | "DRAFT"
  | "SUBMITTED"
  | "CHECKER_VERIFIED"
  | "IN_BATCH"
  | "APPROVED_PAID"
  | "CLARIFY_NEEDED"
  | "BLOCKED"
  | "REJECTED";

export interface Organization {
  org_id: string;
  name: string;
  tax_id: string;
  total_cash: number;
}

export interface Department {
  dept_id: string;
  name: string;
  budget_quarterly: number;
  budget_spent: number;
  budget_remaining: number;
  utilization_pct: number;
}

export interface Employee {
  emp_id: string;
  dept_id: string;
  full_name: string;
  email: string;
  role: Role;
  role_tier: number;
  daily_approved: number;
}

export interface ExpensePolicy {
  policy_id: string;
  category: string;
  max_per_item: number;
  auto_green_limit: number;
  description_vi: string;
}

export interface EvidenceHighlight {
  field: string;
  label_vi: string;
  value: string;
  severity: "green" | "amber" | "red";
  bbox: [number, number, number, number];
}

export interface PaymentRequestItem {
  req_id: string;
  intent_id: string;
  dept_id: string;
  dept_name: string;
  requester_id: string;
  requester_name: string;
  batch_id: string | null;
  doc_id: string | null;
  po_id: string | null;
  po_number: string | null;
  vendor_id: string | null;
  req_type: "EXPENSE_REIMB" | "VENDOR_AP" | "ADVANCE";
  category: string;
  recipient_name: string;
  recipient_account: string;
  bank_code: string;
  amount_requested: number;
  amount_eligible: number;
  policy_overage: number;
  invoice_date: string | null;
  invoice_number: string | null;
  privacy_trace_id: string | null;
  note: string;
  source_type: "CHAT" | "VOICE" | "OCR_IMAGE" | "OCR_PDF" | "XML_INVOICE";
  lane: Lane;
  decision: string;
  reasons_vi: string[];
  evidence_highlights: EvidenceHighlight[];
  ekyc_required: boolean;
  status: RequestStatus;
  created_at: string;
}

export interface PaymentBatch {
  batch_id: string;
  title: string;
  created_by: string;
  total_amount: number;
  item_count: number;
  ca_signature_ref: string | null;
  ekyc_verified: boolean;
  ekyc_required: boolean;
  status: "PENDING_CFO" | "SIGNED_PAID" | "REJECTED";
  created_at: string;
  signed_at: string | null;
  items: PaymentRequestItem[];
}

export interface AuditVerification {
  chain_valid: boolean;
  total_entries: number;
  verified_entries: number;
  broken_log_id: number | null;
  head_hash: string;
  message_vi: string;
}

export interface WorkspaceState {
  active_role: Role;
  organization: Organization;
  departments: Department[];
  employees: Employee[];
  expense_policies: ExpensePolicy[];
  requests: PaymentRequestItem[];
  batches: PaymentBatch[];
  badges: Record<Role, number>;
  lane_counts: Record<Lane, number>;
  kpis: {
    pending_sign_total: number;
    pending_batch_count: number;
    budget_remaining_total: number;
    budget_quarterly_total: number;
    budget_spent_total: number;
    blocked_risk_amount: number;
    blocked_risk_count: number;
    avg_review_minutes: number;
  };
  audit_summary: AuditVerification;
  privacy_traces_count: number;
  latest_privacy_trace_id: string | null;
  adapters: Record<string, string>;
}

export interface ThreeWayMatch {
  invoice_amount: number;
  po_number: string | null;
  po_amount: number | null;
  variance_amount: number | null;
  variance_pct: number | null;
  match_status: string;
  dept_name: string;
  budget_remaining: number;
  budget_after_pct: number;
  budget_ok: boolean;
}

export interface XRayPayload {
  request: PaymentRequestItem;
  document: {
    doc_id: string;
    source_format: string;
    file_name: string;
    file_url: string;
    invoice_symbol: string;
    invoice_no: string;
    vendor_tax_id: string;
    content_sha256: string;
    extracted: Record<string, unknown> & {
      vendor_name?: string;
      vendor_tax_id?: string;
      po_number?: string;
      recipient_account?: string;
      bank_code?: string;
      total_amount?: number;
      line_items?: Array<{ name: string; qty: string; amount: number }>;
    };
    ocr_raw_text: string;
  } | null;
  three_way_match: ThreeWayMatch | null;
  bank_change_diff: {
    vendor_name: string;
    tax_id: string;
    stored_account: string;
    stored_bank: string;
    incoming_account: string;
    incoming_bank: string;
  } | null;
  evidence_highlights: EvidenceHighlight[];
  reasons_vi: string[];
  history: Array<{
    log_id: number;
    actor_id: string;
    actor_role: string;
    action: string;
    diff: Record<string, unknown>;
    created_at: string;
  }>;
}

export interface BatchImpactPreview {
  batch_id: string;
  selected_count: number;
  total_selected: number;
  cash_before: number;
  cash_after: number;
  departments: Array<{
    dept_id: string;
    name: string;
    budget_quarterly: number;
    spent_before: number;
    delta: number;
    spent_after: number;
    pct_before: number;
    pct_after: number;
    warning: "OK" | "NEAR_LIMIT" | "OVER_BUDGET";
  }>;
  ekyc: {
    ekyc_required: boolean;
    reason_vi: string;
  };
}

export interface PrivacyTraceSummary {
  trace_id: string;
  source_action: string;
  created_at: string;
  token_counts: Record<string, number>;
  tokens_masked_count: number;
  leaked_fields_count: number;
  fail_closed_passed: boolean;
}

export interface PrivacyTraceDetail {
  trace_id: string;
  source_action: string;
  created_at: string;
  raw_internal: Record<string, unknown>;
  masked_outbound: Record<string, unknown>;
  tokens_masked: string[];
  leaked_fields_count: number;
  fail_closed_passed: boolean;
  ttl_seconds: number;
  note_vi: string;
}

export interface AuditLogRow {
  log_id: number;
  actor_id: string;
  actor_role: string;
  action: string;
  entity_type: string;
  entity_id: string;
  diff_json: string;
  prev_hash: string;
  entry_hash: string;
  created_at: string;
}

export interface DemoScenario {
  id: string;
  code: string;
  title: string;
  role: Role;
  duration: string;
  description: string;
}

export interface CopilotResponse {
  answer_vi: string;
  table: Array<{
    dept_name: string;
    budget_quarterly: number;
    budget_spent: number;
    budget_remaining: number;
    utilization_pct: number;
  }>;
  blocked_summary: { blocked_count: number; blocked_total: number };
  drill_links: Array<{ req_id: string; label: string; amount: number; lane: Lane }>;
  privacy_trace_id: string;
  ai_mode: string;
  ai_note_vi: string;
}
