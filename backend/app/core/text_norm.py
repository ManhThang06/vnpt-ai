"""
text_norm.py — Chuẩn hóa văn bản tiếng Việt cho SafePay Agent.
Nguồn: tutorial.md mục 2.
"""

import re
import unicodedata

HONORIFICS = ("thang ", "con ", "anh ", "chi ", "em ", "ong ", "ba ", "chu ", "co ", "bac ", "sep ")


def normalize_text(s: str) -> str:
    """'thằng Nam' -> 'thang nam'"""
    s = unicodedata.normalize("NFD", s.strip().lower().replace("đ", "d"))
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", s)


def strip_honorific(n: str) -> str:
    """'thang nam' -> 'nam'; 'sep' đứng một mình giữ nguyên"""
    for h in HONORIFICS:
        if n.startswith(h) and len(n) > len(h):
            return n[len(h):].strip()
    return n


# SafePay Enterprise additions — zero-width sanitization & safe account masking
_ZERO_WIDTH_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff]")


def strip_zero_width(s: str) -> str:
    if not s:
        return ""
    return _ZERO_WIDTH_RE.sub("", s)


def mask_account_display(account_number: str) -> str:
    """Keep last 4 digits visible for safe UI/tool reference."""
    digits = re.sub(r"\s+", "", account_number or "")
    if len(digits) <= 4:
        return "*" * len(digits)
    return f"{'*' * (len(digits) - 4)}{digits[-4:]}"
