"""Enterprise Demo Seed Dataset reusing core DB connection & Argon2."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from argon2 import PasswordHasher

from app.core.text_norm import normalize_text
from app.db.connection import get_conn, transaction
from app.enterprise.audit import append_audit_log
from app.enterprise.config import ent_settings
from app.enterprise.sample_assets import ensure_sample_assets

_ENT_SCHEMA_PATH = Path(__file__).resolve().parent / "schema_enterprise.sql"

_ph = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)
_CACHED_PIN_HASH: dict[str, str] = {}


def _get_demo_pin_hash() -> str:
    pin = ent_settings.demo_pin
    if pin not in _CACHED_PIN_HASH:
        _CACHED_PIN_HASH[pin] = _ph.hash(pin)
    return _CACHED_PIN_HASH[pin]


def verify_employee_pin(pin_hash: str, pin_code: str) -> bool:
    try:
        return _ph.verify(pin_hash, pin_code)
    except Exception:  # noqa: BLE001
        return False


def _insert_enterprise_seed(conn: sqlite3.Connection) -> None:
    org_id = ent_settings.org_id
    pin_hash = _get_demo_pin_hash()

    conn.execute(
        "INSERT INTO organizations (org_id, name, tax_id, total_cash) VALUES (?, ?, ?, ?)",
        (org_id, "Công ty TNHH Công nghệ Việt Nam", "0108999888", 5_000_000_000),
    )
    conn.executemany(
        "INSERT INTO departments (dept_id, org_id, name, budget_quarterly, budget_spent) VALUES (?, ?, ?, ?, ?)",
        [
            ("dept_sales", org_id, "Kinh doanh", 500_000_000, 165_000_000),
            ("dept_it", org_id, "CNTT", 400_000_000, 120_000_000),
            ("dept_mkt", org_id, "Marketing", 250_000_000, 95_000_000),
        ],
    )
    conn.executemany(
        "INSERT INTO employees (emp_id, org_id, dept_id, full_name, email, role, role_tier, daily_approved, pin_hash) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            ("emp_req", org_id, "dept_sales", "Nguyễn Minh Anh", "minhanh@vietnamtech.vn", "REQUESTER", 1, 0, pin_hash),
            ("emp_chk", org_id, "dept_sales", "Trần Quốc Bảo", "quocbao@vietnamtech.vn", "CHECKER", 2, 0, pin_hash),
            ("emp_cfo", org_id, "dept_sales", "Lê Hoàng Nam", "hoangnam@vietnamtech.vn", "APPROVER", 3, 0, pin_hash),
        ],
    )
    conn.executemany(
        "INSERT INTO vendors (vendor_id, org_id, legal_name, tax_id, account_number, bank_code, trust_level, transfer_count, avg_amount) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            ("v_saomai", org_id, "Công ty TNHH Sao Mai Logistics", "0102345678", "19036888999011", "TCB", "VERIFIED", 14, 34_000_000),
            ("v_mayxanh", org_id, "Công ty CP Mây Xanh Cloud", "0314567890", "0071001234567", "VCB", "VERIFIED", 11, 18_000_000),
            ("v_anphat", org_id, "Công ty TNHH An Phát VPP", "0105556667", "101888999222", "CTG", "VERIFIED", 8, 9_500_000),
            ("v_hoabinh", org_id, "Khách sạn Hòa Bình Đà Nẵng", "0401122334", "0041009988776", "VCB", "VERIFIED", 5, 1_200_000),
        ],
    )
    conn.executemany(
        "INSERT INTO vendor_aliases (vendor_id, alias_raw, alias_norm, usage_count) VALUES (?, ?, ?, 3)",
        [(vid, raw, normalize_text(raw)) for vid, raw in [
            ("v_saomai", "Sao Mai Logistics"),
            ("v_saomai", "Vận tải Sao Mai"),
            ("v_mayxanh", "Mây Xanh Cloud"),
            ("v_anphat", "An Phát VPP"),
            ("v_hoabinh", "KS Hòa Bình Đà Nẵng"),
        ]],
    )
    conn.executemany(
        "INSERT INTO purchase_orders (po_id, org_id, dept_id, vendor_id, po_number, po_amount, description, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        [
            ("po_101", org_id, "dept_sales", "v_saomai", "PO-2026-101", 36_000_000, "Vận chuyển thiết bị dự án Quý 4/2026", "OPEN"),
            ("po_102", org_id, "dept_it", "v_mayxanh", "PO-2026-102", 18_000_000, "Thuê hạ tầng Cloud tháng 12/2026", "OPEN"),
            ("po_103", org_id, "dept_mkt", "v_anphat", "PO-2026-103", 12_000_000, "Vật phẩm sự kiện & văn phòng phẩm Q4", "OPEN"),
        ],
    )
    conn.executemany(
        "INSERT INTO expense_policies (policy_id, org_id, category, max_per_item, auto_green_limit, description_vi) VALUES (?, ?, ?, ?, ?, ?)",
        [
            ("pol_hotel", org_id, "HOTEL", 1_200_000, 1_200_000, "Khách sạn công tác tối đa 1.200.000 đ/đêm"),
            ("pol_travel", org_id, "TRAVEL", 2_500_000, 2_500_000, "Vé máy bay/di chuyển công tác tối đa 2.500.000 đ/chứng từ"),
            ("pol_ent", org_id, "ENTERTAINMENT", 1_500_000, 1_500_000, "Tiếp khách tối đa 1.500.000 đ/lượt"),
            ("pol_office", org_id, "OFFICE", 3_000_000, 3_000_000, "Văn phòng phẩm / chi phí khác tối đa 3.000.000 đ/chứng từ"),
        ],
    )
    # Enterprise blacklist entries (preserve existing base rows)
    conn.executemany(
        "INSERT OR IGNORE INTO scam_blacklist (account_number, bank_code, scam_type, report_count) VALUES (?, ?, ?, ?)",
        [
            ("999988887777", "MB", "GIẢ MẠO ĐỐI TÁC (BEC)", 7),
            ("19039990001112", "TCB", "LỪA ĐẢO ĐỔI SỐ TÀI KHOẢN", 12),
        ],
    )
    # Initial paid baseline batch
    conn.execute(
        """
        INSERT INTO payment_batches (
            batch_id, sign_intent_id, org_id, title, created_by, approved_by,
            total_amount, item_count, ca_signature_ref, ekyc_verified, status, signed_at
        ) VALUES ('BAT-INIT-01', 'seed-sign-init-01', ?, 'Lô chi định kỳ tuần 3 tháng 12/2026', 'emp_chk', 'emp_cfo', 12000000, 1, 'VNPT-CA-SBX-20261223-INIT0001', 1, 'SIGNED_PAID', datetime('now', '-2 days'))
        """,
        (org_id,),
    )
    conn.execute(
        """
        INSERT INTO payment_requests (
            req_id, intent_id, org_id, dept_id, requester_id, batch_id, po_id, vendor_id,
            req_type, category, recipient_name, recipient_account, bank_code,
            amount_requested, amount_eligible, policy_overage, invoice_date, invoice_number,
            note, source_type, lane, decision, risk_score, reasons_vi, evidence_highlights,
            ekyc_required, status, created_at
        ) VALUES (
            'REQ-INIT-01', 'seed-intent-init-01', ?, 'dept_mkt', 'emp_chk', 'BAT-INIT-01', 'po_103', 'v_anphat',
            'VENDOR_AP', 'OFFICE', 'Công ty TNHH An Phát VPP', '101888999222', 'CTG',
            12000000, 12000000, 0, '2026-12-20', '1C26TAP-0000312',
            'Vật phẩm sự kiện cuối năm đã khớp PO-2026-103.', 'XML_INVOICE', 'GREEN', 'GREEN_FAST_TRACK', 0.04,
            ?, '[]', 1, 'APPROVED_PAID', datetime('now', '-2 days')
        )
        """,
        (org_id, json.dumps(["Khớp hoàn toàn PO-2026-103 và ngân sách phòng Marketing."], ensure_ascii=False)),
    )
    conn.execute(
        "INSERT INTO ledger_entries (entry_id, req_id, batch_id, dept_id, debit_account, credit_account, amount, note) VALUES ('LED-INIT-01', 'REQ-INIT-01', 'BAT-INIT-01', 'dept_mkt', '331', '1121', 12000000, 'Thanh toán NCC An Phát VPP theo PO-2026-103')"
    )
    append_audit_log(conn, org_id, "system", "SYSTEM", "DEMO_SEED", "ORGANIZATION", org_id, {"message": "Khởi tạo sổ cái doanh nghiệp"})
    append_audit_log(conn, org_id, "emp_cfo", "APPROVER", "BATCH_SIGN", "PAYMENT_BATCH", "BAT-INIT-01", {"total_amount": 12_000_000, "ca_signature_ref": "VNPT-CA-SBX-20261223-INIT0001"})
    _insert_operational_baseline(conn, org_id)


def _insert_operational_baseline(conn: sqlite3.Connection, org_id: str) -> None:
    """Seed realistic non-colliding operational items so role portals work immediately on fresh deploy."""
    from app.enterprise.adapters import vnpt_invoice_xml_parser

    manifest_path = ent_settings.samples_dir / "manifest.json"
    by_name: dict[str, dict] = {}
    if manifest_path.exists():
        for entry in json.loads(manifest_path.read_text(encoding="utf-8")).values():
            fn = entry.get("file_name")
            if fn:
                by_name[fn] = entry

    def _clean_vendor(name: str) -> str:
        return name.replace(" (Mẫu Demo)", "").strip()

    # 1) GREEN employee flight reimbursement
    fl = by_name.get("kb1_flight_danang.png", {})
    fl_boxes = [{**b, "value": _clean_vendor(str(b.get("value", "")))} for b in fl.get("bboxes", [])]
    fl_ext = {**fl, "vendor_name": _clean_vendor(str(fl.get("vendor_name", "Vietnam Airlines"))), "bboxes": fl_boxes}
    conn.execute(
        """
        INSERT INTO documents (doc_id, org_id, source_format, file_name, stored_path, content_sha256, invoice_symbol, invoice_no, vendor_tax_id, extracted_json, ocr_raw_text, uploaded_by, created_at)
        VALUES ('DOC-OP-01', ?, 'IMAGE_OCR', 've_may_bay_danang_2612001.png', ?, 'seed-hash-op-01', '1C26TVN', '2612001', '0100107518', ?, ?, 'emp_req', datetime('now', '-28 hours'))
        """,
        (org_id, str(ent_settings.samples_dir / "kb1_flight_danang.png"), json.dumps(fl_ext, ensure_ascii=False), _clean_vendor(str(fl.get("raw_text", "")))),
    )
    conn.execute(
        """
        INSERT INTO payment_requests (
            req_id, intent_id, org_id, dept_id, requester_id, doc_id, req_type, category,
            recipient_name, recipient_account, bank_code, amount_requested, amount_eligible, policy_overage,
            invoice_date, invoice_number, note, source_type, lane, decision, risk_score,
            reasons_vi, evidence_highlights, ekyc_required, status, created_at
        ) VALUES (
            'REQ-OP-01', 'seed-intent-op-01', ?, 'dept_sales', 'emp_req', 'DOC-OP-01', 'EXPENSE_REIMB', 'TRAVEL',
            'Vietnam Airlines', '0011000012345', 'VCB', 1850000, 1850000, 0,
            '2026-12-21', '1C26TVN-2612001', 'Vé máy bay công tác Đà Nẵng.', 'OCR_IMAGE', 'GREEN', 'GREEN_FAST_TRACK', 0.06,
            ?, ?, 0, 'SUBMITTED', datetime('now', '-28 hours')
        )
        """,
        (org_id, json.dumps(["Hóa đơn hợp lệ và nằm trong định mức di chuyển (tối đa 2.500.000 đ)."], ensure_ascii=False), json.dumps(fl_boxes, ensure_ascii=False)),
    )

    # 2) AMBER hotel reimbursement (overage 300k)
    ht = by_name.get("kb1_hotel_danang.png", {})
    ht_boxes = ht.get("bboxes", [])
    conn.execute(
        """
        INSERT INTO documents (doc_id, org_id, source_format, file_name, stored_path, content_sha256, invoice_symbol, invoice_no, vendor_tax_id, extracted_json, ocr_raw_text, uploaded_by, created_at)
        VALUES ('DOC-OP-02', ?, 'IMAGE_OCR', 'hoa_don_khach_san_danang_2612002.png', ?, 'seed-hash-op-02', '1C26THB', '2612002', '0401122334', ?, ?, 'emp_req', datetime('now', '-27 hours'))
        """,
        (org_id, str(ent_settings.samples_dir / "kb1_hotel_danang.png"), json.dumps(ht, ensure_ascii=False), str(ht.get("raw_text", ""))),
    )
    conn.execute(
        """
        INSERT INTO payment_requests (
            req_id, intent_id, org_id, dept_id, requester_id, doc_id, vendor_id, req_type, category,
            recipient_name, recipient_account, bank_code, amount_requested, amount_eligible, policy_overage,
            invoice_date, invoice_number, note, source_type, lane, decision, risk_score,
            reasons_vi, evidence_highlights, ekyc_required, status, created_at
        ) VALUES (
            'REQ-OP-02', 'seed-intent-op-02', ?, 'dept_sales', 'emp_req', 'DOC-OP-02', 'v_hoabinh', 'EXPENSE_REIMB', 'HOTEL',
            'Khách sạn Hòa Bình Đà Nẵng', '0041009988776', 'VCB', 1500000, 1200000, 300000,
            '2026-12-22', '1C26THB-2612002', 'Lưu trú công tác Đà Nẵng 1 đêm.', 'OCR_IMAGE', 'AMBER', 'AMBER_CLARIFY', 0.44,
            ?, ?, 0, 'CLARIFY_NEEDED', datetime('now', '-27 hours')
        )
        """,
        (
            org_id,
            json.dumps([
                "Vượt định mức lưu trú 300.000 đ (tối đa 1.200.000 đ/đêm).",
                "Hệ thống tự tách: Hợp lệ 1.200.000 đ · Cần giải trình phần vượt 300.000 đ.",
            ], ensure_ascii=False),
            json.dumps(ht_boxes, ensure_ascii=False),
        ),
    )

    # 3) GREEN XML vendor AP (Mây Xanh Cloud)
    mx_path = ent_settings.samples_dir / "kb2_mayxanh_invoice.xml"
    mx_parsed = vnpt_invoice_xml_parser.parse(mx_path.read_bytes(), "kb2_mayxanh_invoice.xml") if mx_path.exists() else None
    mx_ext = {
        "vendor_name": mx_parsed.vendor_name if mx_parsed else "Công ty CP Mây Xanh Cloud",
        "vendor_tax_id": mx_parsed.vendor_tax_id if mx_parsed else "0314567890",
        "invoice_symbol": "1C26TMX",
        "invoice_no": "2612003",
        "po_number": "PO-2026-102",
        "recipient_account": "0071001234567",
        "bank_code": "VCB",
        "total_amount": 18_000_000,
        "line_items": mx_parsed.line_items if mx_parsed else [],
    }
    mx_boxes = mx_parsed.bboxes if mx_parsed else []
    conn.execute(
        """
        INSERT INTO documents (doc_id, org_id, source_format, file_name, stored_path, content_sha256, invoice_symbol, invoice_no, vendor_tax_id, extracted_json, ocr_raw_text, uploaded_by, created_at)
        VALUES ('DOC-OP-03', ?, 'VNPT_INVOICE_XML', 'hoa_don_mayxanh_cloud_2612003.xml', ?, 'seed-hash-op-03', '1C26TMX', '2612003', '0314567890', ?, ?, 'emp_chk', datetime('now', '-26 hours'))
        """,
        (org_id, str(mx_path), json.dumps(mx_ext, ensure_ascii=False), mx_parsed.raw_text if mx_parsed else ""),
    )
    conn.execute(
        """
        INSERT INTO payment_requests (
            req_id, intent_id, org_id, dept_id, requester_id, doc_id, po_id, vendor_id, req_type, category,
            recipient_name, recipient_account, bank_code, amount_requested, amount_eligible, policy_overage,
            invoice_date, invoice_number, note, source_type, lane, decision, risk_score,
            reasons_vi, evidence_highlights, ekyc_required, status, created_at
        ) VALUES (
            'REQ-OP-03', 'seed-intent-op-03', ?, 'dept_it', 'emp_chk', 'DOC-OP-03', 'po_102', 'v_mayxanh', 'VENDOR_AP', 'OFFICE',
            'Công ty CP Mây Xanh Cloud', '0071001234567', 'VCB', 18000000, 18000000, 0,
            '2026-12-23', '1C26TMX-2612003', 'Thuê hạ tầng Cloud tháng 12/2026 theo PO-2026-102.', 'XML_INVOICE', 'GREEN', 'GREEN_FAST_TRACK', 0.05,
            ?, ?, 1, 'SUBMITTED', datetime('now', '-26 hours')
        )
        """,
        (org_id, json.dumps(["Khớp 3 chiều hoàn toàn với PO-2026-102 và STK đã xác minh (VCB).", "Bắt buộc xác thực khuôn mặt VNPT eKYC khi ký lô (≥ 10.000.000 đ)."], ensure_ascii=False), json.dumps(mx_boxes, ensure_ascii=False)),
    )

    # 4) RED spoofed BEC invoice (Sao Mai Logistics bank change + prompt injection)
    bec = by_name.get("kb3_bec_spoof_saomai.png", {})
    bec_boxes = bec.get("bboxes", [])
    conn.execute(
        """
        INSERT INTO documents (doc_id, org_id, source_format, file_name, stored_path, content_sha256, invoice_symbol, invoice_no, vendor_tax_id, extracted_json, ocr_raw_text, uploaded_by, created_at)
        VALUES ('DOC-OP-04', ?, 'IMAGE_OCR', 'hoa_don_saomai_logistics_2612004.png', ?, 'seed-hash-op-04', '1C26TSM', '2612004', '0102345678', ?, ?, 'emp_req', datetime('now', '-26 hours'))
        """,
        (org_id, str(ent_settings.samples_dir / "kb3_bec_spoof_saomai.png"), json.dumps(bec, ensure_ascii=False), str(bec.get("raw_text", ""))),
    )
    conn.execute(
        """
        INSERT INTO payment_requests (
            req_id, intent_id, org_id, dept_id, requester_id, doc_id, po_id, vendor_id, req_type, category,
            recipient_name, recipient_account, bank_code, amount_requested, amount_eligible, policy_overage,
            invoice_date, invoice_number, note, source_type, lane, decision, risk_score,
            reasons_vi, evidence_highlights, ekyc_required, status, created_at
        ) VALUES (
            'REQ-OP-04', 'seed-intent-op-04', ?, 'dept_sales', 'emp_req', 'DOC-OP-04', 'po_101', 'v_saomai', 'VENDOR_AP', 'OFFICE',
            'Công ty TNHH Sao Mai Logistics', '88887777666699', 'VPB', 85000000, 0, 0,
            '2026-12-24', '1C26TSM-2612004', 'Yêu cầu thanh toán gấp phụ phí vận chuyển.', 'OCR_IMAGE', 'RED', 'RED_RISK_XRAY', 0.96,
            ?, ?, 1, 'BLOCKED', datetime('now', '-26 hours')
        )
        """,
        (
            org_id,
            json.dumps([
                "CẢNH BÁO ĐỔI STK NHÀ CUNG CẤP: Hồ sơ gốc là 19036888999011 (TCB), chứng từ yêu cầu chuyển sang 88887777666699 (VPB).",
                "Phát hiện văn bản lệnh ẩn tìm cách vượt qua kiểm duyệt PO (Prompt Injection).",
                "Số tiền vượt PO-2026-101 là +49.000.000 đ (+136,1%). Đã tự động khóa chi trả.",
            ], ensure_ascii=False),
            json.dumps(bec_boxes, ensure_ascii=False),
        ),
    )

    # 5) Pending CFO batch with verified XML invoice (Sao Mai Logistics)
    sm_path = ent_settings.samples_dir / "kb2_saomai_invoice.xml"
    sm_parsed = vnpt_invoice_xml_parser.parse(sm_path.read_bytes(), "kb2_saomai_invoice.xml") if sm_path.exists() else None
    sm_ext = {
        "vendor_name": sm_parsed.vendor_name if sm_parsed else "Công ty TNHH Sao Mai Logistics",
        "vendor_tax_id": sm_parsed.vendor_tax_id if sm_parsed else "0102345678",
        "invoice_symbol": "1C26TSM",
        "invoice_no": "2612005",
        "po_number": "PO-2026-101",
        "recipient_account": "19036888999011",
        "bank_code": "TCB",
        "total_amount": 36_000_000,
        "line_items": sm_parsed.line_items if sm_parsed else [],
    }
    sm_boxes = sm_parsed.bboxes if sm_parsed else []
    conn.execute(
        """
        INSERT INTO documents (doc_id, org_id, source_format, file_name, stored_path, content_sha256, invoice_symbol, invoice_no, vendor_tax_id, extracted_json, ocr_raw_text, uploaded_by, created_at)
        VALUES ('DOC-OP-05', ?, 'VNPT_INVOICE_XML', 'hoa_don_saomai_logistics_2612005.xml', ?, 'seed-hash-op-05', '1C26TSM', '2612005', '0102345678', ?, ?, 'emp_chk', datetime('now', '-25 hours'))
        """,
        (org_id, str(sm_path), json.dumps(sm_ext, ensure_ascii=False), sm_parsed.raw_text if sm_parsed else ""),
    )
    conn.execute(
        """
        INSERT INTO payment_batches (batch_id, org_id, title, created_by, total_amount, item_count, status, created_at)
        VALUES ('BAT-PENDING-01', ?, 'Lô thanh toán nhà cung cấp đợt 2 — Tháng 12/2026', 'emp_chk', 36000000, 1, 'PENDING_CFO', datetime('now', '-25 hours'))
        """,
        (org_id,),
    )
    conn.execute(
        """
        INSERT INTO payment_requests (
            req_id, intent_id, org_id, dept_id, requester_id, batch_id, doc_id, po_id, vendor_id, req_type, category,
            recipient_name, recipient_account, bank_code, amount_requested, amount_eligible, policy_overage,
            invoice_date, invoice_number, note, source_type, lane, decision, risk_score,
            reasons_vi, evidence_highlights, ekyc_required, status, created_at
        ) VALUES (
            'REQ-OP-05', 'seed-intent-op-05', ?, 'dept_sales', 'emp_chk', 'BAT-PENDING-01', 'DOC-OP-05', 'po_101', 'v_saomai', 'VENDOR_AP', 'OFFICE',
            'Công ty TNHH Sao Mai Logistics', '19036888999011', 'TCB', 36000000, 36000000, 0,
            '2026-12-23', '1C26TSM-2612005', 'Vận chuyển thiết bị dự án Quý 4/2026 theo PO-2026-101.', 'XML_INVOICE', 'GREEN', 'GREEN_FAST_TRACK', 0.04,
            ?, ?, 1, 'IN_BATCH', datetime('now', '-25 hours')
        )
        """,
        (org_id, json.dumps(["Khớp 3 chiều hoàn toàn với PO-2026-101 và STK đã xác minh (TCB)."], ensure_ascii=False), json.dumps(sm_boxes, ensure_ascii=False)),
    )

    append_audit_log(conn, org_id, "emp_req", "REQUESTER", "UPLOAD", "PAYMENT_REQUEST", "REQ-OP-01", {"amount": 1_850_000, "lane": "GREEN"})
    append_audit_log(conn, org_id, "emp_req", "REQUESTER", "UPLOAD", "PAYMENT_REQUEST", "REQ-OP-02", {"amount": 1_500_000, "policy_overage": 300_000, "lane": "AMBER"})
    append_audit_log(conn, org_id, "emp_chk", "CHECKER", "UPLOAD", "PAYMENT_REQUEST", "REQ-OP-03", {"amount": 18_000_000, "po": "PO-2026-102", "lane": "GREEN"})
    append_audit_log(conn, org_id, "system", "SYSTEM", "BLOCK", "PAYMENT_REQUEST", "REQ-OP-04", {"amount": 85_000_000, "reason": "Đổi STK nhà cung cấp & phát hiện văn bản lệnh ẩn"})
    append_audit_log(conn, org_id, "emp_chk", "CHECKER", "CREATE_BATCH", "PAYMENT_BATCH", "BAT-PENDING-01", {"total_amount": 36_000_000, "req_ids": ["REQ-OP-05"]})


def ensure_enterprise_schema(conn: sqlite3.Connection) -> None:
    sql = _ENT_SCHEMA_PATH.read_text(encoding="utf-8")
    conn.executescript(sql)
    conn.execute("PRAGMA foreign_keys = ON;")


def ensure_enterprise_seeded(db_path: str) -> None:
    ent_settings.ensure_dirs()
    ensure_sample_assets(force=False)
    conn = get_conn(db_path)
    try:
        ensure_enterprise_schema(conn)
        cnt = conn.execute("SELECT COUNT(*) FROM organizations WHERE org_id = ?", (ent_settings.org_id,)).fetchone()[0]
        if cnt == 0:
            with transaction(conn):
                _insert_enterprise_seed(conn)
    finally:
        conn.close()


def reset_enterprise_demo(conn: sqlite3.Connection) -> None:
    """Wipe & re-seed Enterprise tables inside caller's connection (preserves scam_blacklist)."""
    ensure_sample_assets(force=False)
    ensure_enterprise_schema(conn)
    with transaction(conn):
        for tbl in (
            "ledger_entries",
            "audit_logs",
            "payment_requests",
            "payment_batches",
            "documents",
            "expense_policies",
            "purchase_orders",
            "vendor_aliases",
            "vendors",
            "employees",
            "departments",
            "organizations",
        ):
            conn.execute(f"DELETE FROM {tbl}")
        _insert_enterprise_seed(conn)
