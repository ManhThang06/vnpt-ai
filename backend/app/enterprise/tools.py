"""9 Zero-PII Agent Tools for SafePay Enterprise LangGraph Orchestrator.

Matches SPEC_VNPT_HACKATHON.md section 7.3 with strict Privilege Separation:
- NO tool can execute disbursements, sign batches, or mutate vendor bank accounts.
- OCR/XML sources are strictly forbidden from modifying vendor_aliases (NO_OCR_VENDOR_MUTATION).
- Sensitive fields (account_number, tax_id) are always masked before returning to the LLM.
"""
from __future__ import annotations

import sqlite3
from typing import Any

from app.core.text_norm import mask_account_display, normalize_text
from app.enterprise.adapters import (
    tool_get_department_budget,
    tool_lookup_vendor,
    tool_query_ledger_summary,
    vnpt_invoice_xml_parser,
    vnpt_smartreader_stub,
)
from app.enterprise.audit import append_audit_log
from app.enterprise.config import ent_settings
from app.wallet.guardrails import check_scam_blacklist


def lookup_vendor(conn: sqlite3.Connection, query: str, org_id: str | None = None) -> list[dict[str, Any]]:
    """Tool 1/9: Look up verified vendors with masked account numbers."""
    return tool_lookup_vendor(conn, org_id or ent_settings.org_id, query)


def lookup_purchase_order(
    conn: sqlite3.Connection,
    po_ref: str,
    vendor_id: str | None = None,
    org_id: str | None = None,
) -> dict[str, Any] | None:
    """Tool 2/9: Look up an open PO and its remaining ceiling without exposing raw contract PII."""
    oid = org_id or ent_settings.org_id
    params: list[Any] = [oid, po_ref.strip()]
    sql = """
        SELECT po_id, po_number, dept_id, vendor_id, po_amount, description, status
        FROM purchase_orders
        WHERE org_id = ? AND po_number = ?
    """
    if vendor_id:
        sql += " AND vendor_id = ?"
        params.append(vendor_id)
    row = conn.execute(sql + " LIMIT 1", tuple(params)).fetchone()
    if not row:
        return None
    return {
        "po_id": row["po_id"],
        "po_number": row["po_number"],
        "dept_id": row["dept_id"],
        "vendor_id": row["vendor_id"],
        "po_amount": int(row["po_amount"]),
        "description": row["description"] or "",
        "status": row["status"],
    }


def get_department_budget(
    conn: sqlite3.Connection,
    dept_id: str | None = None,
    org_id: str | None = None,
) -> list[dict[str, Any]]:
    """Tool 3/9: Read department quarterly budget utilization for proposals and CFO Q&A."""
    return tool_get_department_budget(conn, org_id or ent_settings.org_id, dept_id)


def get_expense_policy(
    conn: sqlite3.Connection,
    category: str,
    org_id: str | None = None,
) -> dict[str, Any] | None:
    """Tool 4/9: Look up company expense cap for a given category."""
    row = conn.execute(
        """
        SELECT policy_id, category, max_per_item, auto_green_limit, description_vi
        FROM expense_policies
        WHERE org_id = ? AND category = ?
        LIMIT 1
        """,
        (org_id or ent_settings.org_id, category.strip().upper()),
    ).fetchone()
    if not row:
        return None
    return {
        "policy_id": row["policy_id"],
        "category": row["category"],
        "max_per_item": int(row["max_per_item"]),
        "auto_green_limit": int(row["auto_green_limit"]),
        "description_vi": row["description_vi"],
    }


def check_duplicate_and_scam(
    conn: sqlite3.Connection,
    account_number: str,
    bank_code: str,
    content_sha256: str = "",
    vendor_tax_id: str = "",
    invoice_symbol: str = "",
    invoice_no: str = "",
    org_id: str | None = None,
) -> dict[str, Any]:
    """Tool 5/9: Check scam blacklist and duplicate invoices locally (returns Zero-PII flags only)."""
    oid = org_id or ent_settings.org_id
    bl = check_scam_blacklist(conn, account_number.strip(), bank_code.strip().upper())
    dup_file = False
    dup_key = False
    if content_sha256:
        dup_file = bool(
            conn.execute(
                """
                SELECT 1 FROM documents d JOIN payment_requests r ON r.doc_id = d.doc_id
                WHERE d.org_id = ? AND d.content_sha256 = ? AND r.status != 'REJECTED' LIMIT 1
                """,
                (oid, content_sha256),
            ).fetchone()
        )
    if vendor_tax_id and invoice_symbol and invoice_no:
        dup_key = bool(
            conn.execute(
                """
                SELECT 1 FROM documents d JOIN payment_requests r ON r.doc_id = d.doc_id
                WHERE d.org_id = ? AND d.vendor_tax_id = ? AND d.invoice_symbol = ? AND d.invoice_no = ?
                  AND r.status != 'REJECTED' LIMIT 1
                """,
                (oid, vendor_tax_id.strip(), invoice_symbol.strip(), invoice_no.strip()),
            ).fetchone()
        )
    return {
        "masked_account": mask_account_display(account_number),
        "bank_code": bank_code.strip().upper(),
        "is_blacklisted": bool(bl.is_blacklisted),
        "report_count": int(bl.report_count),
        "is_duplicate_file": dup_file,
        "is_duplicate_invoice_key": dup_key,
    }


