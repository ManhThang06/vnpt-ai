"use client";

import * as React from "react";
import { Lock, ShieldCheck, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { enterpriseApi } from "@/services/demoService";
import type { PrivacyTraceDetail, PrivacyTraceSummary } from "@/types/enterprise";

interface Props {
  open: boolean;
  initialTraceId?: string | null;
  onClose: () => void;
}

export function LivePrivacyDrawer({ open, initialTraceId, onClose }: Props) {
  const [traces, setTraces] = React.useState<PrivacyTraceSummary[]>([]);
  const [selectedId, setSelectedId] = React.useState<string | null>(initialTraceId || null);
  const [detail, setDetail] = React.useState<PrivacyTraceDetail | null>(null);

  React.useEffect(() => {
    if (!open) return;
    enterpriseApi.listPrivacyTraces().then((r) => {
      setTraces(r.traces);
      setSelectedId(initialTraceId || r.traces[0]?.trace_id || null);
    }).catch(() => {});
  }, [open, initialTraceId]);

  React.useEffect(() => {
    if (!open || !selectedId) { setDetail(null); return; }
    enterpriseApi.getPrivacyTrace(selectedId).then(setDetail).catch(() => setDetail(null));
  }, [open, selectedId]);

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-slate-900/40 backdrop-blur-[1px]">
      <div className="w-full max-w-3xl bg-white dark:bg-[#0F172A] h-full shadow-drawer flex flex-col">
        <div className="px-5 py-4 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-lg bg-vnpt-ice text-vnpt-blue flex items-center justify-center"><Lock className="w-4 h-4" /></div>
            <div>
              <h2 className="text-sm font-bold">Kính soi Bảo mật Zero-PII (Live Privacy Inspector)</h2>
              <p className="text-[11px] text-slate-500">Chứng minh 0% MST / STK / NCC / Hợp đồng / Nhân sự rời khỏi vùng chủ quyền Zone B.</p>
            </div>
          </div>
          <Button variant="ghost" size="icon" onClick={onClose}><X className="w-5 h-5" /></Button>
        </div>

        <div className="flex-1 overflow-y-auto p-5 space-y-4">
          {!traces.length ? (
            <div className="rounded-xl border border-dashed border-slate-300 p-8 text-center text-xs text-slate-500">
              Chưa có phiên ẩn danh nào. Hãy chạy kịch bản <strong>KB3</strong> hoặc hỏi CFO Q&A (<strong>Ctrl+K</strong>).
            </div>
          ) : (
            <>
              <div className="flex flex-wrap gap-2">
                {traces.map((t) => (
                  <button key={t.trace_id} type="button" onClick={() => setSelectedId(t.trace_id)} className={`px-2.5 py-1.5 rounded-lg text-[11px] font-mono border transition-ui ${selectedId === t.trace_id ? "bg-vnpt-blue text-white border-vnpt-blue" : "bg-slate-50 dark:bg-slate-800 border-slate-200 dark:border-slate-700"}`}>
                    {t.source_action} · {t.tokens_masked_count} nhãn
                  </button>
                ))}
              </div>
              {detail ? (
                <div className="space-y-4">
                  <div className="rounded-xl bg-lane-green-bg border border-lane-green-border p-3.5 flex justify-between text-xs text-emerald-900 font-semibold">
                    <span className="inline-flex items-center gap-2"><ShieldCheck className="w-4 h-4 text-emerald-600" /> Fail-Closed đạt: {detail.leaked_fields_count} trường rò rỉ</span>
                    <span className="font-mono">TTL: {detail.ttl_seconds}s</span>
                  </div>
                  <div className="flex flex-wrap gap-1.5">{detail.tokens_masked.map((tok) => <span key={tok} className="font-mono text-[11px] font-semibold px-2 py-0.5 rounded bg-vnpt-ice text-vnpt-blue border border-blue-200">{tok}</span>)}</div>
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                    <div className="rounded-xl border border-amber-200 bg-amber-50/40 dark:bg-slate-900 overflow-hidden"><div className="px-3 py-2 border-b border-amber-200 text-[11px] font-bold text-amber-800">Dữ liệu nội bộ thực (Zone B)</div><pre className="p-3 text-[11px] font-mono whitespace-pre-wrap break-all max-h-96 overflow-auto">{JSON.stringify(detail.raw_internal, null, 2)}</pre></div>
                    <div className="rounded-xl border border-emerald-200 bg-emerald-50/40 dark:bg-slate-900 overflow-hidden"><div className="px-3 py-2 border-b border-emerald-200 text-[11px] font-bold text-emerald-800">Gói tin ẩn danh (Zone C1)</div><pre className="p-3 text-[11px] font-mono whitespace-pre-wrap break-all max-h-96 overflow-auto">{JSON.stringify(detail.masked_outbound, null, 2)}</pre></div>
                  </div>
                </div>
              ) : null}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
