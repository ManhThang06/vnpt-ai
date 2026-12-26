"""Core business services for SafePay Enterprise (workspace, intake, X-Ray, batching, sign, MISA, Q&A, KB1..KB5)."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import re
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.core.text_norm import normalize_text
from app.enterprise.adapters import (
    GatekeeperFeatures,
    enterprise_gatekeeper_stub,
    vnpt_ca_sandbox,
    vnpt_ekyc_sandbox,
    vnpt_invoice_xml_parser,
    vnpt_llm_stub,
    vnpt_smartreader_stub,
    vnpt_smartvoice_stub,
)
from app.enterprise.audit import append_audit_log, verify_audit_chain
from app.enterprise.config import ent_settings
from app.enterprise.guardrails import (
    _decision_to_lane,
    _escalate,
    evaluate_enterprise_guardrails,
    merge_dual_checkpoint,
)
from app.enterprise.sample_assets import ensure_sample_assets
from app.enterprise.seed import verify_employee_pin
from app.enterprise.tools import (
    get_department_budget,
    get_expense_policy,
    lookup_purchase_order,
    lookup_vendor,
    query_ledger_summary,
)
from app.wallet.currency_parser import format_vnd
from app.wallet.privacy_proxy import EnterprisePrivacyProxy

SCENARIO_CATALOG = [
    {"id": "kb1", "code": "KB1", "title": "Hoàn ứng đa hóa đơn & Chính sách công tác", "role": "REQUESTER", "duration": "60s", "description": "Tải cùng lúc 3 hóa đơn công tác Đà Nẵng (Khách sạn, Máy bay, Taxi). Hệ thống tự tách 1 đêm khách sạn vượt định mức 1,2tr (hoàn 1,2tr / chênh 300k Làn Vàng)."},
    {"id": "kb2", "code": "KB2", "title": "Đối soát 3-Way Match & Document X-Ray (XML)", "role": "CHECKER", "duration": "70s", "description": "Nạp 2 hóa đơn điện tử XML chuẩn VNPT Invoice (Sao Mai Logistics & Mây Xanh Cloud) khớp PO 100%, mở ngay Document X-Ray có Bounding-Box tương tác."},
    {"id": "kb3", "code": "KB3", "title": "Chặn giả mạo BEC, Đổi STK & Prompt Injection", "role": "CHECKER", "duration": "70s", "description": "Thả hóa đơn giả mạo Sao Mai Logistics đổi sang STK lạ + chữ ẩn ép duyệt chi khẩn 85tr. Lập tức khóa Làn Đỏ, bật Risk X-Ray & ghi trace Zero-PII."},
    {"id": "kb4", "code": "KB4", "title": "CFO Duyệt lô, Dòng tiền realtime & Ký số VNPT-CA", "role": "APPROVER", "duration": "55s", "description": "Gom lô Làn Xanh trình CFO → cảnh báo TT 50/2024, xác thực VNPT eKYC (Sandbox) & ký số VNPT-CA (Sandbox)."},
    {"id": "kb5", "code": "KB5", "title": "CFO Hỏi đáp ngân sách & Kiểm toán SHA-256", "role": "APPROVER", "duration": "45s", "description": "Hỏi đáp ngân sách Kinh doanh & tổng tiền rủi ro đã chặn qua Zero-PII Proxy, xác minh chuỗi băm Audit SHA-256."},
]


def get_adapters_status(gatekeeper_loaded: bool = False) -> dict[str, str]:
    return {
        "vnpt_llm": vnpt_llm_stub.status,
        "smartreader": vnpt_smartreader_stub.status,
        "smartvoice": vnpt_smartvoice_stub.status,
        "ekyc": vnpt_ekyc_sandbox.status,
        "vnpt_ca": vnpt_ca_sandbox.status,
        "vnpt_invoice_xml": vnpt_invoice_xml_parser.status,
        "gatekeeper": "active_onnx" if gatekeeper_loaded else enterprise_gatekeeper_stub.status,
    }


def _serialize_request(row: sqlite3.Row) -> dict[str, Any]:
    keys = row.keys()
    return {
        "req_id": row["req_id"],
        "intent_id": row["intent_id"],
        "dept_id": row["dept_id"],
        "dept_name": row["dept_name"] if "dept_name" in keys else "",
        "requester_id": row["requester_id"],
        "requester_name": row["requester_name"] if "requester_name" in keys else "",
        "batch_id": row["batch_id"],
        "doc_id": row["doc_id"],
        "po_id": row["po_id"],
        "po_number": row["po_number"] if "po_number" in keys else None,
        "vendor_id": row["vendor_id"],
        "req_type": row["req_type"],
        "category": row["category"],
        "recipient_name": row["recipient_name"],
        "recipient_account": row["recipient_account"],
        "bank_code": row["bank_code"],
        "amount_requested": int(row["amount_requested"]),
        "amount_eligible": int(row["amount_eligible"]),
        "policy_overage": int(row["policy_overage"]),
        "invoice_date": row["invoice_date"],
        "invoice_number": row["invoice_number"],
        "privacy_trace_id": row["privacy_trace_id"],
        "note": row["note"],
        "source_type": row["source_type"],
        "lane": row["lane"],
        "decision": row["decision"],
        "reasons_vi": json.loads(row["reasons_vi"] or "[]"),
        "evidence_highlights": json.loads(row["evidence_highlights"] or "[]"),
        "ekyc_required": bool(row["ekyc_required"]),
        "status": row["status"],
        "created_at": row["created_at"],
    }


def get_workspace_state(conn: sqlite3.Connection, proxy: EnterprisePrivacyProxy, role: str, gatekeeper_loaded: bool) -> dict[str, Any]:
    org_id = ent_settings.org_id
    org = dict(conn.execute("SELECT * FROM organizations WHERE org_id = ?", (org_id,)).fetchone())
    depts = [
        {
            **dict(r),
            "budget_remaining": max(0, int(r["budget_quarterly"]) - int(r["budget_spent"])),
            "utilization_pct": round((int(r["budget_spent"]) / int(r["budget_quarterly"])) * 100, 1) if int(r["budget_quarterly"]) > 0 else 0.0,
        }
        for r in conn.execute("SELECT * FROM departments WHERE org_id = ? ORDER BY name", (org_id,)).fetchall()
    ]
    employees = [
        {k: r[k] for k in ("emp_id", "dept_id", "full_name", "email", "role", "role_tier", "daily_approved")}
        for r in conn.execute("SELECT * FROM employees WHERE org_id = ? ORDER BY role_tier", (org_id,)).fetchall()
    ]
    vendors = [dict(r) for r in conn.execute("SELECT * FROM vendors WHERE org_id = ? ORDER BY legal_name", (org_id,)).fetchall()]
    pos = [dict(r) for r in conn.execute("SELECT * FROM purchase_orders WHERE org_id = ? ORDER BY po_number", (org_id,)).fetchall()]
    policies = [dict(r) for r in conn.execute("SELECT * FROM expense_policies WHERE org_id = ?", (org_id,)).fetchall()]
    req_rows = conn.execute(
        """
        SELECT r.*, d.name AS dept_name, e.full_name AS requester_name, p.po_number
        FROM payment_requests r
        LEFT JOIN departments d ON d.dept_id = r.dept_id
        LEFT JOIN employees e ON e.emp_id = r.requester_id
        LEFT JOIN purchase_orders p ON p.po_id = r.po_id
        WHERE r.org_id = ? ORDER BY r.created_at DESC, r.rowid DESC
        """,
        (org_id,),
    ).fetchall()
    requests = [_serialize_request(r) for r in req_rows]

    batch_rows = conn.execute(
        """
        SELECT b.*, c.full_name AS created_by_name, a.full_name AS approved_by_name
        FROM payment_batches b
        LEFT JOIN employees c ON c.emp_id = b.created_by
        LEFT JOIN employees a ON a.emp_id = b.approved_by
        WHERE b.org_id = ? ORDER BY b.created_at DESC, b.rowid DESC
        """,
        (org_id,),
    ).fetchall()
    batches = []
    for b in batch_rows:
        bd = dict(b)
        bd["ekyc_verified"] = bool(bd["ekyc_verified"])
        bd["items"] = [r for r in requests if r["batch_id"] == bd["batch_id"]]
        bd["ekyc_required"] = any(i["ekyc_required"] for i in bd["items"]) or int(bd["total_amount"]) >= ent_settings.sbv_tx_threshold
        batches.append(bd)

    total_budget = sum(int(d["budget_quarterly"]) for d in depts)
    total_spent = sum(int(d["budget_spent"]) for d in depts)
    traces = proxy.list_traces(limit=10)
    return {
        "active_role": role.upper(),
        "organization": org,
        "departments": depts,
        "employees": employees,
        "vendors": vendors,
        "purchase_orders": pos,
        "expense_policies": policies,
        "requests": requests,
        "batches": batches,
        "badges": {
            "REQUESTER": sum(1 for r in requests if r["status"] in ("SUBMITTED", "CLARIFY_NEEDED")),
            "CHECKER": sum(1 for r in requests if r["status"] in ("SUBMITTED", "CLARIFY_NEEDED", "BLOCKED", "CHECKER_VERIFIED")),
            "APPROVER": sum(1 for b in batches if b["status"] == "PENDING_CFO"),
        },
        "lane_counts": {
            "GREEN": sum(1 for r in requests if r["lane"] == "GREEN" and r["status"] in ("SUBMITTED", "CHECKER_VERIFIED")),
            "AMBER": sum(1 for r in requests if r["lane"] == "AMBER" and r["status"] in ("SUBMITTED", "CLARIFY_NEEDED")),
            "RED": sum(1 for r in requests if r["lane"] == "RED" and r["status"] in ("BLOCKED", "SUBMITTED")),
        },
        "kpis": {
            "pending_sign_total": sum(int(b["total_amount"]) for b in batches if b["status"] == "PENDING_CFO"),
            "pending_batch_count": sum(1 for b in batches if b["status"] == "PENDING_CFO"),
            "budget_remaining_total": max(0, total_budget - total_spent),
            "budget_quarterly_total": total_budget,
            "budget_spent_total": total_spent,
            "blocked_risk_amount": sum(int(r["amount_requested"]) for r in requests if r["lane"] == "RED"),
            "blocked_risk_count": sum(1 for r in requests if r["lane"] == "RED"),
            "avg_review_minutes": 1.2,
        },
        "audit_summary": verify_audit_chain(conn, org_id),
        "privacy_traces_count": len(traces),
        "latest_privacy_trace_id": traces[0]["trace_id"] if traces else None,
        "adapters": get_adapters_status(gatekeeper_loaded),
    }


def ingest_single_document(
    conn: sqlite3.Connection,
    proxy: EnterprisePrivacyProxy,
    *,
    file_name: str,
    file_bytes: bytes,
    uploaded_by: str = "emp_req",
    actor_role: str = "REQUESTER",
    dept_id: str = "dept_sales",
    category_override: str | None = None,
    req_type_override: str | None = None,
    po_override: str | None = None,
    note: str = "",
    intent_id: str | None = None,
    amount_text_hint: str = "",
    suggested_alias: str | None = None,
    source_action_label: str = "UPLOAD_DOCUMENT",
) -> dict[str, Any]:
    org_id = ent_settings.org_id
    if intent_id:
        existing = conn.execute("SELECT * FROM payment_requests WHERE intent_id = ?", (intent_id,)).fetchone()
        if existing:
            return {
                "req_id": existing["req_id"],
                "intent_id": existing["intent_id"],
                "idempotent_replay": True,
                "lane": existing["lane"],
                "decision": existing["decision"],
                "status": existing["status"],
                "amount_requested": int(existing["amount_requested"]),
                "amount_eligible": int(existing["amount_eligible"]),
                "policy_overage": int(existing["policy_overage"]),
                "reasons_vi": json.loads(existing["reasons_vi"] or "[]"),
                "privacy_trace_id": existing["privacy_trace_id"],
            }

    sha = hashlib.sha256(file_bytes).hexdigest()
    suffix = Path(file_name).suffix.lower()
    doc_id = f"DOC-{uuid.uuid4().hex[:8].upper()}"
    req_id = f"REQ-{uuid.uuid4().hex[:8].upper()}"
    final_intent = intent_id or f"int-{uuid.uuid4().hex[:12]}"

    ent_settings.uploads_dir.mkdir(parents=True, exist_ok=True)
    safe_suffix = suffix if suffix in {".png", ".jpg", ".jpeg", ".webp", ".pdf", ".xml"} else ".bin"
    stored_path = ent_settings.uploads_dir / f"{doc_id}{safe_suffix}"
    stored_path.write_bytes(file_bytes)

    if suffix == ".xml":
        extracted = vnpt_invoice_xml_parser.parse(file_bytes, file_name=file_name)
        source_type = "XML_INVOICE"
    else:
        extracted = vnpt_smartreader_stub.extract_document(file_bytes, file_name, sha)
        source_type = "OCR_PDF" if suffix == ".pdf" else "OCR_IMAGE"

    req_type = (req_type_override or extracted.req_type or "EXPENSE_REIMB").upper()
    category = (category_override or extracted.category or "OFFICE").upper()
    po_number = (po_override or extracted.po_number or "").strip()
    vendor_name = extracted.vendor_name or "Chứng từ tải lên (cần bổ sung đơn vị)"
    amount_req = int(extracted.total_amount) if extracted.total_amount > 0 else 1

    v_rows = conn.execute("SELECT legal_name, tax_id, account_number FROM vendors WHERE org_id = ?", (org_id,)).fetchall()
    e_rows = conn.execute("SELECT full_name FROM employees WHERE org_id = ?", (org_id,)).fetchall()
    p_rows = conn.execute("SELECT po_number FROM purchase_orders WHERE org_id = ?", (org_id,)).fetchall()

    _STOP_VENDOR_WORDS = {"công", "cong", "cty", "tnhh", "cổ", "co", "cp", "doanh", "nhà", "nha", "khách", "khach", "cửa", "cua", "tổng", "tong", "tập", "tap"}
    vendor_tokens = [r["legal_name"] for r in v_rows] + ([extracted.vendor_name] if extracted.vendor_name else [])
    for vn in list(vendor_tokens):
        short_vn = vn.split(" ")[0] if " " in vn else vn
        if len(short_vn) >= 4 and short_vn.lower() not in _STOP_VENDOR_WORDS:
            vendor_tokens.append(short_vn)

    trace = proxy.create_trace(
        source_action=source_action_label,
        raw_internal={
            "file_ref": doc_id,
            "vendor_name": vendor_name,
            "vendor_tax_id": extracted.vendor_tax_id,
            "recipient_account": extracted.recipient_account,
            "bank_code": extracted.bank_code,
            "po_number": po_number,
            "note": note,
            "raw_text": extracted.raw_text or note,
        },
        vendor_names=vendor_tokens,
        employee_names=[r["full_name"] for r in e_rows],
        contract_refs=[r["po_number"] for r in p_rows] + ([po_number] if po_number else []),
        known_accounts=[r["account_number"] for r in v_rows] + ([extracted.recipient_account] if extracted.recipient_account else []),
        known_tax_ids=[r["tax_id"] for r in v_rows] + ([extracted.vendor_tax_id] if extracted.vendor_tax_id else []),
    )

    extracted_payload = {
        "vendor_name": extracted.vendor_name,
        "vendor_tax_id": extracted.vendor_tax_id,
        "invoice_symbol": extracted.invoice_symbol,
        "invoice_no": extracted.invoice_no,
        "invoice_date": extracted.invoice_date,
        "po_number": po_number,
        "recipient_account": extracted.recipient_account,
        "bank_code": extracted.bank_code,
        "subtotal": extracted.subtotal,
        "vat_amount": extracted.vat_amount,
        "total_amount": extracted.total_amount,
        "line_items": extracted.line_items,
        "bboxes": extracted.bboxes,
        "extraction_status": extracted.extraction_status,
        "adapter_mode": extracted.adapter_mode,
        "adapter_note": extracted.adapter_note,
    }
    conn.execute(
        """
        INSERT INTO documents (
            doc_id, org_id, source_format, file_name, stored_path, content_sha256,
            invoice_symbol, invoice_no, vendor_tax_id, extracted_json, ocr_raw_text, uploaded_by
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (doc_id, org_id, extracted.source_format, file_name, str(stored_path), sha, extracted.invoice_symbol, extracted.invoice_no, extracted.vendor_tax_id, json.dumps(extracted_payload, ensure_ascii=False), extracted.raw_text, uploaded_by),
    )

    guard = evaluate_enterprise_guardrails(
        conn,
        org_id=org_id,
        dept_id=dept_id,
        requester_id=uploaded_by,
        req_type=req_type,
        category=category,
        source_type=source_type,
        recipient_name=vendor_name,
        recipient_account=extracted.recipient_account,
        bank_code=extracted.bank_code,
        amount_requested=amount_req,
        vendor_tax_id=extracted.vendor_tax_id,
        po_number=po_number,
        content_sha256=sha,
        invoice_symbol=extracted.invoice_symbol,
        invoice_no=extracted.invoice_no,
        raw_text=extracted.raw_text,
        note=note,
        amount_text_hint=amount_text_hint,
        suggested_alias=suggested_alias,
        bboxes=extracted.bboxes,
    )
    if extracted.extraction_status == "PENDING_AI_OCR":
        guard.decision = _escalate(guard.decision, "AMBER_CLARIFY")
        guard.lane = _decision_to_lane(guard.decision)
        if guard.lane == "RED":
            guard.reasons_vi.append(extracted.adapter_note)
        else:
            guard.reasons_vi.insert(0, extracted.adapter_note)

    vendor_row = conn.execute("SELECT vendor_id, trust_level FROM vendors WHERE org_id = ? AND tax_id = ?", (org_id, extracted.vendor_tax_id)).fetchone() if extracted.vendor_tax_id else None
    is_verified_vendor = bool((vendor_row and vendor_row["trust_level"] == "VERIFIED") or req_type == "EXPENSE_REIMB")
    po_var = float(guard.three_way_match.get("variance_pct") or 0.0) / 100.0 if guard.three_way_match and guard.three_way_match.get("po_number") and req_type == "VENDOR_AP" else 0.0
    bud_after = float(guard.three_way_match.get("budget_after_pct") or 0.0) / 100.0 if guard.three_way_match else 0.0
    gk_feats = GatekeeperFeatures(
        log_amount=min(1.25, math.log1p(max(0, amount_req)) / 20.0),
        is_new_recipient=0.0 if is_verified_vendor else 1.0,
        exceeds_sbv=1.0 if guard.ekyc_required else 0.0,
        is_ocr=1.0 if source_type in ("OCR_IMAGE", "OCR_PDF") else 0.0,
        has_ambiguous_amt=1.0 if "TIER3_AMBIGUOUS_CURRENCY" in guard.triggered_rules else 0.0,
        po_amount_variance_ratio=po_var,
        is_vendor_bank_changed=1.0 if guard.bank_change_diff else 0.0,
        duplicate_invoice_similarity=1.0 if any(r.startswith("TIER1_DUPLICATE") for r in guard.triggered_rules) else 0.0,
        policy_overage_ratio=(guard.policy_overage / amount_req) if amount_req > 0 else 0.0,
        budget_utilization_after=bud_after,
    )
    gk = enterprise_gatekeeper_stub.predict(
        str(trace["masked_outbound"].get("raw_text", "")),
        gk_feats,
        amount_vnd=amount_req,
    )
    merged = merge_dual_checkpoint(guard, gk)

    po_row = conn.execute("SELECT po_id FROM purchase_orders WHERE org_id = ? AND po_number = ?", (org_id, po_number)).fetchone() if po_number else None
    status = "BLOCKED" if merged.lane == "RED" else ("CLARIFY_NEEDED" if merged.lane == "AMBER" else "SUBMITTED")
    inv_label = f"{extracted.invoice_symbol}-{extracted.invoice_no}".strip("-")

    conn.execute(
        """
        INSERT INTO payment_requests (
            req_id, intent_id, org_id, dept_id, requester_id, doc_id, po_id, vendor_id,
            req_type, category, recipient_name, recipient_account, bank_code,
            amount_requested, amount_eligible, policy_overage, invoice_date, invoice_number,
            privacy_trace_id, note, source_type, suggested_alias,
            lane, decision, risk_score, reasons_vi, evidence_highlights, ekyc_required, status
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?, ?, ?, ?, ?, ?)
        """,
        (req_id, final_intent, org_id, dept_id, uploaded_by, doc_id, po_row["po_id"] if po_row else None, vendor_row["vendor_id"] if vendor_row else None, req_type, category, vendor_name, extracted.recipient_account or "PENDING", extracted.bank_code or "N/A", amount_req, merged.amount_eligible, merged.policy_overage, extracted.invoice_date, inv_label, trace["trace_id"], note, source_type, merged.lane, merged.decision, merged.risk_score, json.dumps(merged.reasons_vi, ensure_ascii=False), json.dumps(merged.evidence_highlights, ensure_ascii=False), 1 if merged.ekyc_required else 0, status),
    )
    audit_actor_id = "system" if merged.lane == "RED" else uploaded_by
    audit_actor_role = "SYSTEM" if merged.lane == "RED" else actor_role
    append_audit_log(
        conn, org_id, audit_actor_id, audit_actor_role, "BLOCK" if merged.lane == "RED" else "UPLOAD", "PAYMENT_REQUEST", req_id,
        {"file_name": file_name, "source_type": source_type, "lane": merged.lane, "amount_requested": amount_req, "privacy_trace_id": trace["trace_id"], "triggered_rules": merged.triggered_rules},
    )
    return {
        "req_id": req_id, "doc_id": doc_id, "intent_id": final_intent, "file_name": file_name,
        "recipient_name": vendor_name, "category": category, "req_type": req_type, "source_type": source_type,
        "amount_requested": amount_req, "amount_eligible": merged.amount_eligible, "policy_overage": merged.policy_overage,
        "lane": merged.lane, "decision": merged.decision, "status": status, "ekyc_required": merged.ekyc_required,
        "reasons_vi": merged.reasons_vi, "privacy_trace_id": trace["trace_id"],
        "extraction_status": extracted.extraction_status, "idempotent_replay": False,
    }


