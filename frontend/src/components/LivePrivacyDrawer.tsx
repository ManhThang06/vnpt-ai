"use client";

import * as React from "react";
import { Lock, ShieldCheck, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { privacyActionLabel } from "@/lib/format";
import { enterpriseApi } from "@/services/enterpriseApi";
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
    <div className="fixed inset-0 z-[60] flex justify-end bg-slate-900/40 backdrop-blur-[1px]">
      <div className="w-full max-w-3xl bg-white dark:bg-[#0F172A] h-full shadow-drawer flex flex-col">
        <div className="px-5 py-4 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-lg bg-vnpt-ice text-vnpt-blue flex items-center justify-center"><Lock className="w-4 h-4" /></div>
            <div>
              <h2 className="text-sm font-bold">Kính soi Bảo mật AI (Zero-PII)</h2>
              <p className="text-[11px] text-slate-500">Ẩn danh 100% mã số thuế, số tài khoản, nhà cung cấp và thông tin nhân sự trước khi AI phân tích.</p>
            </div>
          </div>
          <Button variant="ghost" size="icon" onClick={onClose}><X className="w-5 h-5" /></Button>
        </div>

        <div className="flex-1 overflow-y-auto p-5 space-y-4">
          {!traces.length ? (
            <div className="rounded-xl border border-dashed border-slate-300 p-8 text-center text-xs text-slate-500">
              Chưa có phiên ẩn danh nào. Hãy tải hóa đơn hoặc đặt câu hỏi cho <strong>Trợ lý AI (Ctrl+K)</strong>.
            </div>
          ) : (
            <>
              <div className="flex flex-wrap gap-2">
                {traces.map((t) => (
                  <button key={t.trace_id} type="button" onClick={() => setSelectedId(t.trace_id)} className={`px-2.5 py-1.5 rounded-lg text-[11px] font-mono border transition-ui ${selectedId === t.trace_id ? "bg-vnpt-blue text-white border-vnpt-blue" : "bg-slate-50 dark:bg-slate-800 border-slate-200 dark:border-slate-700"}`}>
                    {privacyActionLabel(t.source_action)} · {t.created_at.slice(11, 19)} · {t.tokens_masked_count} nhãn ẩn danh
                  </button>
                ))}
              </div>
              {detail ? (
                <div className="space-y-4">
                  <div className="rounded-xl bg-lane-green-bg border border-lane-green-border p-3.5 flex justify-between text-xs text-emerald-900 dark:text-emerald-200 font-semibold">
                    <span className="inline-flex items-center gap-2"><ShieldCheck className="w-4 h-4 text-emerald-600 dark:text-emerald-400" /> Kiểm định bảo mật đạt: {detail.leaked_fields_count} trường nhạy cảm rò rỉ</span>
                    <span className="font-mono">Lưu tạm bộ nhớ: {detail.ttl_seconds}s</span>
                  </div>
                  <div className="flex flex-wrap gap-1.5">{detail.tokens_masked.map((tok) => <span key={tok} className="font-mono text-[11px] font-semibold px-2 py-0.5 rounded bg-vnpt-ice text-vnpt-blue dark:text-sky-200 border border-blue-200 dark:border-sky-800">{tok}</span>)}</div>
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                    <div className="rounded-xl border border-amber-200 dark:border-amber-800/60 bg-amber-50/40 dark:bg-amber-950/20 overflow-hidden"><div className="px-3 py-2 border-b border-amber-200 dark:border-amber-800/60 text-[11px] font-bold text-amber-800 dark:text-amber-300">Dữ liệu gốc tại doanh nghiệp</div><pre className="p-3 text-[11px] font-mono whitespace-pre-wrap break-all max-h-96 overflow-auto">{JSON.stringify(detail.raw_internal, null, 2)}</pre></div>
                    <div className="rounded-xl border border-emerald-200 dark:border-emerald-800/60 bg-emerald-50/40 dark:bg-emerald-950/20 overflow-hidden"><div className="px-3 py-2 border-b border-emerald-200 dark:border-emerald-800/60 text-[11px] font-bold text-emerald-800 dark:text-emerald-300">Gói tin đã ẩn danh gửi tới AI</div><pre className="p-3 text-[11px] font-mono whitespace-pre-wrap break-all max-h-96 overflow-auto">{JSON.stringify(detail.masked_outbound, null, 2)}</pre></div>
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
