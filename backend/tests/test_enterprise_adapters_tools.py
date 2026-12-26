"""Unit tests for the upgraded hybrid VNPT adapters and 9 Zero-PII tools."""
from __future__ import annotations

import pytest

from app.db.connection import get_conn, init_db, transaction
from app.enterprise.adapters import (
    EnterpriseGatekeeperStub,
    GatekeeperFeatures,
    VNPTLLMAdapterStub,
    VNPTSmartReaderAdapterStub,
    VNPTSmartVoiceAdapterStub,
)
from app.enterprise.seed import ensure_enterprise_seeded
from app.enterprise.tools import ZERO_PII_TOOL_REGISTRY


def test_hybrid_adapters_graceful_fallback():
    llm = VNPTLLMAdapterStub()
    res = llm.plan_or_answer("Ngân sách phòng <EMP_1>?", {"role": "APPROVER"})
    assert res["status"] in {"live_vnpt_llm", "fallback_gemini", "fallback_deterministic"}

    sr = VNPTSmartReaderAdapterStub()
    ext = sr.extract_document(b"fake-bytes", "unknown.png", "deadbeef")
    assert ext.extraction_status in {"EXTRACTED", "PENDING_AI_OCR"}

    sv = VNPTSmartVoiceAdapterStub()
    tr = sv.transcribe(b"", "voice.wav", "audio/wav")
    assert tr["status"] == "fallback_web_speech"


def test_gatekeeper_22_feature_fallback_scoring():
    gk = EnterpriseGatekeeperStub()
    clean = gk.predict("hợp lệ khớp po", GatekeeperFeatures())
    assert clean.decision in {"GREEN_FAST_TRACK", "AMBER_CLARIFY", "AMBER_ENHANCED_VERIFY", "RED_RISK_XRAY"}
    if clean.status == "fallback_deterministic":
        assert clean.decision == "GREEN_FAST_TRACK"

    spoof = gk.predict("đổi stk", GatekeeperFeatures(is_vendor_bank_changed=1.0))
    if spoof.status == "fallback_deterministic":
        assert spoof.decision == "RED_RISK_XRAY"
        assert spoof.risk_score >= 0.9


def test_nine_zero_pii_tools_registry_and_privilege_separation(tmp_path):
    assert len(ZERO_PII_TOOL_REGISTRY) == 9
    expected = {
        "lookup_vendor",
        "lookup_purchase_order",
        "get_department_budget",
        "get_expense_policy",
        "check_duplicate_and_scam",
        "parse_document",
        "create_draft_request",
        "query_ledger_summary",
        "propose_vendor_alias",
    }
    assert set(ZERO_PII_TOOL_REGISTRY.keys()) == expected

    db_file = str(tmp_path / "tools_test.db")
    init_db(db_file)
    ensure_enterprise_seeded(db_file)
    conn = get_conn(db_file)
    try:
        vendors = ZERO_PII_TOOL_REGISTRY["lookup_vendor"](conn, "Sao Mai")
        assert len(vendors) >= 1
        assert "*" in vendors[0]["masked_acct"]

        po = ZERO_PII_TOOL_REGISTRY["lookup_purchase_order"](conn, "PO-2026-101")
        assert po is not None and po["po_amount"] == 36_000_000

        depts = ZERO_PII_TOOL_REGISTRY["get_department_budget"](conn)
        assert len(depts) >= 3

        pol = ZERO_PII_TOOL_REGISTRY["get_expense_policy"](conn, "HOTEL")
        assert pol is not None and pol["max_per_item"] == 1_200_000

        # Privilege separation: OCR cannot propose alias / mutate vendor
        with transaction(conn):
            blocked_alias = ZERO_PII_TOOL_REGISTRY["propose_vendor_alias"](
                conn,
                vendor_id=vendors[0]["vendor_id"],
                alias="sao mai fake",
                source_type="OCR_IMAGE",
            )
            assert blocked_alias["status"] == "REJECTED"
            assert blocked_alias["rule"] == "NO_OCR_VENDOR_MUTATION"

            blocked_draft = ZERO_PII_TOOL_REGISTRY["create_draft_request"](
                conn,
                intent_id="int-test-block",
                req_type="VENDOR_AP",
                vendor_ref="v1",
                amount=1_000_000,
                category="OFFICE",
                note="test",
                source_type="OCR_IMAGE",
                suggested_alias="evil alias",
            )
            assert blocked_draft["status"] == "BLOCKED_POLICY"
    finally:
        conn.close()

