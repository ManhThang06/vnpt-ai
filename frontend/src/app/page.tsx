import Link from "next/link";
import {
  ArrowRight,
  Briefcase,
  ClipboardCheck,
  Lock,
  ScanLine,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  UserCircle2,
} from "lucide-react";
import { SafePayLogo } from "@/components/SafePayLogo";
import { ThemeToggle } from "@/components/ThemeToggle";

const AI_PILLARS = [
  {
    icon: ScanLine,
    title: "AI Bóc tách Chứng từ OCR & XML",
    desc: "Đọc tự động ảnh hóa đơn, PDF và hóa đơn điện tử XML; định vị tọa độ trường dữ liệu trực tiếp trên Document X-Ray.",
    tone: "text-vnpt-blue bg-vnpt-ice dark:bg-sky-950/50 dark:text-sky-300",
  },
  {
    icon: ShieldAlert,
    title: "AI Phòng thủ Giao dịch 3 Làn",
    desc: "Phân làn Xanh / Vàng / Đỏ bằng mô hình học máy cục bộ kết hợp 6 tầng luật cứng chống đổi STK, trùng hóa đơn và lệnh ẩn.",
    tone: "text-red-600 bg-red-50 dark:bg-red-950/40 dark:text-red-300",
  },
  {
    icon: Lock,
    title: "Bảo mật Chủ quyền Zero-PII",
    desc: "Ẩn danh 100% MST, STK, tên nhà cung cấp và nhân sự trong RAM trước khi gửi dữ liệu tới tầng phân tích AI.",
    tone: "text-emerald-600 bg-emerald-50 dark:bg-emerald-950/40 dark:text-emerald-300",
  },
  {
    icon: Sparkles,
    title: "Trợ lý AI Tài chính & Kiểm toán",
    desc: "Hỏi đáp ngân sách tức thì từ sổ cái thực tế (0% ảo giác), kèm chuỗi băm SHA-256 chống chỉnh sửa lịch sử.",
    tone: "text-amber-600 bg-amber-50 dark:bg-amber-950/40 dark:text-amber-300",
  },
];

const ROLE_PORTALS = [
  {
    href: "/nhan-vien",
    icon: UserCircle2,
    badge: "Phân hệ 01",
    title: "Cổng Nhân viên",
    subtitle: "Nguyễn Minh Anh · Phòng Kinh doanh",
    desc: "Gửi chứng từ đa hóa đơn bằng thao tác kéo-thả hoặc giọng nói tiếng Việt; AI tự kiểm tra định mức và theo dõi tiến độ hoàn ứng.",
    highlights: ["Bóc tách OCR hóa đơn tức thì", "Ghi chú bằng giọng nói tiếng Việt", "Tự tách phần hợp lệ & vượt định mức"],
    accent: "from-sky-500 to-vnpt-blue",
    cta: "Vào cổng Nhân viên",
  },
  {
    href: "/ke-toan",
    icon: ClipboardCheck,
    badge: "Phân hệ 02",
    title: "Cổng Kế toán công nợ",
    subtitle: "Trần Quốc Bảo · Đối soát 3-Way Match",
    desc: "Quản lý hàng đợi thông minh 3 làn, soi trực quan Document X-Ray phát hiện gian lận đổi STK và gom lô thanh toán 1 chạm.",
    highlights: ["Phân làn AI Xanh / Vàng / Đỏ", "Đối chiếu 3 chiều PO & Ngân sách", "Soi tọa độ gian lận & đổi STK"],
    accent: "from-vnpt-blue to-indigo-700",
    cta: "Vào cổng Kế toán",
  },
  {
    href: "/cfo",
    icon: Briefcase,
    badge: "Phân hệ 03",
    title: "Cổng Giám đốc Tài chính (CFO)",
    subtitle: "Lê Hoàng Nam · Phê duyệt & Kiểm toán",
    desc: "Xem dự báo dòng tiền realtime, ký duyệt lô chi bảo mật với VNPT eKYC & chữ ký số VNPT-CA, xuất bút toán MISA và kiểm toán SHA-256.",
    highlights: ["Dự báo ngân sách quý realtime", "Xác thực VNPT eKYC & Ký số VNPT-CA", "Xuất CSV MISA & Kiểm toán SHA-256"],
    accent: "from-vnpt-navy to-slate-800",
    cta: "Vào cổng CFO",
  },
];

