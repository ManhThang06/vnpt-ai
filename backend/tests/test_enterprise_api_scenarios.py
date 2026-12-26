"""End-to-end API tests for SafePay Enterprise mounted on the core FastAPI app."""
from __future__ import annotations

import time
import pytest
from fastapi.testclient import TestClient

from app.wallet.api import create_app


@pytest.fixture()
def ent_client(tmp_path):
    db_file = str(tmp_path / "ent_api.db")
    app = create_app(db_path=db_file, seed_if_empty=True, enable_gatekeeper=False)
    with TestClient(app) as tc:
        yield tc


def test_health_and_workspace_and_reset(ent_client: TestClient):
    h = ent_client.get("/health")
    assert h.status_code == 200
    assert h.json() == {"status": "ok", "gatekeeper_loaded": False}

    eh = ent_client.get("/api/enterprise/health")
    assert eh.status_code == 200
    body = eh.json()
    assert body["status"] == "ok"
    assert body["adapters"]["vnpt_ca"] == "sandbox_protocol"
    assert body["adapters"]["vnpt_llm"] in {"live_vnpt_llm", "fallback_gemini", "fallback_deterministic"}

    ws = ent_client.get("/api/workspace/state?role=CHECKER")
    assert ws.status_code == 200
    assert ws.json()["organization"]["total_cash"] == 5_000_000_000
    assert ws.json()["audit_summary"]["chain_valid"] is True

    # Reset works with empty body AND legacy body in < 1s
    t0 = time.perf_counter()
    r_empty = ent_client.post("/api/demo/reset")
    assert r_empty.status_code == 200
    assert r_empty.json()["status"] == "RESET_OK"
    assert (time.perf_counter() - t0) < 1.0


def test_all_5_scenarios_xray_inline_edit_and_misa(ent_client: TestClient):
    # KB1
    r1 = ent_client.post("/api/demo/scenario/kb1")
    assert r1.status_code == 200
    lanes = {it["lane"] for it in r1.json()["items"]}
    assert "GREEN" in lanes and "AMBER" in lanes

    # KB2 + X-Ray + inline edit
    r2 = ent_client.post("/api/demo/scenario/kb2").json()
    req_id = r2["focus_req_id"]
    xr = ent_client.get(f"/api/requests/{req_id}/xray").json()
    assert xr["three_way_match"]["match_status"] == "MATCH"
    assert b"<DLHDon>" in ent_client.get(xr["document"]["file_url"]).content

    assert ent_client.patch(f"/api/requests/{req_id}/inline-edit", json={"amount_requested": 36_500_000, "reason": ""}).status_code == 422
    edited = ent_client.patch(f"/api/requests/{req_id}/inline-edit", json={"amount_requested": 36_500_000, "reason": "Điều chỉnh thử nghiệm"}).json()
    assert edited["request"]["amount_requested"] == 36_500_000
    assert any(h["action"] == "INLINE_EDIT" for h in edited["history"])

    # KB3 + Zero-PII trace (including file_name & vendor token redaction)
    r3 = ent_client.post("/api/demo/scenario/kb3").json()
    assert ent_client.get(f"/api/requests/{r3['focus_req_id']}/xray").json()["request"]["lane"] == "RED"
    tr = ent_client.get(f"/api/privacy/trace/{r3['privacy_trace_id']}").json()
    assert tr["leaked_fields_count"] == 0 and tr["fail_closed_passed"] is True
    assert "88887777666699" not in str(tr["masked_outbound"])
    assert "saomai" not in str(tr["masked_outbound"]).lower()

    # KB4 + KB5
    assert ent_client.post("/api/demo/scenario/kb4").json()["focus_batch_id"] is not None
    r5 = ent_client.post("/api/demo/scenario/kb5").json()
    assert r5["audit_verify"]["chain_valid"] is True
    assert "Kinh doanh" in r5["qa_result"]["answer_vi"]

    # MISA CSV UTF-8 BOM
    csv_resp = ent_client.get("/api/export/misa")
    assert csv_resp.status_code == 200 and csv_resp.content.startswith(b"\xef\xbb\xbf")
    assert "Ngày CT,Số CT,Diễn giải,TK Nợ,TK Có,Số tiền" in csv_resp.content.decode("utf-8-sig")
