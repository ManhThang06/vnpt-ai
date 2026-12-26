"use client";

import * as React from "react";
import { AlertTriangle, CheckCircle2, Edit3, FileCode2, Lock, Save, ShieldAlert, X, ZoomIn, ZoomOut } from "lucide-react";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { actorLabel, auditActionLabel, formatVND, laneHeadline, laneLabel, sourceLabel } from "@/lib/format";
import { apiUrl, enterpriseApi } from "@/services/enterpriseApi";
import type { EvidenceHighlight, Role, XRayPayload } from "@/types/enterprise";

interface Props {
  role: Role;
  reqId: string | null;
  onClose: () => void;
  onChanged: () => Promise<void>;
  onOpenPrivacyTrace?: (traceId: string) => void;
}

const actorIdForRole = (r: Role) => (r === "REQUESTER" ? "emp_req" : r === "CHECKER" ? "emp_chk" : "emp_cfo");

const boxCls = (sev: "green" | "amber" | "red", active: boolean) =>
  sev === "red"
    ? active ? "border-red-600 bg-red-500/25 ring-2 ring-red-400" : "border-red-500 bg-red-500/10 hover:bg-red-500/20"
    : sev === "amber"
    ? active ? "border-amber-500 bg-amber-400/25 ring-2 ring-amber-300" : "border-amber-500 bg-amber-400/10 hover:bg-amber-400/20"
    : active ? "border-emerald-600 bg-emerald-500/25 ring-2 ring-emerald-300" : "border-emerald-500 bg-emerald-500/10 hover:bg-emerald-500/20";

