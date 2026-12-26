# Hướng dẫn Tích hợp AI/ML cho TV1

Toàn bộ mã AI/ML lõi được **giữ nguyên 100% không xoá/sửa**:
- `ml/gatekeeper/` (v1 ONNX INT8 `4.25M` params, `14` features, `spm_bpe_16000`)
- `backend/app/orchestrator/` (`graph.py`, `llm_client.py`, `ocr.py`, `gatekeeper_hook.py`, `tools.py`, `demo_cache.py`, `privacy_guard.py`)
- `qa/` (bộ kiểm thử Red-Team `test_redteam.jsonl` gốc)

## Điểm cắm nối vào SafePay Enterprise (`backend/app/enterprise/adapters.py`)

| Stub Class / Function | Đích cần TV1 tích hợp | Biến môi trường |
| :--- | :--- | :--- |
| `VNPTLLMAdapterStub` | Kết nối VNPT LLM/GenAI Platform (fallback về `app/orchestrator/llm_client.py` Gemini → `demo_cache.py`) | `VNPT_LLM_ENABLED`, `VNPT_LLM_ENDPOINT`, `VNPT_LLM_API_KEY` |
| `VNPTSmartReaderAdapterStub` | Kết nối VNPT SmartReader OCR (fallback về `app/orchestrator/ocr.py` RapidOCR) trả thêm tọa độ BBox `%` | `VNPT_SMARTREADER_ENABLED`, `VNPT_SMARTREADER_ENDPOINT` |
| `VNPTSmartVoiceAdapterStub` | Kết nối VNPT SmartVoice STT (`POST /api/voice/transcribe`) | `VNPT_SMARTVOICE_ENABLED`, `VNPT_SMARTVOICE_ENDPOINT` |
| `EnterpriseGatekeeperStub` | Nối `ml/gatekeeper/inference.py` (v1 14 features ở Sprint 1 → v2 Enterprise 22 features trong `GatekeeperFeatures` ở Sprint 2) | `SAFEPAY_GATEKEEPER_ENABLED`, `GATEKEEPER_ONNX_PATH` |
| `tool_lookup_vendor`, `tool_get_department_budget`, `tool_query_ledger_summary` | Đăng ký vào `app/orchestrator/tools.py` + LangGraph | Không có quyền chi tiền/sửa STK NCC |

## Khởi chạy có/không có gói AI
`backend/app/wallet/api.py` đã bọc import `app.orchestrator.*` trong `try ... except ImportError`:
- Máy chỉ chạy Web (chưa cài `langgraph`/`onnxruntime`/`rapidocr`/`sentencepiece`) → **tự chạy chế độ Web + 6 tầng Hard Guardrails + Protocol Sandboxes**.
- Khi TV1 cài đủ `pip install -r backend/requirements.txt` → **tự động nạp lại toàn bộ `SafePayOrchestrator`, `RapidOCR` và `OnnxGatekeeperHook`**.
