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
        (org_id, "Công ty TNHH Công nghệ Việt Nam Demo", "0108999888", 5_000_000_000),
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
            ("emp_req", org_id, "dept_sales", "Nguyễn Minh Anh", "minhanh@vietnamtech.demo", "REQUESTER", 1, 0, pin_hash),
            ("emp_chk", org_id, "dept_sales", "Trần Quốc Bảo", "quocbao@vietnamtech.demo", "CHECKER", 2, 0, pin_hash),
            ("emp_cfo", org_id, "dept_sales", "Lê Hoàng Nam", "hoangnam@vietnamtech.demo", "APPROVER", 3, 0, pin_hash),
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
    append_audit_log(conn, org_id, "system", "SYSTEM", "DEMO_SEED", "ORGANIZATION", org_id, {"message": "Khởi tạo dữ liệu doanh nghiệp mẫu"})
    append_audit_log(conn, org_id, "emp_cfo", "APPROVER", "BATCH_SIGN", "PAYMENT_BATCH", "BAT-INIT-01", {"total_amount": 12_000_000, "ca_signature_ref": "VNPT-CA-SBX-20261223-INIT0001"})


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