export function DocumentXRayDrawer({ role, reqId, onClose, onChanged, onOpenPrivacyTrace }: Props) {
  const [data, setData] = React.useState<XRayPayload | null>(null);
  const [loading, setLoading] = React.useState(false);
  const [zoom, setZoom] = React.useState(1);
  const [activeField, setActiveField] = React.useState<string | null>(null);
  const [editing, setEditing] = React.useState(false);
  const [saving, setSaving] = React.useState(false);
  const [form, setForm] = React.useState({ recipient_name: "", recipient_account: "", bank_code: "", amount_requested: "", po_number: "", reason: "" });

  React.useEffect(() => {
    if (!reqId) { setData(null); return; }
    let cancel = false;
    setLoading(true); setActiveField(null); setEditing(false); setZoom(1);
    enterpriseApi.getXRay(reqId).then((res) => {
      if (cancel) return;
      setData(res);
      setForm({
        recipient_name: res.request.recipient_name,
        recipient_account: res.request.recipient_account,
        bank_code: res.request.bank_code,
        amount_requested: String(res.request.amount_requested),
        po_number: res.request.po_number || String(res.document?.extracted?.po_number || ""),
        reason: "",
      });
    }).catch((err) => {
      if (!cancel) toast.error(err instanceof Error ? err.message : "Không tải được X-Ray.");
    }).finally(() => { if (!cancel) setLoading(false); });
    return () => { cancel = true; };
  }, [reqId]);

  if (!reqId) return null;

  const saveEdit = async () => {
    if (form.reason.trim().length < 3) { toast.warning("Bắt buộc nhập lý do chỉnh sửa (≥ 3 ký tự)."); return; }
    setSaving(true);
    try {
      const updated = await enterpriseApi.inlineEdit(reqId, {
        ...form,
        amount_requested: Number(form.amount_requested),
        reason: form.reason.trim(),
        actor_id: actorIdForRole(role),
        actor_role: role,
      });
      setData(updated); setEditing(false); setForm((f) => ({ ...f, reason: "" }));
      await onChanged();
      toast.success("Đã cập nhật chứng từ & lưu vết Audit SHA-256.");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Lưu thất bại.");
    } finally { setSaving(false); }
  };

  const decide = async (action: "VERIFY" | "CLARIFY" | "BLOCK") => {
    try {
      await enterpriseApi.decideRequest(reqId, action, `Thao tác từ Document X-Ray (${action})`, actorIdForRole(role), role);
      await onChanged();
      setData(await enterpriseApi.getXRay(reqId));
      toast.success(action === "VERIFY" ? "Đã xác nhận hồ sơ sạch." : action === "BLOCK" ? "Đã khóa & báo cáo rủi ro cao." : "Đã yêu cầu bổ sung thông tin.");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Thao tác thất bại.");
    }
  };

  const isXml = data?.document?.source_format === "VNPT_INVOICE_XML";
  const isImage = data?.document && !isXml && /\.(png|jpg|jpeg|webp)$/i.test(data.document.file_name);
  const highlights: EvidenceHighlight[] = data?.evidence_highlights || [];
  const xmlFieldCls = (fld: string) =>
    `flex justify-between items-center gap-2 rounded-lg px-2.5 py-1.5 cursor-pointer transition-ui border ${
      activeField === fld
        ? "border-vnpt-blue bg-vnpt-ice text-vnpt-navy ring-2 ring-vnpt-blue/30"
        : "border-transparent hover:bg-slate-50"
    }`;
  const canEdit =
    data &&
    data.request.status !== "APPROVED_PAID" &&
    (role === "CHECKER" || (role === "REQUESTER" && (data.request.status === "SUBMITTED" || data.request.status === "CLARIFY_NEEDED")));

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-slate-900/45 backdrop-blur-[1px]">
      <div role="dialog" aria-modal="true" aria-label="Document X-Ray" className="w-full max-w-6xl bg-white dark:bg-[#0F172A] h-full shadow-drawer flex flex-col">
        <div className="px-6 py-4 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between gap-4">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-mono text-xs text-slate-500">{reqId}</span>
              {data ? (
                <Badge variant={data.request.lane === "RED" ? "red" : data.request.lane === "AMBER" ? "amber" : "green"}>
                  {data.request.lane === "RED" ? <ShieldAlert className="w-3 h-3" /> : data.request.lane === "AMBER" ? <AlertTriangle className="w-3 h-3" /> : <CheckCircle2 className="w-3 h-3" />}
                  {laneLabel(data.request.lane)} · {laneHeadline(data.request.lane)}
                </Badge>
              ) : null}
            </div>
            <h2 className="text-base font-bold truncate mt-1">Document X-Ray — {data?.request.recipient_name || "Đang tải..."}</h2>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            {data?.request.privacy_trace_id && onOpenPrivacyTrace ? (
              <Button variant="secondary" size="sm" onClick={() => onOpenPrivacyTrace(data.request.privacy_trace_id!)}><Lock className="w-3.5 h-3.5" /> Soi Zero-PII</Button>
            ) : null}
            <Button variant="ghost" size="icon" onClick={onClose}><X className="w-5 h-5" /></Button>
          </div>
        </div>

        {loading || !data ? (
          <div className="flex-1 flex items-center justify-center text-sm text-slate-500">Đang tải chứng từ & tọa độ đối chiếu...</div>
        ) : (
          <div className="flex-1 grid grid-cols-1 lg:grid-cols-12 min-h-0">
            <div className="lg:col-span-6 border-r border-slate-200 dark:border-slate-800 bg-slate-100/80 dark:bg-slate-950/60 flex flex-col min-h-0">
              <div className="px-4 py-2 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between text-xs bg-white/80 dark:bg-slate-900/60">
                <span className="font-semibold truncate">{data.document?.file_name || "Chứng từ gốc"} · {sourceLabel(data.request.source_type)}</span>
                <div className="flex items-center gap-1">
                  <button type="button" onClick={() => setZoom((z) => Math.max(0.8, Number((z - 0.25).toFixed(2))))} className="p-1 rounded hover:bg-slate-200"><ZoomOut className="w-4 h-4" /></button>
                  <span className="font-mono w-12 text-center tabular-nums">{Math.round(zoom * 100)}%</span>
                  <button type="button" onClick={() => setZoom((z) => Math.min(1.75, Number((z + 0.25).toFixed(2))))} className="p-1 rounded hover:bg-slate-200"><ZoomIn className="w-4 h-4" /></button>
                </div>
              </div>
              <div className="flex-1 overflow-auto p-4 flex justify-center items-start">
                <div style={{ width: `${Math.round(zoom * 100)}%`, maxWidth: zoom === 1 ? 540 : undefined }} className="relative bg-white rounded-lg shadow-md border border-slate-200 overflow-hidden shrink-0">
                  {isImage ? (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img src={apiUrl(data.document!.file_url)} alt={data.document!.file_name} className="w-full h-auto block select-none" />
                  ) : isXml ? (
                    <div className="p-6 text-slate-900 aspect-[3/4] flex flex-col justify-between bg-white">
                      <div>
                        <div className="h-2 w-full vnpt-accent-bar rounded-full mb-4" />
                        <div className="flex justify-between gap-2 mb-5">
                          <div>
                            <div className="inline-flex items-center gap-1.5 text-xs font-bold text-vnpt-blue"><FileCode2 className="w-4 h-4" /> HÓA ĐƠN ĐIỆN TỬ XML — VNPT INVOICE</div>
                            <div className="text-[11px] text-slate-500">Cấu trúc &lt;HDon&gt;&lt;DLHDon&gt;</div>
                          </div>
                          <button type="button" onClick={() => setActiveField("invoice_no")} className={`text-right text-xs font-mono rounded-lg px-2.5 py-1 border cursor-pointer transition-ui ${activeField === "invoice_no" ? "border-vnpt-blue bg-vnpt-ice ring-2 ring-vnpt-blue/30" : "border-slate-200 hover:border-vnpt-blue"}`}>
                            <div>{data.document?.invoice_symbol}</div>
                            <div className="font-bold">#{data.document?.invoice_no}</div>
                          </button>
                        </div>
                        <div className="space-y-1 text-xs border-y border-slate-200 py-3">
                          <button type="button" onClick={() => setActiveField("vendor_name")} className={`w-full ${xmlFieldCls("vendor_name")}`}><span className="text-slate-500">Đơn vị bán:</span><span className="font-bold text-right">{data.document?.extracted.vendor_name}</span></button>
                          <button type="button" onClick={() => setActiveField("vendor_tax_id")} className={`w-full ${xmlFieldCls("vendor_tax_id")}`}><span className="text-slate-500">MST:</span><span className="font-mono font-semibold">{data.document?.extracted.vendor_tax_id}</span></button>
                          <button type="button" onClick={() => setActiveField("po_number")} className={`w-full ${xmlFieldCls("po_number")}`}><span className="text-slate-500">Số PO:</span><span className="font-mono font-semibold text-vnpt-blue">{data.document?.extracted.po_number || "—"}</span></button>
                          <button type="button" onClick={() => setActiveField("recipient_account")} className={`w-full ${xmlFieldCls("recipient_account")}`}><span className="text-slate-500">STK nhận:</span><span className="font-mono font-semibold">{data.document?.extracted.recipient_account} ({data.document?.extracted.bank_code})</span></button>
                        </div>
                        <div className="mt-4 space-y-2">
                          {(data.document?.extracted.line_items || []).map((li, i) => (
                            <div key={i} className="flex justify-between text-xs bg-slate-50 rounded p-2.5 border border-slate-200">
                              <span>{li.name}</span><span className="font-bold tabular-nums">{formatVND(li.amount)}</span>
                            </div>
                          ))}
                        </div>
                      </div>
                      <button type="button" onClick={() => setActiveField("total_amount")} className={`w-full border-t-2 border-emerald-500 rounded-lg px-3 pt-3 pb-2 flex justify-between items-baseline cursor-pointer transition-ui ${activeField === "total_amount" ? "bg-emerald-50 ring-2 ring-emerald-400" : "hover:bg-emerald-50/50"}`}>
                        <span className="text-xs font-semibold text-slate-600">Tổng thanh toán:</span>
                        <span className="text-lg font-bold text-emerald-700 tabular-nums">{formatVND(Number(data.document?.extracted.total_amount || data.request.amount_requested))}</span>
                      </button>
                    </div>
                  ) : (
                    <div className="p-10 text-center text-xs text-slate-500">Chưa có bản xem trước trực quan cho định dạng tệp này.</div>
                  )}
                  {isImage
                    ? highlights.map((h) => (
                        <button
                          key={h.field}
                          type="button"
                          onClick={() => setActiveField(activeField === h.field ? null : h.field)}
                          style={{ left: `${h.bbox[0]}%`, top: `${h.bbox[1]}%`, width: `${h.bbox[2]}%`, height: `${h.bbox[3]}%` }}
                          title={`${h.label_vi}: ${h.value}`}
                          className={`absolute border-2 rounded cursor-pointer transition-ui ${boxCls(h.severity, activeField === h.field)}`}
                        >
                          {activeField === h.field ? <span className="absolute -top-6 left-0 whitespace-nowrap text-[10px] font-bold px-1.5 py-0.5 rounded bg-slate-900 text-white shadow">{h.label_vi}</span> : null}
                        </button>
                      ))
                    : null}
                </div>
              </div>
            </div>

            <div className="lg:col-span-6 overflow-y-auto p-5 space-y-4">
              <div className={`rounded-xl p-4 border space-y-1.5 ${data.request.lane === "RED" ? "bg-lane-red-bg border-lane-red-border" : data.request.lane === "AMBER" ? "bg-lane-amber-bg border-lane-amber-border" : "bg-lane-green-bg border-lane-green-border"}`}>
                <div className="text-xs font-bold uppercase text-slate-800 dark:text-slate-100">{data.request.lane === "RED" ? "Phân tích cảnh báo rủi ro (Risk X-Ray)" : data.request.lane === "AMBER" ? "Điểm cần Kế toán làm rõ" : "Kết quả kiểm tra tự động"}</div>
                <ul className="space-y-1 text-sm text-slate-800 dark:text-slate-100">{data.reasons_vi.map((x, i) => <li key={i}>• {x}</li>)}</ul>
              </div>

              {data.bank_change_diff ? (
                <div className="rounded-xl border-2 border-red-300 dark:border-red-800 bg-red-50/70 dark:bg-red-950/25 p-4 space-y-2">
                  <div className="text-xs font-bold text-red-700 dark:text-red-300 uppercase">So sánh STK nhà cung cấp</div>
                  <div className="grid grid-cols-2 gap-3 text-xs">
                    <div className="bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 rounded-lg p-3 border border-emerald-200 dark:border-emerald-800"><div className="text-slate-500 dark:text-slate-400">Hồ sơ gốc xác minh</div><div className="font-mono font-bold text-emerald-700 dark:text-emerald-400 text-sm">{data.bank_change_diff.stored_account}</div><div className="font-semibold text-slate-800 dark:text-slate-100">{data.bank_change_diff.stored_bank}</div></div>
                    <div className="bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 rounded-lg p-3 border border-red-300 dark:border-red-800"><div className="text-slate-500 dark:text-slate-400">Trên chứng từ mới</div><div className="font-mono font-bold text-red-600 dark:text-red-400 text-sm">{data.bank_change_diff.incoming_account}</div><div className="font-semibold text-red-700 dark:text-red-300">{data.bank_change_diff.incoming_bank}</div></div>
                  </div>
                </div>
              ) : null}

              {highlights.length > 0 ? (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                  {highlights.map((h) => (
                    <button key={h.field} type="button" onClick={() => setActiveField(h.field)} className={`text-left rounded-lg border px-3 py-2 text-xs transition-ui ${activeField === h.field ? "border-vnpt-blue bg-vnpt-ice" : "border-slate-200 dark:border-slate-700 hover:border-vnpt-blue"}`}>
                      <div className="flex justify-between text-slate-500"><span>{h.label_vi}</span><span className={`w-2 h-2 rounded-full ${h.severity === "red" ? "bg-red-500" : h.severity === "amber" ? "bg-amber-500" : "bg-emerald-500"}`} /></div>
                      <div className="font-semibold truncate mt-0.5">{h.value}</div>
                    </button>
                  ))}
                </div>
              ) : null}

              {data.three_way_match ? (
                <div className="rounded-xl border border-slate-200 dark:border-slate-700 overflow-hidden text-xs">
                  <div className="px-3.5 py-2 bg-slate-50 dark:bg-slate-800/60 font-bold">Đối chiếu 3 chiều (Hóa đơn ↔ PO/Định mức ↔ Ngân sách)</div>
                  <div className="grid grid-cols-3 gap-2 p-3 tabular-nums">
                    <div><div className="text-slate-500">Hóa đơn</div><div className="font-bold">{formatVND(data.three_way_match.invoice_amount)}</div></div>
                    <div><div className="text-slate-500">{data.three_way_match.po_number || "PO"}</div><div className="font-bold">{data.three_way_match.po_amount != null ? formatVND(data.three_way_match.po_amount) : "Chưa có PO"}</div></div>
                    <div className="text-right"><div className="text-slate-500">Chênh lệch</div><div className={`font-bold ${data.three_way_match.variance_amount && Math.abs(data.three_way_match.variance_amount) > 10_000 ? "text-red-600" : "text-emerald-600"}`}>{data.three_way_match.variance_amount != null ? formatVND(data.three_way_match.variance_amount) : "—"}</div></div>
                  </div>
                </div>
              ) : null}

              <div className="rounded-xl border border-slate-200 dark:border-slate-700 p-4 space-y-2.5 text-xs">
                <div className="flex justify-between items-center">
                  <span className="font-bold">Điều chỉnh thông tin chứng từ (lưu vết SHA-256)</span>
                  {canEdit ? (
                    <button type="button" onClick={() => setEditing((e) => !e)} className="inline-flex items-center gap-1 font-semibold text-vnpt-blue dark:text-sky-300 hover:underline"><Edit3 className="w-3.5 h-3.5" /> {editing ? "Hủy" : "Sửa"}</button>
                  ) : null}
                </div>
                {editing ? (
                  <div className="space-y-2">
                    <div className="grid grid-cols-2 gap-2">
                      <input value={form.recipient_name} onChange={(e) => setForm((f) => ({ ...f, recipient_name: e.target.value }))} placeholder="NCC" className="rounded-lg border border-slate-300 dark:border-slate-600 px-2.5 py-1.5 bg-transparent" />
                      <input value={form.amount_requested} type="number" onChange={(e) => setForm((f) => ({ ...f, amount_requested: e.target.value }))} placeholder="Số tiền" className="rounded-lg border border-slate-300 dark:border-slate-600 px-2.5 py-1.5 tabular-nums bg-transparent" />
                      <input value={form.recipient_account} onChange={(e) => setForm((f) => ({ ...f, recipient_account: e.target.value }))} placeholder="STK" className="rounded-lg border border-slate-300 dark:border-slate-600 px-2.5 py-1.5 font-mono bg-transparent" />
                      <input value={form.po_number} onChange={(e) => setForm((f) => ({ ...f, po_number: e.target.value }))} placeholder="Số PO" className="rounded-lg border border-slate-300 dark:border-slate-600 px-2.5 py-1.5 font-mono bg-transparent" />
                    </div>
                    <input value={form.reason} onChange={(e) => setForm((f) => ({ ...f, reason: e.target.value }))} placeholder="Bắt buộc nhập lý do chỉnh sửa..." className="w-full rounded-lg border border-amber-300 bg-amber-50/40 dark:bg-slate-900 px-2.5 py-1.5" />
                    <Button size="sm" disabled={saving} onClick={saveEdit}><Save className="w-3.5 h-3.5" /> {saving ? "Đang lưu..." : "Lưu & kiểm tra lại"}</Button>
                  </div>
                ) : null}
                {data.history.slice(0, 4).map((h) => (
                  <div key={h.log_id} className="text-[11px] text-slate-500 flex justify-between border-t border-slate-100 dark:border-slate-800 pt-1.5">
                    <span><strong>{auditActionLabel(h.action)}</strong> bởi {actorLabel(h.actor_id, h.actor_role)}{h.diff?.reason ? ` — "${String(h.diff.reason)}"` : ""}</span>
                    <span className="font-mono">{h.created_at.slice(11, 19)}</span>
                  </div>
                ))}
              </div>

              {role === "CHECKER" ? (
                <div className="flex flex-wrap gap-2 pt-2 border-t border-slate-200 dark:border-slate-800">
                  <Button size="sm" className="flex-1 bg-emerald-600 hover:bg-emerald-700" disabled={data.request.lane === "RED" || data.request.status === "APPROVED_PAID"} onClick={() => decide("VERIFY")}>Chấp nhận trình lô</Button>
                  <Button size="sm" className="flex-1 bg-amber-500 hover:bg-amber-600" disabled={data.request.status === "APPROVED_PAID"} onClick={() => decide("CLARIFY")}>Yêu cầu bổ sung</Button>
                  <Button size="sm" variant="destructive" className="flex-1" disabled={data.request.status === "APPROVED_PAID"} onClick={() => decide("BLOCK")}>Khóa rủi ro</Button>
                </div>
              ) : (
                <div className="pt-2 border-t border-slate-200 dark:border-slate-800 text-[11px] text-slate-500 dark:text-slate-400">
                  Chế độ xem vai trò <strong>{role === "REQUESTER" ? "Nhân viên" : "CFO"}</strong> — chỉ Kế toán công nợ mới thực hiện xác nhận, yêu cầu bổ sung hoặc khóa rủi ro.
                </div>
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
