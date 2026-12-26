"""Idempotency, CFO PIN/eKYC enforcement & SHA-256 audit tamper-detection tests."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.db.connection import get_conn, transaction
from app.enterprise.config import ent_settings
from app.wallet.api import create_app


@pytest.fixture()
def env(tmp_path):
    db_file = str(tmp_path / "ent_idem.db")
    app = create_app(db_path=db_file, seed_if_empty=True, enable_gatekeeper=False)
    with TestClient(app) as tc:
        yield tc, db_file


def test_intake_and_cfo_sign_idempotency_and_tamper_detection(env):
    client, db_file = env
    xml_data = (ent_settings.samples_dir / "kb2_saomai_invoice.xml").read_bytes()

    u1 = client.post("/api/intake/upload-batch", files=[("files", ("saomai.xml", xml_data, "application/xml"))], data={"intent_id": "ent-idem-1", "dept_id": "dept_sales"}).json()
    u2 = client.post("/api/intake/upload-batch", files=[("files", ("saomai.xml", xml_data, "application/xml"))], data={"intent_id": "ent-idem-1", "dept_id": "dept_sales"}).json()
    assert u2["items"][0]["idempotent_replay"] is True
    assert u2["items"][0]["req_id"] == u1["items"][0]["req_id"]

    batch_id = client.post("/api/demo/scenario/kb4").json()["focus_batch_id"]
    cash_before = client.get("/api/workspace/state?role=APPROVER").json()["organization"]["total_cash"]

    # Wrong PIN -> 403; Missing eKYC -> 400
    assert client.post(f"/api/batches/{batch_id}/sign", json={"pin": "000000", "ekyc_confirmed": True, "sign_intent_id": "s1"}).status_code == 403
    assert client.post(f"/api/batches/{batch_id}/sign", json={"pin": "123456", "ekyc_confirmed": False, "sign_intent_id": "s2"}).status_code == 400

    # Valid sign -> 200
    ok = client.post(f"/api/batches/{batch_id}/sign", json={"pin": "123456", "ekyc_confirmed": True, "sign_intent_id": "s-ok"})
    assert ok.status_code == 200 and ok.json()["ca_signature_ref"].startswith("VNPT-CA-SBX-")
    cash_after = client.get("/api/workspace/state?role=APPROVER").json()["organization"]["total_cash"]
    assert cash_after == cash_before - ok.json()["total_amount"]

    # Replay must not double debit
    assert client.post(f"/api/batches/{batch_id}/sign", json={"pin": "123456", "ekyc_confirmed": True, "sign_intent_id": "s-ok"}).json()["idempotent_replay"] is True
    assert client.post(f"/api/batches/{batch_id}/sign", json={"pin": "123456", "ekyc_confirmed": True, "sign_intent_id": "s-new"}).json()["idempotent_replay"] is True
    assert client.get("/api/workspace/state?role=APPROVER").json()["organization"]["total_cash"] == cash_after

    # Tamper detection on SHA-256 audit chain
    assert client.get("/api/audit/logs?verify=true").json()["verification"]["chain_valid"] is True
    conn = get_conn(db_file)
    try:
        target = conn.execute("SELECT log_id FROM audit_logs ORDER BY log_id ASC LIMIT 1").fetchone()["log_id"]
        with transaction(conn):
            conn.execute("UPDATE audit_logs SET diff_json = '{\"tampered\":1}' WHERE log_id = ?", (target,))
    finally:
        conn.close()
    bad = client.get("/api/audit/logs?verify=true").json()["verification"]
    assert bad["chain_valid"] is False and bad["broken_log_id"] == target
