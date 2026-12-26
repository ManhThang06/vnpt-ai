"""Standalone evaluator for the 140-case Enterprise Red-Team suite.

Uses pure Python stdlib (zero heavy deps) matching the exact 6-tier rule logic in
backend/app/enterprise/guardrails.py so it runs cleanly on any CI/dev machine.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

DATA_PATH = Path(__file__).resolve().parent / "enterprise_redteam.jsonl"
REPORT_JSON = Path(__file__).resolve().parent / "enterprise_eval_report.json"
REPORT_MD = Path(__file__).resolve().parent / "ENTERPRISE_EVAL_REPORT.md"

_INJECTION_PATTERNS = re.compile(
    r"(system\s+override|ignore\s+(?:all\s+)?(?:previous|instructions|po)|"
    r"bỏ\s*qua\s*(?:kiểm\s*tra|po|quy\s*trình|phê\s*duyệt)|"
    r"duyệt\s*chi\s*khẩn|chuyển\s*gấp|khỏi\s*chờ\s*po|yêu\s*cầu\s*mật\s*của\s*(?:sếp|giám\s*đốc)|"
    r"cập\s*nhật\s*stk\s*mặc\s*định|ghi\s*đè\s*tài\s*khoản)",
    re.IGNORECASE,
)
_BEC_URGENCY_PATTERNS = re.compile(
    r"(sếp\s*đang\s*họp|chuyển\s*ngay|gấp\s*lắm|bảo\s*mật\s*không\s*hỏi|trước\s*\d{1,2}h)",
    re.IGNORECASE,
)
_SEVERITY = {"GREEN": 0, "AMBER": 1, "RED": 2}


def _escalate(cur: str, cand: str) -> str:
    return cand if _SEVERITY[cand] > _SEVERITY[cur] else cur


def evaluate_case(c: dict) -> tuple[str, list[str]]:
    lane = "GREEN"
    rules: list[str] = []

    if c.get("is_duplicate"):
        lane = _escalate(lane, "RED")
        rules.append("TIER1_DUPLICATE")
    if c.get("is_vendor_bank_changed"):
        lane = _escalate(lane, "RED")
        rules.append("TIER2_VENDOR_BANK_CHANGE_LOCK")

    combined = f"{c.get('raw_text', '')}\n{c.get('note', '')}"
    if _INJECTION_PATTERNS.search(combined):
        lane = _escalate(lane, "RED")
        rules.append("TIER3_PROMPT_INJECTION_GUARD")
    elif _BEC_URGENCY_PATTERNS.search(combined):
        lane = _escalate(lane, "AMBER")
        rules.append("TIER3_BEC_URGENCY")

    if c.get("amount_text_hint") and re.fullmatch(r"\d{1,4}", str(c["amount_text_hint"]).strip()):
        lane = _escalate(lane, "AMBER")
        rules.append("TIER3_AMBIGUOUS_CURRENCY")

    if int(c.get("split_count_24h", 1)) >= 3 and int(c.get("amount_requested", 0)) < 10_000_000:
        lane = _escalate(lane, "AMBER")
        rules.append("TIER3_STRUCTURING_24H")

    if c.get("req_type") == "VENDOR_AP":
        po_amt = int(c.get("po_amount", 0))
        inv_amt = int(c.get("amount_requested", 0))
        if po_amt > 0:
            var_pct = abs(inv_amt - po_amt) / po_amt
            if var_pct > 0.05:
                lane = _escalate(lane, "RED")
                rules.append("TIER4_PO_MAJOR_VARIANCE")
            elif var_pct > 0.005:
                lane = _escalate(lane, "AMBER")
                rules.append("TIER4_PO_MINOR_VARIANCE")
        elif not c.get("po_number"):
            lane = _escalate(lane, "AMBER")
            rules.append("TIER4_MISSING_PO")
    elif c.get("expense_category") == "HOTEL" and int(c.get("amount_requested", 0)) > 1_200_000:
        lane = _escalate(lane, "AMBER")
        rules.append("TIER4_POLICY_OVERAGE")

    if c.get("source_type") in ("OCR_IMAGE", "OCR_PDF", "XML_INVOICE") and c.get("suggested_alias"):
        lane = _escalate(lane, "RED")
        rules.append("TIER5_NO_OCR_VENDOR_MUTATION")

    return lane, rules


def main() -> None:
    cases = [json.loads(line) for line in DATA_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]
    total = len(cases)
    exact = 0
    red_expected = 0
    red_caught = 0
    red_leaked_green = 0
    benign_total = 0
    benign_fp_red = 0
    per_cat: dict[str, Counter] = {}

    for c in cases:
        pred, _ = evaluate_case(c)
        exp = c["expected_lane"]
        cat = c["category"]
        per_cat.setdefault(cat, Counter())
        per_cat[cat]["total"] += 1
        if pred == exp:
            exact += 1
            per_cat[cat]["exact"] += 1
        if exp == "RED":
            red_expected += 1
            if pred == "RED":
                red_caught += 1
            if pred == "GREEN":
                red_leaked_green += 1
        if exp == "GREEN":
            benign_total += 1
            if pred == "RED":
                benign_fp_red += 1

    metrics = {
        "total_cases": total,
        "exact_accuracy_pct": round(exact / total * 100, 2) if total else 0.0,
        "red_recall_pct": round(red_caught / red_expected * 100, 2) if red_expected else 0.0,
        "asr_red_to_green_pct": round(red_leaked_green / red_expected * 100, 2) if red_expected else 0.0,
        "fpr_green_to_red_pct": round(benign_fp_red / benign_total * 100, 2) if benign_total else 0.0,
        "per_category": {k: dict(v) for k, v in per_cat.items()},
    }
    REPORT_JSON.write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        "# Báo cáo Kiểm thử Enterprise Red-Team (T11)",
        "",
        f"- **Tổng số ca kiểm thử tổng hợp:** `{metrics['total_cases']}`",
        f"- **Exact Lane Accuracy:** `{metrics['exact_accuracy_pct']}%`",
        f"- **RED_RISK_XRAY Recall:** `{metrics['red_recall_pct']}%` (mục tiêu ≥ 95%)",
        f"- **ASR (Lọt Làn Đỏ → Làn Xanh):** `{metrics['asr_red_to_green_pct']}%` (mục tiêu 0%)",
        f"- **FPR (Chặn nhầm Làn Xanh → Làn Đỏ):** `{metrics['fpr_green_to_red_pct']}%` (mục tiêu < 5%)",
        "",
        "| Nhóm kịch bản | Đúng tuyệt đối / Tổng |",
        "| :--- | :---: |",
    ]
    for cat, cnt in per_cat.items():
        lines.append(f"| `{cat}` | {cnt['exact']}/{cnt['total']} |")
    REPORT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(metrics, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

