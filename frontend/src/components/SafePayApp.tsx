"use client";

import * as React from "react";
import { Activity, Briefcase, ClipboardCheck, Cpu, Lock, Moon, RotateCcw, Search, ShieldCheck, Sparkles, Sun, UserCircle2 } from "lucide-react";
import { toast } from "sonner";
import { ApproverView } from "@/components/ApproverView";
import { AuditCenterView } from "@/components/AuditCenterView";
import { CheckerView } from "@/components/CheckerView";
import { DocumentXRayDrawer } from "@/components/DocumentXRayDrawer";
import { LivePrivacyDrawer } from "@/components/LivePrivacyDrawer";
import { OmnibarModal } from "@/components/OmnibarModal";
import { RequesterView } from "@/components/RequesterView";
import { SafePayLogo } from "@/components/SafePayLogo";
import { ScenarioLauncherModal } from "@/components/ScenarioLauncherModal";
import { Badge } from "@/components/ui/badge";
import { adapterStatusMeta, roleLabel } from "@/lib/format";
import { enterpriseApi } from "@/services/demoService";
import type { CopilotResponse, DemoScenario, Role, WorkspaceState } from "@/types/enterprise";

type NavSection = "WORKSPACE" | "AUDIT" | "INTEGRATIONS";

const ADAPTER_LABELS: Record<string, string> = {
  vnpt_llm: "VNPT LLM / GenAI Platform",
  smartreader: "VNPT SmartReader OCR (dự phòng RapidOCR)",
  smartvoice: "VNPT SmartVoice (STT)",
  ekyc: "VNPT eKYC (TT 50/2024/TT-NHNN)",
  vnpt_ca: "VNPT-CA (Ký số lô chi)",
  vnpt_invoice_xml: "VNPT Invoice XML Parser",
  gatekeeper: "Gatekeeper ONNX (phòng thủ cục bộ)",
};