export default function HomePage() {
  return (
    <div className="min-h-screen flex flex-col">
      <div className="h-[3px] w-full vnpt-accent-bar sticky top-0 z-40" />

      <header className="sticky top-[3px] z-30 h-[64px] bg-white/95 dark:bg-[#111A2C]/95 backdrop-blur border-b border-slate-200 dark:border-slate-800 px-4 sm:px-8 flex items-center justify-between">
        <div className="flex items-center gap-2.5">
          <SafePayLogo size={34} />
          <div className="leading-tight">
            <div className="text-base font-bold text-vnpt-navy dark:text-white tracking-tight">
              SafePay <span className="text-vnpt-blue dark:text-vnpt-cyan">Enterprise</span>
            </div>
            <div className="text-[11px] font-medium text-slate-500 dark:text-slate-400">
              Nền tảng AI Quản trị Chi tiêu & Phòng thủ Giao dịch
            </div>
          </div>
        </div>
        <div className="flex items-center gap-2.5">
          <span className="hidden sm:inline-flex items-center gap-1.5 text-xs font-semibold text-emerald-700 dark:text-emerald-300 bg-emerald-50 dark:bg-emerald-950/40 border border-emerald-200 dark:border-emerald-800 px-2.5 py-1 rounded-full">
            <ShieldCheck className="w-3.5 h-3.5" /> Chuẩn Zero-PII & TT 50/2024
          </span>
          <ThemeToggle />
        </div>
      </header>

      <main className="flex-1 max-w-6xl w-full mx-auto px-4 sm:px-8 py-10 sm:py-14 space-y-12">
        <section className="text-center max-w-3xl mx-auto space-y-4">
          <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-vnpt-ice dark:bg-sky-950/50 border border-blue-200 dark:border-sky-800 text-xs font-semibold text-vnpt-blue dark:text-sky-300">
            <Sparkles className="w-3.5 h-3.5" /> Trợ lý AI Tài chính Doanh nghiệp Thế hệ Mới
          </div>
          <h1 className="text-3xl sm:text-4xl lg:text-[42px] font-bold tracking-tight text-vnpt-navy dark:text-white leading-tight">
            Tự động hóa đối soát hóa đơn &amp; phòng thủ gian lận chi trả bằng <span className="text-vnpt-blue dark:text-vnpt-cyan">AI Chủ quyền</span>
          </h1>
          <p className="text-sm sm:text-base text-slate-600 dark:text-slate-300 leading-relaxed">
            Chọn đúng phân hệ theo vai trò của bạn để trải nghiệm quy trình khép kín từ tiếp nhận hóa đơn OCR, phân làn rủi ro thông minh đến phê duyệt lô chi và kiểm toán bất biến SHA-256.
          </p>
        </section>

        <section className="grid grid-cols-1 md:grid-cols-3 gap-5">
          {ROLE_PORTALS.map(({ href, icon: Icon, badge, title, subtitle, desc, highlights, accent, cta }) => (
            <Link
              key={href}
              href={href}
              className="group panel-card rounded-2xl overflow-hidden shadow-card hover:shadow-xl hover:-translate-y-0.5 border border-slate-200 dark:border-slate-800 hover:border-vnpt-blue/60 transition-ui flex flex-col"
            >
              <div className={`h-1.5 w-full bg-gradient-to-r ${accent}`} />
              <div className="p-6 flex-1 flex flex-col justify-between gap-5">
                <div className="space-y-3">
                  <div className="flex items-center justify-between">
                    <span className="w-11 h-11 rounded-xl bg-vnpt-ice dark:bg-sky-950/50 text-vnpt-blue dark:text-sky-300 flex items-center justify-center">
                      <Icon className="w-5 h-5" />
                    </span>
                    <span className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">
                      {badge}
                    </span>
                  </div>
                  <div>
                    <h2 className="text-lg font-bold text-vnpt-navy dark:text-white group-hover:text-vnpt-blue dark:group-hover:text-vnpt-cyan transition-ui">
                      {title}
                    </h2>
                    <p className="text-xs font-medium text-slate-500 dark:text-slate-400 mt-0.5">{subtitle}</p>
                  </div>
                  <p className="text-xs text-slate-600 dark:text-slate-300 leading-relaxed">{desc}</p>
                  <ul className="space-y-1.5 pt-1">
                    {highlights.map((h) => (
                      <li key={h} className="text-xs text-slate-600 dark:text-slate-300 flex items-start gap-2">
                        <span className="w-1.5 h-1.5 rounded-full bg-vnpt-blue dark:bg-vnpt-cyan mt-1.5 shrink-0" />
                        <span>{h}</span>
                      </li>
                    ))}
                  </ul>
                </div>
                <div className="pt-3 border-t border-slate-100 dark:border-slate-800 flex items-center justify-between text-xs font-bold text-vnpt-blue dark:text-sky-300">
                  <span>{cta}</span>
                  <ArrowRight className="w-4 h-4 group-hover:translate-x-1 transition-ui" />
                </div>
              </div>
            </Link>
          ))}
        </section>

        <section className="space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-bold text-vnpt-navy dark:text-white">
              Kiến trúc AI bảo vệ xuyên suốt quy trình chi trả
            </h2>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            {AI_PILLARS.map(({ icon: Icon, title, desc, tone }) => (
              <div key={title} className="panel-card rounded-xl p-4 shadow-card space-y-2.5">
                <div className={`w-9 h-9 rounded-lg flex items-center justify-center ${tone}`}>
                  <Icon className="w-4 h-4" />
                </div>
                <h3 className="text-sm font-bold text-vnpt-navy dark:text-white leading-snug">{title}</h3>
                <p className="text-xs text-slate-600 dark:text-slate-300 leading-relaxed">{desc}</p>
              </div>
            ))}
          </div>
        </section>
      </main>

      <footer className="border-t border-slate-200 dark:border-slate-800 py-5 px-4 text-center text-xs text-slate-500 dark:text-slate-400">
        SafePay Enterprise · Công ty TNHH Công nghệ Việt Nam · Bảo mật dữ liệu Zero-PII &amp; Kiểm toán bất biến SHA-256
      </footer>
    </div>
  );
}
