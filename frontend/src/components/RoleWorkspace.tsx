"use client";

import * as React from "react";
import Link from "next/link";
import { Activity, ArrowLeft, Briefcase, ClipboardCheck, Lock, Search, ShieldCheck, UserCircle2 } from "lucide-react";
import { toast } from "sonner";
import { ApproverView } from "@/components/ApproverView";
import { AuditCenterView } from "@/components/AuditCenterView";
import { CheckerView } from "@/components/CheckerView";
import { DocumentXRayDrawer } from "@/components/DocumentXRayDrawer";
import { LivePrivacyDrawer } from "@/components/LivePrivacyDrawer";
import { OmnibarModal } from "@/components/OmnibarModal";
import { RequesterView } from "@/components/RequesterView";
import { SafePayLogo } from "@/components/SafePayLogo";
import { ThemeToggle } from "@/components/ThemeToggle";
import { personaName, roleLabel } from "@/lib/format";
import { enterpriseApi } from "@/services/enterpriseApi";
import type { Role, WorkspaceState } from "@/types/enterprise";

type NavSection = "WORKSPACE" | "AUDIT";

interface Props {
  role: Role;
}

export function RoleWorkspace({ role }: Props) {
  const [section, setSection] = React.useState<NavSection>("WORKSPACE");
  const [state, setState] = React.useState<WorkspaceState | null>(null);
  const [loading, setLoading] = React.useState(true);
  const [xrayReqId, setXrayReqId] = React.useState<string | null>(null);
  const [privacyOpen, setPrivacyOpen] = React.useState(false);
  const [privacyTraceId, setPrivacyTraceId] = React.useState<string | null>(null);
  const [omnibarOpen, setOmnibarOpen] = React.useState(false);

  const refresh = React.useCallback(async () => {
    setState(await enterpriseApi.getWorkspaceState(role));
  }, [role]);

  React.useEffect(() => {
    refresh()
      .catch(() => toast.error("Không thể kết nối máy chủ xử lý. Vui lòng thử lại sau."))
      .finally(() => setLoading(false));
  }, [refresh]);

  React.useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setOmnibarOpen((v) => !v);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const RoleIcon = role === "REQUESTER" ? UserCircle2 : role === "CHECKER" ? ClipboardCheck : Briefcase;
  const workspaceTitle =
    role === "REQUESTER"
      ? "Gửi chứng từ & Hoàn ứng"
      : role === "CHECKER"
      ? "Đối soát & Phân làn AI"
      : "Phê duyệt & Ký số lô chi";

  const showAuditTab = role === "APPROVER";

  return (
    <div className="min-h-screen flex flex-col">
      <div className="h-[3px] w-full vnpt-accent-bar sticky top-0 z-40" />

      <header className="sticky top-[3px] z-30 h-[60px] bg-white/95 dark:bg-[#111A2C]/95 backdrop-blur border-b border-slate-200 dark:border-slate-800 px-3 sm:px-5 flex items-center justify-between gap-2 min-w-0">
        <div className="flex items-center gap-3 shrink-0">
          <Link href="/" className="flex items-center gap-2 hover:opacity-90 transition-ui">
            <SafePayLogo size={32} />
            <div className="leading-tight hidden sm:block">
              <div className="text-sm font-bold text-vnpt-navy dark:text-white tracking-tight">
                SafePay <span className="text-vnpt-blue dark:text-vnpt-cyan">Enterprise</span>
              </div>
              <div className="text-[10px] font-medium text-slate-500 dark:text-slate-400">
                Trợ lý AI Quản trị Chi tiêu
              </div>
            </div>
          </Link>
          <Link
            href="/"
            className="inline-flex items-center gap-1 px-2 py-1 rounded-lg border border-slate-200 dark:border-slate-700 text-[11px] font-medium text-slate-600 dark:text-slate-300 hover:border-vnpt-blue hover:text-vnpt-blue transition-ui"
          >
            <ArrowLeft className="w-3 h-3" />
            <span className="hidden md:inline">Cổng phân hệ</span>
          </Link>
        </div>

        <div className="inline-flex items-center gap-2 px-3 py-1.5 rounded-xl bg-vnpt-ice dark:bg-sky-950/40 border border-blue-200 dark:border-sky-800 text-xs font-semibold text-vnpt-navy dark:text-sky-200 min-w-0">
          <RoleIcon className="w-3.5 h-3.5 text-vnpt-blue dark:text-vnpt-cyan shrink-0" />
          <span className="truncate">{roleLabel(role)}</span>
          <span className="hidden lg:inline font-normal text-slate-500 dark:text-slate-400">· {personaName(role)}</span>
        </div>

        <div className="flex items-center gap-1.5 shrink-0">
          <button
            type="button"
            aria-label="Trợ lý AI Tài chính"
            title="Trợ lý AI Tài chính (Ctrl+K)"
            onClick={() => setOmnibarOpen(true)}
            className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-medium hover:border-vnpt-blue hover:text-vnpt-blue transition-ui cursor-pointer"
          >
            <Search className="w-3.5 h-3.5" />
            <span className="hidden sm:inline">Trợ lý AI</span>
            <kbd className="hidden xl:inline text-[10px] font-mono bg-slate-100 dark:bg-slate-800 px-1 rounded">Ctrl+K</kbd>
          </button>
          <button
            type="button"
            aria-label="Bảo mật Zero-PII"
            title="Kiểm định bảo mật dữ liệu ẩn danh AI (Zero-PII)"
            onClick={() => setPrivacyOpen(true)}
            className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-semibold hover:border-emerald-500 transition-ui cursor-pointer"
          >
            <Lock className="w-3.5 h-3.5 text-emerald-600 dark:text-emerald-400" />
            <span className="hidden lg:inline">Bảo mật AI</span>
          </button>
          <ThemeToggle />
        </div>
      </header>

      {showAuditTab ? (
        <nav className="lg:hidden flex items-center gap-1 px-3 py-1.5 bg-white dark:bg-[#111A2C] border-b border-slate-200 dark:border-slate-800 overflow-x-auto">
          {([
            ["WORKSPACE", workspaceTitle, Activity],
            ["AUDIT", "Kiểm toán SHA-256", ShieldCheck],
          ] as const).map(([key, label, Icon]) => {
            const active = section === key;
            return (
              <button
                key={key}
                type="button"
                onClick={() => setSection(key)}
                className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-[11px] font-semibold whitespace-nowrap shrink-0 transition-ui ${
                  active
                    ? "bg-vnpt-ice text-vnpt-blue dark:text-sky-200 border border-blue-200 dark:border-sky-800"
                    : "text-slate-600 dark:text-slate-300"
                }`}
              >
                <Icon className="w-3.5 h-3.5" /> {label}
              </button>
            );
          })}
        </nav>
      ) : null}

      <div className="flex-1 flex min-h-0">
        <aside className="hidden lg:flex flex-col w-60 shrink-0 bg-white dark:bg-[#111A2C] border-r border-slate-200 dark:border-slate-800 justify-between">
          <nav className="p-3 space-y-1">
            <div className="px-3 py-2 text-[10px] font-bold uppercase tracking-wider text-slate-400">
              Nghiệp vụ {role === "REQUESTER" ? "nhân viên" : role === "CHECKER" ? "kế toán" : "CFO"}
            </div>
            <button
              type="button"
              onClick={() => setSection("WORKSPACE")}
              className={`w-full flex items-center gap-2.5 px-3 py-2.5 rounded-lg text-xs font-semibold relative transition-ui cursor-pointer ${
                section === "WORKSPACE"
                  ? "bg-vnpt-ice dark:bg-sky-950/40 text-vnpt-blue dark:text-sky-200"
                  : "text-slate-600 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-800/50"
              }`}
            >
              {section === "WORKSPACE" ? <span className="absolute left-0 top-1.5 bottom-1.5 w-1 rounded-r bg-vnpt-blue" /> : null}
              <Activity className="w-4 h-4 shrink-0" /> {workspaceTitle}
            </button>
            {showAuditTab ? (
              <button
                type="button"
                onClick={() => setSection("AUDIT")}
                className={`w-full flex items-center gap-2.5 px-3 py-2.5 rounded-lg text-xs font-semibold relative transition-ui cursor-pointer ${
                  section === "AUDIT"
                    ? "bg-vnpt-ice dark:bg-sky-950/40 text-vnpt-blue dark:text-sky-200"
                    : "text-slate-600 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-800/50"
                }`}
              >
                {section === "AUDIT" ? <span className="absolute left-0 top-1.5 bottom-1.5 w-1 rounded-r bg-vnpt-blue" /> : null}
                <ShieldCheck className="w-4 h-4 shrink-0" /> Kiểm toán SHA-256
              </button>
            ) : null}

            <div className="pt-4 px-3 pb-1 text-[10px] font-bold uppercase tracking-wider text-slate-400">
              Đơn vị công tác
            </div>
            <div className="mx-1.5 p-3 rounded-lg bg-slate-50 dark:bg-slate-900/60 border border-slate-200 dark:border-slate-800 text-[11px] space-y-1">
              <div className="font-bold leading-snug">{state?.organization.name || "Đang tải..."}</div>
              <div className="font-mono text-slate-500">MST: {state?.organization.tax_id || "—"}</div>
            </div>
          </nav>

          <div className="p-3 m-3 rounded-lg bg-vnpt-tint dark:bg-slate-900 border border-blue-200 dark:border-slate-800 text-[11px] space-y-1">
            <div className="font-bold text-vnpt-navy dark:text-sky-200 flex items-center gap-1.5">
              <Lock className="w-3.5 h-3.5 text-emerald-600 dark:text-emerald-400" />
              Bảo mật AI Zero-PII
            </div>
            <div className="text-slate-600 dark:text-slate-400">
              Mọi thông tin định danh (MST, STK, nhân sự) được ẩn danh cục bộ trước khi AI phân tích; kết hợp 6 tầng kiểm soát rủi ro và mô hình AI phòng thủ.
            </div>
          </div>
        </aside>

        <main className="flex-1 p-4 sm:p-6 overflow-y-auto min-w-0">
          {loading || !state ? (
            <div className="panel-card rounded-xl p-12 text-center text-sm text-slate-500">
              Đang tải dữ liệu phân hệ...
            </div>
          ) : section === "AUDIT" && showAuditTab ? (
            <AuditCenterView />
          ) : role === "REQUESTER" ? (
            <RequesterView state={state} onRefresh={refresh} onOpenXRay={setXrayReqId} />
          ) : role === "CHECKER" ? (
            <CheckerView state={state} onRefresh={refresh} onOpenXRay={setXrayReqId} />
          ) : (
            <ApproverView state={state} onRefresh={refresh} onOpenXRay={setXrayReqId} />
          )}
        </main>
      </div>

      <DocumentXRayDrawer
        role={role}
        reqId={xrayReqId}
        onClose={() => setXrayReqId(null)}
        onChanged={refresh}
        onOpenPrivacyTrace={(tid) => {
          setPrivacyTraceId(tid);
          setPrivacyOpen(true);
        }}
      />
      <LivePrivacyDrawer
        open={privacyOpen}
        initialTraceId={privacyTraceId}
        onClose={() => setPrivacyOpen(false)}
      />
      <OmnibarModal
        open={omnibarOpen}
        role={role}
        onClose={() => setOmnibarOpen(false)}
        onOpenXRay={setXrayReqId}
        onOpenPrivacyTrace={(tid) => {
          setPrivacyTraceId(tid);
          setPrivacyOpen(true);
        }}
      />
    </div>
  );
}
