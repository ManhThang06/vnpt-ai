"use client";

import * as React from "react";
import { CheckCircle2, ChevronDown, ChevronRight, ShieldAlert, ShieldCheck } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { actorLabel, auditActionLabel, entityTypeLabel, formatDateTimeVN } from "@/lib/format";
import { enterpriseApi } from "@/services/enterpriseApi";
import type { AuditLogRow, AuditVerification } from "@/types/enterprise";

export function AuditCenterView() {
  const [logs, setLogs] = React.useState<AuditLogRow[]>([]);
  const [verification, setVerification] = React.useState<AuditVerification | null>(null);
  const [checking, setChecking] = React.useState(false);
  const [expanded, setExpanded] = React.useState<number | null>(null);

  const load = async (notify = true) => {
    setChecking(true);
    try {
      const res = await enterpriseApi.getAuditLogs(true);
      setLogs(res.logs);
      setVerification(res.verification);
      if (notify && res.verification) {
        if (res.verification.chain_valid) toast.success(res.verification.message_vi);
        else toast.error(res.verification.message_vi);
      }
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Không tải được audit log.");
    } finally { setChecking(false); }
  };

  React.useEffect(() => { load(false); }, []);

  return (
    <div className="space-y-5">
      <div className="panel-card rounded-xl p-5 shadow-card flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-bold">Kiểm toán Bất biến (Hash-Chained SHA-256)</h1>
          <p className="text-sm text-slate-600 dark:text-slate-300 mt-1">
            Mọi thao tác tải hóa đơn, điều chỉnh đối soát, khóa rủi ro, ký lô và xuất CSV đều được liên kết mã băm bảo mật chống chỉnh sửa.
          </p>
        </div>
        <Button disabled={checking} onClick={() => load(true)}><ShieldCheck className="w-4 h-4" /> {checking ? "Đang xác minh..." : "Kiểm tra chuỗi SHA-256"}</Button>
      </div>

      {verification ? (
        <div className={`rounded-xl p-4 border flex items-center gap-3 text-sm ${verification.chain_valid ? "bg-lane-green-bg border-lane-green-border text-emerald-900 dark:text-emerald-200" : "bg-lane-red-bg border-lane-red-border text-red-900 dark:text-red-200"}`}>
          {verification.chain_valid ? <CheckCircle2 className="w-5 h-5 text-emerald-600 dark:text-emerald-400 shrink-0" /> : <ShieldAlert className="w-5 h-5 text-red-600 dark:text-red-400 shrink-0" />}
          <div className="min-w-0"><div className="font-bold">{verification.message_vi}</div><div className="font-mono text-[11px] opacity-80 truncate">Mã băm hiện tại: {verification.head_hash}</div></div>
        </div>
      ) : null}

      <div className="panel-card rounded-xl shadow-card overflow-x-auto">
        <table className="w-full text-xs border-collapse">
          <thead>
            <tr className="bg-slate-50 dark:bg-slate-900/60 border-b border-slate-200 dark:border-slate-800 text-[11px] font-semibold uppercase text-slate-500">
              <th className="py-3 pl-3 w-7" /><th className="py-3 px-2 text-left">#</th><th className="py-3 px-2 text-left">Thời gian</th><th className="py-3 px-2 text-left">Người thực hiện</th><th className="py-3 px-2 text-left">Hành động</th><th className="py-3 px-2 text-left">Đối tượng</th><th className="py-3 pl-2 pr-3 text-left">Chuỗi băm</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
            {logs.map((r) => (
              <React.Fragment key={r.log_id}>
                <tr onClick={() => setExpanded(expanded === r.log_id ? null : r.log_id)} className="cursor-pointer hover:bg-slate-50/70 dark:hover:bg-slate-800/30">
                  <td className="pl-3 text-slate-400">{expanded === r.log_id ? <ChevronDown className="w-3.5 h-3.5" /> : <ChevronRight className="w-3.5 h-3.5" />}</td>
                  <td className="px-2 py-2.5 font-mono text-slate-500 dark:text-slate-400">#{r.log_id}</td>
                  <td className="px-2 py-2.5 font-mono whitespace-nowrap">{formatDateTimeVN(r.created_at)}</td>
                  <td className="px-2 py-2.5 whitespace-nowrap"><strong>{actorLabel(r.actor_id, r.actor_role)}</strong></td>
                  <td className="px-2 py-2.5 whitespace-nowrap"><span className="inline-flex px-2 py-0.5 rounded bg-vnpt-ice text-vnpt-navy dark:text-sky-200 font-semibold text-[10px] whitespace-nowrap">{auditActionLabel(r.action)}</span></td>
                  <td className="px-2 py-2.5 whitespace-nowrap">{entityTypeLabel(r.entity_type)} · <span className="font-mono">{r.entity_id === "org_demo" ? "VNT-0108999888" : r.entity_id}</span></td>
                  <td className="pl-2 pr-3 py-2.5 font-mono text-[10px] text-slate-500 dark:text-slate-400 whitespace-nowrap">{r.prev_hash.slice(0, 6)}… → <span className="text-emerald-700 dark:text-emerald-400 font-semibold">{r.entry_hash.slice(0, 8)}…</span></td>
                </tr>
                {expanded === r.log_id ? (
                  <tr className="bg-slate-50/80 dark:bg-slate-900/60"><td colSpan={7} className="px-10 py-3"><pre className="font-mono text-[11px] whitespace-pre-wrap break-all">{JSON.stringify(JSON.parse(r.diff_json || "{}"), null, 2)}</pre></td></tr>
                ) : null}
              </React.Fragment>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
