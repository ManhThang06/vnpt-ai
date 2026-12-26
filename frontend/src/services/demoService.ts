/**
 * SafePay Enterprise API client.
 * Uses relative `/api/*` paths by default so Next.js rewrite proxy handles backend routing cleanly.
 */
import type {
  AuditLogRow,
  AuditVerification,
  BatchImpactPreview,
  CopilotResponse,
  DemoScenario,
  PrivacyTraceDetail,
  PrivacyTraceSummary,
  Role,
  WorkspaceState,
  XRayPayload,
} from "@/types/enterprise";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/+$/, "") || "";

export function makeIntentId(prefix = "ent"): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return `${prefix}-${crypto.randomUUID()}`;
  }
  return `${prefix}-${Date.now()}-${Math.floor(Math.random() * 1_000_000)}`;
}

async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, { ...init, cache: "no-store" });
  if (!res.ok) {
    let msg = `Yêu cầu thất bại (HTTP ${res.status})`;
    try {
      const body = await res.json();
      if (body?.detail) msg = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
      else if (body?.message) msg = String(body.message);
    } catch {
      // ignore
    }
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

export const enterpriseApi = {
  getWorkspaceState: (role: Role) => apiFetch<WorkspaceState>(`/api/workspace/state?role=${role}`),
  getScenarios: () => apiFetch<{ scenarios: DemoScenario[] }>("/api/demo/scenarios"),
  resetDemo: () =>
    apiFetch<{ status: string; balance: number; elapsed_ms?: number; message_vi?: string }>(
      "/api/demo/reset",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ user_id: "u_demo" }),
      }
    ),
  triggerScenario: (id: string) =>
    apiFetch<{
      scenario_id: string;
      target_role: Role;
      focus_req_id?: string;
      focus_batch_id?: string;
      privacy_trace_id?: string;
      qa_result?: CopilotResponse;
      audit_verify?: AuditVerification;
      message_vi: string;
    }>(`/api/demo/scenario/${id}`, { method: "POST" }),
  uploadBatch: (formData: FormData) =>
    apiFetch<{
      count: number;
      items: Array<{
        req_id: string;
        file_name: string;
        recipient_name: string;
        amount_requested: number;
        amount_eligible: number;
        policy_overage: number;
        lane: "GREEN" | "AMBER" | "RED";
        reasons_vi: string[];
        privacy_trace_id: string;
        extraction_status: string;
      }>;
      summary: {
        total_requested: number;
        total_eligible: number;
        total_overage: number;
        green_count: number;
        amber_count: number;
        red_count: number;
      };
    }>("/api/intake/upload-batch", { method: "POST", body: formData }),
  getXRay: (reqId: string) => apiFetch<XRayPayload>(`/api/requests/${reqId}/xray`),
  inlineEdit: (
    reqId: string,
    payload: {
      reason: string;
      recipient_name?: string;
      recipient_account?: string;
      bank_code?: string;
      amount_requested?: number;
      po_number?: string;
    }
  ) =>
    apiFetch<XRayPayload>(`/api/requests/${reqId}/inline-edit`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ...payload, actor_id: "emp_chk", actor_role: "CHECKER" }),
    }),
  decideRequest: (reqId: string, action: "VERIFY" | "CLARIFY" | "BLOCK" | "REJECT", reason = "") =>
    apiFetch<{ req_id: string; status: string; action: string }>(`/api/requests/${reqId}/decision`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action, actor_id: "emp_chk", actor_role: "CHECKER", reason }),
    }),
  createBatch: (title: string, reqIds: string[]) =>
    apiFetch<{ batch_id: string; title: string; total_amount: number; item_count: number }>("/api/batches", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title, req_ids: reqIds, created_by: "emp_chk" }),
    }),
  previewBatchImpact: (batchId: string, selectedReqIds: string[]) =>
    apiFetch<BatchImpactPreview>(`/api/batches/${batchId}/preview-impact`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ selected_req_ids: selectedReqIds }),
    }),
  signBatch: (
    batchId: string,
    payload: { pin: string; sign_intent_id: string; ekyc_confirmed: boolean; selected_req_ids: string[] }
  ) =>
    apiFetch<{
      batch_id: string;
      status: string;
      total_amount: number;
      ca_signature_ref: string;
      ekyc_verified: boolean;
      idempotent_replay: boolean;
      message_vi: string;
      ca_receipt?: { payload_digest_sha256: string; certificate_subject: string };
    }>(`/api/batches/${batchId}/sign`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ...payload, approver_id: "emp_cfo" }),
    }),
  askCopilot: (message: string, role: Role) =>
    apiFetch<CopilotResponse>("/api/copilot/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message, role }),
    }),
  listPrivacyTraces: () => apiFetch<{ traces: PrivacyTraceSummary[] }>("/api/privacy/traces"),
  getPrivacyTrace: (traceId: string) => apiFetch<PrivacyTraceDetail>(`/api/privacy/trace/${traceId}`),
  getAuditLogs: (verify = false) =>
    apiFetch<{ logs: AuditLogRow[]; verification: AuditVerification | null }>(
      `/api/audit/logs?verify=${verify ? "true" : "false"}`
    ),
};