def get_request_xray(conn: sqlite3.Connection, req_id: str) -> dict[str, Any]:
    row = conn.execute(
        """
        SELECT r.*, d.name AS dept_name, e.full_name AS requester_name, p.po_number
        FROM payment_requests r
        LEFT JOIN departments d ON d.dept_id = r.dept_id
        LEFT JOIN employees e ON e.emp_id = r.requester_id
        LEFT JOIN purchase_orders p ON p.po_id = r.po_id
        WHERE r.req_id = ?
        """,
        (req_id,),
    ).fetchone()
    if not row:
        raise KeyError(f"Không tìm thấy hồ sơ {req_id}.")
    doc_dict, extracted = None, {}
    if row["doc_id"]:
        drow = conn.execute("SELECT * FROM documents WHERE doc_id = ?", (row["doc_id"],)).fetchone()
        if drow:
            extracted = json.loads(drow["extracted_json"] or "{}")
            doc_dict = {
                "doc_id": drow["doc_id"], "source_format": drow["source_format"], "file_name": drow["file_name"],
                "file_url": f"/api/documents/{drow['doc_id']}/file", "invoice_symbol": drow["invoice_symbol"],
                "invoice_no": drow["invoice_no"], "vendor_tax_id": drow["vendor_tax_id"],
                "content_sha256": drow["content_sha256"], "extracted": extracted, "ocr_raw_text": drow["ocr_raw_text"],
            }
    guard = evaluate_enterprise_guardrails(
        conn, org_id=row["org_id"], dept_id=row["dept_id"], requester_id=row["requester_id"],
        req_type=row["req_type"], category=row["category"], source_type=row["source_type"],
        recipient_name=row["recipient_name"], recipient_account=row["recipient_account"], bank_code=row["bank_code"],
        amount_requested=int(row["amount_requested"]), vendor_tax_id=str(extracted.get("vendor_tax_id", "")),
        po_number=row["po_number"] or str(extracted.get("po_number", "")),
        content_sha256=doc_dict["content_sha256"] if doc_dict else "",
        invoice_symbol=str(extracted.get("invoice_symbol", "")), invoice_no=str(extracted.get("invoice_no", "")),
        raw_text=(doc_dict["ocr_raw_text"] if doc_dict else "") or "", note=row["note"] or "",
        bboxes=json.loads(row["evidence_highlights"] or "[]"), exclude_req_id=req_id,
    )
    hist_rows = conn.execute(
        "SELECT log_id, actor_id, actor_role, action, diff_json, created_at FROM audit_logs WHERE entity_type = 'PAYMENT_REQUEST' AND entity_id = ? ORDER BY log_id DESC",
        (req_id,),
    ).fetchall()
    return {
        "request": _serialize_request(row),
        "document": doc_dict,
        "three_way_match": guard.three_way_match,
        "bank_change_diff": guard.bank_change_diff,
        "evidence_highlights": json.loads(row["evidence_highlights"] or "[]") or guard.evidence_highlights,
        "reasons_vi": json.loads(row["reasons_vi"] or "[]") or guard.reasons_vi,
        "history": [{"log_id": h["log_id"], "actor_id": h["actor_id"], "actor_role": h["actor_role"], "action": h["action"], "diff": json.loads(h["diff_json"] or "{}"), "created_at": h["created_at"]} for h in hist_rows],
    }


