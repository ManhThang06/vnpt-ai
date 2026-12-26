"use client";

import * as React from "react";
import { ArrowRight, Lock, Search, Sparkles } from "lucide-react";
import { MarkdownMessage } from "@/components/MarkdownMessage";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { formatVND, laneLabel } from "@/lib/format";
import { enterpriseApi } from "@/services/demoService";
import type { CopilotResponse, Role } from "@/types/enterprise";

interface Props {
  open: boolean;
  role: Role;
  initialResult?: CopilotResponse | null;
  onClose: () => void;
  onSwitchRole: (role: Role) => void;
  onOpenXRay: (reqId: string) => void;
  onOpenPrivacyTrace: (traceId: string) => void;
}

const SUGGESTIONS = [
  "Phòng Kinh doanh còn bao nhiêu ngân sách quý này và vừa chặn rủi ro bao nhiêu tiền?",
  "Tổng ngân sách toàn công ty còn lại bao nhiêu?",
  "Khoản chi hợp lệ cao nhất hiện tại là gì?",
];

export function OmnibarModal({ open, role, initialResult, onClose, onSwitchRole, onOpenXRay, onOpenPrivacyTrace }: Props) {
  const [query, setQuery] = React.useState("");
  const [loading, setLoading] = React.useState(false);
  const [result, setResult] = React.useState<CopilotResponse | null>(initialResult || null);

  React.useEffect(() => { if (initialResult) setResult(initialResult); }, [initialResult]);

  const ask = async (text: string) => {
    if (!text.trim()) return;
    setLoading(true);
    try { setResult(await enterpriseApi.askCopilot(text.trim(), role)); }
    finally { setLoading(false); }
  };

  return (
    <Dialog open={open} onOpenChange={(o) => { if (!o) onClose(); }}>
      <DialogContent className="max-w-2xl p-0">
        <div className="flex items-center gap-3 px-4 py-3 pr-12 border-b border-slate-200 dark:border-slate-800">
          <Search className="w-4 h-4 text-vnpt-blue shrink-0" />
          <input value={query} onChange={(e) => setQuery(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter") ask(query); }} placeholder="Hỏi nhanh ngân sách CFO, rủi ro đã chặn (Zero-PII)..." className="flex-1 bg-transparent text-sm focus:outline-none" />
          <Button size="sm" disabled={loading} onClick={() => ask(query)}>{loading ? "Đang tra..." : "Hỏi"}</Button>
        </div>
        <div className="p-4 space-y-4 max-h-[70vh] overflow-y-auto">
          <div className="flex flex-wrap gap-1.5">
            {SUGGESTIONS.map((q) => (
              <button key={q} type="button" onClick={() => { setQuery(q); ask(q); }} className="text-left text-xs px-2.5 py-1.5 rounded-lg bg-slate-100 dark:bg-slate-800 hover:bg-vnpt-ice hover:text-vnpt-blue transition-ui">{q}</button>
            ))}
          </div>
          <div className="flex items-center gap-2 text-xs text-slate-500">
            <span>Chuyển vai:</span>
            {(["REQUESTER", "CHECKER", "APPROVER"] as Role[]).map((r) => (
              <button key={r} type="button" onClick={() => { onSwitchRole(r); onClose(); }} className="px-2 py-1 rounded border border-slate-200 dark:border-slate-700 hover:border-vnpt-blue hover:text-vnpt-blue">{r === "REQUESTER" ? "Nhân viên" : r === "CHECKER" ? "Kế toán" : "CFO"}</button>
            ))}
          </div>
          {result ? (
            <div className="rounded-xl border border-blue-200 bg-vnpt-tint/60 dark:bg-slate-900 p-4 space-y-3">
              <div className="flex justify-between text-[11px]">
                <span className="inline-flex items-center gap-1 font-semibold text-vnpt-blue"><Sparkles className="w-3.5 h-3.5" /> Dữ liệu sổ cái nội bộ (0% ảo giác)</span>
                <button type="button" onClick={() => onOpenPrivacyTrace(result.privacy_trace_id)} className="inline-flex items-center gap-1 font-semibold text-emerald-700 hover:underline"><Lock className="w-3 h-3" /> Soi trace Zero-PII</button>
              </div>
              <MarkdownMessage content={result.answer_vi} />
              <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#111A2C]">
                <table className="w-full text-xs tabular-nums">
                  <thead><tr className="bg-slate-50 dark:bg-slate-800 text-slate-500"><th className="py-2 px-3 text-left">Phòng ban</th><th className="py-2 px-3 text-right">Dự toán</th><th className="py-2 px-3 text-right">Đã chi</th><th className="py-2 px-3 text-right">Còn lại</th><th className="py-2 px-3 text-right">%</th></tr></thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                    {result.table.map((row) => (
                      <tr key={row.dept_name}><td className="py-2 px-3 font-semibold">{row.dept_name}</td><td className="py-2 px-3 text-right">{formatVND(row.budget_quarterly)}</td><td className="py-2 px-3 text-right">{formatVND(row.budget_spent)}</td><td className="py-2 px-3 text-right font-bold text-vnpt-blue">{formatVND(row.budget_remaining)}</td><td className="py-2 px-3 text-right">{row.utilization_pct}%</td></tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="flex flex-wrap gap-1.5">
                {result.drill_links.map((dl) => (
                  <button key={dl.req_id} type="button" onClick={() => { onOpenXRay(dl.req_id); onClose(); }} className="inline-flex items-center gap-1 text-[11px] px-2.5 py-1 rounded bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 hover:border-vnpt-blue">
                    {dl.label} · {laneLabel(dl.lane)} <ArrowRight className="w-3 h-3 text-vnpt-blue" />
                  </button>
                ))}
              </div>
              <div className="text-[11px] text-slate-500 border-t border-blue-100 dark:border-slate-800 pt-2">{result.ai_note_vi}</div>
            </div>
          ) : null}
        </div>
      </DialogContent>
    </Dialog>
  );
}
