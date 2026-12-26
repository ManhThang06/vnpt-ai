"use client";

import * as React from "react";
import { CheckCircle2, Download, Fingerprint, KeyRound, ShieldCheck } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { formatVND } from "@/lib/format";
import { enterpriseApi, makeIntentId } from "@/services/demoService";
import type { BatchImpactPreview, PaymentBatch } from "@/types/enterprise";

interface Props {
  batch: PaymentBatch;
  selectedReqIds: string[];
  impact: BatchImpactPreview | null;
  onClose: () => void;
  onSigned: () => Promise<void>;
}

/**
 * ComplianceSignModal — Enterprise CFO batch signing modal.
 * Strictly renders Raw Draft DB fields + Argon2 PIN + VNPT eKYC/VNPT-CA Sandbox.
 */
export function ComplianceSignModal({ batch, selectedReqIds, impact, onClose, onSigned }: Props) {
  const rawItems = React.useMemo(() => batch.items.filter((i) => selectedReqIds.includes(i.req_id)), [batch.items, selectedReqIds]);
  const rawTotal = React.useMemo(() => rawItems.reduce((sum, i) => sum + i.amount_eligible, 0), [rawItems]);
  const ekycRequired = Boolean(impact?.ekyc.ekyc_required ?? rawTotal >= 10_000_000);

  const [pin, setPin] = React.useState("");
  const [ekycDone, setEkycDone] = React.useState(false);
  const [submitting, setSubmitting] = React.useState(false);
  const [signIntentId] = React.useState(() => makeIntentId("sign"));
  const [receipt, setReceipt] = React.useState<{ ca_signature_ref: string; total_amount: number; digest?: string } | null>(null);

  const handleSign = async () => {
    if (ekycRequired && !ekycDone) {
      toast.warning("Vui lòng xác thực VNPT eKYC (Sandbox) theo Thông tư 50/2024/TT-NHNN.");
      return;
    }
    if (!pin.trim()) {
      toast.warning("Vui lòng nhập mã PIN CFO (gợi ý demo: 123456).");
      return;
    }
    setSubmitting(true);
    try {
      const res = await enterpriseApi.signBatch(batch.batch_id, {
        pin: pin.trim(),
        sign_intent_id: signIntentId,
        ekyc_confirmed: ekycDone,
        selected_req_ids: selectedReqIds,
      });
      setReceipt({ ca_signature_ref: res.ca_signature_ref, total_amount: res.total_amount, digest: res.ca_receipt?.payload_digest_sha256 });
      toast.success(res.message_vi);
      await onSigned();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Ký duyệt thất bại.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Dialog open onOpenChange={(o) => { if (!o && !submitting) onClose(); }}>
      <DialogContent className="p-0 max-h-[90vh] overflow-y-auto">
        <div className="h-1.5 w-full vnpt-accent-bar" />
        <div className="p-6 space-y-4">
          <DialogHeader>
            <DialogTitle>{receipt ? "Đã ký số lô thanh toán thành công" : "Xác nhận & Ký số lô chi (Dữ liệu gốc từ DB)"}</DialogTitle>
            <DialogDescription className="font-mono">{batch.batch_id}</DialogDescription>
          </DialogHeader>

          {receipt ? (
            <div className="space-y-4">
              <div className="rounded-xl bg-lane-green-bg border border-lane-green-border p-4 flex gap-3 text-sm">
                <CheckCircle2 className="w-6 h-6 text-lane-green shrink-0 mt-0.5" />
                <div className="space-y-1 text-emerald-900">
                  <div className="font-bold">Đã ghi sổ cái nguyên tử & ký số VNPT-CA (Sandbox)</div>
                  <div className="tabular-nums">Tổng giải ngân: <strong>{formatVND(receipt.total_amount)}</strong></div>
                  <div className="font-mono text-xs">{receipt.ca_signature_ref}</div>
                  {receipt.digest ? <div className="font-mono text-[10px] break-all opacity-80">SHA-256: {receipt.digest}</div> : null}
                </div>
              </div>
              <div className="flex justify-end gap-2">
                <a href={`/api/export/misa?batch_id=${batch.batch_id}`} className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg border border-blue-200 bg-vnpt-tint text-vnpt-blue text-sm font-semibold hover:bg-vnpt-ice">
                  <Download className="w-4 h-4" /> Tải CSV MISA
                </a>
                <Button variant="navy" onClick={onClose}>Hoàn tất</Button>
              </div>
            </div>
          ) : (
            <div className="space-y-4">
              <div className="rounded-xl border border-slate-200 dark:border-slate-700 overflow-hidden">
                <div className="px-3.5 py-2 bg-slate-50 dark:bg-slate-800/60 text-[11px] font-bold text-slate-600 dark:text-slate-300">
                  Đối chiếu trực tiếp từ DB (Raw Draft Rendering — không qua LLM)
                </div>
                <div className="divide-y divide-slate-100 dark:divide-slate-800 max-h-40 overflow-y-auto">
                  {rawItems.map((it) => (
                    <div key={it.req_id} className="px-3.5 py-2 flex justify-between text-xs">
                      <div><div className="font-semibold">{it.recipient_name}</div><div className="font-mono text-slate-500">{it.recipient_account} · {it.bank_code}</div></div>
                      <span className="font-bold tabular-nums">{formatVND(it.amount_eligible)}</span>
                    </div>
                  ))}
                </div>
                <div className="px-3.5 py-2.5 bg-vnpt-ice dark:bg-sky-950/40 flex justify-between text-sm font-bold text-vnpt-navy dark:text-sky-200 tabular-nums">
                  <span>Tổng chi ({rawItems.length} lệnh)</span>
                  <span>{formatVND(rawTotal)}</span>
                </div>
              </div>

              {ekycRequired ? (
                <div className="rounded-xl border border-amber-300 bg-amber-50/70 dark:bg-amber-950/20 p-3.5 space-y-2">
                  <div className="text-xs font-semibold text-amber-900 dark:text-amber-200">Bắt buộc xác thực Thông tư 50/2024/TT-NHNN (≥ 10tr/lần hoặc ≥ 20tr/ngày)</div>
                  <Button variant={ekycDone ? "default" : "outline"} size="sm" className={ekycDone ? "w-full bg-emerald-600 hover:bg-emerald-700" : "w-full border-amber-400 text-amber-800"} onClick={() => setEkycDone(true)}>
                    <Fingerprint className="w-4 h-4" />
                    {ekycDone ? "Đã xác thực VNPT eKYC (Sandbox)" : "Xác thực khuôn mặt VNPT eKYC (Sandbox)"}
                  </Button>
                </div>
              ) : null}

              <div>
                <label className="block text-xs font-semibold mb-1.5">Mã PIN xác thực CFO (demo: <span className="font-mono">123456</span>)</label>
                <div className="relative">
                  <KeyRound className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                  <Input type="password" value={pin} onChange={(e) => setPin(e.target.value)} placeholder="Nhập mã PIN 6 số" className="pl-9 font-mono tracking-widest" />
                </div>
              </div>

              <div className="flex justify-end gap-2 pt-1">
                <Button variant="outline" onClick={onClose}>Hủy</Button>
                <Button variant="navy" disabled={submitting} onClick={handleSign}>
                  <ShieldCheck className="w-4 h-4" /> {submitting ? "Đang ký số..." : "Ký số VNPT-CA (Sandbox)"}
                </Button>
              </div>
            </div>
          )}
        </div>
      </DialogContent>
    </Dialog>
  );
}
