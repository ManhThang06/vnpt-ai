"""
privacy_proxy.py — Regex Privacy Proxy (Masking/De-masking tạm trong RAM)
và khóa đầu ra Zero-PII cho tool `lookup_contact`.

Đặc tả (CONTEXT.md mục 3.2 & tutorial.md mục 2):
- Quét chuỗi đầu vào bằng Regex nhận diện:
  * STK ngân hàng (8–16 chữ số) -> <ACCT_k>
  * SĐT Việt Nam (0[3|5|7|8|9]\\d{8}) -> <PHONE_k>
  * Số CCCD (12 chữ số) -> <CCCD_k>
- Bảng ánh xạ (mapping table) chỉ lưu tạm trong RAM theo phiên với TTL mặc định 5 phút (300s).
- Tool `lookup_contact` khóa cứng đầu ra Zero-PII: chỉ trả các trường được phép
  (`contact_id`, `alias`, `bank_code`, `masked_acct` dạng `****789`),
  tuyệt đối không để lọt STK/SĐT/CCCD thật.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import re
import sqlite3
import time
from typing import Callable
import unicodedata

from app.core.text_norm import HONORIFICS, normalize_text
from app.db.repo.contacts import lookup_contact_zero_pii

DEFAULT_TTL_SECONDS = 300.0  # 5 phút theo CONTEXT.md mục 3.1

# Regex nhận diện PII theo thứ tự ưu tiên ngữ cảnh
_LABELED_ACCT_RE = re.compile(
    r"(?i)(\b(?:stk|số\s*tài\s*khoản|so\s*tai\s*khoan|tài\s*khoản|tai\s*khoan|số\s*tk|so\s*tk)\s*[:#-]?\s*)(\d{8,16})\b"
)
_LABELED_CCCD_RE = re.compile(
    r"(?i)(\b(?:cccd|cmnd|căn\s*cước(?:\s*công\s*dân)?|can\s*cuoc(?:\s*cong\s*dan)?)\s*[:#-]?\s*)(\d{12})\b"
)
_LABELED_PHONE_RE = re.compile(
    r"(?i)(\b(?:sđt|sdt|điện\s*thoại|dien\s*thoai|số\s*điện\s*thoại|phone)\s*[:#-]?\s*)(0[35789]\d{8})\b"
)
_BANK_SUFFIX_ACCT_RE = re.compile(
    r"(?i)(?<!\d)(\d{8,16})(\s+(?:ngân\s*hàng|ngan\s*hang|bank|vcb|tcb|acb|bidv|vtb|tpb|vpb|stb|vib|mb(?:\s*bank)?|vietcombank|techcombank|mbbank)\b)"
)
_BARE_PHONE_RE = re.compile(r"(?<!\d)(0[35789]\d{8})(?!\d)")
_BARE_ACCT_RE = re.compile(r"(?<!\d)(\d{8,16})(?!\d)")

_TOKEN_RE = re.compile(r"<(?:ACCT|PHONE|CCCD)_\d+>")
_MASKED_ACCT_RE = re.compile(r"^\*{4}.{1,3}$")
_RAW_PII_LEAK_RE = re.compile(r"(?<!\d)(?:0[35789]\d{8}|\d{8,16})(?!\d)")

ALLOWED_ZERO_PII_KEYS = frozenset(
    {"contact_id", "alias", "bank_code", "masked_acct"}
)


@dataclass
class _SessionMapping:
    token_to_raw: dict[str, str] = field(default_factory=dict)
    raw_to_token: dict[str, str] = field(default_factory=dict)
    counters: dict[str, int] = field(default_factory=lambda: {"ACCT": 0, "PHONE": 0, "CCCD": 0})
    expires_at: float = 0.0


@dataclass(frozen=True)
class MaskResult:
    masked_text: str
    tokens: dict[str, str]  # token -> kind ('ACCT' | 'PHONE' | 'CCCD'), KHÔNG chứa raw PII


class PrivacyProxy:
    """
    Privacy Proxy lưu bảng ánh xạ tạm trong RAM theo `session_id` với TTL.
    """

    def __init__(
        self,
        ttl_seconds: float = DEFAULT_TTL_SECONDS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._ttl_seconds = ttl_seconds
        self._clock = clock
        self._sessions: dict[str, _SessionMapping] = {}

    def _purge_expired(self) -> None:
        now = self._clock()
        expired = [sid for sid, sess in self._sessions.items() if sess.expires_at <= now]
        for sid in expired:
            del self._sessions[sid]

    def _get_or_create_session(self, session_id: str) -> _SessionMapping:
        self._purge_expired()
        now = self._clock()
        sess = self._sessions.get(session_id)
        if sess is None:
            sess = _SessionMapping(expires_at=now + self._ttl_seconds)
            self._sessions[session_id] = sess
        else:
            sess.expires_at = now + self._ttl_seconds
        return sess

    def _register(self, sess: _SessionMapping, kind: str, raw_value: str) -> str:
        existing = sess.raw_to_token.get(raw_value)
        if existing is not None:
            return existing
        sess.counters[kind] += 1
        token = f"<{kind}_{sess.counters[kind]}>"
        sess.raw_to_token[raw_value] = token
        sess.token_to_raw[token] = raw_value
        return token

    def mask(self, session_id: str, text: str) -> MaskResult:
        """
        Thay thế STK (8-16 số), SĐT VN, CCCD (12 số) thành token ẩn danh
        <ACCT_k>, <PHONE_k>, <CCCD_k> và lưu mapping trong RAM theo session_id.
        """
        sess = self._get_or_create_session(session_id)
        tokens_found: dict[str, str] = {}

        def _sub_labeled(kind: str) -> Callable[[re.Match[str]], str]:
            def _repl(match: re.Match[str]) -> str:
                prefix, raw = match.group(1), match.group(2)
                tok = self._register(sess, kind, raw)
                tokens_found[tok] = kind
                return f"{prefix}{tok}"

            return _repl

        def _sub_bare(kind: str) -> Callable[[re.Match[str]], str]:
            def _repl(match: re.Match[str]) -> str:
                raw = match.group(1)
                tok = self._register(sess, kind, raw)
                tokens_found[tok] = kind
                return tok

            return _repl

        def _sub_bank_suffix(match: re.Match[str]) -> str:
            raw, suffix = match.group(1), match.group(2)
            tok = self._register(sess, "ACCT", raw)
            tokens_found[tok] = "ACCT"
            return f"{tok}{suffix}"

        out = text
        # 1. Ngữ cảnh tường minh trước (VD: "STK 0987654321" hoặc "0981530964 MB Bank" phải là ACCT, không phải PHONE)
        out = _LABELED_ACCT_RE.sub(_sub_labeled("ACCT"), out)
        out = _LABELED_CCCD_RE.sub(_sub_labeled("CCCD"), out)
        out = _LABELED_PHONE_RE.sub(_sub_labeled("PHONE"), out)
        out = _BANK_SUFFIX_ACCT_RE.sub(_sub_bank_suffix, out)
        # 2. Số trần không nhãn: SĐT VN (10 số) trước, rồi STK (8-16 số)
        out = _BARE_PHONE_RE.sub(_sub_bare("PHONE"), out)
        out = _BARE_ACCT_RE.sub(_sub_bare("ACCT"), out)

        return MaskResult(masked_text=out, tokens=tokens_found)

    def demask(self, session_id: str, text: str) -> str:
        """
        Ánh xạ ngược token (<ACCT_1>, <PHONE_1>, <CCCD_1>) về giá trị thật trong RAM.
        Nếu phiên đã hết hạn hoặc không tồn tại, không giải mã (trả nguyên chuỗi).
        """
        self._purge_expired()
        sess = self._sessions.get(session_id)
        if sess is None:
            return text

        def _repl(match: re.Match[str]) -> str:
            tok = match.group(0)
            return sess.token_to_raw.get(tok, tok)

        return _TOKEN_RE.sub(_repl, text)

    def resolve_token(self, session_id: str, token: str) -> str | None:
        """Tra cứu 1 token cụ thể trong RAM (dùng cục bộ ở Backend)."""
        self._purge_expired()
        sess = self._sessions.get(session_id)
        if sess is None:
            return None
        return sess.token_to_raw.get(token)

    def clear_session(self, session_id: str) -> None:
        """Xóa ngay bảng ánh xạ của phiên khỏi RAM."""
        self._sessions.pop(session_id, None)

    def has_session(self, session_id: str) -> bool:
        self._purge_expired()
        return session_id in self._sessions


def _mask_account_tail(account_or_masked: str) -> str:
    """Đảm bảo định dạng masked_acct luôn là '****' + 3 ký tự cuối (VD: '****789')."""
    if _MASKED_ACCT_RE.match(account_or_masked):
        return account_or_masked
    tail = account_or_masked[-3:] if len(account_or_masked) >= 3 else account_or_masked
    return f"****{tail}"


def _sanitize_alias_no_pii(alias: str) -> str:
    """Chặn tuyệt đối mọi chuỗi STK/SĐT/CCCD vô tình lọt vào trường alias trả cho LLM."""
    return _RAW_PII_LEAK_RE.sub("****", alias)


def _has_vietnamese_diacritics(text: str) -> bool:
    nfc = unicodedata.normalize("NFC", text.strip().lower())
    return normalize_text(nfc) != nfc


def _strip_honorific_words(text: str) -> list[str]:
    nfc = re.sub(r"\s+", " ", unicodedata.normalize("NFC", text.strip().lower()))
    words = [w for w in nfc.split(" ") if w]
    if len(words) > 1:
        first_norm = normalize_text(words[0]) + " "
        if first_norm in HONORIFICS:
            return words[1:]
    return words


def _is_diacritic_compatible(query: str, alias_raw: str) -> bool:
    """
    Phân biệt gõ không dấu ('nam' -> khớp 'Nam') với gõ sai dấu ('Năm' vs 'Nam', 'mình' vs 'Minh').
    - Nếu query không có dấu tiếng Việt -> cho phép khớp.
    - Nếu từ trong query có dấu -> bắt buộc khớp chính xác từng dấu của từ tương ứng trong alias_raw.
    """
    if not _has_vietnamese_diacritics(query):
        return True

    q_words = _strip_honorific_words(query)
    a_words = _strip_honorific_words(alias_raw)
    if not q_words or not a_words:
        return True

    q_norms = [normalize_text(w) for w in q_words]
    a_norms = [normalize_text(w) for w in a_words]

    # Khớp theo phần đuôi (VD: 'Minh' vs 'Lê Quang Minh') hoặc phần đầu
    aligned_pairs: list[tuple[str, str]] | None = None
    if len(a_words) >= len(q_words):
        if a_norms[-len(q_words) :] == q_norms:
            aligned_pairs = list(zip(q_words, a_words[-len(q_words) :]))
        elif a_norms[: len(q_words)] == q_norms:
            aligned_pairs = list(zip(q_words, a_words[: len(q_words)]))

    if aligned_pairs is not None:
        return all(
            (qw == aw) if _has_vietnamese_diacritics(qw) else True
            for qw, aw in aligned_pairs
        )

    # Fallback: đối chiếu từng từ có dấu trong query với các từ cùng dạng không dấu trong alias
    for qw, qn in zip(q_words, q_norms):
        if not _has_vietnamese_diacritics(qw):
            continue
        same_norm_aliases = [aw for aw, an in zip(a_words, a_norms) if an == qn]
        if same_norm_aliases and qw not in same_norm_aliases:
            return False
    return True


def lookup_contact_with_fuzzy(conn: sqlite3.Connection, owner_id: str, query: str) -> dict:
    """
    Tra cứu danh bạ Zero-PII tách biệt giữa:
    - `matches`: khớp chính xác (hoặc query không dấu).
    - `fuzzy_matches`: chỉ khớp khi bỏ dấu (do người dùng gõ sai dấu tiếng Việt, VD: 'Năm' vs 'Nam').
    """
    raw_result = lookup_contact_zero_pii(conn, owner_id, query)
    exact_matches: list[dict[str, str]] = []
    fuzzy_matches: list[dict[str, str]] = []

    for item in raw_result.get("matches", []):
        locked_item = {
            "contact_id": str(item["contact_id"]),
            "alias": _sanitize_alias_no_pii(str(item["alias"])),
            "bank_code": str(item["bank_code"]),
            "masked_acct": _mask_account_tail(str(item["masked_acct"])),
        }
        assert set(locked_item.keys()) == ALLOWED_ZERO_PII_KEYS
        assert _MASKED_ACCT_RE.match(locked_item["masked_acct"])

        alias_rows = conn.execute(
            "SELECT alias_raw FROM contact_aliases WHERE contact_id = ?",
            (locked_item["contact_id"],),
        ).fetchall()
        candidate_aliases = [str(r["alias_raw"]) for r in alias_rows] or [str(item["alias"])]

        if any(_is_diacritic_compatible(query, a_raw) for a_raw in candidate_aliases):
            exact_matches.append(locked_item)
        else:
            fuzzy_matches.append(locked_item)

    return {"matches": exact_matches, "fuzzy_matches": fuzzy_matches}


def lookup_contact(conn: sqlite3.Connection, owner_id: str, query: str) -> dict:
    """
    Tra cứu danh bạ nội bộ. Tool sẽ lọc các trường trước khi trả cho LLM.

    Khóa cứng đầu ra theo chuẩn Zero-PII:
    - Chỉ giữ đúng whitelist key: contact_id, alias, bank_code, masked_acct.
    - `masked_acct` bắt buộc dạng `****xxx` (3 số cuối).
    - Chặn/ẩn mọi chuỗi số PII (8-16 số, SĐT VN) nếu có trong alias.
    - Tuyệt đối KHÔNG trả account_number đầy đủ, full_name, SĐT, số dư.
    """
    return {"matches": lookup_contact_with_fuzzy(conn, owner_id, query)["matches"]}


# ===========================================================================
# SafePay Enterprise Extension: EnterprisePrivacyProxy & PrivacyTraceStore
# Kế thừa trực tiếp PrivacyProxy (TTL 300s trong RAM), bổ sung mask
# <TAX_ID_k>, <VENDOR_k>, <CONTRACT_k>, <EMP_k> + Fail-Closed + Trace Viewer.
# ===========================================================================
from datetime import datetime, timezone
import json
import threading
from typing import Any
import uuid

from app.core.text_norm import strip_zero_width

_ENT_PHONE_RE = re.compile(r"(?<!\d)(?:\+84|0)(?:3|5|7|8|9)\d{8}(?!\d)")
_ENT_CCCD_RE = re.compile(r"(?<!\d)0\d{11}(?!\d)")
_ENT_TAX_ID_RE = re.compile(r"(?<!\d)\d{10}(?:-\d{3})?(?!\d)")
_ENT_BANK_ACCT_RE = re.compile(r"(?<!\d)\d{9,16}(?!\d)")
_ENT_CONTRACT_RE = re.compile(r"\b(?:HD|HĐ|CONTRACT)[-_]?\d{4}[-_]?\d+\b", re.IGNORECASE)
_ENT_BANK_LABEL_RE = re.compile(
    r"((?:STK|Số tài khoản|So tai khoan|TK|Account)\s*[:#]?\s*)(\d{8,18})",
    re.IGNORECASE,
)


class PrivacyLeakBlockedError(RuntimeError):
    """Fail-closed exception raised when outbound payload still contains raw enterprise PII."""

    def __init__(self, leaked_items: list[str]) -> None:
        self.leaked_items = leaked_items
        super().__init__(f"Fail-closed Privacy Guard blocked outbound payload ({len(leaked_items)} leak(s)).")


class EnterprisePrivacyProxy(PrivacyProxy):
    """Enterprise Zero-PII proxy extending inherited PrivacyProxy with trace store."""

    def __init__(
        self,
        ttl_seconds: float = DEFAULT_TTL_SECONDS,
        trace_limit: int = 50,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        super().__init__(ttl_seconds=ttl_seconds, clock=clock)
        self._trace_limit = trace_limit
        self._trace_lock = threading.RLock()
        self._traces: list[dict[str, Any]] = []

    def clear_traces(self) -> None:
        with self._trace_lock:
            self._sessions.clear()
            self._traces.clear()

    def mask_enterprise_text(
        self,
        text: str,
        *,
        session_id: str,
        vendor_names: list[str] | None = None,
        employee_names: list[str] | None = None,
        contract_refs: list[str] | None = None,
        known_accounts: list[str] | None = None,
        known_tax_ids: list[str] | None = None,
    ) -> tuple[str, dict[str, str], list[str]]:
        sess = self._get_or_create_session(session_id)
        out = strip_zero_width(text or "")
        sensitive: list[str] = []
        tokens_seen: dict[str, str] = {}

        def _mint(kind: str, raw: str) -> str:
            clean = raw.strip()
            existing = sess.raw_to_token.get(clean)
            if existing is not None:
                tokens_seen[existing] = kind
                return existing
            sess.counters[kind] = sess.counters.get(kind, 0) + 1
            tok = f"<{kind}_{sess.counters[kind]}>"
            sess.raw_to_token[clean] = tok
            sess.token_to_raw[tok] = clean
            tokens_seen[tok] = kind
            return tok

        def _replace_exact(values: list[str] | None, kind: str) -> None:
            nonlocal out
            if not values:
                return
            for raw in sorted({v.strip() for v in values if v and v.strip()}, key=len, reverse=True):
                if len(raw) < 3:
                    continue
                pat = re.compile(re.escape(raw), re.IGNORECASE)
                if pat.search(out):
                    tok = _mint(kind, raw)
                    out = pat.sub(tok, out)
                    sensitive.append(raw)

        _replace_exact(vendor_names, "VENDOR")
        _replace_exact(employee_names, "EMP")
        _replace_exact(contract_refs, "CONTRACT")
        _replace_exact(known_accounts, "ACCT")
        _replace_exact(known_tax_ids, "TAX_ID")

        out = _ENT_CONTRACT_RE.sub(lambda m: (sensitive.append(m.group(0)), _mint("CONTRACT", m.group(0)))[1], out)
        out = _ENT_BANK_LABEL_RE.sub(
            lambda m: (sensitive.append(m.group(2)), f"{m.group(1)}{_mint('ACCT', m.group(2))}")[1],
            out,
        )
        out = _ENT_CCCD_RE.sub(lambda m: (sensitive.append(m.group(0)), _mint("CCCD", m.group(0)))[1], out)
        out = _ENT_PHONE_RE.sub(lambda m: (sensitive.append(m.group(0)), _mint("PHONE", m.group(0)))[1], out)
        out = _ENT_TAX_ID_RE.sub(lambda m: (sensitive.append(m.group(0)), _mint("TAX_ID", m.group(0)))[1], out)
        out = _ENT_BANK_ACCT_RE.sub(lambda m: (sensitive.append(m.group(0)), _mint("ACCT", m.group(0)))[1], out)

        return out, tokens_seen, list(dict.fromkeys(sensitive))

    def assert_zero_pii_outbound(
        self, masked_payload: Any, sensitive_values: list[str] | None = None
    ) -> dict[str, Any]:
        serialized = (
            masked_payload if isinstance(masked_payload, str) else json.dumps(masked_payload, ensure_ascii=False)
        )
        leaked: list[str] = []
        for val in sensitive_values or []:
            if val and len(val) >= 4 and val.lower() in serialized.lower():
                leaked.append(f"raw_entity_len_{len(val)}")
        for label, pat in (
            ("CCCD", _ENT_CCCD_RE),
            ("PHONE", _ENT_PHONE_RE),
            ("TAX_ID", _ENT_TAX_ID_RE),
            ("ACCT", _ENT_BANK_ACCT_RE),
        ):
            if pat.search(serialized):
                leaked.append(f"pattern_{label}")
        if leaked:
            raise PrivacyLeakBlockedError(sorted(set(leaked)))
        return {"fail_closed_passed": True, "leaked_fields_count": 0}

    def create_trace(
        self,
        *,
        source_action: str,
        raw_internal: dict[str, Any],
        vendor_names: list[str] | None = None,
        employee_names: list[str] | None = None,
        contract_refs: list[str] | None = None,
        known_accounts: list[str] | None = None,
        known_tax_ids: list[str] | None = None,
        note_hint: str | None = None,
    ) -> dict[str, Any]:
        session_id = f"ent_{uuid.uuid4().hex[:8]}"
        trace_id = f"tr_{uuid.uuid4().hex[:10]}"
        masked_obj: dict[str, Any] = {}
        all_sensitive: list[str] = []
        token_summary: dict[str, str] = {}

        for key, val in raw_internal.items():
            if val is None or isinstance(val, (bool, int, float)):
                masked_obj[key] = val
                continue
            raw_str = val if isinstance(val, str) else json.dumps(val, ensure_ascii=False)
            masked_str, toks, sens = self.mask_enterprise_text(
                raw_str,
                session_id=session_id,
                vendor_names=vendor_names,
                employee_names=employee_names,
                contract_refs=contract_refs,
                known_accounts=known_accounts,
                known_tax_ids=known_tax_ids,
            )
            masked_obj[key] = masked_str
            all_sensitive.extend(sens)
            token_summary.update(toks)

        check = self.assert_zero_pii_outbound(masked_obj, all_sensitive)
        token_counts: dict[str, int] = {}
        for kind in token_summary.values():
            token_counts[kind] = token_counts.get(kind, 0) + 1

        trace = {
            "trace_id": trace_id,
            "source_action": source_action,
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "raw_internal": raw_internal,
            "masked_outbound": masked_obj,
            "tokens_masked": sorted(token_summary.keys()),
            "token_counts": token_counts,
            "leaked_fields_count": check["leaked_fields_count"],
            "fail_closed_passed": check["fail_closed_passed"],
            "ttl_seconds": int(self._ttl_seconds),
            "destination_zone": "Zone C1 (Vùng AI bên ngoài — dữ liệu đã ẩn danh 0% PII trong RAM)",
            "note_vi": note_hint
            or "Toàn bộ định danh doanh nghiệp đã được thay bằng nhãn ẩn danh trong RAM trước khi gửi ra ngoài.",
        }
        with self._trace_lock:
            self._traces.insert(0, trace)
            if len(self._traces) > self._trace_limit:
                self._traces = self._traces[: self._trace_limit]
        return trace

    def list_traces(self, limit: int = 20) -> list[dict[str, Any]]:
        with self._trace_lock:
            return [
                {
                    "trace_id": t["trace_id"],
                    "source_action": t["source_action"],
                    "created_at": t["created_at"],
                    "token_counts": t["token_counts"],
                    "tokens_masked_count": len(t["tokens_masked"]),
                    "leaked_fields_count": t["leaked_fields_count"],
                    "fail_closed_passed": t["fail_closed_passed"],
                }
                for t in self._traces[:limit]
            ]

    def get_trace(self, trace_id: str) -> dict[str, Any] | None:
        with self._trace_lock:
            for t in self._traces:
                if t["trace_id"] == trace_id:
                    return t
            return None
