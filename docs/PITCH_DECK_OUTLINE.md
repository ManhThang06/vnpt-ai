# Đề cương Slide Pitch Deck — SafePay Enterprise v1.0 (Track 1: *The Dreamer*)

**Mục tiêu:** 10–12 slide cô đọng, nhấn mạnh **giá trị kinh doanh, UX khác biệt, tích hợp hệ sinh thái VNPT & chủ quyền dữ liệu**.

1. **Slide 1 — Cover:** SafePay Enterprise — *Trợ lý Tài chính, Quản trị Chi tiêu & Phòng thủ Giao dịch Chủ quyền cho Doanh nghiệp*. Logo nhóm, Track 1 *The Dreamer*.
2. **Slide 2 — Nỗi đau thực tế (BFSI / SOE / Mid-Large):**
   - Xử lý hóa đơn & hoàn ứng thủ công (15–20 phút/chứng từ).
   - Approval fatigue do duyệt lẻ tẻ cả khoản khớp 100% lẫn khoản bất thường.
   - Thất thoát từ BEC, đổi ngầm STK NCC, trùng/chẻ hóa đơn & Prompt Injection.
   - Rào cản NĐ 13/2023/NĐ-CP & TT 50/2024/TT-NHNN khi đẩy dữ liệu ra LLM nước ngoài.
3. **Slide 3 — Giải pháp: SafePay Enterprise (3 trụ cột):**
   - *Role-Adaptive Workspace + Adaptive Friction* (Làn Xanh duyệt lô, Làn Vàng làm rõ, Làn Đỏ Risk X-Ray).
   - *Sovereign Hybrid VNPT Ecosystem* (Adapter + Auto-Fallback).
   - *Privacy-by-Design + Gatekeeper ONNX (<10M tham số, <10 ms CPU)*.
4. **Slide 4 — Demo trực quan (Ảnh chụp sản phẩm):** 3 vai trò (`Nhân viên → Kế toán → CFO`), **Document X-Ray** khoanh vùng Bounding-Box, **Live Privacy Inspector (0% PII)**, **CFO Batch Sign**.
5. **Slide 5 — So sánh cạnh tranh:** Bảng đối chiếu ERP truyền thống (MISA/Bravo) vs SaaS ngoại (Ramp/Brex) vs Generic LLM Wrapper vs **SafePay Enterprise (VNPT)**.
6. **Slide 6 — Tích hợp sâu hệ sinh thái VNPT (Minh bạch Live vs Sandbox):**
   - Adapter live/fallback: **VNPT LLM, SmartReader OCR, SmartVoice STT, VNPT Cloud**.
   - Sandbox chuẩn giao thức: **VNPT Invoice XML, VNPT-CA, VNPT eKYC**.
7. **Slide 7 — Kiến trúc Chủ quyền 3 Vùng Tin cậy:** Zone A (Client Raw Draft Rendering) → Zone B (Sovereign Core: Privacy Proxy + 6-Tier Hard Guardrails + Gatekeeper ONNX + Audit SHA-256) → Zone C (Zero-PII LLM & VNPT Adapters).
8. **Slide 8 — Phòng thủ Gian lận & Kết quả Kiểm thử:**
   - So sánh `Rule-only` vs `Gatekeeper v1 ONNX` (từ baseline 272 ca zero-leakage: `95.22%` Acc, `0%` ASR, `1.67%` FPR).
   - Kết quả chạy **140 ca Enterprise Red-Team** (xem `qa/enterprise/ENTERPRISE_EVAL_REPORT.md`, ghi rõ dữ liệu tổng hợp).
9. **Slide 9 — Mô hình Kinh doanh & GTM (Dual-Engine B2B & B2B2B):**
   - B2B SaaS (`Starter / Growth / Business`) trên VNPT Cloud.
   - B2B2B Co-Sell Bundle đi kèm **VNPT Invoice / VNPT-CA / VNPT OneBusiness**.
   - Sovereign On-Premise License cho SOE & BFSI.
10. **Slide 10 — ROI mục tiêu & Lộ trình Pilot (Giả thuyết kiểm chứng):** Rút ngắn thời gian lập hồ sơ 70–85%, giảm tải 60–75% thao tác soi thủ công, tiết kiệm >80% chi phí suy luận so với gọi LLM lớn.
11. **Slide 11 — Lộ trình phát triển:** Sprint 1 (MVP Web + Adapter Hybrid + v1) → Sprint 2 (Gatekeeper v2 22 features + Red-Team mở rộng) → Phase 2 (Open Banking/NAPAS, SAP/Oracle/MISA AMIS webhook, Private VPC/HSM).
12. **Slide 12 — Call to Action & Link Demo Live:** QR code mở app có sẵn 5 kịch bản `KB1–KB5` + nút `Reset <1s`.

