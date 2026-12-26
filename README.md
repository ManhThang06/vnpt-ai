# SafePay Enterprise v1.0

**Nền tảng Trợ lý Tài chính, Quản trị Chi tiêu & Phòng thủ Giao dịch Chủ quyền cho Doanh nghiệp** — *VNPT AI Hackathon (Track 1: The Dreamer)* theo [SPEC_VNPT_HACKATHON.md](SPEC_VNPT_HACKATHON.md).

> **Trạng thái phạm vi:** Toàn bộ phần **Web** (DB, API, Zero-PII Privacy Proxy, 6 tầng Hard Guardrails, Protocol Sandboxes `VNPT Invoice XML / VNPT-CA / VNPT eKYC`, Frontend Next.js 16.4.6 + Tailwind CSS 4.3.3 theo nhận diện VNPT, 5 kịch bản demo 1 chạm, test tự động) đã hoàn tất.  
> Toàn bộ phần **AI/ML kế thừa** (`ml/gatekeeper/`, `backend/app/orchestrator/`, `qa/`) được **giữ nguyên 100%** để TV1 tiếp tục tích hợp `VNPT LLM`, `SmartReader`, `SmartVoice`, `Gatekeeper ONNX` — xem [backend/app/enterprise/README_AI_INTEGRATION.md](backend/app/enterprise/README_AI_INTEGRATION.md).

## 1. Chạy nhanh cục bộ (Local Dev)

Có thể dùng `start.bat` hoặc chạy 2 terminal:

```bash
# Terminal 1 — Backend FastAPI (kế thừa app.wallet.api:app)
cd backend
pip install -r requirements.txt   # bản web nhẹ không cần cài torch/onnxruntime ngay
uvicorn app.wallet.api:app --reload --port 8000

# Terminal 2 — Frontend Next.js 16.4.6 (Turbopack)
cd frontend
npm install
npm run dev
```

Mở `http://localhost:3000`. Next.js proxy `/api/*` và `/health` sang `http://127.0.0.1:8000`.

## 2. Chạy bằng Docker Compose

```bash
docker compose up --build
```

## 2.1. Deploy Cloud (Railway + Vercel)

Backend FastAPI kèm `onnxruntime` + `rapidocr` vượt giới hạn 250 MB serverless của Vercel nên khuyến nghị deploy tách đôi:
- **Backend (Railway — `railway.toml` / `Dockerfile.backend`):** Gắn Persistent Volume tại `/data` (lưu `SAFEPAY_DB_PATH=/data/safepay.sqlite` và `/data/uploads`), cấu hình `SAFEPAY_CORS_ORIGINS=https://<ten-mien-vercel>`.
- **Frontend (Vercel — root `frontend/`):** Đặt biến build `BACKEND_INTERNAL_URL=https://<ten-mien-railway>` (Next.js rewrite proxy toàn bộ `/api/*` và `/health`).
- **Entrypoint ASGI chuẩn:** `backend/main.py` (`uvicorn main:app`).

## 3. Kiểm thử tự động

```bash
# Backend (legacy + enterprise)
cd backend
pytest tests/test_schema_constraints.py tests/test_openapi_contract.py tests/test_wallet_guardrails.py tests/test_enterprise_privacy_guardrails.py tests/test_enterprise_api_scenarios.py tests/test_enterprise_idempotency_audit.py -v

# Frontend production build
cd frontend && npm run build
```

## 4. Thông tin Demo mặc định
- **Doanh nghiệp mẫu:** Công ty TNHH Công nghệ Việt Nam Demo (`MST: 0108999888`, quỹ `5.000.000.000 đ`)
- **3 Vai trò (1-Click Persona Switcher trên Topbar):** `Nhân viên` (Nguyễn Minh Anh) ↔ `Kế toán` (Trần Quốc Bảo) ↔ `CFO` (Lê Hoàng Nam)
- **Mã PIN CFO demo:** `123456` (băm Argon2)
- **5 Kịch bản Demo 1 chạm:** nhấn nút **Kịch bản Demo** (`KB1..KB5`).
- **Khôi phục cả ví cũ & dữ liệu doanh nghiệp:** nút **Reset** (`~65 ms`).

Chi tiết ma trận kế thừa, danh sách file thay đổi/thêm mới, ngôn ngữ thiết kế VNPT và hướng dẫn bàn giao TV1 nằm tại [TONG_HOP.md](TONG_HOP.md).
