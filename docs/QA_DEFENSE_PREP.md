# Bộ Câu hỏi Phản biện Q&A — SafePay Enterprise (Track 1)

## 1. Chi phí & Mô hình giá B2B2B cùng VNPT là gì?
- **B2B SaaS (Cloud):** Thuê bao theo bậc chứng từ/tháng (`Starter / Growth / Business`) trên **VNPT Cloud** + add-on lưu trữ kiểm toán.
- **B2B2B Co-Sell Bundle:** Chia sẻ doanh thu (*Revenue Share*) dạng mô-đun cộng thêm vào **VNPT Invoice / VNPT-CA / VNPT OneBusiness** — tận dụng tệp khách hàng doanh nghiệp sẵn có của VNPT để giảm mạnh chi phí CAC.
- **Sovereign Enterprise / On-Premise:** License năm + phí tích hợp ERP & Private VPC cho SOE / BFSI.
- **Lợi thế chi phí AI:** Chạy phân loại rủi ro nội bộ bằng **Gatekeeper ONNX (<10M tham số)** trên CPU thường giúp tiết kiệm **>80%** chi phí suy luận so với gọi LLM lớn cho mọi giao dịch.

## 2. Giải pháp tuân thủ pháp lý Việt Nam (NĐ 13/2023 & TT 50/2024) như thế nào?
- **Nghị định 13/2023/NĐ-CP (Bảo vệ dữ liệu cá nhân):** Enterprise Privacy Proxy che toàn bộ STK, MST, CCCD, SĐT, tên NCC, hợp đồng, nhân sự thành token `<ACCT_k>`, `<TAX_ID_k>`, `<VENDOR_k>`, `<CONTRACT_k>`, `<EMP_k>` lưu tạm trong RAM (`TTL 5 phút`) + cơ chế **fail-closed `assert_zero_pii_outbound`** đảm bảo **0% PII** rời khỏi Sovereign Core.
- **Thông tư 50/2024/TT-NHNN:** Mọi lệnh chi **≥ 10.000.000 đ/lần** hoặc tổng ngày **≥ 20.000.000 đ/ngày** tự động kích hoạt bắt buộc xác thực nâng cao **VNPT eKYC** (kết hợp ký số **VNPT-CA** ở bước CFO).

## 3. Hiện tại dữ liệu kiểm thử là dữ liệu tổng hợp — lộ trình sang dữ liệu thật khi pilot?
- Chúng tôi minh bạch tuyệt đối rằng dữ liệu v1 và bộ Enterprise Red-Team 140 ca là **dữ liệu tổng hợp** (0% PII thật).
- Khi pilot với doanh nghiệp:
  1. Giai đoạn **Shadow Mode (2–4 tuần):** Chạy song song quy trình cũ để đo FPR/Recall thực tế trên chứng từ ẩn danh hóa của khách hàng.
  2. Hiệu chỉnh ngưỡng (`calibration.json`) theo khẩu vị rủi ro từng phòng ban & retrain **Gatekeeper v2** trên Private VPC (dữ liệu không rời doanh nghiệp).
  3. Tích hợp live webhook hai chiều với **VNPT Invoice** và ERP nội bộ.

## 4. Điểm khác biệt cốt lõi so với ERP truyền thống (MISA, Bravo) và SaaS ngoại (Ramp, Brex)?
- **So với ERP truyền thống:** Tự động hóa đa phương thức (ảnh/PDF/XML + giọng nói Việt), giảm ma sát bằng **Làn Xanh duyệt lô + Document X-Ray tương tác** và có lá chắn chống BEC/Prompt Injection thời gian thực.
- **So với SaaS ngoại (Ramp/Brex):** Gốc bản địa Việt Nam (hóa đơn GTGT XML, định dạng tiền tệ VN, **VNPT-CA / eKYC**, xuất bút toán MISA) và đáp ứng **chủ quyền dữ liệu nội bộ** (On-Premise / VNPT Cloud) thay vì đẩy dữ liệu lên cloud nước ngoài.
- **So với Generic LLM Wrapper:** Tách biệt đặc quyền (**9 Zero-PII tools** không có quyền chi tiền/sửa STK), **Raw Draft Rendering** (thẻ ký duyệt đọc trực tiếp DB), **6 tầng Hard Guardrails** và **Audit Trail SHA-256**.

## 5. Nếu API VNPT hoặc mạng chập chờn khi đang demo/vận hành thì sao?
- Kiến trúc **Adapter + Circuit Breaker** (timeout chặt 8–10s) tự động chuyển mạch dự phòng:
  - `VNPT LLM → Gemini → Local Deterministic Ledger Q&A`
  - `VNPT SmartReader → RapidOCR cục bộ → Manual Review`
  - `VNPT SmartVoice → Web Speech API (vi-VN)`
- Riêng lõi bảo mật (6 tầng Hard Guardrails + Privacy Proxy + Gatekeeper ONNX + Audit SHA-256) chạy **100% cục bộ**, không phụ thuộc API ngoài.

