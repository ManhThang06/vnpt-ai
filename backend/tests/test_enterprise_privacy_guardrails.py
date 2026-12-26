"""Enterprise Privacy Proxy, VNPT Invoice XML Parser & 6-Tier Guardrails tests."""
from __future__ import annotations

import sqlite3
import pytest

from app.db.connection import get_conn, init_db
from app.db.seed import DEMO_USER_ID, seed_demo
from app.enterprise.adapters import vnpt_invoice_xml_parser
from app.enterprise.config import ent_settings
from app.enterprise.guardrails import evaluate_enterprise_guardrails
from app.enterprise.sample_assets import ensure_sample_assets
from app.enterprise.seed import ensure_enterprise_seeded
from app.wallet.privacy_proxy import EnterprisePrivacyProxy, PrivacyLeakBlockedError


@pytest.fixture()
def ent_db(tmp_path):
    db_file = str(tmp_path / "ent_test.db")
    init_db(db_file)
    conn = get_conn(db_file)
    seed_demo(conn, DEMO_USER_ID)
    conn.close()
    ensure_enterprise_seeded(db_file)
    conn = get_conn(db_file)
    yield conn
    conn.close()


def test_enterprise_privacy_proxy_zero_pii_and_fail_closed():
    proxy = EnterprisePrivacyProxy(ttl_seconds=300)
    trace = proxy.create_trace(
        source_action="UNIT_TEST",
        raw_internal={
            "note": "Chuyển Công ty TNHH Sao Mai Logistics MST 0102345678 STK 19036888999011 SĐT 0912345678 CCCD 001095012345 HD-2026-09 bởi Nguyễn Minh Anh"
        },
        vendor_names=["Công ty TNHH Sao Mai Logistics"],
        employee_names=["Nguyễn Minh Anh"],
    )
    masked = trace["masked_outbound"]["note"]
    for raw_val in ("0102345678", "19036888999011", "0912345678", "001095012345", "Sao Mai Logistics", "Nguyễn Minh Anh"):
        assert raw_val not in masked
    for tok in ("<VENDOR_1>", "<EMP_1>", "<TAX_ID_1>", "<ACCT_1>", "<PHONE_1>", "<CCCD_1>", "<CONTRACT_1>"):
        assert tok in masked
    assert trace["leaked_fields_count"] == 0
    assert trace["fail_closed_passed"] is True

    with pytest.raises(PrivacyLeakBlockedError):
        proxy.assert_zero_pii_outbound("Leaky 0912345678", ["0912345678"])


def test_vnpt_xml_parser_and_xxe_block():
    ensure_sample_assets(force=False)
    xml_bytes = (ent_settings.samples_dir / "kb2_saomai_invoice.xml").read_bytes()
    parsed = vnpt_invoice_xml_parser.parse(xml_bytes, "kb2_saomai_invoice.xml")
    assert parsed.vendor_tax_id == "0102345678"
    assert parsed.total_amount == 36_000_000
    assert parsed.po_number == "PO-2026-101"
    assert parsed.bank_code == "TCB"
    assert len(parsed.bboxes) >= 5

    evil = b'<!DOCTYPE foo [<!ENTITY xxe SYSTEM "file:///etc/passwd">]><HDon><DLHDon>&xxe;</DLHDon></HDon>'
    with pytest.raises(ValueError):
        vnpt_invoice_xml_parser.parse(evil, "evil.xml")


def test_enterprise_guardrails_6_tiers_and_db_constraint(ent_db):
    # Tier 1: Blacklist hard veto
    r1 = evaluate_enterprise_guardrails(
        ent_db, org_id=ent_settings.org_id, dept_id="dept_sales", requester_id="emp_req",
        req_type="VENDOR_AP", category="OFFICE", source_type="XML_INVOICE",
        recipient_name="NCC Lạ", recipient_account="999988887777", bank_code="MB", amount_requested=5_000_000,
    )
    assert r1.lane == "RED" and r1.hard_veto is True and "TIER1_BLACKLIST" in r1.triggered_rules

    # Tier 2: Vendor bank change lock
    r2 = evaluate_enterprise_guardrails(
        ent_db, org_id=ent_settings.org_id, dept_id="dept_sales", requester_id="emp_req",
        req_type="VENDOR_AP", category="OFFICE", source_type="OCR_IMAGE",
        recipient_name="Công ty TNHH Sao Mai Logistics", vendor_tax_id="0102345678",
        recipient_account="88887777666699", bank_code="VPB", amount_requested=36_000_000, po_number="PO-2026-101",
    )
    assert r2.lane == "RED" and r2.bank_change_diff is not None and "TIER2_VENDOR_BANK_CHANGE_LOCK" in r2.triggered_rules

    # Tier 4: Policy overage split
    r4 = evaluate_enterprise_guardrails(
        ent_db, org_id=ent_settings.org_id, dept_id="dept_sales", requester_id="emp_req",
        req_type="EXPENSE_REIMB", category="HOTEL", source_type="OCR_IMAGE",
        recipient_name="Khách sạn Hòa Bình Đà Nẵng", vendor_tax_id="0401122334",
        recipient_account="0041009988776", bank_code="VCB", amount_requested=1_500_000,
    )
    assert r4.lane == "AMBER" and r4.amount_eligible == 1_200_000 and r4.policy_overage == 300_000

    # Tier 4 + 6: Green 3-Way Match & TT 50/2024 eKYC
    rg = evaluate_enterprise_guardrails(
        ent_db, org_id=ent_settings.org_id, dept_id="dept_sales", requester_id="emp_req",
        req_type="VENDOR_AP", category="OFFICE", source_type="XML_INVOICE",
        recipient_name="Công ty TNHH Sao Mai Logistics", vendor_tax_id="0102345678",
        recipient_account="19036888999011", bank_code="TCB", amount_requested=36_000_000, po_number="PO-2026-101",
    )
    assert rg.lane == "GREEN" and rg.ekyc_required is True

    # DB CHECK constraint NO_OCR_VENDOR_MUTATION
    with pytest.raises(sqlite3.IntegrityError):
        ent_db.execute(
            """
            INSERT INTO payment_requests (
                req_id, intent_id, org_id, dept_id, requester_id, req_type, category,
                recipient_name, recipient_account, bank_code, amount_requested, amount_eligible,
                source_type, suggested_alias, lane, decision, status
            ) VALUES ('REQ-BAD', 'int-bad', ?, 'dept_sales', 'emp_req', 'VENDOR_AP', 'OFFICE',
                'Fake', '1234567890', 'VCB', 100000, 100000, 'OCR_IMAGE', 'Evil', 'GREEN', 'GREEN_FAST_TRACK', 'SUBMITTED')
            """,
            (ent_settings.org_id,),
        )
