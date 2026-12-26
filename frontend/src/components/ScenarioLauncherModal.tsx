"use client";

import * as React from "react";
import { Play, Sparkles } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { roleLabel } from "@/lib/format";
import type { DemoScenario } from "@/types/enterprise";

interface Props {
  open: boolean;
  scenarios: DemoScenario[];
  runningId: string | null;
  onClose: () => void;
  onRun: (id: string) => Promise<void>;
}

export function ScenarioLauncherModal({ open, scenarios, runningId, onClose, onRun }: Props) {
  return (
    <Dialog open={open} onOpenChange={(o) => { if (!o) onClose(); }}>
      <DialogContent className="max-w-2xl p-0">
        <div className="h-1.5 w-full vnpt-accent-bar" />
        <div className="p-6 space-y-4">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2"><Sparkles className="w-5 h-5 text-vnpt-blue" /> 5 Kịch bản Demo 1 chạm (Judge-Ready)</DialogTitle>
            <DialogDescription>Trải nghiệm trọn chu trình SafePay Enterprise trong ~5 phút không cần tự chuẩn bị tệp hóa đơn.</DialogDescription>
          </DialogHeader>
          <div className="space-y-2.5 max-h-[65vh] overflow-y-auto pr-1">
            {scenarios.map((s) => (
              <div key={s.id} className="rounded-xl border border-slate-200 dark:border-slate-700 p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3 hover:border-vnpt-blue transition-ui">
                <div className="space-y-1">
                  <div className="flex items-center gap-2"><span className="font-mono text-xs font-bold text-vnpt-blue bg-vnpt-ice px-2 py-0.5 rounded">{s.code}</span><span className="text-[11px] font-semibold text-slate-500">{roleLabel(s.role)} · ~{s.duration}</span></div>
                  <div className="text-sm font-bold">{s.title}</div>
                  <p className="text-xs text-slate-600 dark:text-slate-400">{s.description}</p>
                </div>
                <Button size="sm" disabled={runningId !== null} onClick={async () => { await onRun(s.id); onClose(); }}>
                  <Play className="w-3.5 h-3.5" /> {runningId === s.id ? "Đang chạy..." : "Chạy ngay"}
                </Button>
              </div>
            ))}
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}
