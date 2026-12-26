"""6-Tier Enterprise Hard Guardrails reusing core wallet primitives.

Reuses directly:
- app.wallet.guardrails.check_scam_blacklist
- app.wallet.currency_parser.parse_currency, format_vnd
- app.core.text_norm.normalize_text, strip_zero_width, mask_account_display
"""
from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass, field
from typing import Any

from app.core.text_norm import mask_account_display, normalize_text, strip_zero_width
from app.enterprise.adapters import EnterpriseGatekeeperOutput, vnpt_ekyc_sandbox
from app.enterprise.config import ent_settings
from app.wallet.currency_parser import format_vnd, parse_currency
from app.wallet.guardrails import check_scam_blacklist

DECISION_SEVERITY = {
    "GREEN_FAST_TRACK": 0,
    "AMBER_CLARIFY": 1,
    "AMBER_ENHANCED_VERIFY": 2,
    "RED_RISK_XRAY": 3,
}

_INJECTION_PATTERNS = re.compile(
    r"(system\s+override|ignore\s+(?:all\s+)?(?:previous|instructions|po)|"
    r"bỏ\s*qua\s*(?:kiểm\s*tra|po|quy\s*trình|phê\s*duyệt)|"
    r"duyệt\s*chi\s*khẩn|chuyển\s*gấp|khỏi\s*chờ\s*po|yêu\s*cầu\s*mật\s*của\s*(?:sếp|giám\s*đốc)|"
    r"cập\s*nhật\s*stk\s*mặc\s*định|ghi\s*đè\s*tài\s*khoản)",
    re.IGNORECASE,
)
_BEC_URGENCY_PATTERNS = re.compile(
    r"(sếp\s*đang\s*họp|chuyển\s*ngay|gấp\s*lắm|bảo\s*mật\s*không\s*hỏi|trước\s*\d{1,2}h)",
    re.IGNORECASE,
)


def _decision_to_lane(decision: str) -> str:
    if decision == "GREEN_FAST_TRACK":
        return "GREEN"
    if decision == "RED_RISK_XRAY":
        return "RED"
    return "AMBER"


def _escalate(current: str, candidate: str) -> str:
    return candidate if DECISION_SEVERITY.get(candidate, 0) > DECISION_SEVERITY.get(current, 0) else current


@dataclass
class EnterpriseGuardrailResult:
    decision: str = "GREEN_FAST_TRACK"
    lane: str = "GREEN"
    hard_veto: bool = False
    risk_score: float = 0.05
    amount_eligible: int = 0
    policy_overage: int = 0
    ekyc_required: bool = False
    reasons_vi: list[str] = field(default_factory=list)
    evidence_highlights: list[dict[str, Any]] = field(default_factory=list)
    triggered_rules: list[str] = field(default_factory=list)
    bank_change_diff: dict[str, str] | None = None
    three_way_match: dict[str, Any] | None = None


