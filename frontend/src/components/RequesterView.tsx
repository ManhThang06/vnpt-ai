"use client";

import * as React from "react";
import { AlertTriangle, CheckCircle2, Clock, FileCode2, FileImage, Mic, MicOff, Send, ShieldAlert, Sparkles, UploadCloud, X } from "lucide-react";
import { toast } from "sonner";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { categoryLabel, formatVND, laneLabel, sourceLabel, statusLabel } from "@/lib/format";
import { enterpriseApi, makeIntentId } from "@/services/enterpriseApi";
import type { PaymentRequestItem, WorkspaceState } from "@/types/enterprise";

interface Props {
  state: WorkspaceState;
  onRefresh: () => Promise<void>;
  onOpenXRay: (reqId: string) => void;
}

const STEPS = ["Đã gửi", "Kế toán đối soát", "Chờ CFO ký", "Đã chi trả"];
const stepIdx = (s: PaymentRequestItem["status"]) => (s === "APPROVED_PAID" ? 3 : s === "IN_BATCH" ? 2 : s === "CHECKER_VERIFIED" ? 1 : 0);

export function RequesterView({ state, onRefresh, onOpenXRay }: Props) {
  const [files, setFiles] = React.useState<File[]>([]);
  const [dragging, setDragging] = React.useState(false);
  const [note, setNote] = React.useState("");
  const [category, setCategory] = React.useState("");
  const [reqType, setReqType] = React.useState("");
  const [poNumber, setPoNumber] = React.useState("");
  const [submitting, setSubmitting] = React.useState(false);
  const [listening, setListening] = React.useState(false);
  const [lastResult, setLastResult] = React.useState<{ count: number; total_eligible: number; total_overage: number; red_count: number; items: Array<{ req_id: string; recipient_name: string; amount_requested: number; lane?: string; extraction_status?: string; reasons_vi: string[] }> } | null>(null);
  const fileRef = React.useRef<HTMLInputElement | null>(null);
  const recRef = React.useRef<{ stop: () => void } | null>(null);

  const toggleVoice = async () => {
    if (listening && recRef.current) {
      recRef.current.stop();
      setListening(false);
      return;
    }
    const w = window as unknown as Record<string, (new () => { lang: string; continuous: boolean; interimResults: boolean; onresult: (e: { results: ArrayLike<{ 0: { transcript: string } }> }) => void; onerror: (ev?: { error?: string }) => void; onend: () => void; start: () => void; stop: () => void }) | undefined>;
    const SR = w.SpeechRecognition || w.webkitSpeechRecognition;
    if (SR) {
      try {
        const rec = new SR();
        rec.lang = "vi-VN";
        rec.continuous = false;
        rec.interimResults = true;
        rec.onresult = (e) => {
          let t = "";
          for (let i = 0; i < e.results.length; i += 1) t += e.results[i][0].transcript;
          setNote(t.trim());
        };
        rec.onerror = (ev) => {
          setListening(false);
          const code = ev?.error || "";
          if (code === "not-allowed" || code === "service-not-allowed") {
            toast.warning("Trình duyệt chưa cấp quyền micro. Vui lòng cho phép micro hoặc nhập ghi chú.");
          } else if (code === "audio-capture") {
            toast.warning("Không tìm thấy micro trên thiết bị. Bạn có thể nhập trực tiếp vào ô ghi chú.");
          } else if (code === "no-speech") {
            toast.info("Chưa nghe thấy giọng nói, hãy thử bấm Nói lại.");
          } else {
            toast.warning("Không nhận diện được giọng nói lúc này. Hãy nhập tay hoặc thử lại.");
          }
        };
        rec.onend = () => setListening(false);
        recRef.current = rec;
        setListening(true);
        rec.start();
        toast.info("Đang nghe tiếng Việt — bấm lại nút Nói để dừng.");
        return;
      } catch {
        setListening(false);
        toast.warning("Không khởi động được micro. Vui lòng nhập ghi chú trực tiếp.");
        return;
      }
    }
    if (typeof navigator !== "undefined" && navigator.mediaDevices?.getUserMedia && typeof MediaRecorder !== "undefined") {
      try {
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        const chunks: BlobPart[] = [];
        const mr = new MediaRecorder(stream);
        mr.ondataavailable = (ev) => { if (ev.data.size > 0) chunks.push(ev.data); };
        mr.onstop = async () => {
          stream.getTracks().forEach((t) => t.stop());
          setListening(false);
          try {
            const resp = await enterpriseApi.transcribeVoice(new Blob(chunks, { type: "audio/webm" }));
            if (resp.transcript) {
              setNote(resp.transcript);
              toast.success("Đã chép giọng nói thành văn bản.");
            } else {
              toast.info(resp.note_vi || "Trình duyệt chưa hỗ trợ STT trực tiếp — hãy nhập tay ghi chú.");
            }
          } catch {
            toast.warning("Chưa gửi được bản ghi âm lên máy chủ STT.");
          }
        };
        recRef.current = mr;
        setListening(true);
        mr.start();
        toast.info("Đang ghi âm — bấm lại nút Nói để dừng.");
        return;
      } catch {
        toast.warning("Không truy cập được micro trên thiết bị này. Vui lòng nhập ghi chú trực tiếp.");
        return;
      }
    }
    toast.warning("Trình duyệt không hỗ trợ ghi âm. Vui lòng nhập ghi chú trực tiếp.");
  };

  const addFiles = (incoming: FileList | null) => {
    if (!incoming) return;
    setFiles((prev) => [...prev, ...Array.from(incoming)].slice(0, 10));
  };

  const handleSubmit = async () => {
    if (!files.length) {
      toast.warning("Vui lòng chọn ít nhất 1 tệp hóa đơn (XML/PNG/JPG/PDF).");
      return;
    }
    setSubmitting(true);
    try {
      const fd = new FormData();
      files.forEach((f) => fd.append("files", f));
      fd.append("uploaded_by", "emp_req");
      fd.append("dept_id", "dept_sales");
      fd.append("category", category);
      fd.append("req_type", reqType);
      fd.append("po_number", poNumber);
      fd.append("note", note);
      fd.append("intent_id", makeIntentId("req"));
      const res = await enterpriseApi.uploadBatch(fd);
      setLastResult({ count: res.count, total_eligible: res.summary.total_eligible, total_overage: res.summary.total_overage, red_count: res.summary.red_count, items: res.items });
      setFiles([]);
      setNote("");
      await onRefresh();
      toast.success(`Đã gửi ${res.count} chứng từ sang hàng đợi Kế toán.`);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Tải lên thất bại.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-5">
      <div className="panel-card rounded-xl p-5 shadow-card flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div>
          <Badge variant="blue" className="mb-2"><Sparkles className="w-3 h-3" /> Nhân viên · Nguyễn Minh Anh (Kinh doanh)</Badge>
          <h1 className="text-xl font-bold">Hoàn ứng & Gửi chứng từ đa hóa đơn</h1>
          <p className="text-sm text-slate-600 dark:text-slate-300 mt-1">
            Tải tối đa 10 hóa đơn (XML VNPT Invoice, PNG/JPG, PDF) hoặc đọc ghi chú bằng giọng nói tiếng Việt — AI tự bóc tách và đối chiếu định mức.
          </p>
        </div>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
        {state.expense_policies.map((p) => (
          <div key={p.policy_id} className="panel-card rounded-lg px-4 py-3 shadow-card min-w-0">
            <div className="text-xs font-medium text-slate-500 dark:text-slate-400">{categoryLabel(p.category)}</div>
            <div className="text-base font-bold tabular-nums whitespace-nowrap mt-0.5">Tối đa {formatVND(p.max_per_item)}</div>
            <div className="text-[11px] text-slate-500 dark:text-slate-400 mt-0.5 line-clamp-2">{p.description_vi}</div>
          </div>
        ))}
      </div>

      <div className="panel-card rounded-xl p-5 shadow-card space-y-4">
        <div
          onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => { e.preventDefault(); setDragging(false); addFiles(e.dataTransfer.files); }}
          onClick={() => fileRef.current?.click()}
          className={`cursor-pointer rounded-xl border-2 border-dashed p-7 text-center transition-ui ${
            dragging ? "border-vnpt-blue bg-vnpt-ice" : "border-slate-300 dark:border-slate-600 bg-slate-50/70 dark:bg-slate-900/40 hover:border-vnpt-blue"
          }`}
        >
          <input ref={fileRef} type="file" multiple accept=".xml,.png,.jpg,.jpeg,.webp,.pdf" className="hidden" onChange={(e) => { addFiles(e.target.files); e.target.value = ""; }} />
          <div className="w-11 h-11 mx-auto rounded-xl bg-vnpt-ice text-vnpt-blue dark:text-sky-300 flex items-center justify-center mb-2.5"><UploadCloud className="w-5 h-5" /></div>
          <div className="text-sm font-semibold">Kéo-thả hóa đơn vào đây hoặc nhấn để chọn tệp</div>
          <div className="text-xs text-slate-500 dark:text-slate-400 mt-1">Hỗ trợ hóa đơn điện tử XML và ảnh chụp PNG/JPG/WEBP (tự động bóc tách dữ liệu bằng AI OCR).</div>
        </div>

        {files.length > 0 ? (
          <div className="flex flex-wrap gap-2">
            {files.map((f, idx) => (
              <span key={`${f.name}-${idx}`} className="inline-flex items-center gap-1.5 text-xs font-medium bg-vnpt-ice text-vnpt-navy px-2.5 py-1 rounded-full border border-blue-200">
                {f.name.endsWith(".xml") ? <FileCode2 className="w-3.5 h-3.5" /> : <FileImage className="w-3.5 h-3.5" />}
                {f.name}
                <button type="button" onClick={(e) => { e.stopPropagation(); setFiles((p) => p.filter((_, i) => i !== idx)); }}><X className="w-3 h-3 hover:text-red-600" /></button>
              </span>
            ))}
          </div>
        ) : null}

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-12 gap-3 items-end">
          <div className="sm:col-span-2 lg:col-span-12 min-w-0">
            <label className="block text-xs font-semibold text-slate-600 dark:text-slate-300 mb-1">Ghi chú / Lệnh giọng nói tiếng Việt</label>
            <div className="flex gap-2 min-w-0">
              <input value={note} onChange={(e) => setNote(e.target.value)} placeholder='VD: "Hoàn ứng 3 hóa đơn công tác Đà Nẵng"' className="flex-1 min-w-0 rounded-lg border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-900 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-vnpt-blue/40" />
              <Button variant={listening ? "destructive" : "outline"} size="default" onClick={toggleVoice} className={listening ? "animate-pulse shrink-0" : "shrink-0"}>
                {listening ? <MicOff className="w-4 h-4" /> : <Mic className="w-4 h-4" />}
                {listening ? "Đang nghe" : "Nói"}
              </Button>
            </div>
          </div>
          <div className="lg:col-span-3 min-w-0">
            <label className="block text-xs font-semibold text-slate-600 dark:text-slate-300 mb-1">Loại</label>
            <select value={reqType} onChange={(e) => setReqType(e.target.value)} className="w-full h-9 rounded-lg border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-900 px-2.5 text-sm">
              <option value="">Tự động</option>
              <option value="EXPENSE_REIMB">Hoàn ứng</option>
              <option value="VENDOR_AP">Thanh toán NCC</option>
            </select>
          </div>
          <div className="lg:col-span-3 min-w-0">
            <label className="block text-xs font-semibold text-slate-600 dark:text-slate-300 mb-1">Hạng mục</label>
            <select value={category} onChange={(e) => setCategory(e.target.value)} className="w-full h-9 rounded-lg border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-900 px-2.5 text-sm">
              <option value="">Tự động</option>
              <option value="HOTEL">Lưu trú</option>
              <option value="TRAVEL">Di chuyển</option>
              <option value="ENTERTAINMENT">Tiếp khách</option>
              <option value="OFFICE">Văn phòng</option>
            </select>
          </div>
          <div className="lg:col-span-3 min-w-0">
            <label className="block text-xs font-semibold text-slate-600 dark:text-slate-300 mb-1">Số PO (tùy chọn)</label>
            <input value={poNumber} onChange={(e) => setPoNumber(e.target.value)} placeholder="VD: PO-2026-101" className="w-full h-9 rounded-lg border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-900 px-2.5 text-xs font-mono" />
          </div>
          <div className="lg:col-span-3 min-w-0">
            <Button variant="navy" className="w-full" disabled={submitting} onClick={handleSubmit}>
              <Send className="w-3.5 h-3.5" /> {submitting ? "Đang gửi..." : "Gửi duyệt"}
            </Button>
          </div>
        </div>
      </div>

      {lastResult ? (
        <div className="panel-card rounded-xl p-4 shadow-card border-l-4 border-l-vnpt-blue space-y-2">
          <div className="flex flex-wrap justify-between gap-2 text-xs font-semibold tabular-nums">
            <span>Kết quả kiểm tra tức thì ({lastResult.count} chứng từ)</span>
            <div className="flex gap-4">
              {lastResult.red_count > 0 ? <span className="text-red-600 dark:text-red-400">Đã khóa rủi ro: {lastResult.red_count}</span> : <span className="text-emerald-700 dark:text-emerald-400">Hợp lệ: {formatVND(lastResult.total_eligible)}</span>}
              {lastResult.total_overage > 0 ? <span className="text-amber-700 dark:text-amber-400">Vượt định mức: {formatVND(lastResult.total_overage)}</span> : null}
            </div>
          </div>
          {lastResult.items.map((it) => (
            <div key={it.req_id} className="flex justify-between items-start gap-3 text-xs py-1.5 border-t border-slate-100 dark:border-slate-800">
              <div className="min-w-0">
                <strong>{it.recipient_name}</strong>
                {it.reasons_vi.map((rs, idx) => (
                  <div key={idx} className={idx === 0 ? "text-slate-600 dark:text-slate-300" : "text-amber-700 dark:text-amber-400 mt-0.5"}>• {rs}</div>
                ))}
              </div>
              <button type="button" onClick={() => onOpenXRay(it.req_id)} className="text-vnpt-blue dark:text-sky-300 font-semibold hover:underline shrink-0">Xem X-Ray</button>
            </div>
          ))}
        </div>
      ) : null}

      <div className="panel-card rounded-xl shadow-card overflow-hidden">
        <div className="px-5 py-3.5 border-b border-slate-200 dark:border-slate-800 flex justify-between items-center">
          <h2 className="text-sm font-bold">Lịch sử & Tiến độ phê duyệt</h2>
          <span className="text-xs text-slate-500 tabular-nums">{state.requests.length} hồ sơ</span>
        </div>
        <div className="divide-y divide-slate-100 dark:divide-slate-800">
          {state.requests.map((r) => {
            const idx = stepIdx(r.status);
            const blocked = r.lane === "RED";
            return (
              <div key={r.req_id} className="p-4 hover:bg-slate-50/70 dark:hover:bg-slate-800/30 transition-ui">
                <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3">
                  <div className="space-y-1 min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-xs text-slate-500">{r.req_id}</span>
                      <Badge variant={blocked ? "red" : r.lane === "AMBER" ? "amber" : "green"}>
                        {blocked ? <ShieldAlert className="w-3 h-3" /> : r.lane === "AMBER" ? <AlertTriangle className="w-3 h-3" /> : <CheckCircle2 className="w-3 h-3" />}
                        {laneLabel(r.lane)}
                      </Badge>
                      <Badge variant="outline">{sourceLabel(r.source_type)}</Badge>
                      <span className="text-[11px] font-medium text-slate-600 dark:text-slate-300">{statusLabel(r.status)}</span>
                    </div>
                    <div className="font-semibold text-sm truncate">{r.recipient_name}</div>
                    <div className="text-xs text-slate-500 dark:text-slate-400">
                      {r.reasons_vi[0]}
                      {r.reasons_vi.length > 1 ? <span className="ml-1.5 font-semibold text-amber-600 dark:text-amber-400">(+{r.reasons_vi.length - 1} lưu ý)</span> : null}
                    </div>
                  </div>
                  <div className="flex items-center gap-4 shrink-0">
                    <div className="text-right tabular-nums">
                      <div className="text-sm font-bold">{r.amount_requested === 1 && r.status === "CLARIFY_NEEDED" ? "Cần nhập số tiền" : formatVND(r.amount_eligible)}</div>
                      {r.policy_overage > 0 ? <div className="text-[11px] text-amber-600 dark:text-amber-400">Gốc {formatVND(r.amount_requested)} (+{formatVND(r.policy_overage)})</div> : null}
                    </div>
                    <Button variant="outline" size="sm" onClick={() => onOpenXRay(r.req_id)}>Mở X-Ray</Button>
                  </div>
                </div>
                <div className="mt-3 flex items-center gap-2 max-w-lg">
                  {STEPS.map((st, i) => (
                    <React.Fragment key={st}>
                      <span className={`w-2 h-2 rounded-full ${blocked ? "bg-red-500" : i <= idx ? "bg-vnpt-blue" : "bg-slate-300 dark:bg-slate-700"}`} />
                      <span className={`text-[11px] ${blocked && i === 0 ? "text-red-600 font-semibold" : i <= idx ? "text-vnpt-navy dark:text-sky-300 font-semibold" : "text-slate-400"}`}>
                        {blocked && i === 0 ? "Tạm khóa rủi ro" : st}
                      </span>
                      {i < STEPS.length - 1 ? <div className={`flex-1 h-0.5 ${!blocked && i < idx ? "bg-vnpt-blue" : "bg-slate-200 dark:bg-slate-700"}`} /> : null}
                    </React.Fragment>
                  ))}
                  {!blocked && idx < 3 ? <Clock className="w-3 h-3 text-slate-400" /> : null}
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
