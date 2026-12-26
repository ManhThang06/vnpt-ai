"use client";

import * as React from "react";
import { AlertTriangle, ArrowRight, CheckCircle2, Eye, Layers, ShieldAlert, Sparkles } from "lucide-react";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { formatVND, laneLabel, sourceLabel, statusLabel } from "@/lib/format";
import { enterpriseApi } from "@/services/demoService";
import type { Lane, Role, WorkspaceState } from "@/types/enterprise";

interface Props {
  state: WorkspaceState;
  onRefresh: () => Promise<void>;
  onOpenXRay: (reqId: string) => void;
  onSwitchRole: (role: Role) => void;
  onRunScenario: (id: string) => Promise<void>;
}

export function CheckerView({ state, onRefresh, onOpenXRay, onSwitchRole, onRunScenario }: Props) {
  const [laneFilter, setLaneFilter] = React.useState<Lane | "ALL">("ALL");
  const [selected, setSelected] = React.useState<string[]>([]);
  const [busy, setBusy] = React.useState(false);

  const greenIds = React.useMemo(
    () => state.requests.filter((r) => r.lane === "GREEN" && (r.status === "SUBMITTED" || r.status === "CHECKER_VERIFIED")).map((r) => r.req_id),
    [state.requests]
  );
  const rows = React.useMemo(
    () => (laneFilter === "ALL" ? state.requests : state.requests.filter((r) => r.lane === laneFilter)),
    [state.requests, laneFilter]
  );

  const submitBatch = async (ids: string[]) => {
    if (!ids.length) {
      toast.warning("Chưa có hồ sơ Làn Xanh sẵn sàng gom lô.");
      return;
    }
    setBusy(true);
    try {
      const b = await enterpriseApi.createBatch(`Lô chi Làn Xanh (${ids.length} khoản)`, ids);
      setSelected([]);
      await onRefresh();
      toast.success(`Đã gom lô ${b.batch_id} (${formatVND(b.total_amount)}) trình CFO ký duyệt.`);
      onSwitchRole("APPROVER");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Không lập được lô.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-5">
      <div className="panel-card rounded-xl p-5 shadow-card flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div>
          <Badge variant="blue" className="mb-2"><Layers className="w-3 h-3" /> Kế toán công nợ · Trần Quốc Bảo (3-Way Match)</Badge>
          <h1 className="text-xl font-bold">Hàng đợi phân làn thông minh & Document X-Ray</h1>
          <p className="text-sm text-slate-600 dark:text-slate-300 mt-1">
            Chứng từ khớp PO tự vào <strong>Làn Xanh</strong> để gom lô 1 chạm; ca lệch/rủi ro được tách riêng để soi trực tiếp trên bản gốc.
          </p>
        </div>
        <div className="flex flex-wrap gap-2 shrink-0">
          <Button variant="secondary" size="sm" onClick={() => onRunScenario("kb2")}><Sparkles className="w-3.5 h-3.5" /> Nạp XML chuẩn (KB2)</Button>
          <Button variant="destructive" size="sm" onClick={() => onRunScenario("kb3")}><ShieldAlert className="w-3.5 h-3.5" /> Thử bẫy BEC/Đổi STK (KB3)</Button>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
        {(
          [
            { lane: "GREEN" as Lane, title: "Làn Xanh · Sẵn sàng gom lô", sub: "Khớp PO & định mức", Icon: CheckCircle2, cls: "text-lane-green", active: "bg-lane-green-bg border-lane-green ring-2 ring-emerald-200" },
            { lane: "AMBER" as Lane, title: "Làn Vàng · Cần làm rõ", sub: "Vượt nhẹ / thiếu PO", Icon: AlertTriangle, cls: "text-lane-amber", active: "bg-lane-amber-bg border-lane-amber ring-2 ring-amber-200" },
            { lane: "RED" as Lane, title: "Làn Đỏ · Cảnh báo rủi ro", sub: "Nghi đổi STK, BEC, lệnh ẩn", Icon: ShieldAlert, cls: "text-lane-red", active: "bg-lane-red-bg border-lane-red ring-2 ring-red-200" },
          ] as const
        ).map(({ lane, title, sub, Icon, cls, active }) => (
          <button
            key={lane}
            type="button"
            onClick={() => setLaneFilter(lane)}
            className={`text-left rounded-xl p-4 border shadow-card transition-ui ${laneFilter === lane ? active : "panel-card hover:border-vnpt-blue/50"}`}
          >
            <div className="flex items-center justify-between text-xs font-semibold"><span className={cls}>{title}</span><Icon className={`w-4 h-4 ${cls}`} /></div>
            <div className="text-2xl font-bold tabular-nums mt-1">{state.lane_counts[lane]}</div>
            <div className="text-[11px] text-slate-500 mt-0.5">{sub}</div>
          </button>
        ))}
        <div className="rounded-xl p-4 bg-gradient-to-br from-vnpt-navy to-vnpt-blue text-white shadow-card flex flex-col justify-between">
          <div className="text-xs text-sky-100 font-medium">Làn Xanh duyệt lô nhanh</div>
          <Button variant="outline" size="sm" disabled={busy || !greenIds.length} onClick={() => submitBatch(greenIds)} className="mt-2 bg-white text-vnpt-navy border-white hover:bg-vnpt-ice">
            Gom tất cả ({greenIds.length}) → CFO <ArrowRight className="w-3.5 h-3.5" />
          </Button>
        </div>
      </div>

      <div className="panel-card rounded-xl shadow-card overflow-hidden">
        <div className="px-5 py-3 border-b border-slate-200 dark:border-slate-800 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Button variant={laneFilter === "ALL" ? "default" : "ghost"} size="sm" onClick={() => setLaneFilter("ALL")}>
              Tất cả ({state.requests.length})
            </Button>
            <span className="text-xs text-slate-500">Hiển thị {rows.length} hồ sơ</span>
          </div>
          {selected.length > 0 ? (
            <Button size="sm" disabled={busy} onClick={() => submitBatch(selected)}>
              Lập lô {selected.length} mục đã chọn <ArrowRight className="w-3.5 h-3.5" />
            </Button>
          ) : null}
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm border-collapse">
            <thead>
              <tr className="bg-slate-50 dark:bg-slate-900/60 border-b border-slate-200 dark:border-slate-800 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                <th className="py-3 pl-4 pr-2 w-9" />
                <th className="py-3 px-3 text-left">Mã</th>
                <th className="py-3 px-3 text-left">Nhà cung cấp / NV</th>
                <th className="py-3 px-3 text-left">Phòng ban</th>
                <th className="py-3 px-3 text-right">Số tiền đề nghị</th>
                <th className="py-3 px-3 text-left">Phân làn</th>
                <th className="py-3 px-3 text-left">Nguồn</th>
                <th className="py-3 px-3 text-left">Trạng thái</th>
                <th className="py-3 pl-3 pr-4 text-right">Soi gốc</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {rows.map((r) => (
                <tr key={r.req_id} className={`h-12 transition-ui ${r.lane === "RED" ? "bg-red-50/40 dark:bg-red-950/15" : "hover:bg-slate-50/70 dark:hover:bg-slate-800/30"}`}>
                  <td className="pl-4 pr-2">
                    <input type="checkbox" disabled={!greenIds.includes(r.req_id)} checked={selected.includes(r.req_id)} onChange={() => setSelected((p) => (p.includes(r.req_id) ? p.filter((i) => i !== r.req_id) : [...p, r.req_id]))} className="rounded border-slate-300" />
                  </td>
                  <td className="px-3 font-mono text-xs text-slate-500 whitespace-nowrap">{r.req_id}</td>
                  <td className="px-3">
                    <div className="font-semibold leading-tight">{r.recipient_name}</div>
                    <div className="text-[11px] text-slate-500 font-mono">
                      {r.invoice_number || r.po_number || "Không số HĐ"}
                      {r.ekyc_required ? <span className="ml-2 font-sans font-semibold text-vnpt-blue">· TT 50/2024</span> : null}
                    </div>
                  </td>
                  <td className="px-3 text-xs text-slate-600 dark:text-slate-300 whitespace-nowrap">{r.dept_name}</td>
                  <td className="px-3 text-right tabular-nums whitespace-nowrap">
                    <div className="font-bold">{formatVND(r.amount_requested)}</div>
                    {r.policy_overage > 0 ? <div className="text-[11px] text-amber-600">Hợp lệ: {formatVND(r.amount_eligible)}</div> : null}
                  </td>
                  <td className="px-3 whitespace-nowrap">
                    <Badge variant={r.lane === "RED" ? "red" : r.lane === "AMBER" ? "amber" : "green"}>{laneLabel(r.lane)}</Badge>
                  </td>
                  <td className="px-3 text-xs text-slate-500 whitespace-nowrap">{sourceLabel(r.source_type)}</td>
                  <td className="px-3 text-xs font-medium whitespace-nowrap">{statusLabel(r.status)}</td>
                  <td className="pl-3 pr-4 text-right whitespace-nowrap">
                    <Button variant="secondary" size="sm" onClick={() => onOpenXRay(r.req_id)}><Eye className="w-3.5 h-3.5" /> X-Ray</Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
