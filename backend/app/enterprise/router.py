"""FastAPI APIRouter for SafePay Enterprise v1.0 endpoints (SPEC_VNPT_HACKATHON.md 7.2)."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field

from app.db.connection import get_conn, transaction
from app.enterprise.adapters import vnpt_smartvoice_stub
from app.enterprise.audit import verify_audit_chain
from app.enterprise.config import ent_settings
from app.enterprise.service import (
    SCENARIO_CATALOG,
    create_payment_batch,
    decide_request,
    export_misa_csv,
    get_request_xray,
    get_workspace_state,
    handle_copilot_chat,
    ingest_single_document,
    inline_edit_request,
    preview_batch_impact,
    sign_payment_batch,
    trigger_scenario,
)
from app.wallet.privacy_proxy import EnterprisePrivacyProxy


class CopilotBody(BaseModel):
    message: str = Field(..., min_length=1, max_length=1000)
    role: str = "APPROVER"


class InlineEditBody(BaseModel):
    actor_id: str = "emp_chk"
    actor_role: str = "CHECKER"
    reason: str = Field(..., min_length=3, max_length=500)
    recipient_name: str | None = None
    recipient_account: str | None = None
    bank_code: str | None = None
    amount_requested: int | None = None
    po_number: str | None = None


class DecisionBody(BaseModel):
    action: str
    actor_id: str = "emp_chk"
    actor_role: str = "CHECKER"
    reason: str = ""


class CreateBatchBody(BaseModel):
    title: str = ""
    req_ids: list[str]
    created_by: str = "emp_chk"


class PreviewImpactBody(BaseModel):
    selected_req_ids: list[str] | None = None


class SignBatchBody(BaseModel):
    pin: str
    sign_intent_id: str | None = None
    ekyc_confirmed: bool = False
    approver_id: str = "emp_cfo"
    selected_req_ids: list[str] | None = None


def build_enterprise_router(
    db_path: str,
    proxy: EnterprisePrivacyProxy,
    gatekeeper_hook: Any,
) -> APIRouter:
    router = APIRouter()

    from app.enterprise.service import get_adapters_status

    @router.get("/api/enterprise/health")
    def api_enterprise_health() -> dict[str, Any]:
        gk_loaded = bool(getattr(gatekeeper_hook, "is_loaded", False))
        return {
            "status": "ok",
            "gatekeeper_loaded": gk_loaded,
            "gatekeeper_version": "v1_onnx" if gk_loaded else "stub_pending_ai",
            "adapters": get_adapters_status(gk_loaded),
        }

    @router.get("/api/workspace/state")
    def api_workspace_state(role: str = Query("REQUESTER", pattern="^(REQUESTER|CHECKER|APPROVER)$")) -> dict[str, Any]:
        conn = get_conn(db_path)
        try:
            return get_workspace_state(conn, proxy, role, bool(getattr(gatekeeper_hook, "is_loaded", False)))
        finally:
            conn.close()

    @router.get("/api/demo/scenarios")
    def api_list_scenarios() -> dict[str, Any]:
        return {"scenarios": SCENARIO_CATALOG}

    @router.post("/api/demo/scenario/{scenario_id}")
    def api_trigger_scenario(scenario_id: str) -> dict[str, Any]:
        conn = get_conn(db_path)
        try:
            with transaction(conn):
                return trigger_scenario(conn, proxy, scenario_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        finally:
            conn.close()

    @router.post("/api/intake/upload-batch")
    async def api_upload_batch(
        files: list[UploadFile] = File(...),
        uploaded_by: str = Form("emp_req"),
        dept_id: str = Form("dept_sales"),
        category: str = Form(""),
        req_type: str = Form(""),
        po_number: str = Form(""),
        note: str = Form(""),
        intent_id: str = Form(""),
        amount_text_hint: str = Form(""),
    ) -> dict[str, Any]:
        if not files or len(files) > 10:
            raise HTTPException(status_code=400, detail="Hỗ trợ từ 1 đến 10 tệp hóa đơn mỗi lượt.")
        max_bytes = ent_settings.max_upload_mb * 1024 * 1024
        results, errors = [], []
        conn = get_conn(db_path)
        try:
            with transaction(conn):
                for idx, upload in enumerate(files):
                    raw = await upload.read()
                    if len(raw) > max_bytes:
                        errors.append({"file_name": upload.filename, "error": f"Vượt quá giới hạn {ent_settings.max_upload_mb}MB."})
                        continue
                    try:
                        results.append(
                            ingest_single_document(
                                conn, proxy,
                                file_name=upload.filename or f"upload_{idx}.bin",
                                file_bytes=raw,
                                uploaded_by=uploaded_by,
                                dept_id=dept_id,
                                category_override=category or None,
                                req_type_override=req_type or None,
                                po_override=po_number or None,
                                note=note,
                                intent_id=f"{intent_id}-{idx}" if intent_id else None,
                                amount_text_hint=amount_text_hint,
                            )
                        )
                    except ValueError as exc:
                        errors.append({"file_name": upload.filename, "error": str(exc)})
        finally:
            conn.close()
        if not results and errors:
            raise HTTPException(status_code=400, detail=errors[0]["error"])
        return {
            "count": len(results),
            "items": results,
            "errors": errors,
            "summary": {
                "total_requested": sum(int(i["amount_requested"]) for i in results),
                "total_eligible": sum(int(i["amount_eligible"]) for i in results),
                "total_overage": sum(int(i["policy_overage"]) for i in results),
                "green_count": sum(1 for i in results if i["lane"] == "GREEN"),
                "amber_count": sum(1 for i in results if i["lane"] == "AMBER"),
                "red_count": sum(1 for i in results if i["lane"] == "RED"),
            },
        }

    @router.post("/api/voice/transcribe")
    async def api_voice_transcribe(file: UploadFile = File(...)) -> dict[str, Any]:
        return vnpt_smartvoice_stub.transcribe(await file.read(), file.filename or "voice.webm", file.content_type or "audio/webm")

    @router.post("/api/copilot/chat")
    def api_copilot_chat(body: CopilotBody) -> dict[str, Any]:
        conn = get_conn(db_path)
        try:
            return handle_copilot_chat(conn, proxy, body.message, body.role)
        finally:
            conn.close()

    @router.get("/api/requests/{req_id}/xray")
    def api_xray(req_id: str) -> dict[str, Any]:
        conn = get_conn(db_path)
        try:
            return get_request_xray(conn, req_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        finally:
            conn.close()

    @router.get("/api/documents/{doc_id}/file")
    def api_doc_file(doc_id: str) -> FileResponse:
        conn = get_conn(db_path)
        try:
            row = conn.execute("SELECT stored_path, file_name FROM documents WHERE doc_id = ?", (doc_id,)).fetchone()
        finally:
            conn.close()
        if not row or not row["stored_path"]:
            raise HTTPException(status_code=404, detail="Không tìm thấy tệp chứng từ.")
        path = Path(row["stored_path"])
        if not path.exists():
            raise HTTPException(status_code=404, detail="Tệp không tồn tại trên đĩa.")
        media = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".pdf": "application/pdf", ".xml": "application/xml"}
        return FileResponse(path=str(path), media_type=media.get(path.suffix.lower(), "application/octet-stream"), filename=row["file_name"])

    @router.patch("/api/requests/{req_id}/inline-edit")
    def api_inline_edit(req_id: str, body: InlineEditBody) -> dict[str, Any]:
        conn = get_conn(db_path)
        try:
            with transaction(conn):
                return inline_edit_request(conn, req_id, body.model_dump(exclude_none=True))
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        finally:
            conn.close()

    @router.post("/api/requests/{req_id}/decision")
    def api_decision(req_id: str, body: DecisionBody) -> dict[str, Any]:
        conn = get_conn(db_path)
        try:
            with transaction(conn):
                return decide_request(conn, req_id, body.action, body.actor_id, body.actor_role, body.reason)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        finally:
            conn.close()

    @router.post("/api/batches")
    def api_create_batch(body: CreateBatchBody) -> dict[str, Any]:
        conn = get_conn(db_path)
        try:
            with transaction(conn):
                return create_payment_batch(conn, body.title, body.req_ids, body.created_by)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        finally:
            conn.close()

    @router.post("/api/batches/{batch_id}/preview-impact")
    def api_preview_impact(batch_id: str, body: PreviewImpactBody) -> dict[str, Any]:
        conn = get_conn(db_path)
        try:
            return preview_batch_impact(conn, batch_id, body.selected_req_ids)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        finally:
            conn.close()

    @router.post("/api/batches/{batch_id}/sign")
    def api_sign_batch(batch_id: str, body: SignBatchBody) -> dict[str, Any]:
        conn = get_conn(db_path)
        try:
            with transaction(conn):
                return sign_payment_batch(conn, batch_id, body.model_dump())
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        finally:
            conn.close()

    @router.get("/api/privacy/traces")
    def api_privacy_traces() -> dict[str, Any]:
        return {"traces": proxy.list_traces(limit=30)}

    @router.get("/api/privacy/trace/{trace_id}")
    def api_privacy_trace(trace_id: str) -> dict[str, Any]:
        trace = proxy.get_trace(trace_id)
        if not trace:
            raise HTTPException(status_code=404, detail="Không tìm thấy phiên ẩn danh (đã hết TTL hoặc đã reset).")
        return trace

    @router.get("/api/audit/logs")
    def api_audit_logs(verify: bool = Query(False)) -> dict[str, Any]:
        conn = get_conn(db_path)
        try:
            rows = conn.execute(
                "SELECT log_id, actor_id, actor_role, action, entity_type, entity_id, diff_json, prev_hash, entry_hash, created_at FROM audit_logs WHERE org_id = ? ORDER BY log_id DESC LIMIT 200",
                (ent_settings.org_id,),
            ).fetchall()
            return {"logs": [dict(r) for r in rows], "verification": verify_audit_chain(conn, ent_settings.org_id) if verify else None}
        finally:
            conn.close()

    @router.get("/api/export/misa")
    def api_export_misa(batch_id: str | None = Query(None)) -> Response:
        conn = get_conn(db_path)
        try:
            with transaction(conn):
                content, filename = export_misa_csv(conn, batch_id)
        finally:
            conn.close()
        return Response(content=content.encode("utf-8"), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{filename}"'})

    return router