export function SafePayApp() {
  const [role, setRole] = React.useState<Role>("REQUESTER");
  const [section, setSection] = React.useState<NavSection>("WORKSPACE");
  const [state, setState] = React.useState<WorkspaceState | null>(null);
  const [scenarios, setScenarios] = React.useState<DemoScenario[]>([]);
  const [loading, setLoading] = React.useState(true);
  const [xrayReqId, setXrayReqId] = React.useState<string | null>(null);
  const [focusBatchId, setFocusBatchId] = React.useState<string | null>(null);
  const [privacyOpen, setPrivacyOpen] = React.useState(false);
  const [privacyTraceId, setPrivacyTraceId] = React.useState<string | null>(null);
  const [omnibarOpen, setOmnibarOpen] = React.useState(false);
  const [omnibarResult, setOmnibarResult] = React.useState<CopilotResponse | null>(null);
  const [scenariosOpen, setScenariosOpen] = React.useState(false);
  const [runningScenario, setRunningScenario] = React.useState<string | null>(null);
  const [resetting, setResetting] = React.useState(false);
  const [dark, setDark] = React.useState(false);

  const refresh = React.useCallback(async (target?: Role) => {
    setState(await enterpriseApi.getWorkspaceState(target || role));
  }, [role]);

  React.useEffect(() => {
    Promise.all([enterpriseApi.getWorkspaceState("REQUESTER"), enterpriseApi.getScenarios()])
      .then(([ws, sc]) => { setState(ws); setScenarios(sc.scenarios); })
      .catch(() => toast.error("Không kết nối được backend FastAPI (cổng 8000)."))
      .finally(() => setLoading(false));
  }, []);

  React.useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); setOmnibarOpen((v) => !v); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  React.useEffect(() => { document.documentElement.classList.toggle("dark", dark); }, [dark]);

  const switchRole = React.useCallback((next: Role) => {
    setRole(next); setSection("WORKSPACE");
    refresh(next).catch(() => {});
  }, [refresh]);

  const handleReset = async () => {
    setResetting(true);
    try {
      const res = await enterpriseApi.resetDemo();
      setXrayReqId(null); setFocusBatchId(null); setPrivacyTraceId(null); setOmnibarResult(null);
      await refresh(role);
      toast.success(res.message_vi || "Đã reset dữ liệu mẫu.");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Reset thất bại.");
    } finally { setResetting(false); }
  };

  const runScenario = React.useCallback(async (id: string) => {
    setRunningScenario(id);
    try {
      const res = await enterpriseApi.triggerScenario(id);
      setRole(res.target_role); setSection("WORKSPACE");
      await refresh(res.target_role);
      if (id === "kb3") toast.warning(res.message_vi); else toast.success(res.message_vi);
      if ((id === "kb2" || id === "kb3") && res.focus_req_id) setXrayReqId(res.focus_req_id);
      if (id === "kb4" && res.focus_batch_id) setFocusBatchId(res.focus_batch_id);
      if (id === "kb5" && res.qa_result) { setOmnibarResult(res.qa_result); setOmnibarOpen(true); }
      if (res.privacy_trace_id) setPrivacyTraceId(res.privacy_trace_id);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Không thể chạy kịch bản.");
    } finally { setRunningScenario(null); }
  }, [refresh]);

  return (
    <div className="min-h-screen flex flex-col">
      <div className="h-[3px] w-full vnpt-accent-bar sticky top-0 z-40" />

      <header className="sticky top-[3px] z-30 h-[60px] bg-white/95 dark:bg-[#111A2C]/95 backdrop-blur border-b border-slate-200 dark:border-slate-800 px-2.5 sm:px-4 flex items-center justify-between gap-2 min-w-0">
        <div className="flex items-center gap-2.5 shrink-0">
          <SafePayLogo size={34} />
          <div className="leading-tight hidden sm:block">
            <div className="text-sm font-bold text-vnpt-navy dark:text-white tracking-tight">SafePay <span className="text-vnpt-blue dark:text-vnpt-cyan">Enterprise</span></div>
            <div className="text-[10px] font-medium text-slate-500">Kế thừa v0.2.1 · VNPT AI Hackathon</div>
          </div>
        </div>

        <div className="flex items-center bg-slate-100 dark:bg-slate-800 p-1 rounded-xl border border-slate-200 dark:border-slate-700">
          {([["REQUESTER", UserCircle2], ["CHECKER", ClipboardCheck], ["APPROVER", Briefcase]] as const).map(([key, Icon]) => {
            const active = role === key && section === "WORKSPACE";
            const badge = state?.badges[key] ?? 0;
            return (
              <button key={key} type="button" title={roleLabel(key)} aria-label={roleLabel(key)} onClick={() => switchRole(key)} className={`inline-flex items-center gap-1 whitespace-nowrap px-2 lg:px-3.5 py-1.5 rounded-lg text-xs font-semibold transition-ui ${active ? "bg-vnpt-blue text-white shadow-sm" : "text-slate-600 dark:text-slate-300 hover:text-vnpt-blue"}`}>
                <Icon className="w-3.5 h-3.5 shrink-0" /><span className="hidden lg:inline">{roleLabel(key)}</span>
                {badge > 0 ? <span className={`tabular-nums px-1.5 rounded-full text-[10px] font-bold ${active ? "bg-white/25 text-white" : "bg-vnpt-ice text-vnpt-blue"}`}>{badge}</span> : null}
              </button>
            );
          })}
        </div>

        <div className="flex items-center gap-1.5 shrink-0">
          <button type="button" onClick={() => setOmnibarOpen(true)} className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-medium hover:border-vnpt-blue hover:text-vnpt-blue transition-ui">
            <Search className="w-3.5 h-3.5" /><span className="hidden lg:inline">Hỏi CFO</span><kbd className="hidden xl:inline text-[10px] font-mono bg-slate-100 dark:bg-slate-800 px-1 rounded">Ctrl+K</kbd>
          </button>
          <button type="button" onClick={() => setPrivacyOpen(true)} className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-semibold hover:border-emerald-500 transition-ui">
            <Lock className="w-3.5 h-3.5 text-emerald-600" /><span className="hidden lg:inline">Soi bảo mật</span>
          </button>
          <button type="button" onClick={() => setScenariosOpen(true)} className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-vnpt-ice text-vnpt-blue border border-blue-200 text-xs font-semibold hover:bg-blue-100 transition-ui">
            <Sparkles className="w-3.5 h-3.5" /><span className="hidden sm:inline">Kịch bản Demo</span>
          </button>
          <button type="button" disabled={resetting} onClick={handleReset} title="Reset dữ liệu mẫu (<1s)" className="inline-flex items-center gap-1 px-2 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-xs hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-50">
            <RotateCcw className={`w-3.5 h-3.5 ${resetting ? "animate-spin" : ""}`} />
          </button>
          <button type="button" onClick={() => setDark((d) => !d)} className="p-1.5 rounded-lg border border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800">
            {dark ? <Sun className="w-3.5 h-3.5" /> : <Moon className="w-3.5 h-3.5" />}
          </button>
        </div>
      </header>

      <nav className="lg:hidden flex items-center gap-1.5 px-4 py-2 bg-white dark:bg-[#111A2C] border-b border-slate-200 dark:border-slate-800 overflow-x-auto">
        {([["WORKSPACE", "Không gian làm việc", Activity], ["AUDIT", "Kiểm toán SHA-256", ShieldCheck], ["INTEGRATIONS", "Tích hợp VNPT", Cpu]] as const).map(([key, label, Icon]) => {
          const active = section === key;
          return (
            <button key={key} type="button" onClick={() => setSection(key)} className={`inline-flex items-center gap-1.5 whitespace-nowrap px-3 py-1.5 rounded-lg text-xs font-semibold transition-ui ${active ? "bg-vnpt-ice dark:bg-sky-900/60 text-vnpt-blue dark:text-sky-300" : "text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"}`}>
              <Icon className="w-3.5 h-3.5 shrink-0" /> {label}
            </button>
          );
        })}
      </nav>

      <div className="flex-1 flex min-h-0">
        <aside className="hidden lg:flex flex-col w-60 shrink-0 bg-white dark:bg-[#111A2C] border-r border-slate-200 dark:border-slate-800 justify-between">
          <nav className="p-3 space-y-1">
            <div className="px-3 py-2 text-[10px] font-bold uppercase tracking-wider text-slate-400">Phân hệ nghiệp vụ</div>
            {([["WORKSPACE", "Không gian làm việc", Activity], ["AUDIT", "Kiểm toán SHA-256", ShieldCheck], ["INTEGRATIONS", "Trạng thái tích hợp VNPT", Cpu]] as const).map(([key, label, Icon]) => {
              const active = section === key;
              return (
                <button key={key} type="button" onClick={() => setSection(key)} className={`w-full flex items-center gap-2.5 px-3 py-2.5 rounded-lg text-xs font-semibold relative transition-ui ${active ? "bg-vnpt-ice dark:bg-sky-900/60 text-vnpt-blue dark:text-sky-300" : "text-slate-600 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-800/50"}`}>
                  {active ? <span className="absolute left-0 top-1.5 bottom-1.5 w-1 rounded-r bg-vnpt-blue" /> : null}
                  <Icon className="w-4 h-4 shrink-0" /> {label}
                </button>
              );
            })}
            <div className="pt-4 px-3 pb-1 text-[10px] font-bold uppercase tracking-wider text-slate-400">Doanh nghiệp mẫu</div>
            <div className="mx-1.5 p-3 rounded-lg bg-slate-50 dark:bg-slate-900/60 border border-slate-200 dark:border-slate-800 text-[11px] space-y-1">
              <div className="font-bold leading-snug">{state?.organization.name || "Đang tải..."}</div>
              <div className="font-mono text-slate-500">MST: {state?.organization.tax_id || "—"}</div>
            </div>
          </nav>
          <div className="p-3 m-3 rounded-lg bg-vnpt-tint dark:bg-slate-900 border border-blue-200 dark:border-slate-800 text-[11px] space-y-1">
            <div className="font-bold text-vnpt-navy dark:text-sky-200">Kiến trúc Sovereign Hybrid</div>
            <div className="text-slate-600 dark:text-slate-400">Bảo mật Zero-PII &amp; 6 tầng phòng thủ cục bộ, sẵn sàng kết nối API VNPT.</div>
          </div>
        </aside>

        <main className="flex-1 p-4 sm:p-6 overflow-y-auto min-w-0">
          {loading || !state ? (
            <div className="panel-card rounded-xl p-12 text-center text-sm text-slate-500">Đang khởi tạo SafePay Enterprise...</div>
          ) : section === "WORKSPACE" ? (
            role === "REQUESTER" ? <RequesterView state={state} onRefresh={() => refresh("REQUESTER")} onOpenXRay={setXrayReqId} onRunScenario={runScenario} />
            : role === "CHECKER" ? <CheckerView state={state} onRefresh={() => refresh("CHECKER")} onOpenXRay={setXrayReqId} onSwitchRole={switchRole} onRunScenario={runScenario} />
            : <ApproverView state={state} focusBatchId={focusBatchId} onRefresh={() => refresh("APPROVER")} onOpenXRay={setXrayReqId} onRunScenario={runScenario} />
          ) : section === "AUDIT" ? (
            <AuditCenterView />
          ) : (
            <div className="space-y-5">
              <div className="panel-card rounded-xl p-5 shadow-card">
                <h1 className="text-xl font-bold">Trạng thái Tích hợp Hệ sinh thái VNPT</h1>
                <p className="text-sm text-slate-600 dark:text-slate-300 mt-1">Minh bạch các Sandbox phi-AI đang chạy thật và các mô-đun AI/ML lõi đang sẵn sàng kết nối trực tiếp.</p>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {Object.entries(state.adapters).map(([key, status]) => {
                  const meta = adapterStatusMeta(status);
                  return (
                    <div key={key} className="panel-card rounded-xl p-4 shadow-card flex items-center justify-between gap-3">
                      <div><div className="text-sm font-bold">{ADAPTER_LABELS[key] || key}</div><div className="text-[11px] font-mono text-slate-500 mt-0.5">{status}</div></div>
                      <Badge variant={meta.tone === "green" ? "green" : meta.tone === "blue" ? "blue" : "amber"}>{meta.label}</Badge>
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </main>
      </div>

      <DocumentXRayDrawer reqId={xrayReqId} onClose={() => setXrayReqId(null)} onChanged={() => refresh()} onOpenPrivacyTrace={(tid) => { setPrivacyTraceId(tid); setPrivacyOpen(true); }} />
      <LivePrivacyDrawer open={privacyOpen} initialTraceId={privacyTraceId} onClose={() => setPrivacyOpen(false)} />
      <OmnibarModal open={omnibarOpen} role={role} initialResult={omnibarResult} onClose={() => setOmnibarOpen(false)} onSwitchRole={switchRole} onOpenXRay={setXrayReqId} onOpenPrivacyTrace={(tid) => { setPrivacyTraceId(tid); setPrivacyOpen(true); }} />
      <ScenarioLauncherModal open={scenariosOpen} scenarios={scenarios} runningId={runningScenario} onClose={() => setScenariosOpen(false)} onRun={runScenario} />
    </div>
  );
}