def parse_document(
    file_bytes: bytes,
    file_name: str,
    content_sha256: str,
) -> dict[str, Any]:
    """Tool 6/9: Parse XML/image/PDF via VNPT hybrid adapters and return masked metadata + bboxes."""
    if file_name.lower().endswith(".xml"):
        ext = vnpt_invoice_xml_parser.parse(file_bytes, file_name=file_name)
    else:
        ext = vnpt_smartreader_stub.extract_document(file_bytes, file_name, content_sha256)
    return {
        "source_format": ext.source_format,
        "vendor_name_present": bool(ext.vendor_name),
        "vendor_tax_id_masked": f"***{ext.vendor_tax_id[-4:]}" if len(ext.vendor_tax_id) >= 4 else "",
        "recipient_account_masked": mask_account_display(ext.recipient_account) if ext.recipient_account else "",
        "bank_code": ext.bank_code,
        "invoice_symbol": ext.invoice_symbol,
        "invoice_no": ext.invoice_no,
        "po_number": ext.po_number,
        "total_amount": int(ext.total_amount),
        "extraction_status": ext.extraction_status,
        "adapter_mode": ext.adapter_mode,
        "bboxes": ext.bboxes,
    }


def create_draft_request(
    conn: sqlite3.Connection,
    *,
    intent_id: str,
    req_type: str,
    vendor_ref: str,
    amount: int,
    category: str,
    note: str,
    source_type: str,
    po_ref: str | None = None,
    suggested_alias: str | None = None,
    requester_id: str = "emp_req",
    dept_id: str = "dept_sales",
    org_id: str | None = None,
) -> dict[str, Any]:
    """Tool 7/9: Create a draft payment request (NEVER approves, NEVER mutates vendor bank/aliases from OCR)."""
    if source_type in ("OCR_IMAGE", "OCR_PDF", "XML_INVOICE") and suggested_alias:
        return {
            "status": "BLOCKED_POLICY",
            "rule": "NO_OCR_VENDOR_MUTATION",
            "message_vi": "Cấm đề xuất hoặc ghi đè biệt danh/STK nhà cung cấp từ chứng từ OCR/XML ngoài.",
        }
    oid = org_id or ent_settings.org_id
    existing = conn.execute("SELECT req_id, lane, status FROM payment_requests WHERE intent_id = ?", (intent_id,)).fetchone()
    if existing:
        return {
            "status": "IDEMPOTENT_REPLAY",
            "req_id": existing["req_id"],
            "lane": existing["lane"],
            "request_status": existing["status"],
        }
    if amount <= 0:
        return {"status": "INVALID_AMOUNT", "message_vi": "Số tiền phải lớn hơn 0 đ."}
    return {
        "status": "DRAFT_READY",
        "intent_id": intent_id,
        "org_id": oid,
        "dept_id": dept_id,
        "requester_id": requester_id,
        "req_type": req_type,
        "vendor_ref": vendor_ref,
        "po_ref": po_ref,
        "amount": int(amount),
        "category": category.upper(),
        "note": note,
        "source_type": source_type,
        "message_vi": "Bản nháp hợp lệ — chuyển qua 6 tầng Hard Guardrails & hàng đợi Kế toán.",
    }


def query_ledger_summary(
    conn: sqlite3.Connection,
    org_id: str | None = None,
) -> dict[str, Any]:
    """Tool 8/9: Aggregate ledger spending & blocked risk totals for CFO Q&A (Zero-PII)."""
    return tool_query_ledger_summary(conn, org_id or ent_settings.org_id)


def propose_vendor_alias(
    conn: sqlite3.Connection,
    *,
    vendor_id: str,
    alias: str,
    source_type: str,
    actor_id: str = "emp_chk",
    org_id: str | None = None,
) -> dict[str, Any]:
    """Tool 9/9: Suggest a vendor alias for manual Checker approval (enforces NO_OCR_VENDOR_MUTATION & NO_SILENT_OVERWRITE)."""
    if source_type in ("OCR_IMAGE", "OCR_PDF", "XML_INVOICE"):
        return {
            "status": "REJECTED",
            "rule": "NO_OCR_VENDOR_MUTATION",
            "message_vi": "Không được phép cập nhật biệt danh nhà cung cấp từ nguồn OCR/XML ngoài.",
        }
    clean = alias.strip()
    norm = normalize_text(clean)
    if len(norm) < 2:
        return {"status": "REJECTED", "message_vi": "Biệt danh quá ngắn."}
    existing = conn.execute(
        "SELECT vendor_id, alias_raw FROM vendor_aliases WHERE alias_norm = ? LIMIT 1",
        (norm,),
    ).fetchone()
    if existing and existing["vendor_id"] != vendor_id:
        return {
            "status": "CONFLICT_NO_SILENT_OVERWRITE",
            "rule": "NO_SILENT_OVERWRITE",
            "message_vi": f"Biệt danh '{clean}' đã gắn với nhà cung cấp khác — không tự động ghi đè.",
        }
    append_audit_log(
        conn,
        org_id or ent_settings.org_id,
        actor_id,
        "CHECKER",
        "PROPOSE_ALIAS",
        "VENDOR",
        vendor_id,
        {"alias_raw": clean, "alias_norm": norm, "source_type": source_type},
    )
    return {
        "status": "PENDING_HUMAN_CONFIRM",
        "vendor_id": vendor_id,
        "alias_raw": clean,
        "message_vi": "Đã ghi nhận đề xuất biệt danh — chờ Kế toán xác nhận thủ công.",
    }


ZERO_PII_TOOL_REGISTRY = {
    "lookup_vendor": lookup_vendor,
    "lookup_purchase_order": lookup_purchase_order,
    "get_department_budget": get_department_budget,
    "get_expense_policy": get_expense_policy,
    "check_duplicate_and_scam": check_duplicate_and_scam,
    "parse_document": parse_document,
    "create_draft_request": create_draft_request,
    "query_ledger_summary": query_ledger_summary,
    "propose_vendor_alias": propose_vendor_alias,
}

