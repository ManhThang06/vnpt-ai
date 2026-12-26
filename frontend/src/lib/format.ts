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
  return role === "REQUESTER" ? "Nhân viên" : role === "CHECKER" ? "Kế toán công nợ" : "Giám đốc Tài chính (CFO)";
}

export function personaName(role: Role): string {
  return role === "REQUESTER" ? "Nguyễn Minh Anh" : role === "CHECKER" ? "Trần Quốc Bảo" : "Lê Hoàng Nam";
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

export function actorLabel(actorId: string, actorRole?: string): string {
  const map: Record<string, string> = {
    emp_req: "Nguyễn Minh Anh (Nhân viên)",
    emp_chk: "Trần Quốc Bảo (Kế toán)",
    emp_cfo: "Lê Hoàng Nam (CFO)",
    system: "Hệ thống SafePay AI",
  };
  if (map[actorId]) return map[actorId];
  return actorRole ? `${actorId} (${actorRole})` : actorId;
}

export function auditActionLabel(action: string): string {
  const map: Record<string, string> = {
    DEMO_SEED: "Khởi tạo sổ cái",
    SYSTEM_INIT: "Khởi tạo sổ cái",
    UPLOAD: "Tiếp nhận chứng từ",
    INLINE_EDIT: "Điều chỉnh đối soát",
    VERIFY: "Xác nhận hợp lệ",
    CLARIFY: "Yêu cầu bổ sung",
    BLOCK: "Khóa rủi ro",
    REJECT: "Từ chối hồ sơ",
    CREATE_BATCH: "Lập lô thanh toán",
    BATCH_SIGN: "Ký số giải ngân",
    EXPORT: "Xuất bút toán MISA",
  };
  return map[action] || action;
}

export function entityTypeLabel(entityType: string): string {
  const map: Record<string, string> = {
    PAYMENT_REQUEST: "Hồ sơ chi",
    PAYMENT_BATCH: "Lô thanh toán",
    ORGANIZATION: "Hệ thống",
    MISA_CSV: "Sổ kế toán MISA",
  };
  return map[entityType] || entityType;
}

export function privacyActionLabel(action: string): string {
  if (action.includes("COPILOT")) return "Hỏi đáp Trợ lý AI Tài chính";
  if (action.includes("UPLOAD") || action.includes("EXPENSE") || action.includes("XML") || action.includes("BEC")) {
    return "Quét OCR & Phân tích chứng từ";
  }
  return "Phân tích AI ẩn danh";
}

export function formatDateTimeVN(iso: string): string {
  if (!iso) return "";
  const normalized = /Z|[+-]\d{2}:\d{2}$/.test(iso) ? iso : `${iso.replace(" ", "T")}Z`;
  const d = new Date(normalized);
  if (Number.isNaN(d.getTime())) return iso.slice(0, 19).replace("T", " ");
  return d.toLocaleString("vi-VN", {
    timeZone: "Asia/Ho_Chi_Minh",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  });
}