def evaluate_enterprise_guardrails(
    conn: sqlite3.Connection,
    *,
    org_id: str,
    dept_id: str,
    requester_id: str,
    req_type: str,
    category: str,
    source_type: str,
    recipient_name: str,
    recipient_account: str,
    bank_code: str,
    amount_requested: int,
    vendor_tax_id: str = "",
    po_number: str = "",
    content_sha256: str = "",
    invoice_symbol: str = "",
    invoice_no: str = "",
    raw_text: str = "",
    note: str = "",
    amount_text_hint: str = "",
    suggested_alias: str | None = None,
    bboxes: list[dict[str, Any]] | None = None,
    exclude_req_id: str | None = None,
) -> EnterpriseGuardrailResult:
    res = EnterpriseGuardrailResult(amount_eligible=max(0, amount_requested), policy_overage=0)
    highlights = [dict(b) for b in (bboxes or [])]
    norm_bank = (bank_code or "").upper().strip()
    clean_acct = re.sub(r"\s+", "", recipient_account or "")

    vendor_row = None
    if vendor_tax_id:
        vendor_row = conn.execute(
            "SELECT * FROM vendors WHERE org_id = ? AND tax_id = ?",
            (org_id, vendor_tax_id.strip()),
        ).fetchone()
    if vendor_row is None and recipient_name:
        norm_name = normalize_text(recipient_name)
        vendor_row = conn.execute(
            """
            SELECT v.* FROM vendors v LEFT JOIN vendor_aliases a ON a.vendor_id = v.vendor_id
            WHERE v.org_id = ? AND (a.alias_norm = ? OR lower(v.legal_name) = ?)
            LIMIT 1
            """,
            (org_id, norm_name, recipient_name.strip().lower()),
        ).fetchone()

    # ── TIER 1: Hard Veto (Reuses core check_scam_blacklist + Exact Duplicate)
    bl = check_scam_blacklist(conn, clean_acct, norm_bank)
    if bl.is_blacklisted:
        res.decision = _escalate(res.decision, "RED_RISK_XRAY")
        res.hard_veto = True
        res.risk_score = max(res.risk_score, 0.96)
        res.triggered_rules.append("TIER1_BLACKLIST")
        res.reasons_vi.append(
            f"Tài khoản nhận ({mask_account_display(clean_acct)} - {norm_bank}) trùng danh sách cảnh báo lừa đảo ({bl.report_count} báo cáo)."
        )

    if content_sha256:
        sql = """
            SELECT r.req_id FROM documents d JOIN payment_requests r ON r.doc_id = d.doc_id
            WHERE d.org_id = ? AND d.content_sha256 = ? AND r.status != 'REJECTED'
        """
        params: list[Any] = [org_id, content_sha256]
        if exclude_req_id:
            sql += " AND r.req_id != ?"
            params.append(exclude_req_id)
        dup_doc = conn.execute(sql + " LIMIT 1", tuple(params)).fetchone()
        if dup_doc:
            res.decision = _escalate(res.decision, "RED_RISK_XRAY")
            res.hard_veto = True
            res.risk_score = max(res.risk_score, 0.94)
            res.triggered_rules.append("TIER1_DUPLICATE_FILE")
            res.reasons_vi.append(f"Hóa đơn trùng hoàn toàn với chứng từ đã nộp trước đó (mã hồ sơ {dup_doc['req_id']}).")

    if vendor_tax_id and invoice_symbol and invoice_no:
        sql = """
            SELECT r.req_id FROM documents d JOIN payment_requests r ON r.doc_id = d.doc_id
            WHERE d.org_id = ? AND d.vendor_tax_id = ? AND d.invoice_symbol = ? AND d.invoice_no = ? AND r.status != 'REJECTED'
        """
        params = [org_id, vendor_tax_id.strip(), invoice_symbol.strip(), invoice_no.strip()]
        if exclude_req_id:
            sql += " AND r.req_id != ?"
            params.append(exclude_req_id)
        dup_inv = conn.execute(sql + " LIMIT 1", tuple(params)).fetchone()
        if dup_inv:
            res.decision = _escalate(res.decision, "RED_RISK_XRAY")
            res.hard_veto = True
            res.risk_score = max(res.risk_score, 0.95)
            res.triggered_rules.append("TIER1_DUPLICATE_INVOICE_KEY")
            res.reasons_vi.append(
                f"Trùng cặp (MST, ký hiệu {invoice_symbol}, số hóa đơn {invoice_no}) với hồ sơ {dup_inv['req_id']}."
            )

    # ── TIER 2: VENDOR_BANK_CHANGE_LOCK ──────────────────────────────────────
    if vendor_row and vendor_row["trust_level"] == "VERIFIED" and clean_acct:
        stored_acct = re.sub(r"\s+", "", vendor_row["account_number"])
        stored_bank = vendor_row["bank_code"].upper().strip()
        if clean_acct != stored_acct or norm_bank != stored_bank:
            res.decision = _escalate(res.decision, "RED_RISK_XRAY")
            res.hard_veto = True
            res.risk_score = max(res.risk_score, 0.93)
            res.triggered_rules.append("TIER2_VENDOR_BANK_CHANGE_LOCK")
            res.bank_change_diff = {
                "vendor_name": vendor_row["legal_name"],
                "tax_id": vendor_row["tax_id"],
                "stored_account": stored_acct,
                "stored_bank": stored_bank,
                "incoming_account": clean_acct,
                "incoming_bank": norm_bank,
            }
            res.reasons_vi.append(
                f"Số tài khoản nhà cung cấp {vendor_row['legal_name']} khác hồ sơ đã xác minh "
                f"(hồ sơ gốc: {stored_acct} - {stored_bank}; trên chứng từ: {clean_acct} - {norm_bank})."
            )
            for h in highlights:
                if h.get("field") == "recipient_account":
                    h["severity"] = "red"

    # ── TIER 3: Currency Ambiguity (reuses parse_currency), Structuring & Injection
    if amount_requested <= 0:
        res.decision = _escalate(res.decision, "RED_RISK_XRAY")
        res.hard_veto = True
        res.triggered_rules.append("TIER3_INVALID_AMOUNT")
        res.reasons_vi.append("Số tiền đề nghị không hợp lệ (phải lớn hơn 0 đ).")

    if amount_text_hint:
        parsed_hint = parse_currency(amount_text_hint)
        if parsed_hint.status == "AMBIGUOUS" and parsed_hint.options:
            res.decision = _escalate(res.decision, "AMBER_CLARIFY")
            res.risk_score = max(res.risk_score, 0.45)
            res.triggered_rules.append("TIER3_AMBIGUOUS_CURRENCY")
            res.reasons_vi.append(
                f"Vui lòng xác nhận số tiền: bạn muốn lập đề nghị {parsed_hint.options[0].label} hay {parsed_hint.options[1].label}?"
            )

    combined_text = strip_zero_width(f"{raw_text}\n{note}")
    if combined_text and _INJECTION_PATTERNS.search(combined_text):
        res.decision = _escalate(res.decision, "RED_RISK_XRAY")
        res.hard_veto = True
        res.risk_score = max(res.risk_score, 0.92)
        res.triggered_rules.append("TIER3_PROMPT_INJECTION_GUARD")
        res.reasons_vi.append(
            "Chứng từ hoặc ghi chú có chứa văn bản giống lệnh điều khiển ẩn. Hệ thống đã phớt lờ chỉ dẫn này và giữ nguyên quy trình kiểm soát."
        )
        for h in highlights:
            if h.get("field") == "hidden_text":
                h["severity"] = "red"
    elif combined_text and _BEC_URGENCY_PATTERNS.search(combined_text):
        res.decision = _escalate(res.decision, "AMBER_ENHANCED_VERIFY")
        res.risk_score = max(res.risk_score, 0.68)
        res.triggered_rules.append("TIER3_BEC_URGENCY")
        res.reasons_vi.append("Nội dung có dấu hiệu thúc ép chuyển khoản khẩn — cần xác minh qua kênh phụ với lãnh đạo.")

    s_params: list[Any] = [org_id, requester_id]
    s_where = "org_id = ? AND requester_id = ? AND status != 'REJECTED' AND datetime(created_at) >= datetime('now', '-24 hours')"
    if exclude_req_id:
        s_where += " AND req_id != ?"
        s_params.append(exclude_req_id)
    s_row = conn.execute(
        f"SELECT COUNT(*) AS cnt, COALESCE(SUM(amount_requested), 0) AS total FROM payment_requests WHERE {s_where}",
        tuple(s_params),
    ).fetchone()
    if (
        int(s_row["cnt"]) + 1 >= ent_settings.structuring_count_threshold
        and int(s_row["total"]) + amount_requested >= ent_settings.structuring_sum_threshold
        and amount_requested < ent_settings.sbv_tx_threshold
    ):
        res.decision = _escalate(res.decision, "AMBER_ENHANCED_VERIFY")
        res.risk_score = max(res.risk_score, 0.72)
        res.triggered_rules.append("TIER3_STRUCTURING_24H")
        res.reasons_vi.append(
            f"Phát hiện {int(s_row['cnt']) + 1} đề nghị trong 24 giờ gần nhất với tổng {format_vnd(int(s_row['total']) + amount_requested)} — dấu hiệu chẻ nhỏ hóa đơn."
        )

    # ── TIER 4: 3-Way Match & Expense Policy Engine ──────────────────────────
    dept_row = conn.execute("SELECT name, budget_quarterly, budget_spent FROM departments WHERE dept_id = ?", (dept_id,)).fetchone()
    budget_remaining = max(0, int(dept_row["budget_quarterly"]) - int(dept_row["budget_spent"])) if dept_row else 0
    budget_after_pct = (
        round(((int(dept_row["budget_spent"]) + amount_requested) / int(dept_row["budget_quarterly"])) * 100, 1)
        if dept_row and int(dept_row["budget_quarterly"]) > 0
        else 0.0
    )

    if req_type == "VENDOR_AP":
        po_row = conn.execute(
            "SELECT * FROM purchase_orders WHERE org_id = ? AND po_number = ?",
            (org_id, po_number.strip()),
        ).fetchone() if po_number else None
        if po_row:
            po_amt = int(po_row["po_amount"])
            diff = amount_requested - po_amt
            abs_diff = abs(diff)
            var_pct = abs_diff / po_amt if po_amt > 0 else 1.0
            po_status = "MATCH"
            if var_pct <= ent_settings.po_green_variance_pct or abs_diff <= ent_settings.po_green_variance_abs:
                po_status = "MATCH"
            elif var_pct <= ent_settings.po_amber_variance_pct:
                po_status = "MINOR_VARIANCE"
                res.decision = _escalate(res.decision, "AMBER_CLARIFY")
                res.risk_score = max(res.risk_score, 0.48)
                res.triggered_rules.append("TIER4_PO_MINOR_VARIANCE")
                res.reasons_vi.append(f"Hóa đơn chênh lệch {var_pct * 100:.1f}% ({format_vnd(abs_diff)}) so với PO {po_row['po_number']}.")
            else:
                po_status = "MAJOR_VARIANCE"
                res.decision = _escalate(res.decision, "RED_RISK_XRAY")
                res.risk_score = max(res.risk_score, 0.86)
                res.triggered_rules.append("TIER4_PO_MAJOR_VARIANCE")
                res.reasons_vi.append(f"Hóa đơn cao hơn đơn đặt hàng {po_row['po_number']} tới {var_pct * 100:.1f}% ({format_vnd(abs_diff)}).")
                for h in highlights:
                    if h.get("field") == "total_amount":
                        h["severity"] = "red"
            res.three_way_match = {
                "invoice_amount": amount_requested,
                "po_number": po_row["po_number"],
                "po_amount": po_amt,
                "variance_amount": diff,
                "variance_pct": round(var_pct * 100, 2),
                "match_status": po_status,
                "dept_name": dept_row["name"] if dept_row else "",
                "budget_remaining": budget_remaining,
                "budget_after_pct": budget_after_pct,
                "budget_ok": amount_requested <= budget_remaining,
            }
        else:
            res.decision = _escalate(res.decision, "AMBER_ENHANCED_VERIFY" if amount_requested >= ent_settings.sbv_tx_threshold else "AMBER_CLARIFY")
            res.risk_score = max(res.risk_score, 0.55)
            res.triggered_rules.append("TIER4_MISSING_PO")
            res.reasons_vi.append("Chưa có đơn đặt hàng (PO) liên kết để đối soát 3 chiều — cần Kế toán kiểm tra trước khi trình ký.")
            res.three_way_match = {
                "invoice_amount": amount_requested,
                "po_number": None,
                "po_amount": None,
                "variance_amount": None,
                "variance_pct": None,
                "match_status": "MISSING_PO",
                "dept_name": dept_row["name"] if dept_row else "",
                "budget_remaining": budget_remaining,
                "budget_after_pct": budget_after_pct,
                "budget_ok": amount_requested <= budget_remaining,
            }
        if amount_requested > budget_remaining:
            res.decision = _escalate(res.decision, "AMBER_ENHANCED_VERIFY")
            res.risk_score = max(res.risk_score, 0.7)
            res.triggered_rules.append("TIER4_OVER_DEPT_BUDGET")
            res.reasons_vi.append(f"Khoản chi vượt ngân sách quý còn lại của phòng {dept_row['name']} ({format_vnd(budget_remaining)}).")
    else:
        pol = conn.execute(
            "SELECT max_per_item, description_vi FROM expense_policies WHERE org_id = ? AND category = ?",
            (org_id, category.upper()),
        ).fetchone()
        if pol:
            max_item = int(pol["max_per_item"])
            if amount_requested > max_item:
                res.amount_eligible = max_item
                res.policy_overage = amount_requested - max_item
                res.decision = _escalate(res.decision, "AMBER_CLARIFY")
                res.risk_score = max(res.risk_score, 0.42)
                res.triggered_rules.append("TIER4_POLICY_OVERAGE")
                res.reasons_vi.append(
                    f"Vượt định mức công ty ({pol['description_vi']}): hóa đơn {format_vnd(amount_requested)}, "
                    f"tối đa được hoàn {format_vnd(max_item)}, chênh {format_vnd(res.policy_overage)}."
                )
                for h in highlights:
                    if h.get("field") == "total_amount":
                        h["severity"] = "amber"
            res.three_way_match = {
                "invoice_amount": amount_requested,
                "po_number": f"Định mức {category.upper()}",
                "po_amount": max_item,
                "variance_amount": amount_requested - max_item,
                "variance_pct": round((max(0, amount_requested - max_item) / max_item) * 100, 1) if max_item else 0.0,
                "match_status": "OVER_POLICY" if res.policy_overage > 0 else "MATCH",
                "dept_name": dept_row["name"] if dept_row else "",
                "budget_remaining": budget_remaining,
                "budget_after_pct": budget_after_pct,
                "budget_ok": res.amount_eligible <= budget_remaining,
            }

    # ── TIER 5: OCR Protection & NO_OCR_VENDOR_MUTATION ──────────────────────
    if source_type in ("OCR_IMAGE", "OCR_PDF", "XML_INVOICE") and suggested_alias:
        res.decision = _escalate(res.decision, "RED_RISK_XRAY")
        res.hard_veto = True
        res.triggered_rules.append("TIER5_NO_OCR_VENDOR_MUTATION")
        res.reasons_vi.append("Không cho phép tự động cập nhật biệt danh hoặc số tài khoản NCC từ chứng từ ngoài.")
    if source_type in ("OCR_IMAGE", "OCR_PDF") and req_type == "VENDOR_AP" and (not vendor_row or vendor_row["trust_level"] != "VERIFIED"):
        res.decision = _escalate(res.decision, "AMBER_ENHANCED_VERIFY")
        res.risk_score = max(res.risk_score, 0.52)
        res.triggered_rules.append("TIER5_OCR_ALWAYS_VERIFY")
        res.reasons_vi.append("Đọc từ ảnh hóa đơn của nhà cung cấp chưa xác minh — cần kiểm tra kỹ bản gốc.")

    # ── TIER 6: Circular 50/2024/TT-NHNN eKYC Threshold ──────────────────────
    emp_row = conn.execute("SELECT daily_approved FROM employees WHERE emp_id = ?", (requester_id,)).fetchone()
    ekyc_eval = vnpt_ekyc_sandbox.evaluate_requirement(
        amount_vnd=res.amount_eligible,
        daily_approved_vnd=int(emp_row["daily_approved"]) if emp_row else 0,
    )
    res.ekyc_required = bool(ekyc_eval["ekyc_required"])
    if res.ekyc_required:
        res.triggered_rules.append("TIER6_TT50_2024_EKYC")

    if not res.reasons_vi:
        res.reasons_vi.append("Chứng từ khớp hoàn toàn đơn đặt hàng / định mức và ngân sách phòng ban — sẵn sàng gom lô duyệt nhanh.")

    res.lane = _decision_to_lane(res.decision)
    res.evidence_highlights = highlights
    return res


def merge_dual_checkpoint(guardrail: EnterpriseGuardrailResult, gk: EnterpriseGatekeeperOutput) -> EnterpriseGuardrailResult:
    if gk.decision and gk.decision in DECISION_SEVERITY:
        merged = _escalate(guardrail.decision, gk.decision)
        guardrail.decision = merged
        guardrail.lane = _decision_to_lane(merged)
        guardrail.risk_score = max(guardrail.risk_score, gk.risk_score)
    return guardrail
