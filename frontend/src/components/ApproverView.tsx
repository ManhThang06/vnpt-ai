"use client";

import * as React from "react";
import { CheckCircle2, Download, FileCheck2, ShieldAlert, ShieldCheck, Wallet } from "lucide-react";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { formatShortVND, formatVND } from "@/lib/format";
import { enterpriseApi } from "@/services/enterpriseApi";
import type { BatchImpactPreview, PaymentBatch, WorkspaceState } from "@/types/enterprise";
import { ComplianceSignModal } from "./ComplianceSignModal";

interface Props {
  state: WorkspaceState;
  focusBatchId?: string | null;
  onRefresh: () => Promise<void>;
  onOpenXRay: (reqId: string) => void;
}

export function ApproverView({ state, focusBatchId, onRefresh, onOpenXRay }: Props) {
  const pending = state.batches.filter((b) => b.status === "PENDING_CFO");
  const signed = state.batches.filter((b) => b.status === "SIGNED_PAID");
  const [activeId, setActiveId] = React.useState<string | null>(focusBatchId || pending[0]?.batch_id || null);
  const [selected, setSelected] = React.useState<string[]>([]);
  const [impact, setImpact] = React.useState<BatchImpactPreview | null>(null);
  const [signingBatch, setSigningBatch] = React.useState<PaymentBatch | null>(null);

  React.useEffect(() => {
    if (focusBatchId && pending.some((b) => b.batch_id === focusBatchId)) setActiveId(focusBatchId);
    else if (!activeId && pending[0]) setActiveId(pending[0].batch_id);
  }, [focusBatchId, pending, activeId]);

  const active = pending.find((b) => b.batch_id === activeId) || pending[0] || null;
  React.useEffect(() => {
    if (!active) { setSelected([]); setImpact(null); return; }
    setSelected(active.items.map((i) => i.req_id));
  }, [active?.batch_id]);

  React.useEffect(() => {
    if (!active) return;
    let cancel = false;
    enterpriseApi.previewBatchImpact(active.batch_id, selected).then((r) => { if (!cancel) setImpact(r); }).catch(() => {});
    return () => { cancel = true; };
  }, [active, selected]);

  return (
    <div className="space-y-5">
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
        {[
          { label: "Tổng chờ ký lô", value: formatVND(state.kpis.pending_sign_total), sub: `${state.kpis.pending_batch_count} lô chờ duyệt`, Icon: FileCheck2, color: "text-vnpt-blue" },
          { label: "Ngân sách quý còn lại", value: formatShortVND(state.kpis.budget_remaining_total), sub: `Quỹ tiền mặt: ${formatShortVND(state.organization.total_cash)}`, Icon: Wallet, color: "text-emerald-600" },
          { label: "Số tiền rủi ro đã chặn", value: formatVND(state.kpis.blocked_risk_amount), sub: `${state.kpis.blocked_risk_count} cảnh báo Làn Đỏ`, Icon: ShieldAlert, color: "text-lane-red" },
          { label: "Thời gian duyệt TB", value: `${state.kpis.avg_review_minutes} phút`, sub: `Audit SHA-256: ${state.audit_summary.chain_valid ? "Hợp lệ 100%" : "Lỗi"}`, Icon: ShieldCheck, color: "text-vnpt-cyan" },
        ].map((k) => (
          <div key={k.label} className="panel-card rounded-xl p-4 shadow-card">
            <div className="flex justify-between text-xs text-slate-500 font-medium"><span>{k.label}</span><k.Icon className={`w-4 h-4 ${k.color}`} /></div>
            <div className={`text-xl font-bold tabular-nums mt-1.5 ${k.label.includes("rủi ro") ? "text-lane-red" : ""}`}>{k.value}</div>
            <div className="text-[11px] text-slate-500 mt-0.5 tabular-nums">{k.sub}</div>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <div className="lg:col-span-7 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-bold">Lô chi chờ CFO phê duyệt & ký số</h2>
          </div>
          {!active ? (
            <div className="panel-card rounded-xl p-10 text-center shadow-card">
              <CheckCircle2 className="w-9 h-9 text-emerald-500 mx-auto mb-2" />
              <div className="text-sm font-semibold">Không có lô chi đang chờ ký</div>
              <p className="text-xs text-slate-500 mt-1">Các lô thanh toán do Kế toán công nợ tổng hợp sẽ tự động hiển thị tại đây.</p>
            </div>
          ) : (
            <div className="panel-card rounded-xl shadow-card overflow-hidden">
              <div className="px-5 py-4 border-b border-slate-200 dark:border-slate-800 flex justify-between items-center bg-slate-50/70 dark:bg-slate-900/50">
                <div>
                  <div className="flex items-center gap-2"><span className="font-mono text-xs text-slate-500">{active.batch_id}</span>{impact?.ekyc.ekyc_required ? <Badge variant="amber">TT 50/2024 eKYC</Badge> : null}</div>
                  <div className="text-sm font-bold mt-0.5">{active.title}</div>
                </div>
                <div className="text-right tabular-nums shrink-0 whitespace-nowrap"><div className="text-xs text-slate-500">Tổng đã chọn</div><div className="text-lg font-bold text-vnpt-blue whitespace-nowrap">{formatVND(impact?.total_selected ?? active.total_amount)}</div></div>
              </div>
              <div className="divide-y divide-slate-100 dark:divide-slate-800">
                {active.items.map((it) => (
                  <div key={it.req_id} className="px-5 py-3 flex items-center justify-between gap-3">
                    <label className="flex items-start gap-3 cursor-pointer flex-1 min-w-0">
                      <input type="checkbox" checked={selected.includes(it.req_id)} onChange={() => setSelected((p) => (p.includes(it.req_id) ? p.filter((x) => x !== it.req_id) : [...p, it.req_id]))} className="mt-1 rounded border-slate-300" />
                      <div className="min-w-0"><div className="text-sm font-semibold truncate">{it.recipient_name}</div><div className="text-[11px] text-slate-500 font-mono">{it.recipient_account} ({it.bank_code}) · {it.dept_name}</div></div>
                    </label>
                    <div className="flex items-center gap-3 shrink-0">
                      <span className="font-bold text-sm tabular-nums">{formatVND(it.amount_eligible)}</span>
                      <button type="button" onClick={() => onOpenXRay(it.req_id)} className="text-xs font-semibold text-vnpt-blue hover:underline">X-Ray</button>
                    </div>
                  </div>
                ))}
              </div>
              <div className="px-5 py-3.5 border-t border-slate-200 dark:border-slate-800 flex justify-between items-center bg-slate-50/50 dark:bg-slate-900/40">
                <span className="text-xs text-slate-500">Tích/bỏ chọn để xem ngân sách nhảy realtime.</span>
                <Button variant="navy" disabled={!selected.length} onClick={() => setSigningBatch(active)}><ShieldCheck className="w-4 h-4" /> Ký duyệt lô ({selected.length})</Button>
              </div>
            </div>
          )}
        </div>

        <div className="lg:col-span-5 panel-card rounded-xl p-5 shadow-card space-y-4">
          <div className="flex justify-between items-center"><h3 className="text-sm font-bold">Dự báo dòng tiền & Ngân sách</h3><Badge variant="blue">Realtime</Badge></div>
          <div className="rounded-lg bg-vnpt-tint dark:bg-slate-800/70 p-3.5 text-xs space-y-1 tabular-nums">
            <div className="flex justify-between"><span>Quỹ hiện tại:</span><span className="font-semibold">{formatVND(impact?.cash_before ?? state.organization.total_cash)}</span></div>
            <div className="flex justify-between"><span>Quỹ sau khi ký:</span><span className="font-bold text-vnpt-blue">{formatVND(impact?.cash_after ?? state.organization.total_cash)}</span></div>
          </div>
          <div className="space-y-4">
            {(impact?.departments || state.departments.map((d) => ({ dept_id: d.dept_id, name: d.name, budget_quarterly: d.budget_quarterly, spent_before: d.budget_spent, delta: 0, pct_before: d.utilization_pct, pct_after: d.utilization_pct, warning: "OK" as const }))).map((d) => (
              <div key={d.dept_id} className="space-y-1.5">
                <div className="flex justify-between text-xs"><span className="font-semibold">{d.name}</span><span className="tabular-nums">{d.pct_before}% {d.delta > 0 ? <strong className={d.warning === "OVER_BUDGET" ? "text-red-600" : d.warning === "NEAR_LIMIT" ? "text-amber-600" : "text-vnpt-blue"}>→ {d.pct_after}%</strong> : null}</span></div>
                <div className="h-2.5 w-full rounded-full bg-slate-200 dark:bg-slate-800 overflow-hidden flex">
                  <div className="h-full bg-vnpt-navy transition-ui" style={{ width: `${Math.min(100, d.pct_before)}%` }} />
                  {d.delta > 0 ? <div className={`h-full transition-ui ${d.warning === "OVER_BUDGET" ? "bg-red-500" : d.warning === "NEAR_LIMIT" ? "bg-amber-500" : "bg-vnpt-cyan"}`} style={{ width: `${Math.min(100 - Math.min(100, d.pct_before), Math.max(0, d.pct_after - d.pct_before))}%` }} /> : null}
                </div>
                <div className="flex justify-between text-[11px] text-slate-500 tabular-nums"><span>Đã tiêu: {formatShortVND(d.spent_before)}{d.delta > 0 ? ` (+${formatShortVND(d.delta)})` : ""}</span><span>Dự toán: {formatShortVND(d.budget_quarterly)}</span></div>
              </div>
            ))}
          </div>
        </div>
      </div>

      <div className="panel-card rounded-xl shadow-card overflow-hidden">
        <div className="px-5 py-3.5 border-b border-slate-200 dark:border-slate-800 flex justify-between items-center">
          <h3 className="text-sm font-bold">Lô đã ký số & Xuất bút toán MISA / ERP</h3>
          <button type="button" onClick={() => enterpriseApi.downloadMisaCsv().catch((e) => toast.error(e instanceof Error ? e.message : "Xuất CSV thất bại."))} className="inline-flex items-center gap-1.5 text-xs font-semibold text-vnpt-blue dark:text-sky-300 hover:underline cursor-pointer"><Download className="w-3.5 h-3.5" /> Xuất tất cả CSV MISA</button>
        </div>
        <div className="divide-y divide-slate-100 dark:divide-slate-800">
          {signed.map((b) => (
            <div key={b.batch_id} className="px-5 py-3 flex flex-wrap justify-between items-center gap-3 text-sm">
              <div><div className="font-semibold"><span className="font-mono text-xs text-slate-500 mr-2">{b.batch_id}</span>{b.title}</div><div className="text-[11px] text-slate-500 font-mono">Chữ ký số VNPT-CA: {b.ca_signature_ref}</div></div>
              <div className="flex items-center gap-4"><span className="font-bold tabular-nums text-emerald-700 dark:text-emerald-400">{formatVND(b.total_amount)}</span><button type="button" onClick={() => enterpriseApi.downloadMisaCsv(b.batch_id).catch((e) => toast.error(e instanceof Error ? e.message : "Xuất CSV thất bại."))} className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-semibold hover:bg-slate-50 dark:hover:bg-slate-800 cursor-pointer"><Download className="w-3.5 h-3.5" /> CSV MISA</button></div>
            </div>
          ))}
        </div>
      </div>

      {signingBatch ? <ComplianceSignModal batch={signingBatch} selectedReqIds={selected} impact={impact} onClose={() => setSigningBatch(null)} onSigned={onRefresh} /> : null}
    </div>
  );
}
