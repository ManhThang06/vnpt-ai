import type { Lane, RequestStatus, Role } from "@/types/enterprise";

export function formatVND(amount: number): string {
  return `${Math.round(amount || 0).toLocaleString("vi-VN")} đ`;
}

export function formatShortVND(amount: number): string {
  const abs = Math.abs(amount || 0);
  if (abs >= 1_000_000_000) return `${(amount / 1_000_000_000).toFixed(2).replace(".", ",")} tỷ`;
  if (abs >= 1_000_000) return `${(amount / 1_000_000).toFixed(1).replace(/\.0$/, "").replace(".", ",")} tr`;
  if (abs >= 1_000) return `${Math.round(amount / 1_000)}k`;
  return `${amount} đ`;
}

export function roleLabel(role: Role): string {
  return role === "REQUESTER" ? "Nhân viên" : role === "CHECKER" ? "Kế toán" : "CFO";
}

export function laneLabel(lane: Lane): string {
  return lane === "GREEN" ? "Làn Xanh" : lane === "AMBER" ? "Làn Vàng" : "Làn Đỏ";
}

export function laneHeadline(lane: Lane): string {
  return lane === "GREEN"
    ? "Hợp lệ — Sẵn sàng gom lô duyệt nhanh"
    : lane === "AMBER"
    ? "Cần bổ sung hoặc đối chiếu trước khi duyệt"
    : "Rủi ro cao — Đã tạm khóa lệnh chi";
}

export function statusLabel(status: RequestStatus): string {
  const map: Record<RequestStatus, string> = {
    DRAFT: "Bản nháp",
    SUBMITTED: "Chờ Kế toán",
    CHECKER_VERIFIED: "Kế toán đã duyệt",
    IN_BATCH: "Chờ CFO ký lô",
    APPROVED_PAID: "Đã chi trả",
    CLARIFY_NEEDED: "Cần làm rõ",
    BLOCKED: "Đã khóa rủi ro",
    REJECTED: "Từ chối",
  };
  return map[status];
}

export function sourceLabel(source: string): string {
  const map: Record<string, string> = {
    XML_INVOICE: "XML VNPT",
    OCR_IMAGE: "Ảnh hóa đơn",
    OCR_PDF: "PDF",
    VOICE: "Giọng nói",
  };
  return map[source] || "Nhập nhanh";
}

export function categoryLabel(cat: string): string {
  const map: Record<string, string> = {
    HOTEL: "Lưu trú",
    TRAVEL: "Di chuyển",
    ENTERTAINMENT: "Tiếp khách",
    OFFICE: "Văn phòng / NCC",
  };
  return map[(cat || "").toUpperCase()] || cat;
}

export function adapterStatusMeta(status: string): { label: string; tone: "green" | "amber" | "blue" } {
  if (status === "active_onnx" || status === "live_onnx_v1" || status === "live_onnx_v2") {
    return { label: "ONNX đang chạy", tone: "green" };
  }
  if (status.startsWith("live_vnpt_")) {
    return { label: "Live API VNPT", tone: "green" };
  }
  if (status === "active_sandbox_protocol" || status === "sandbox_protocol") {
    return { label: "Sandbox chuẩn giao thức", tone: "blue" };
  }
  if (status.startsWith("fallback_")) {
    return { label: "Dự phòng cục bộ (Auto-Fallback)", tone: "blue" };
  }
  if (status === "configured_pending_tv1_impl") {
    return { label: "Đã cấu hình · Chờ TV1", tone: "amber" };
  }
  return { label: "Chờ TV1 tích hợp AI", tone: "amber" };
}