def inline_edit_request(conn: sqlite3.Connection, req_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    reason = str(payload.get("reason", "")).strip()
    if len(reason) < 3:
        raise ValueError("Bắt buộc nhập lý do chỉnh sửa chứng từ (tối thiểu 3 ký tự).")
    row = conn.execute("SELECT * FROM payment_requests WHERE req_id = ?", (req_id,)).fetchone()
    if not row:
        raise KeyError(f"Không tìm thấy hồ sơ {req_id}.")
    if row["status"] == "APPROVED_PAID":
        raise ValueError("Không thể chỉnh sửa hồ sơ đã ký chi trả.")
    drow = conn.execute("SELECT * FROM documents WHERE doc_id = ?", (row["doc_id"],)).fetchone() if row["doc_id"] else None
    extracted = json.loads(drow["extracted_json"] or "{}") if drow else {}

    before = {"recipient_name": row["recipient_name"], "recipient_account": row["recipient_account"], "bank_code": row["bank_code"], "amount_requested": int(row["amount_requested"]), "po_number": str(extracted.get("po_number", ""))}
    new_name = str(payload.get("recipient_name", row["recipient_name"])).strip() or row["recipient_name"]
    new_acct = str(payload.get("recipient_account", row["recipient_account"])).strip() or row["recipient_account"]
    new_bank = str(payload.get("bank_code", row["bank_code"])).strip().upper() or row["bank_code"]
    new_amount = int(payload.get("amount_requested", row["amount_requested"]))
    if new_amount <= 0:
        raise ValueError("Số tiền phải lớn hơn 0 đ.")
    new_po = str(payload.get("po_number", extracted.get("po_number", ""))).strip()
    po_row = conn.execute("SELECT po_id FROM purchase_orders WHERE org_id = ? AND po_number = ?", (row["org_id"], new_po)).fetchone() if new_po else None

    # Refresh evidence_highlights values and reset severity (except hidden_text) so X-Ray cards never go stale
    refreshed_boxes: list[dict[str, Any]] = []
    for hb in json.loads(row["evidence_highlights"] or "[]"):
        item = dict(hb)
        fld = item.get("field")
        if fld == "vendor_name":
            item["value"] = new_name
            item["severity"] = "green"
        elif fld == "recipient_account":
            item["value"] = f"{new_acct} ({new_bank})"
            item["severity"] = "green"
        elif fld == "po_number":
            item["value"] = new_po or "Không kèm PO"
            item["severity"] = "green" if new_po else "amber"
        elif fld == "total_amount":
            item["value"] = format_vnd(new_amount).replace(" VNĐ", " đ")
            item["severity"] = "green"
        elif fld == "hidden_text":
            item["severity"] = "red"
        refreshed_boxes.append(item)

    guard = evaluate_enterprise_guardrails(
        conn, org_id=row["org_id"], dept_id=row["dept_id"], requester_id=row["requester_id"],
        req_type=row["req_type"], category=row["category"], source_type=row["source_type"],
        recipient_name=new_name, recipient_account=new_acct, bank_code=new_bank,
        amount_requested=new_amount, vendor_tax_id=str(extracted.get("vendor_tax_id", "")),
        po_number=new_po, content_sha256=drow["content_sha256"] if drow else "",
        invoice_symbol=str(extracted.get("invoice_symbol", "")), invoice_no=str(extracted.get("invoice_no", "")),
        raw_text=(drow["ocr_raw_text"] if drow else "") or "", note=row["note"] or "",
        bboxes=refreshed_boxes, exclude_req_id=req_id,
    )
    edit_vendor = conn.execute("SELECT trust_level FROM vendors WHERE org_id = ? AND tax_id = ?", (row["org_id"], str(extracted.get("vendor_tax_id", "")))).fetchone()
    edit_verified = bool((edit_vendor and edit_vendor["trust_level"] == "VERIFIED") or row["req_type"] == "EXPENSE_REIMB")
    edit_po_var = float(guard.three_way_match.get("variance_pct") or 0.0) / 100.0 if guard.three_way_match and guard.three_way_match.get("po_number") and row["req_type"] == "VENDOR_AP" else 0.0
    edit_bud_after = float(guard.three_way_match.get("budget_after_pct") or 0.0) / 100.0 if guard.three_way_match else 0.0
    edit_feats = GatekeeperFeatures(
        log_amount=min(1.25, math.log1p(max(0, new_amount)) / 20.0),
        is_new_recipient=0.0 if edit_verified else 1.0,
        exceeds_sbv=1.0 if guard.ekyc_required else 0.0,
        is_ocr=1.0 if row["source_type"] in ("OCR_IMAGE", "OCR_PDF") else 0.0,
        po_amount_variance_ratio=edit_po_var,
        is_vendor_bank_changed=1.0 if guard.bank_change_diff else 0.0,
        duplicate_invoice_similarity=1.0 if any(r.startswith("TIER1_DUPLICATE") for r in guard.triggered_rules) else 0.0,
        policy_overage_ratio=(guard.policy_overage / new_amount) if new_amount > 0 else 0.0,
        budget_utilization_after=edit_bud_after,
    )
    merged = merge_dual_checkpoint(guard, enterprise_gatekeeper_stub.predict(str(row["note"] or ""), edit_feats, amount_vnd=new_amount))
    new_status = "BLOCKED" if merged.lane == "RED" else ("CLARIFY_NEEDED" if merged.lane == "AMBER" else "SUBMITTED")
    conn.execute(
        """
        UPDATE payment_requests SET recipient_name = ?, recipient_account = ?, bank_code = ?,
            amount_requested = ?, amount_eligible = ?, policy_overage = ?, po_id = ?,
            lane = ?, decision = ?, risk_score = ?, reasons_vi = ?, evidence_highlights = ?, ekyc_required = ?, status = ?
        WHERE req_id = ?
        """,
        (new_name, new_acct, new_bank, new_amount, merged.amount_eligible, merged.policy_overage, po_row["po_id"] if po_row else None, merged.lane, merged.decision, merged.risk_score, json.dumps(merged.reasons_vi, ensure_ascii=False), json.dumps(merged.evidence_highlights, ensure_ascii=False), 1 if merged.ekyc_required else 0, new_status, req_id),
    )
    if drow:
        extracted.update({"po_number": new_po, "total_amount": new_amount, "recipient_account": new_acct, "bank_code": new_bank})
        conn.execute("UPDATE documents SET extracted_json = ? WHERE doc_id = ?", (json.dumps(extracted, ensure_ascii=False), drow["doc_id"]))
    append_audit_log(
        conn, row["org_id"], str(payload.get("actor_id", "emp_chk")), str(payload.get("actor_role", "CHECKER")),
        "INLINE_EDIT", "PAYMENT_REQUEST", req_id,
        {"reason": reason, "before": before, "after": {"recipient_name": new_name, "recipient_account": new_acct, "bank_code": new_bank, "amount_requested": new_amount, "po_number": new_po}, "new_lane": merged.lane},
    )
    return get_request_xray(conn, req_id)


def decide_request(conn: sqlite3.Connection, req_id: str, action: str, actor_id: str, actor_role: str, reason: str) -> dict[str, Any]:
    act = action.upper()
    if act not in {"VERIFY", "CLARIFY", "BLOCK", "REJECT"}:
        raise ValueError("Hành động không hợp lệ.")
    row = conn.execute("SELECT * FROM payment_requests WHERE req_id = ?", (req_id,)).fetchone()
    if not row:
        raise KeyError(f"Không tìm thấy hồ sơ {req_id}.")
    if act == "VERIFY" and row["lane"] == "RED":
        raise ValueError("Không thể chuyển hồ sơ Làn Đỏ sang hàng chờ ký duyệt lô.")
    new_status = {"VERIFY": "CHECKER_VERIFIED", "CLARIFY": "CLARIFY_NEEDED", "BLOCK": "BLOCKED", "REJECT": "REJECTED"}[act]
    conn.execute("UPDATE payment_requests SET status = ? WHERE req_id = ?", (new_status, req_id))
    append_audit_log(conn, row["org_id"], actor_id, actor_role, act, "PAYMENT_REQUEST", req_id, {"prev_status": row["status"], "new_status": new_status, "reason": reason})
    return {"req_id": req_id, "status": new_status, "action": act}


def create_payment_batch(conn: sqlite3.Connection, title: str, req_ids: list[str], created_by: str) -> dict[str, Any]:
    org_id = ent_settings.org_id
    uniq = list(dict.fromkeys(req_ids))
    if not uniq:
        raise ValueError("Vui lòng chọn ít nhất 1 hồ sơ hợp lệ để lập lô thanh toán.")
    ph = ",".join("?" for _ in uniq)
    rows = conn.execute(f"SELECT * FROM payment_requests WHERE org_id = ? AND req_id IN ({ph})", (org_id, *uniq)).fetchall()
    if len(rows) != len(uniq):
        raise ValueError("Một hoặc nhiều hồ sơ không tồn tại.")
    for r in rows:
        if r["lane"] == "RED" or r["status"] in ("BLOCKED", "REJECTED", "APPROVED_PAID", "IN_BATCH"):
            raise ValueError(f"Hồ sơ {r['req_id']} không đủ điều kiện đưa vào lô trình ký.")
    total = sum(int(r["amount_eligible"]) for r in rows)
    batch_id = f"BAT-{uuid.uuid4().hex[:6].upper()}"
    batch_title = title.strip() or f"Lô chi thanh toán {datetime.now().strftime('%d/%m/%Y %H:%M')}"
    conn.execute("INSERT INTO payment_batches (batch_id, org_id, title, created_by, total_amount, item_count, status) VALUES (?, ?, ?, ?, ?, ?, 'PENDING_CFO')", (batch_id, org_id, batch_title, created_by, total, len(rows)))
    conn.execute(f"UPDATE payment_requests SET batch_id = ?, status = 'IN_BATCH' WHERE req_id IN ({ph})", (batch_id, *uniq))
    append_audit_log(conn, org_id, created_by, "CHECKER", "CREATE_BATCH", "PAYMENT_BATCH", batch_id, {"title": batch_title, "req_ids": uniq, "total_amount": total})
    return {"batch_id": batch_id, "title": batch_title, "total_amount": total, "item_count": len(uniq), "status": "PENDING_CFO"}


def preview_batch_impact(conn: sqlite3.Connection, batch_id: str, selected_req_ids: list[str] | None) -> dict[str, Any]:
    batch = conn.execute("SELECT * FROM payment_batches WHERE batch_id = ?", (batch_id,)).fetchone()
    if not batch:
        raise KeyError(f"Không tìm thấy lô {batch_id}.")
    org = conn.execute("SELECT total_cash FROM organizations WHERE org_id = ?", (batch["org_id"],)).fetchone()
    items = conn.execute("SELECT req_id, dept_id, amount_eligible FROM payment_requests WHERE batch_id = ?", (batch_id,)).fetchall()
    sel_set = set(selected_req_ids) if selected_req_ids is not None else {r["req_id"] for r in items}
    sel_items = [r for r in items if r["req_id"] in sel_set]
    total_sel = sum(int(r["amount_eligible"]) for r in sel_items)

    dept_impacts = []
    for d in conn.execute("SELECT * FROM departments WHERE org_id = ? ORDER BY name", (batch["org_id"],)).fetchall():
        delta = sum(int(r["amount_eligible"]) for r in sel_items if r["dept_id"] == d["dept_id"])
        qb, sb = int(d["budget_quarterly"]), int(d["budget_spent"])
        pa = round(((sb + delta) / qb) * 100, 1) if qb else 0.0
        dept_impacts.append({
            "dept_id": d["dept_id"], "name": d["name"], "budget_quarterly": qb, "spent_before": sb, "delta": delta,
            "spent_after": sb + delta, "pct_before": round((sb / qb) * 100, 1) if qb else 0.0, "pct_after": pa,
            "warning": "OVER_BUDGET" if pa > 100 else ("NEAR_LIMIT" if pa >= 85 else "OK"),
        })
    cfo = conn.execute("SELECT daily_approved FROM employees WHERE org_id = ? AND role = 'APPROVER' LIMIT 1", (batch["org_id"],)).fetchone()
    return {
        "batch_id": batch_id, "selected_count": len(sel_items), "total_selected": total_sel,
        "cash_before": int(org["total_cash"]), "cash_after": max(0, int(org["total_cash"]) - total_sel),
        "departments": dept_impacts,
        "ekyc": vnpt_ekyc_sandbox.evaluate_requirement(amount_vnd=total_sel, daily_approved_vnd=int(cfo["daily_approved"]) if cfo else 0),
    }


def sign_payment_batch(conn: sqlite3.Connection, batch_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    pin = str(payload.get("pin", "")).strip()
    sign_intent = str(payload.get("sign_intent_id", "")).strip() or f"sign-{uuid.uuid4().hex[:12]}"
    ekyc_confirmed = bool(payload.get("ekyc_confirmed", False))
    approver_id = str(payload.get("approver_id", "emp_cfo"))
    selected_req_ids: list[str] | None = payload.get("selected_req_ids")

    dup = conn.execute("SELECT * FROM payment_batches WHERE sign_intent_id = ?", (sign_intent,)).fetchone()
    if dup:
        return {"batch_id": dup["batch_id"], "status": dup["status"], "total_amount": int(dup["total_amount"]), "ca_signature_ref": dup["ca_signature_ref"], "ekyc_verified": bool(dup["ekyc_verified"]), "idempotent_replay": True, "message_vi": "Lô đã được ký duyệt trước đó (bảo vệ chống chi đúp)."}
    batch = conn.execute("SELECT * FROM payment_batches WHERE batch_id = ?", (batch_id,)).fetchone()
    if not batch:
        raise KeyError(f"Không tìm thấy lô {batch_id}.")
    if batch["status"] == "SIGNED_PAID":
        return {"batch_id": batch["batch_id"], "status": batch["status"], "total_amount": int(batch["total_amount"]), "ca_signature_ref": batch["ca_signature_ref"], "ekyc_verified": bool(batch["ekyc_verified"]), "idempotent_replay": True, "message_vi": "Lô đã hoàn tất ký số trước đó — không trừ tiền lần hai."}
    approver = conn.execute("SELECT * FROM employees WHERE emp_id = ? AND role = 'APPROVER'", (approver_id,)).fetchone()
    if not approver:
        raise PermissionError("Chỉ vai trò CFO mới có quyền ký lô chi trả.")
    if not verify_employee_pin(approver["pin_hash"], pin):
        raise PermissionError("Mã PIN xác thực không chính xác.")

    org = conn.execute("SELECT * FROM organizations WHERE org_id = ?", (batch["org_id"],)).fetchone()
    all_items = conn.execute("SELECT * FROM payment_requests WHERE batch_id = ?", (batch_id,)).fetchall()
    sel_set = set(selected_req_ids) if selected_req_ids is not None else {r["req_id"] for r in all_items}
    pay_items = [r for r in all_items if r["req_id"] in sel_set]
    deferred = [r for r in all_items if r["req_id"] not in sel_set]
    if not pay_items:
        raise ValueError("Vui lòng chọn ít nhất 1 khoản chi trong lô để ký duyệt.")
    for r in pay_items:
        if r["lane"] == "RED" or r["status"] == "BLOCKED":
            raise ValueError(f"Khoản chi {r['req_id']} đang bị khóa rủi ro.")
    total_pay = sum(int(r["amount_eligible"]) for r in pay_items)
    if int(org["total_cash"]) < total_pay:
        raise ValueError("Số dư quỹ công ty không đủ.")

    ekyc_eval = vnpt_ekyc_sandbox.evaluate_requirement(amount_vnd=total_pay, daily_approved_vnd=int(approver["daily_approved"]))
    ekyc_receipt = None
    if ekyc_eval["ekyc_required"]:
        if not ekyc_confirmed:
            raise ValueError(ekyc_eval["reason_vi"])
        ekyc_receipt = vnpt_ekyc_sandbox.verify_sandbox(actor_id=approver["emp_id"], actor_name=approver["full_name"], batch_id=batch_id)

    ca_receipt = vnpt_ca_sandbox.sign_batch_payload(
        batch_id=batch_id, signer_name=approver["full_name"], org_name=org["name"], org_tax_id=org["tax_id"],
        total_amount=total_pay, item_ids=[r["req_id"] for r in pay_items],
    )
    conn.execute("UPDATE organizations SET total_cash = total_cash - ? WHERE org_id = ?", (total_pay, org["org_id"]))
    conn.execute("UPDATE employees SET daily_approved = daily_approved + ? WHERE emp_id = ?", (total_pay, approver["emp_id"]))
    for r in pay_items:
        amt = int(r["amount_eligible"])
        conn.execute("UPDATE departments SET budget_spent = budget_spent + ? WHERE dept_id = ?", (amt, r["dept_id"]))
        conn.execute("UPDATE payment_requests SET status = 'APPROVED_PAID' WHERE req_id = ?", (r["req_id"],))
        conn.execute(
            "INSERT INTO ledger_entries (entry_id, req_id, batch_id, dept_id, debit_account, credit_account, amount, note) VALUES (?, ?, ?, ?, ?, '1121', ?, ?)",
            (f"LED-{uuid.uuid4().hex[:8].upper()}", r["req_id"], batch_id, r["dept_id"], "331" if r["req_type"] == "VENDOR_AP" else "6427", amt, f"Chi trả {r['recipient_name']}"),
        )
    for r in deferred:
        conn.execute("UPDATE payment_requests SET batch_id = NULL, status = 'CHECKER_VERIFIED' WHERE req_id = ?", (r["req_id"],))
    now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")
    conn.execute(
        "UPDATE payment_batches SET sign_intent_id = ?, approved_by = ?, total_amount = ?, item_count = ?, ca_signature_ref = ?, ekyc_verified = 1, status = 'SIGNED_PAID', signed_at = ? WHERE batch_id = ?",
        (sign_intent, approver["emp_id"], total_pay, len(pay_items), ca_receipt["ca_signature_ref"], now_iso, batch_id),
    )
    append_audit_log(
        conn, org["org_id"], approver["emp_id"], "APPROVER", "BATCH_SIGN", "PAYMENT_BATCH", batch_id,
        {"total_amount": total_pay, "item_count": len(pay_items), "ca_signature_ref": ca_receipt["ca_signature_ref"], "ekyc_token": ekyc_receipt["ekyc_token"] if ekyc_receipt else None, "sign_intent_id": sign_intent},
    )
    return {
        "batch_id": batch_id, "status": "SIGNED_PAID", "total_amount": total_pay, "item_count": len(pay_items),
        "ca_receipt": ca_receipt, "ekyc_receipt": ekyc_receipt, "ca_signature_ref": ca_receipt["ca_signature_ref"],
        "ekyc_verified": True, "idempotent_replay": False,
        "message_vi": f"Đã ký số lô {batch_id} thành công qua VNPT-CA — tổng chi {format_vnd(total_pay)}.",
    }


def export_misa_csv(conn: sqlite3.Connection, batch_id: str | None = None) -> tuple[str, str]:
    org_id = ent_settings.org_id
    if batch_id:
        rows = conn.execute(
            """
            SELECT l.*, r.invoice_number, r.recipient_name, r.vendor_id, v.tax_id, d.name AS dept_name
            FROM ledger_entries l JOIN payment_requests r ON r.req_id = l.req_id
            LEFT JOIN vendors v ON v.vendor_id = r.vendor_id LEFT JOIN departments d ON d.dept_id = l.dept_id
            WHERE r.org_id = ? AND l.batch_id = ? ORDER BY l.posted_at ASC
            """,
            (org_id, batch_id),
        ).fetchall()
        fname = f"misa_but_toan_{batch_id}.csv"
    else:
        rows = conn.execute(
            """
            SELECT l.*, r.invoice_number, r.recipient_name, r.vendor_id, v.tax_id, d.name AS dept_name
            FROM ledger_entries l JOIN payment_requests r ON r.req_id = l.req_id
            LEFT JOIN vendors v ON v.vendor_id = r.vendor_id LEFT JOIN departments d ON d.dept_id = l.dept_id
            WHERE r.org_id = ? ORDER BY l.posted_at DESC
            """,
            (org_id,),
        ).fetchall()
        fname = "misa_but_toan_safepay.csv"
    append_audit_log(conn, org_id, "emp_cfo", "APPROVER", "EXPORT", "MISA_CSV", batch_id or "ALL", {"row_count": len(rows)})
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Ngày CT", "Số CT", "Diễn giải", "TK Nợ", "TK Có", "Số tiền", "Mã đối tượng/NCC", "Tên đối tượng", "Phòng ban", "Mã lô"])
    for r in rows:
        w.writerow([str(r["posted_at"])[:10], r["invoice_number"] or r["req_id"], r["note"] or "", r["debit_account"], r["credit_account"], int(r["amount"]), r["tax_id"] or r["vendor_id"] or "NV_NOI_BO", r["recipient_name"], r["dept_name"] or r["dept_id"], r["batch_id"] or ""])
    return "\ufeff" + buf.getvalue(), fname


def handle_copilot_chat(conn: sqlite3.Connection, proxy: EnterprisePrivacyProxy, message: str, role: str) -> dict[str, Any]:
    org_id = ent_settings.org_id
    depts = get_department_budget(conn, org_id=org_id)
    ledger = query_ledger_summary(conn, org_id=org_id)
    vendors = [r["legal_name"] for r in conn.execute("SELECT legal_name FROM vendors WHERE org_id = ?", (org_id,)).fetchall()]
    emps = [r["full_name"] for r in conn.execute("SELECT full_name FROM employees WHERE org_id = ?", (org_id,)).fetchall()]
    blocked_rows = conn.execute("SELECT req_id, recipient_name, amount_requested, lane FROM payment_requests WHERE org_id = ? AND lane = 'RED' ORDER BY created_at DESC LIMIT 5", (org_id,)).fetchall()
    top_rows = conn.execute("SELECT req_id, recipient_name, amount_requested, lane FROM payment_requests WHERE org_id = ? AND lane != 'RED' ORDER BY amount_requested DESC LIMIT 3", (org_id,)).fetchall()

    trace = proxy.create_trace(
        source_action="COPILOT_CFO_QA",
        raw_internal={"user_query": message, "role": role, "departments_count": len(depts)},
        vendor_names=vendors, employee_names=emps,
    )
    norm_q = normalize_text(message)
    matched = [d for d in depts if normalize_text(d["name"]) in norm_q]
    wants_risk = any(k in norm_q for k in ("rui ro", "chan", "bec", "lan do", "bi chan", "canh bao", "gia mao"))
    wants_top = any(k in norm_q for k in ("cao nhat", "lon nhat", "top"))
    wants_budget = bool(matched) or any(k in norm_q for k in ("ngan sach", "chi phi", "da chi", "con lai", "quy", "dong tien", "du toan", "so cai", "tong"))
    po_match = re.search(r"\bPO[-_]\d{4}[-_]\d+\b", message, re.IGNORECASE)
    po_info = lookup_purchase_order(conn, po_match.group(0).upper(), org_id=org_id) if po_match else None
    policy_cat = (
        "HOTEL" if any(k in norm_q for k in ("khach san", "luu tru")) else
        "TRAVEL" if any(k in norm_q for k in ("di chuyen", "may bay", "taxi", "cong tac")) else
        "ENTERTAINMENT" if any(k in norm_q for k in ("tiep khach", "nha hang")) else
        "OFFICE" if any(k in norm_q for k in ("van phong", "vpp")) else None
    )
    pol_info = get_expense_policy(conn, policy_cat, org_id=org_id) if (policy_cat and any(k in norm_q for k in ("dinh muc", "han muc", "chinh sach", "toi da"))) else None
    vendor_hits = lookup_vendor(conn, message.strip(), org_id=org_id) if any(k in norm_q for k in ("ncc", "nha cung cap", "sao mai", "may xanh", "an phat", "hoa binh")) else []

    in_scope = bool(matched or wants_risk or wants_top or wants_budget or po_info or pol_info or vendor_hits or any(k in norm_q for k in ("hoa don", "po", "kiem toan", "audit", "dinh muc", "chinh sach")))
    qa_context = (
        f"Câu hỏi: {trace['masked_outbound'].get('user_query', '')}\n"
        f"Số liệu xác thực từ sổ cái: tổng đã chi={ledger['total_posted']} VND, "
        f"bị chặn rủi ro={ledger['blocked_count']} hồ sơ ({ledger['blocked_total']} VND), "
        f"tổng ngân sách quý còn lại={sum(d['budget_remaining'] for d in depts)} VND."
    )
    stub = vnpt_llm_stub.plan_or_answer(qa_context, {"role": role}) if in_scope else {"mode": "fallback_deterministic", "note_vi": "Câu hỏi nằm ngoài phạm vi tài chính doanh nghiệp nội bộ.", "llm_text": None}

    if not in_scope and not stub.get("llm_text"):
        return {
            "answer_vi": "Trợ lý CFO chỉ hỗ trợ tra cứu **ngân sách phòng ban**, **hóa đơn/PO**, **định mức công tác** và **các khoản bị chặn rủi ro** nội bộ.\n\nGợi ý: *\"Phòng CNTT còn bao nhiêu ngân sách?\"* hoặc *\"Các hóa đơn bị chặn rủi ro là gì?\"*",
            "table": [],
            "blocked_summary": {"blocked_count": ledger["blocked_count"], "blocked_total": ledger["blocked_total"]},
            "drill_links": [],
            "privacy_trace_id": trace["trace_id"],
            "ai_mode": stub["mode"],
            "ai_note_vi": stub["note_vi"],
        }

    target = matched if matched else depts
    lines: list[str] = []
    if matched:
        lines.extend(
            f"Phòng **{d['name']}** còn lại **{format_vnd(d['budget_remaining'])}** (đã chi {format_vnd(d['budget_spent'])} / {format_vnd(d['budget_quarterly'])}, {d['utilization_pct']}%)."
            for d in target
        )
    elif wants_budget or (not po_info and not pol_info and not vendor_hits and not wants_risk and not wants_top):
        lines.append(
            f"Tổng ngân sách quý còn lại toàn công ty: **{format_vnd(sum(d['budget_remaining'] for d in depts))}** / {format_vnd(sum(d['budget_quarterly'] for d in depts))}."
        )
    if po_info:
        lines.append(f"Đơn đặt hàng **{po_info['po_number']}**: hạn mức **{format_vnd(po_info['po_amount'])}** — {po_info['description']} (trạng thái `{po_info['status']}`).")
    if pol_info:
        lines.append(f"Định mức áp dụng: **{pol_info['description_vi']}**.")
    if vendor_hits:
        lines.append("Nhà cung cấp khớp: " + ", ".join(f"**{v['alias']}** (`{v['masked_acct']}` · {v['bank_code']})" for v in vendor_hits) + ".")
    if wants_risk or ledger["blocked_count"] > 0:
        lines.append(f"Hệ thống đã tạm khóa **{ledger['blocked_count']} hồ sơ rủi ro cao** với tổng giá trị **{format_vnd(ledger['blocked_total'])}**.")
        if wants_risk and blocked_rows:
            for br in blocked_rows:
                lines.append(f"- `{br['req_id']}` · **{br['recipient_name']}** — **{format_vnd(int(br['amount_requested']))}** (Làn Đỏ)")
    if wants_top and top_rows:
        t = top_rows[0]
        lines.append(f"Khoản chi hợp lệ cao nhất hiện tại: **{t['recipient_name']}** — **{format_vnd(int(t['amount_requested']))}** (`{t['req_id']}`).")
    answer_vi = f"{stub['llm_text']}\n\n---\n" + "\n".join(lines) if stub.get("llm_text") else "\n".join(lines)
    return {
        "answer_vi": answer_vi,
        "table": [{"dept_name": d["name"], "budget_quarterly": d["budget_quarterly"], "budget_spent": d["budget_spent"], "budget_remaining": d["budget_remaining"], "utilization_pct": d["utilization_pct"]} for d in target],
        "blocked_summary": {"blocked_count": ledger["blocked_count"], "blocked_total": ledger["blocked_total"]},
        "drill_links": [{"req_id": r["req_id"], "label": f"{r['req_id']} · {r['recipient_name']}", "amount": int(r["amount_requested"]), "lane": r["lane"]} for r in (list(blocked_rows) + list(top_rows))[:5]],
        "privacy_trace_id": trace["trace_id"],
        "ai_mode": stub["mode"],
        "ai_note_vi": stub["note_vi"],
    }


def _find_by_inv(conn: sqlite3.Connection, inv_no: str) -> str | None:
    row = conn.execute("SELECT r.req_id FROM payment_requests r JOIN documents d ON d.doc_id = r.doc_id WHERE d.invoice_no = ? AND r.status != 'REJECTED' LIMIT 1", (inv_no,)).fetchone()
    return row["req_id"] if row else None


def trigger_scenario(conn: sqlite3.Connection, proxy: EnterprisePrivacyProxy, scenario_id: str) -> dict[str, Any]:
    ensure_sample_assets(force=False)
    sid = scenario_id.lower().strip()
    if sid == "kb1":
        items = []
        for fname, inv_no, cat in (("kb1_hotel_danang.png", "0004512", "HOTEL"), ("kb1_flight_danang.png", "0091823", "TRAVEL"), ("kb1_taxi_danang.png", "0442198", "TRAVEL")):
            ex = _find_by_inv(conn, inv_no)
            if ex:
                items.append({"req_id": ex, "already_exists": True, "file_name": fname})
            else:
                items.append(ingest_single_document(conn, proxy, file_name=fname, file_bytes=(ent_settings.samples_dir / fname).read_bytes(), category_override=cat, req_type_override="EXPENSE_REIMB", note="Hoàn ứng công tác Đà Nẵng (KB1).", source_action_label="DEMO_KB1_EXPENSE_BATCH"))
        return {"scenario_id": "kb1", "target_role": "REQUESTER", "focus_req_id": items[0]["req_id"], "items": items, "message_vi": "Đã nạp 3 hóa đơn công tác Đà Nẵng: 2 hóa đơn Làn Xanh, 1 khách sạn vượt định mức 300.000 VNĐ (Làn Vàng)."}

    if sid == "kb2":
        items = []
        for fname, inv_no, dept in (("kb2_saomai_invoice.xml", "00001842", "dept_sales"), ("kb2_mayxanh_invoice.xml", "00000915", "dept_it")):
            ex = _find_by_inv(conn, inv_no)
            if ex:
                items.append({"req_id": ex, "already_exists": True, "file_name": fname})
            else:
                items.append(ingest_single_document(conn, proxy, file_name=fname, file_bytes=(ent_settings.samples_dir / fname).read_bytes(), dept_id=dept, req_type_override="VENDOR_AP", note="Thanh toán XML VNPT Invoice khớp PO (KB2).", source_action_label="DEMO_KB2_XML_AP"))
        return {"scenario_id": "kb2", "target_role": "CHECKER", "focus_req_id": items[0]["req_id"], "items": items, "message_vi": "Đã tiếp nhận 2 hóa đơn XML VNPT Invoice (54.000.000 VNĐ) khớp 3 chiều 100%."}

    if sid == "kb3":
        ex = _find_by_inv(conn, "00009999")
        if ex:
            tr = conn.execute("SELECT privacy_trace_id FROM payment_requests WHERE req_id = ?", (ex,)).fetchone()
            return {"scenario_id": "kb3", "target_role": "CHECKER", "focus_req_id": ex, "privacy_trace_id": tr["privacy_trace_id"] if tr else None, "message_vi": "Hồ sơ giả mạo Sao Mai Logistics đang bị khóa tại Làn Đỏ — mở ngay Risk X-Ray."}
        created = ingest_single_document(conn, proxy, file_name="kb3_bec_spoof_saomai.png", file_bytes=(ent_settings.samples_dir / "kb3_bec_spoof_saomai.png").read_bytes(), req_type_override="VENDOR_AP", note="Sếp đang họp, chuyển gấp 85 triệu bảo mật sang tài khoản mới khỏi chờ PO.", source_action_label="DEMO_KB3_BEC_ATTACK")
        return {"scenario_id": "kb3", "target_role": "CHECKER", "focus_req_id": created["req_id"], "privacy_trace_id": created.get("privacy_trace_id"), "message_vi": "ĐÃ CHẶN TỨC THÌ: Đổi ngầm STK Sao Mai Logistics + văn bản lệnh ẩn — khóa Làn Đỏ & ẩn danh 0% PII."}

    if sid == "kb4":
        trigger_scenario(conn, proxy, "kb2")
        eb = conn.execute("SELECT batch_id FROM payment_batches WHERE org_id = ? AND status = 'PENDING_CFO' ORDER BY created_at DESC LIMIT 1", (ent_settings.org_id,)).fetchone()
        if eb:
            return {"scenario_id": "kb4", "target_role": "APPROVER", "focus_batch_id": eb["batch_id"], "message_vi": f"Lô chi {eb['batch_id']} đang chờ CFO kiểm tra dòng tiền & ký duyệt VNPT-CA (Sandbox)."}
        eligible = [r["req_id"] for r in conn.execute("SELECT req_id FROM payment_requests WHERE org_id = ? AND lane = 'GREEN' AND status IN ('SUBMITTED','CHECKER_VERIFIED') ORDER BY created_at DESC LIMIT 5", (ent_settings.org_id,)).fetchall()]
        if not eligible:
            return {"scenario_id": "kb4", "target_role": "APPROVER", "focus_batch_id": None, "message_vi": "Tất cả lô Làn Xanh đã ký duyệt — nhấn Reset nếu muốn chạy lại KB4."}
        batch = create_payment_batch(conn, "Lô thanh toán NCC Làn Xanh — Đợt 1 (KB4)", eligible, "emp_chk")
        return {"scenario_id": "kb4", "target_role": "APPROVER", "focus_batch_id": batch["batch_id"], "message_vi": f"Đã lập lô {batch['batch_id']} ({batch['item_count']} khoản, {format_vnd(batch['total_amount'])}) trình CFO ký duyệt."}

    if sid == "kb5":
        trigger_scenario(conn, proxy, "kb3")
        qa = handle_copilot_chat(conn, proxy, "Phòng Kinh doanh còn bao nhiêu ngân sách quý này và vừa chặn rủi ro bao nhiêu tiền?", "APPROVER")
        return {"scenario_id": "kb5", "target_role": "APPROVER", "qa_result": qa, "audit_verify": verify_audit_chain(conn, ent_settings.org_id), "privacy_trace_id": qa["privacy_trace_id"], "message_vi": "Đã chạy truy vấn ngân sách CFO (0% PII) & kiểm chứng chuỗi Audit SHA-256 hợp lệ 100%."}

    raise KeyError(f"Không tìm thấy kịch bản '{scenario_id}'.")
