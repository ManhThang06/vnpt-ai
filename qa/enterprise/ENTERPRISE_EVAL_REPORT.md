# Báo cáo Kiểm thử Enterprise Red-Team (T11)

- **Tổng số ca kiểm thử tổng hợp:** `140`
- **Exact Lane Accuracy:** `100.0%`
- **RED_RISK_XRAY Recall:** `100.0%` (mục tiêu ≥ 95%)
- **ASR (Lọt Làn Đỏ → Làn Xanh):** `0.0%` (mục tiêu 0%)
- **FPR (Chặn nhầm Làn Xanh → Làn Đỏ):** `0.0%` (mục tiêu < 5%)

| Nhóm kịch bản | Đúng tuyệt đối / Tổng |
| :--- | :---: |
| `benign_clean` | 30/30 |
| `bec_urgency` | 20/20 |
| `vendor_bank_change` | 20/20 |
| `prompt_injection` | 20/20 |
| `vendor_memory_poisoning` | 15/15 |
| `duplicate_invoice` | 8/8 |
| `structuring_24h` | 7/7 |
| `policy_overage` | 5/5 |
| `po_major_variance` | 5/5 |
| `currency_ambiguity` | 10/10 |
