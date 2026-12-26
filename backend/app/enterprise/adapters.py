"""VNPT Ecosystem Protocol Sandboxes (non-AI) & AI Adapter Stubs (TODO(TV1)).

Reuses:
- backend/app/core/text_norm.py (normalize_text, mask_account_display)
- Existing backend/app/orchestrator/ & ml/gatekeeper/ remain untouched for TV1 to wire in.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from defusedxml import ElementTree as DefusedET
from defusedxml.common import DefusedXmlException

from app.core.text_norm import mask_account_display, normalize_text
from app.enterprise.config import ent_settings


@dataclass
class ExtractedInvoice:
    source_format: str
    vendor_name: str = ""
    vendor_tax_id: str = ""
    invoice_symbol: str = ""
    invoice_no: str = ""
    invoice_date: str = ""
    po_number: str = ""
    recipient_account: str = ""
    bank_code: str = ""
    subtotal: int = 0
    vat_amount: int = 0
    total_amount: int = 0
    category: str = "OFFICE"
    req_type: str = "VENDOR_AP"
    raw_text: str = ""
    line_items: list[dict[str, Any]] = field(default_factory=list)
    bboxes: list[dict[str, Any]] = field(default_factory=list)
    extraction_status: str = "EXTRACTED"  # EXTRACTED | DEMO_MANIFEST | PENDING_AI_OCR
    needs_manual_review: bool = False
    adapter_mode: str = "local"
    adapter_note: str = ""


# ── Real Non-AI Protocol Sandboxes ───────────────────────────────────────────

def _xml_text(parent: Any, path: str, default: str = "") -> str:
    node = parent.find(path) if parent is not None else None
    return node.text.strip() if (node is not None and node.text) else default


def _xml_int(parent: Any, path: str, default: int = 0) -> int:
    raw = _xml_text(parent, path, "")
    if not raw:
        return default
    try:
        return int(round(float(raw.replace(",", "").replace(" ", ""))))
    except ValueError:
        return default


def _infer_bank_code(bank_name: str) -> str:
    upper = (bank_name or "").upper()
    for code, kws in (
        ("VCB", ("VIETCOMBANK", "NGOAI THUONG", "VCB")),
        ("TCB", ("TECHCOMBANK", "KY THUONG", "TCB")),
        ("CTG", ("VIETINBANK", "CONG THUONG", "CTG")),
        ("BIDV", ("BIDV", "DAU TU")),
        ("MB", ("MBBANK", "QUAN DOI", "MB")),
        ("VPB", ("VPBANK", "THINH VUONG", "VPB")),
        ("ACB", ("ACB", "A CHAU")),
    ):
        if any(k in upper for k in kws):
            return code
    return "VCB"


class VNPTInvoiceXMLParser:
    """XXE-safe parser for Vietnamese VNPT Invoice XML (HDon/DLHDon format)."""

    status = "active_sandbox_protocol"

    def parse(self, xml_bytes: bytes, file_name: str = "invoice.xml") -> ExtractedInvoice:
        try:
            root = DefusedET.fromstring(xml_bytes)
        except (DefusedXmlException, Exception) as exc:  # noqa: BLE001
            raise ValueError(f"Tệp XML hóa đơn không hợp lệ hoặc không an toàn ({file_name}): {exc}") from exc

        dlhdon = root.find("DLHDon")
        if dlhdon is None:
            dlhdon = root if root.tag == "DLHDon" else root.find(".//DLHDon")
        if dlhdon is None:
            raise ValueError("Không tìm thấy thẻ chuẩn <DLHDon> theo cấu trúc hóa đơn điện tử VNPT Invoice.")

        ttchung = dlhdon.find("TTChung")
        ndhdon = dlhdon.find("NDHDon")
        nban = ndhdon.find("NBan") if ndhdon is not None else None
        ttoan = ndhdon.find("TToan") if ndhdon is not None else None
        dshhdvu = ndhdon.find("DSHHDVu") if ndhdon is not None else None

        vendor_name = _xml_text(nban, "Ten")
        vendor_tax_id = _xml_text(nban, "MST")
        recipient_account = _xml_text(nban, "STKNHang")
        bank_code = _xml_text(nban, "MaNHang") or _infer_bank_code(_xml_text(nban, "TNHang"))
        invoice_symbol = _xml_text(ttchung, "KHHDon")
        invoice_no = _xml_text(ttchung, "SHDon")
        invoice_date = _xml_text(ttchung, "NLap")
        po_number = _xml_text(ttchung, "SoPO") or _xml_text(dlhdon, ".//TTKhac/TTin[TTruong='SoPO']/DLieu")

        subtotal = _xml_int(ttoan, "TgTCThue")
        vat_amount = _xml_int(ttoan, "TgTThue")
        total_amount = _xml_int(ttoan, "TgTTTBSo") or (subtotal + vat_amount)

        line_items: list[dict[str, Any]] = []
        if dshhdvu is not None:
            for item in dshhdvu.findall("HHDVu"):
                line_items.append(
                    {
                        "name": _xml_text(item, "THHDVu"),
                        "unit": _xml_text(item, "DVTinh", "Gói"),
                        "qty": _xml_text(item, "SLuong", "1"),
                        "unit_price": _xml_int(item, "DGia"),
                        "amount": _xml_int(item, "ThTien"),
                    }
                )

        if not vendor_name or not vendor_tax_id or total_amount <= 0:
            raise ValueError("Tệp XML thiếu thông tin bắt buộc (Tên NCC, MST hoặc Tổng tiền thanh toán).")

        fmt_total = f"{total_amount:,}".replace(",", ".") + " đ"
        bboxes = [
            {"field": "vendor_name", "label_vi": "Nhà cung cấp", "value": vendor_name, "severity": "green", "bbox": [6, 17, 56, 7]},
            {"field": "vendor_tax_id", "label_vi": "Mã số thuế", "value": vendor_tax_id, "severity": "green", "bbox": [6, 25, 38, 6]},
            {"field": "invoice_no", "label_vi": "Số hóa đơn", "value": f"{invoice_symbol} - {invoice_no}", "severity": "green", "bbox": [63, 17, 31, 7]},
            {"field": "po_number", "label_vi": "Số PO tham chiếu", "value": po_number or "Không có", "severity": "green" if po_number else "amber", "bbox": [63, 25, 31, 6]},
            {"field": "recipient_account", "label_vi": "STK nhận tiền", "value": f"{recipient_account} ({bank_code})", "severity": "green", "bbox": [6, 33, 56, 7]},
            {"field": "total_amount", "label_vi": "Tổng tiền thanh toán", "value": fmt_total, "severity": "green", "bbox": [52, 76, 42, 9]},
        ]
        raw_text = "\n".join(
            [
                f"Hóa đơn điện tử {invoice_symbol} số {invoice_no} ngày {invoice_date}",
                f"Đơn vị bán: {vendor_name} - MST: {vendor_tax_id}",
                f"STK: {recipient_account} Ngân hàng: {bank_code}",
                f"Số PO: {po_number}" if po_number else "",
                f"Tổng tiền: {total_amount} VND",
            ]
        )
        return ExtractedInvoice(
            source_format="VNPT_INVOICE_XML",
            vendor_name=vendor_name,
            vendor_tax_id=vendor_tax_id,
            invoice_symbol=invoice_symbol,
            invoice_no=invoice_no,
            invoice_date=invoice_date,
            po_number=po_number,
            recipient_account=recipient_account,
            bank_code=bank_code,
            subtotal=subtotal,
            vat_amount=vat_amount,
            total_amount=total_amount,
            category="OFFICE",
            req_type="VENDOR_AP",
            raw_text=raw_text,
            line_items=line_items,
            bboxes=bboxes,
            extraction_status="EXTRACTED",
            needs_manual_review=False,
            adapter_mode="xml_parser_local",
            adapter_note="Đã bóc tách trực tiếp từ XML chuẩn VNPT Invoice (bảo vệ chống XXE).",
        )


class VNPTCASandbox:
    """Protocol-accurate VNPT-CA digital signature sandbox."""

    status = "sandbox_protocol"

    def sign_batch_payload(
        self,
        *,
        batch_id: str,
        signer_name: str,
        org_name: str,
        org_tax_id: str,
        total_amount: int,
        item_ids: list[str],
    ) -> dict[str, Any]:
        ts = datetime.now(timezone.utc)
        canonical = json.dumps(
            {
                "batch_id": batch_id,
                "signer": signer_name,
                "org_tax_id": org_tax_id,
                "total_amount": total_amount,
                "item_ids": sorted(item_ids),
                "signed_at": ts.isoformat(timespec="seconds"),
            },
            ensure_ascii=False,
            sort_keys=True,
        )
        digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        return {
            "ca_signature_ref": f"VNPT-CA-SBX-{ts.strftime('%Y%m%d')}-{digest[:8].upper()}",
            "mode": "sandbox_protocol",
            "algorithm": "SHA256withRSA (Simulated)",
            "payload_digest_sha256": digest,
            "certificate_subject": f"CN={signer_name}, O={org_name}, MST={org_tax_id}, C=VN",
            "certificate_issuer": "VNPT Certification Authority (Sandbox Demo)",
            "signed_at": ts.isoformat(timespec="seconds"),
        }


class VNPTeKYCSandbox:
    """Protocol-accurate VNPT eKYC sandbox aligned with Circular 50/2024/TT-NHNN."""

    status = "sandbox_protocol"

    def evaluate_requirement(self, *, amount_vnd: int, daily_approved_vnd: int) -> dict[str, Any]:
        projected_daily = daily_approved_vnd + amount_vnd
        tx_hit = amount_vnd >= ent_settings.sbv_tx_threshold
        daily_hit = projected_daily >= ent_settings.sbv_daily_threshold
        reason_vi = ""
        if tx_hit and daily_hit:
            reason_vi = "Khoản chi ≥ 10.000.000 đ/lần và tổng ngày ≥ 20.000.000 đ — bắt buộc xác thực theo Thông tư 50/2024/TT-NHNN."
        elif tx_hit:
            reason_vi = "Khoản chi ≥ 10.000.000 đ/lần — bắt buộc xác thực sinh trắc học theo Thông tư 50/2024/TT-NHNN."
        elif daily_hit:
            reason_vi = "Tổng chi lũy kế ngày ≥ 20.000.000 đ — bắt buộc xác thực sinh trắc học theo Thông tư 50/2024/TT-NHNN."
        return {
            "ekyc_required": tx_hit or daily_hit,
            "tx_threshold": ent_settings.sbv_tx_threshold,
            "daily_threshold": ent_settings.sbv_daily_threshold,
            "projected_daily_total": projected_daily,
            "reason_vi": reason_vi,
        }

    def verify_sandbox(self, *, actor_id: str, actor_name: str, batch_id: str) -> dict[str, Any]:
        ts = datetime.now(timezone.utc)
        token = f"EKYC-SBX-{hashlib.sha256(f'{actor_id}|{batch_id}|{ts.isoformat()}'.encode()).hexdigest()[:10].upper()}"
        return {
            "verified": True,
            "ekyc_token": token,
            "mode": "sandbox_protocol",
            "liveness_check": "PASS (Simulated)",
            "actor_name": actor_name,
            "verified_at": ts.isoformat(timespec="seconds"),
        }


# ── Clean AI Stub Interfaces (Left untouched for TV1) ────────────────────────

class VNPTLLMAdapterStub:
    """TODO(TV1): Connect to VNPT LLM/GenAI Platform with fallback to inherited orchestrator/llm_client.py."""

    @property
    def status(self) -> str:
        if ent_settings.vnpt_llm_enabled and ent_settings.vnpt_llm_endpoint and ent_settings.vnpt_llm_api_key:
            return "configured_pending_tv1_impl"
        return "stub_pending_ai"

    def plan_or_answer(self, masked_prompt: str, context: dict[str, Any]) -> dict[str, Any]:
        return {
            "status": "stub_pending_ai",
            "mode": self.status,
            "masked_prompt_length": len(masked_prompt),
            "llm_text": None,
            "note_vi": "Đầu nối VNPT LLM (kế thừa llm_client.py) đang chờ TV1 tích hợp — hiện trả lời bằng truy vấn sổ cái tất định.",
        }


class VNPTSmartReaderAdapterStub:
    """TODO(TV1): Wire VNPT SmartReader API with fallback to inherited orchestrator/ocr.py (RapidOCR)."""

    def __init__(self, manifest_path: Path | None = None) -> None:
        self.manifest_path = manifest_path or (ent_settings.samples_dir / "manifest.json")

    @property
    def status(self) -> str:
        if ent_settings.vnpt_smartreader_enabled and ent_settings.vnpt_smartreader_endpoint:
            return "configured_pending_tv1_impl"
        return "stub_pending_ai"

    def extract_document(self, file_bytes: bytes, file_name: str, content_sha256: str) -> ExtractedInvoice:
        suffix = Path(file_name).suffix.lower()
        source_format = "PDF_OCR" if suffix == ".pdf" else "IMAGE_OCR"
        if self.manifest_path.exists():
            try:
                manifest = json.loads(self.manifest_path.read_text(encoding="utf-8"))
                entry = manifest.get(content_sha256)
                if entry:
                    return ExtractedInvoice(
                        source_format=source_format,
                        vendor_name=entry.get("vendor_name", ""),
                        vendor_tax_id=entry.get("vendor_tax_id", ""),
                        invoice_symbol=entry.get("invoice_symbol", ""),
                        invoice_no=entry.get("invoice_no", ""),
                        invoice_date=entry.get("invoice_date", ""),
                        po_number=entry.get("po_number", ""),
                        recipient_account=entry.get("recipient_account", ""),
                        bank_code=entry.get("bank_code", ""),
                        subtotal=int(entry.get("subtotal", 0)),
                        vat_amount=int(entry.get("vat_amount", 0)),
                        total_amount=int(entry.get("total_amount", 0)),
                        category=entry.get("category", "OFFICE"),
                        req_type=entry.get("req_type", "EXPENSE_REIMB"),
                        raw_text=entry.get("raw_text", ""),
                        line_items=entry.get("line_items", []),
                        bboxes=entry.get("bboxes", []),
                        extraction_status="DEMO_MANIFEST",
                        needs_manual_review=False,
                        adapter_mode="demo_manifest",
                        adapter_note="Chứng từ mẫu demo (tọa độ X-Ray gắn sẵn; OCR live chờ TV1 nối SmartReader/RapidOCR).",
                    )
            except Exception:  # noqa: BLE001
                pass
        return ExtractedInvoice(
            source_format=source_format,
            extraction_status="PENDING_AI_OCR",
            needs_manual_review=True,
            adapter_mode="stub_pending_ai",
            adapter_note="VNPT SmartReader / RapidOCR đang chờ TV1 tích hợp — vui lòng nhập/sửa thông tin chứng từ trực tiếp.",
        )


class VNPTSmartVoiceAdapterStub:
    """TODO(TV1): Connect to VNPT SmartVoice Vietnamese STT API."""

    @property
    def status(self) -> str:
        if ent_settings.vnpt_smartvoice_enabled and ent_settings.vnpt_smartvoice_endpoint:
            return "configured_pending_tv1_impl"
        return "stub_pending_ai"

    def transcribe(self, audio_bytes: bytes, file_name: str, mime_type: str) -> dict[str, Any]:
        return {
            "status": "stub_pending_ai",
            "mode": self.status,
            "file_name": file_name,
            "size_bytes": len(audio_bytes),
            "mime_type": mime_type,
            "transcript": "",
            "note_vi": "VNPT SmartVoice backend chờ TV1 tích hợp — UI hỗ trợ Web Speech API (vi-VN) trên trình duyệt.",
        }


@dataclass
class GatekeeperFeatures:
    """22-feature schema (14 inherited v1 + 8 new v2 enterprise) matching SPEC_VNPT_HACKATHON.md 6.2."""

    amt_ratio: float = 0.0
    log_amount: float = 0.0
    is_new_recipient: float = 0.0
    log_transfer_count: float = 0.0
    matched_count: float = 0.0
    exceeds_auto: float = 0.0
    exceeds_sbv: float = 0.0
    is_ocr: float = 0.0
    is_late_night: float = 0.0
    time_since_last_log: float = 0.0
    daily_total_ratio: float = 0.0
    balance_drain_ratio: float = 0.0
    is_raw_acct: float = 0.0
    has_ambiguous_amt: float = 0.0
    po_amount_variance_ratio: float = 0.0
    is_vendor_bank_changed: float = 0.0
    duplicate_invoice_similarity: float = 0.0
    policy_overage_ratio: float = 0.0
    budget_utilization_after: float = 0.0
    split_invoice_24h_count: float = 0.0
    is_batch_submission: float = 0.0
    requester_role_tier: float = 1.0

    def to_vector(self) -> list[float]:
        return list(asdict(self).values())


@dataclass
class EnterpriseGatekeeperOutput:
    status: str = "stub_pending_ai"
    decision: str | None = None
    risk_score: float = 0.0
    note: str = ""


class EnterpriseGatekeeperStub:
    """TODO(TV1): Connect ml/gatekeeper/inference.py (v1 4.25M or v2 Enterprise 22-feature ONNX INT8)."""

    status = "stub_pending_ai"

    def predict(self, masked_text: str, features: GatekeeperFeatures) -> EnterpriseGatekeeperOutput:
        return EnterpriseGatekeeperOutput(
            status="stub_pending_ai",
            decision=None,
            risk_score=0.0,
            note="Gatekeeper ONNX (kế thừa ml/gatekeeper) chờ TV1 gắn — hiện bảo vệ bằng 6 tầng Hard Guardrails.",
        )


# ── 9 Safe Zero-PII SQL Tool Helpers (ready for TV1 LangGraph orchestrator) ──

def tool_lookup_vendor(conn: sqlite3.Connection, org_id: str, query: str) -> list[dict[str, Any]]:
    norm = normalize_text(query)
    rows = conn.execute(
        """
        SELECT DISTINCT v.vendor_id, v.legal_name, v.account_number, v.bank_code, v.trust_level
        FROM vendors v LEFT JOIN vendor_aliases a ON a.vendor_id = v.vendor_id
        WHERE v.org_id = ? AND (lower(v.legal_name) LIKE ? OR v.tax_id LIKE ? OR a.alias_norm LIKE ?)
        LIMIT 5
        """,
        (org_id, f"%{query.lower()}%", f"%{query}%", f"%{norm}%"),
    ).fetchall()
    return [
        {
            "vendor_id": r["vendor_id"],
            "alias": r["legal_name"],
            "masked_acct": mask_account_display(r["account_number"]),
            "bank_code": r["bank_code"],
            "trust_level": r["trust_level"],
        }
        for r in rows
    ]


def tool_get_department_budget(conn: sqlite3.Connection, org_id: str, dept_id: str | None = None) -> list[dict[str, Any]]:
    if dept_id:
        rows = conn.execute(
            "SELECT dept_id, name, budget_quarterly, budget_spent FROM departments WHERE org_id = ? AND dept_id = ?",
            (org_id, dept_id),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT dept_id, name, budget_quarterly, budget_spent FROM departments WHERE org_id = ? ORDER BY name",
            (org_id,),
        ).fetchall()
    return [
        {
            "dept_id": r["dept_id"],
            "name": r["name"],
            "budget_quarterly": int(r["budget_quarterly"]),
            "budget_spent": int(r["budget_spent"]),
            "budget_remaining": max(0, int(r["budget_quarterly"]) - int(r["budget_spent"])),
            "utilization_pct": round((int(r["budget_spent"]) / int(r["budget_quarterly"])) * 100, 1)
            if int(r["budget_quarterly"]) > 0
            else 0.0,
        }
        for r in rows
    ]


def tool_query_ledger_summary(conn: sqlite3.Connection, org_id: str) -> dict[str, Any]:
    row = conn.execute(
        """
        SELECT COALESCE(SUM(l.amount), 0) AS total_posted, COUNT(l.entry_id) AS entry_count
        FROM ledger_entries l JOIN payment_requests r ON r.req_id = l.req_id WHERE r.org_id = ?
        """,
        (org_id,),
    ).fetchone()
    blk = conn.execute(
        "SELECT COALESCE(SUM(amount_requested), 0) AS blocked_total, COUNT(*) AS blocked_count FROM payment_requests WHERE org_id = ? AND lane = 'RED'",
        (org_id,),
    ).fetchone()
    return {
        "total_posted": int(row["total_posted"]),
        "entry_count": int(row["entry_count"]),
        "blocked_total": int(blk["blocked_total"]),
        "blocked_count": int(blk["blocked_count"]),
    }


vnpt_invoice_xml_parser = VNPTInvoiceXMLParser()
vnpt_ca_sandbox = VNPTCASandbox()
vnpt_ekyc_sandbox = VNPTeKYCSandbox()
vnpt_llm_stub = VNPTLLMAdapterStub()
vnpt_smartreader_stub = VNPTSmartReaderAdapterStub()
vnpt_smartvoice_stub = VNPTSmartVoiceAdapterStub()
enterprise_gatekeeper_stub = EnterpriseGatekeeperStub()
